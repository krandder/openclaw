#!/usr/bin/env python3
"""
RPC Health Monitor — tracks multiple RPCs per chain with redundancy.

Runs every 2-3 minutes via systemd timer. Checks connectivity, sync status,
getLogs support, and latency. Writes state to data/rpc-health-state.json.

Alerts via Telegram when:
  - The active/primary RPC is down
  - Fewer than 2 healthy RPCs remain for any chain
  - All RPCs for a chain are down (critical)
"""

import json
import os
import sys
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

WORKSPACE = Path(__file__).resolve().parent.parent
STATE_FILE = WORKSPACE / "data" / "rpc-health-state.json"
ALERT_STATE_FILE = WORKSPACE / "data" / "rpc-health-alert-state.json"

# Load secrets for Telegram alerts
SECRETS_FILE = WORKSPACE / "infra" / "secrets" / "env" / "secrets.env"

def load_secret(key):
    if not SECRETS_FILE.exists():
        return None
    for line in SECRETS_FILE.read_text().splitlines():
        if line.startswith(f"{key}="):
            return line.split("=", 1)[1].strip()
    return None

TELEGRAM_BOT_TOKEN = load_secret("TELEGRAM_BOT_TOKEN")
if not TELEGRAM_BOT_TOKEN:
    TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
KELVIN_CHAT_ID = os.environ.get("OPENCLAW_TELEGRAM_DM_TARGET", "1129753305")
GNOSIS_QUICKNODE_RPC_URL = os.environ.get("GNOSIS_QUICKNODE_RPC_URL", "").strip()
MAINNET_INFURA_RPC_URL = os.environ.get("MAINNET_INFURA_RPC_URL", "").strip()

# RPC pools per chain
RPC_POOLS = {
    "gnosis": {
        "chain_id": "0x64",
        "block_time_sec": 5,
        "rpcs": [
            {"name": "Gnosis Official",    "url": "https://rpc.gnosischain.com",      "role": "primary"},
            {"name": "dRPC",               "url": "https://gnosis.drpc.org",           "role": "fallback"},
            {"name": "PublicNode",          "url": "https://gnosis-rpc.publicnode.com", "role": "fallback"},
            {"name": "1RPC",               "url": "https://1rpc.io/gnosis",             "role": "fallback"},
        ],
    },
    "mainnet": {
        "chain_id": "0x1",
        "block_time_sec": 12,
        "rpcs": [
            {"name": "dRPC",               "url": "https://eth.drpc.org",              "role": "primary"},
            {"name": "PublicNode",          "url": "https://ethereum-rpc.publicnode.com","role": "fallback"},
            {"name": "1RPC",               "url": "https://1rpc.io/eth",               "role": "fallback"},
        ],
    },
}

if GNOSIS_QUICKNODE_RPC_URL:
    RPC_POOLS["gnosis"]["rpcs"].append(
        {"name": "QuikNode (optional)", "url": GNOSIS_QUICKNODE_RPC_URL, "role": "paid"}
    )
if MAINNET_INFURA_RPC_URL:
    RPC_POOLS["mainnet"]["rpcs"].append(
        {"name": "Infura (optional)", "url": MAINNET_INFURA_RPC_URL, "role": "paid"}
    )

# Thresholds
MAX_BLOCK_LAG = 50          # blocks behind consensus = "lagging"
GETLOGS_TEST_RANGE = 100    # blocks to test getLogs over
REQUEST_TIMEOUT = 10        # seconds per RPC call


# ---------------------------------------------------------------------------
# RPC Call Helpers
# ---------------------------------------------------------------------------

def rpc_call(url, method, params=None):
    """Make a JSON-RPC call. Returns (result, latency_ms) or raises."""
    payload = json.dumps({
        "jsonrpc": "2.0",
        "method": method,
        "params": params or [],
        "id": 1,
    }).encode()
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "FutarchyRPCMonitor/1.0",
        },
    )
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
            body = json.loads(resp.read())
    except (urllib.error.URLError, urllib.error.HTTPError, OSError, json.JSONDecodeError) as e:
        raise ConnectionError(str(e))
    latency = round((time.monotonic() - t0) * 1000)
    if "error" in body and body["error"]:
        raise RuntimeError(body["error"].get("message", str(body["error"])))
    return body.get("result"), latency


# ---------------------------------------------------------------------------
# Health Checks
# ---------------------------------------------------------------------------

def check_rpc(rpc_entry, expected_chain_id, consensus_block):
    """Run all health checks on a single RPC. Returns a status dict."""
    url = rpc_entry["url"]
    result = {
        "name": rpc_entry["name"],
        "url": url,
        "role": rpc_entry["role"],
        "alive": False,
        "chain_id_ok": False,
        "block_number": None,
        "block_lag": None,
        "get_logs_ok": None,
        "latency_ms": None,
        "error": None,
        "healthy": False,
    }

    # 1) eth_chainId
    try:
        chain_id, latency = rpc_call(url, "eth_chainId")
        result["latency_ms"] = latency
        result["alive"] = True
        result["chain_id_ok"] = (chain_id == expected_chain_id)
        if not result["chain_id_ok"]:
            result["error"] = f"chain_id mismatch: got {chain_id}"
            return result
    except Exception as e:
        result["error"] = f"chainId failed: {e}"
        return result

    # 2) eth_blockNumber
    try:
        block_hex, lat = rpc_call(url, "eth_blockNumber")
        result["latency_ms"] = max(result["latency_ms"], lat)
        block_num = int(block_hex, 16)
        result["block_number"] = block_num
        if consensus_block:
            result["block_lag"] = consensus_block - block_num
    except Exception as e:
        result["error"] = f"blockNumber failed: {e}"
        return result

    # 3) eth_getLogs (small test — narrow range + specific address to avoid huge results)
    try:
        to_block = result["block_number"] - 10  # slight offset to avoid tip
        from_block = to_block - 10  # only 10 blocks
        # Use a zero-result address to keep response small
        params = [{
            "fromBlock": hex(from_block),
            "toBlock": hex(to_block),
            "address": "0x0000000000000000000000000000000000000001",
        }]
        _, lat = rpc_call(url, "eth_getLogs", params)
        result["get_logs_ok"] = True
        result["latency_ms"] = max(result["latency_ms"], lat)
    except Exception as e:
        result["get_logs_ok"] = False
        result["error"] = f"getLogs failed: {e}"

    # Healthy = alive + correct chain + not too far behind + getLogs works
    lag = result["block_lag"] or 0
    result["healthy"] = (
        result["alive"]
        and result["chain_id_ok"]
        and abs(lag) <= MAX_BLOCK_LAG
        and result["get_logs_ok"] is not False
    )
    return result


def get_consensus_block(rpcs, expected_chain_id):
    """Quick poll all RPCs for block height; return median as consensus."""
    heights = []
    for rpc in rpcs:
        try:
            chain_id, _ = rpc_call(rpc["url"], "eth_chainId")
            if chain_id != expected_chain_id:
                continue
            block_hex, _ = rpc_call(rpc["url"], "eth_blockNumber")
            heights.append(int(block_hex, 16))
        except Exception:
            continue
    if not heights:
        return None
    heights.sort()
    return heights[len(heights) // 2]  # median


# ---------------------------------------------------------------------------
# Alerting
# ---------------------------------------------------------------------------

def send_telegram(text):
    if not TELEGRAM_BOT_TOKEN:
        print(f"[alert] No bot token, skipping: {text}", file=sys.stderr)
        return
    payload = json.dumps({
        "chat_id": KELVIN_CHAT_ID,
        "text": text,
        "parse_mode": "HTML",
    }).encode()
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    try:
        urllib.request.urlopen(req, timeout=10)
    except Exception as e:
        print(f"[alert] Telegram send failed: {e}", file=sys.stderr)


def load_alert_state():
    if ALERT_STATE_FILE.exists():
        try:
            return json.loads(ALERT_STATE_FILE.read_text())
        except Exception:
            pass
    return {}


def save_alert_state(state):
    ALERT_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    ALERT_STATE_FILE.write_text(json.dumps(state, indent=2))


def maybe_alert(chain_name, chain_result, alert_state):
    """Track alert state changes. No DMs — status is consumed by heartbeat."""
    healthy_count = chain_result["healthy_count"]
    total = chain_result["total"]
    primary_healthy = chain_result["primary_healthy"]
    key = f"{chain_name}_status"

    if healthy_count == 0:
        level = "critical"
    elif not primary_healthy:
        level = "warn_primary"
    elif healthy_count < 2:
        level = "warn_low"
    else:
        level = "ok"

    alert_state[key] = level


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def run():
    timestamp = datetime.now(timezone.utc).isoformat()
    state = {"timestamp": timestamp, "chains": {}}
    alert_state = load_alert_state()

    for chain_name, chain_cfg in RPC_POOLS.items():
        expected = chain_cfg["chain_id"]
        rpcs = chain_cfg["rpcs"]

        # Get consensus block height
        consensus = get_consensus_block(rpcs, expected)

        # Check each RPC
        results = []
        for rpc in rpcs:
            r = check_rpc(rpc, expected, consensus)
            results.append(r)

        healthy = [r for r in results if r["healthy"]]
        primary_results = [r for r in results if r["role"] == "primary"]
        primary_healthy = any(r["healthy"] for r in primary_results)

        chain_result = {
            "chain_id": expected,
            "consensus_block": consensus,
            "total": len(results),
            "healthy_count": len(healthy),
            "primary_healthy": primary_healthy,
            "status": "ok" if len(healthy) >= 2 and primary_healthy
                      else "degraded" if len(healthy) >= 1
                      else "critical",
            "rpcs": results,
        }
        state["chains"][chain_name] = chain_result

        # Alert logic
        maybe_alert(chain_name, chain_result, alert_state)

    # Write state
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2))
    save_alert_state(alert_state)

    # Print summary
    for chain_name, cr in state["chains"].items():
        healthy_names = [r["name"] for r in cr["rpcs"] if r["healthy"]]
        down_names = [r["name"] for r in cr["rpcs"] if not r["healthy"]]
        print(f"[{chain_name}] {cr['status'].upper()} — "
              f"{cr['healthy_count']}/{cr['total']} healthy "
              f"(consensus block: {cr['consensus_block']})")
        if healthy_names:
            print(f"  OK: {', '.join(healthy_names)}")
        if down_names:
            print(f"  DOWN: {', '.join(down_names)}")


if __name__ == "__main__":
    run()
