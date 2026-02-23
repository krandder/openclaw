#!/usr/bin/env python3
"""Read-only FAOSale dashboard adapter (Gnosis) -> normalized JSON snapshot.

T375 scaffold/implementation step.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass
from typing import Any

DEFAULT_RPC = "https://rpc.gnosischain.com"
DEFAULT_CHAIN_ID = 100
DEFAULT_SALE = "0x3f3ab07ad792bb89dff7528d1cef78372b0d8b93"
DEFAULT_TOKEN = "0x19c85acb4ca0ff6fed5f8d7b376bfbb37a2d67e9"


@dataclass
class AdapterContext:
    rpc_url: str
    timeout_sec: int = 20


def _run(cmd: list[str], timeout_sec: int) -> str:
    out = subprocess.check_output(cmd, stderr=subprocess.STDOUT, timeout=timeout_sec)
    return out.decode("utf-8", errors="replace").strip()


def _parse_cast_scalar(raw: str) -> str:
    s = raw.strip().splitlines()[-1].strip()
    if " [" in s and s.endswith("]"):
        return s.split(" [", 1)[0].strip()
    return s


SELECTORS = {
    "saleStarted": "0x53f7f9a5",
    "saleStartTime": "0x0be4f9d2",
    "initialPhaseEndTime": "0x70f3d7df",
    "currentPriceWeiPerToken": "0x8cefb85f",
    "totalSaleTokens": "0x89f9ce63",
    "bondingCurveSaleTokens": "0xfe153119",
    "totalAmountRaised": "0xb88a802f",
    "name": "0x06fdde03",
    "symbol": "0x95d89b41",
    "decimals": "0x313ce567",
    "totalSupply": "0x18160ddd",
    "balanceOf": "0x70a08231",
    "inConditionalMode": "0x8d261d91",
    "totalManagedLiquidity": "0x6650bf17",
    "emergencyMode": "0xa00f73f4",
    "emergencyExitExecuted": "0x7f0a95da",
}


def _rpc(ctx: AdapterContext, method: str, params: list[Any]) -> Any:
    payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode("utf-8")
    req = urllib.request.Request(
        ctx.rpc_url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=ctx.timeout_sec) as resp:
        obj = json.loads(resp.read().decode("utf-8", errors="replace"))
    if "error" in obj:
        raise RuntimeError(f"rpc_error {obj['error']}")
    return obj.get("result")


def _decode_string(hex_data: str) -> str:
    d = hex_data[2:] if hex_data.startswith("0x") else hex_data
    if len(d) < 128:
        return ""
    str_len = int(d[64:128], 16)
    raw = d[128 : 128 + str_len * 2]
    return bytes.fromhex(raw).decode("utf-8", errors="replace")


def _decode_scalar(hex_data: str) -> int:
    d = hex_data[2:] if hex_data.startswith("0x") else hex_data
    if not d:
        return 0
    return int(d, 16)


def _encode_address_arg(addr: str) -> str:
    a = addr.lower().replace("0x", "")
    return a.rjust(64, "0")


def rpc_call(ctx: AdapterContext, address: str, data: str) -> str:
    return _rpc(ctx, "eth_call", [{"to": address, "data": data}, "latest"])


def call_uint(ctx: AdapterContext, address: str, selector: str) -> int:
    return _decode_scalar(rpc_call(ctx, address, selector))


def call_bool(ctx: AdapterContext, address: str, selector: str) -> bool:
    return bool(_decode_scalar(rpc_call(ctx, address, selector)))


def call_string(ctx: AdapterContext, address: str, selector: str) -> str:
    return _decode_string(rpc_call(ctx, address, selector))


def call_balance_of(ctx: AdapterContext, token: str, holder: str) -> int:
    data = SELECTORS["balanceOf"] + _encode_address_arg(holder)
    return _decode_scalar(rpc_call(ctx, token, data))


def chain_block_number(ctx: AdapterContext) -> int:
    raw = _rpc(ctx, "eth_blockNumber", [])
    return int(raw, 16)


def cast_call(ctx: AdapterContext, address: str, signature: str, *args: str) -> str:
    cmd = ["cast", "call", address, signature, *args, "--rpc-url", ctx.rpc_url]
    return _parse_cast_scalar(_run(cmd, timeout_sec=ctx.timeout_sec))


def cast_block_number(ctx: AdapterContext) -> int:
    raw = _run(["cast", "block-number", "--rpc-url", ctx.rpc_url], timeout_sec=ctx.timeout_sec)
    return int(_parse_cast_scalar(raw), 10)


def try_call(errors: list[dict[str, str]], fn_name: str, fn, default: Any = None):
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001
        errors.append({"source": fn_name, "message": str(exc)})
        return default


def as_int(v: Any, default: int = 0) -> int:
    try:
        if isinstance(v, bool):
            return int(v)
        return int(str(v), 10)
    except Exception:  # noqa: BLE001
        return default


def as_bool(v: Any, default: bool = False) -> bool:
    if isinstance(v, bool):
        return v
    if v is None:
        return default
    s = str(v).strip().lower()
    if s in {"true", "1"}:
        return True
    if s in {"false", "0"}:
        return False
    return default


def read_snapshot(ctx: AdapterContext, sale: str, token: str, manager: str | None) -> dict[str, Any]:
    errors: list[dict[str, str]] = []
    now = int(time.time())
    now_iso = dt.datetime.now(dt.timezone.utc).isoformat()
    use_cast = shutil.which("cast") is not None

    def get_bool(addr: str, method: str, sig: str) -> bool:
        return bool(cast_call(ctx, addr, sig) if use_cast else call_bool(ctx, addr, SELECTORS[method]))

    def get_uint(addr: str, method: str, sig: str) -> int:
        return int(cast_call(ctx, addr, sig), 10) if use_cast else call_uint(ctx, addr, SELECTORS[method])

    def get_str(addr: str, method: str, sig: str) -> str:
        return cast_call(ctx, addr, sig) if use_cast else call_string(ctx, addr, SELECTORS[method])

    sale_started = as_bool(
        try_call(errors, "saleStarted", lambda: get_bool(sale, "saleStarted", "saleStarted()(bool)"), False),
        False,
    )
    sale_start_ts = as_int(
        try_call(errors, "saleStartTime", lambda: get_uint(sale, "saleStartTime", "saleStartTime()(uint256)"), 0),
        0,
    )
    initial_phase_end_ts = as_int(
        try_call(
            errors,
            "initialPhaseEndTime",
            lambda: get_uint(sale, "initialPhaseEndTime", "initialPhaseEndTime()(uint256)"),
            0,
        ),
        0,
    )
    current_price = as_int(
        try_call(
            errors,
            "currentPriceWeiPerToken",
            lambda: get_uint(sale, "currentPriceWeiPerToken", "currentPriceWeiPerToken()(uint256)"),
            0,
        ),
        0,
    )
    total_sale_tokens = as_int(
        try_call(errors, "totalSaleTokens", lambda: get_uint(sale, "totalSaleTokens", "totalSaleTokens()(uint256)"), 0),
        0,
    )
    bonding_curve_tokens = as_int(
        try_call(
            errors,
            "bondingCurveSaleTokens",
            lambda: get_uint(sale, "bondingCurveSaleTokens", "bondingCurveSaleTokens()(uint256)"),
            0,
        ),
        0,
    )
    total_amount_raised = as_int(
        try_call(errors, "totalAmountRaised", lambda: get_uint(sale, "totalAmountRaised", "totalAmountRaised()(uint256)"), 0),
        0,
    )

    token_name = try_call(errors, "token.name", lambda: get_str(token, "name", "name()(string)"), "")
    token_symbol = try_call(errors, "token.symbol", lambda: get_str(token, "symbol", "symbol()(string)"), "")
    token_decimals = as_int(
        try_call(errors, "token.decimals", lambda: get_uint(token, "decimals", "decimals()(uint8)"), 18),
        18,
    )
    token_total_supply = as_int(
        try_call(errors, "token.totalSupply", lambda: get_uint(token, "totalSupply", "totalSupply()(uint256)"), 0),
        0,
    )
    sale_token_balance = as_int(
        try_call(
            errors,
            "token.balanceOf(sale)",
            lambda: int(cast_call(ctx, token, "balanceOf(address)(uint256)", sale), 10)
            if use_cast
            else call_balance_of(ctx, token, sale),
            0,
        ),
        0,
    )

    liquidity: dict[str, Any] = {"address": manager}
    if manager:
        liquidity.update(
            {
                "inConditionalMode": as_bool(
                    try_call(
                        errors,
                        "lm.inConditionalMode",
                        lambda: get_bool(manager, "inConditionalMode", "inConditionalMode()(bool)"),
                        False,
                    ),
                    False,
                ),
                "totalManagedLiquidityRaw": str(
                    as_int(
                        try_call(
                            errors,
                            "lm.totalManagedLiquidity",
                            lambda: get_uint(manager, "totalManagedLiquidity", "totalManagedLiquidity()(uint256)"),
                            0,
                        ),
                        0,
                    )
                ),
                "emergencyMode": as_bool(
                    try_call(
                        errors,
                        "lm.emergencyMode",
                        lambda: get_bool(manager, "emergencyMode", "emergencyMode()(bool)"),
                        False,
                    ),
                    False,
                ),
                "emergencyExitExecuted": as_bool(
                    try_call(
                        errors,
                        "lm.emergencyExitExecuted",
                        lambda: get_bool(manager, "emergencyExitExecuted", "emergencyExitExecuted()(bool)"),
                        False,
                    ),
                    False,
                ),
            }
        )

    phase = "NOT_STARTED"
    if sale_started and now >= sale_start_ts and now <= initial_phase_end_ts:
        phase = "ACTIVE"
    elif sale_started and now > initial_phase_end_ts:
        phase = "ENDED_NOT_FINALIZED"

    block_number = try_call(
        errors,
        "block-number",
        lambda: cast_block_number(ctx) if use_cast else chain_block_number(ctx),
        None,
    )

    return {
        "schemaVersion": "v1",
        "addresses": {
            "chainId": DEFAULT_CHAIN_ID,
            "sale": sale,
            "token": token,
            "liquidityManager": manager,
            "rpcUrl": ctx.rpc_url,
        },
        "sale": {
            "saleStarted": sale_started,
            "saleStartTime": sale_start_ts,
            "initialPhaseEndTime": initial_phase_end_ts,
            "salePhase": phase,
            "nowTs": now,
            "secondsUntilStart": max(sale_start_ts - now, 0),
            "secondsUntilInitialPhaseEnd": max(initial_phase_end_ts - now, 0),
            "currentPriceWeiPerTokenRaw": str(current_price),
            "totalSaleTokensRaw": str(total_sale_tokens),
            "bondingCurveSaleTokensRaw": str(bonding_curve_tokens),
            "totalAmountRaisedRaw": str(total_amount_raised),
        },
        "token": {
            "name": token_name,
            "symbol": token_symbol,
            "decimals": token_decimals,
            "totalSupplyRaw": str(token_total_supply),
            "saleTokenBalanceRaw": str(sale_token_balance),
        },
        "liquidity": liquidity,
        "meta": {
            "lastRefreshedAt": now_iso,
            "lastBlockNumber": block_number,
            "stale": False,
            "errors": errors,
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="FAOSale dashboard read adapter")
    ap.add_argument("--rpc-url", default=os.getenv("GNOSIS_RPC_URL", os.getenv("RPC_URL", DEFAULT_RPC)))
    ap.add_argument("--sale", default=os.getenv("FAO_SALE", DEFAULT_SALE))
    ap.add_argument("--token", default=os.getenv("FAO_TOKEN", DEFAULT_TOKEN))
    ap.add_argument("--liquidity-manager", default=os.getenv("FAO_LIQUIDITY_MANAGER", ""))
    ap.add_argument("--out", default="")
    ap.add_argument("--pretty", action="store_true")
    args = ap.parse_args()

    ctx = AdapterContext(rpc_url=args.rpc_url)
    payload = read_snapshot(ctx, sale=args.sale, token=args.token, manager=args.liquidity_manager or None)
    txt = json.dumps(payload, indent=2 if args.pretty else None, ensure_ascii=False)

    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(txt)
            f.write("\n")
    else:
        print(txt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
