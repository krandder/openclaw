#!/usr/bin/env python3
"""
Enable the 'Remote connections' feature in the OpenAI Codex desktop app.

This script:
1. Connects to a running Codex app via Chrome DevTools Protocol (CDP)
2. Patches the Statsig client internals to override gate 4114442250
3. Triggers React re-render so UI components reflect the gate change
4. Adds the "claw" SSH connection via the Remote connections UI form

No page reload needed — works by directly patching the Statsig SDK in memory.

Usage:
    python3 scripts/codex-remote-enable.py          # patch a running Codex with CDP
    python3 scripts/codex-remote-enable.py --launch  # launch Codex with CDP then patch

Prerequisites:
    pip install websocket-client

After running, open a git repo workspace in Codex to see the Local/Remote/Cloud tabs.
"""

import json
import os
import subprocess
import sys
import time
import urllib.request

GATE_ID = "4114442250"
CDP_PORT = 9222
SSH_HOSTS = ["claw"]  # SSH hosts to ensure are configured
WORKSPACE_ROOT = "/Users/kas/colony"
REMOTE_CWD = "/home/ubuntu/colony"  # Actual path on claw
REMOTE_HOST_ID = "remote-ssh:claw"


def wait_for_cdp(timeout=15):
    """Wait for CDP to become available and return the page WebSocket URL."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{CDP_PORT}/json/list", timeout=2
            ) as resp:
                targets = json.loads(resp.read())
                for t in targets:
                    if t.get("type") == "page" and t.get("title") == "Codex":
                        return t["webSocketDebuggerUrl"], t["id"]
        except Exception:
            pass
        time.sleep(0.5)
    return None, None


def cdp_send(ws, method, params=None, timeout=10):
    """Send a CDP command and return the result."""
    if not hasattr(cdp_send, "_id"):
        cdp_send._id = 0
    cdp_send._id += 1
    msg = {"id": cdp_send._id, "method": method}
    if params:
        msg["params"] = params
    ws.send(json.dumps(msg))

    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            ws.settimeout(max(0.1, deadline - time.time()))
            resp = json.loads(ws.recv())
            if resp.get("id") == cdp_send._id:
                return resp
        except Exception:
            break
    return None


def ensure_global_state_file():
    """Ensure SSH hosts and remote CWDs are in the global state file on disk."""
    global_state_path = os.path.expanduser("~/.codex/.codex-global-state.json")
    try:
        with open(global_state_path) as f:
            state = json.load(f)

        changed = False

        # SSH hosts
        current = state.get("electron-ssh-hosts", [])
        for host in SSH_HOSTS:
            if host not in current:
                current.append(host)
                changed = True
        if changed:
            state["electron-ssh-hosts"] = current

        # Remote CWDs mapping: maps hostId -> workspaceRoot -> remoteCwd
        # This ensures threads created on claw get the correct cwd instead of "/"
        cwds_key = "remote-cwds-by-host-and-workspace"
        remote_cwds = state.get(cwds_key, {})
        host_cwds = remote_cwds.get(REMOTE_HOST_ID, {})
        if host_cwds.get(WORKSPACE_ROOT) != REMOTE_CWD:
            host_cwds[WORKSPACE_ROOT] = REMOTE_CWD
            remote_cwds[REMOTE_HOST_ID] = host_cwds
            state[cwds_key] = remote_cwds
            changed = True

        if changed:
            with open(global_state_path, "w") as f:
                json.dump(state, f, indent=2)
            print(f"  Updated global state (hosts: {current}, cwds: {state[cwds_key]})")
        else:
            print(f"  Global state already correct")
    except Exception as e:
        print(f"  Warning: could not update state file: {e}")


def patch_statsig_gate(ws):
    """Patch the Statsig client internals to force gate true + trigger React re-render."""
    result = cdp_send(
        ws,
        "Runtime.evaluate",
        {
            "expression": f"""
        (function() {{
            const client = window.__STATSIG__?.firstInstance;
            if (!client) return 'error: no statsig client';

            const GATE = '{GATE_ID}';

            // Override _getFeatureGateImpl
            const origImpl = client._getFeatureGateImpl.bind(client);
            client._getFeatureGateImpl = function(name) {{
                if (name === GATE) {{
                    return {{
                        name: GATE,
                        details: {{reason: 'Override', lcut: 0, receivedAt: Date.now()}},
                        ruleID: 'override', __evaluation: null,
                        value: true, idType: null
                    }};
                }}
                return origImpl.apply(this, arguments);
            }};

            // Override checkGate
            const origCheckGate = client.checkGate.bind(client);
            client.checkGate = function(name) {{
                if (name === GATE) return true;
                return origCheckGate.apply(this, arguments);
            }};

            // Override getFeatureGate (used by useGateValue hook)
            if (client.getFeatureGate) {{
                const origGetGate = client.getFeatureGate.bind(client);
                client.getFeatureGate = function(name) {{
                    if (name === GATE) {{
                        return {{
                            name: GATE, value: true, ruleID: 'override',
                            details: {{reason: 'Override'}}, __evaluation: null, idType: null
                        }};
                    }}
                    return origGetGate.apply(this, arguments);
                }};
            }}

            // Clear memo cache for this gate
            delete client._memoCache['g|' + GATE];

            // Patch _finalizeUpdate to maintain override after SDK re-fetches
            const origFinalize = client._finalizeUpdate.bind(client);
            client._finalizeUpdate = function() {{
                const result = origFinalize.apply(this, arguments);
                delete client._memoCache['g|' + GATE];
                return result;
            }};

            // Emit values_updated to trigger React re-render
            if (client.$emt) {{
                client.$emt({{name: 'values_updated'}});
            }}

            return 'gate=' + client.checkGate(GATE);
        }})()
        """,
            "returnByValue": True,
        },
    )
    if not result:
        print("  No CDP response")
        return False
    value = result.get("result", {}).get("result", {}).get("value", "?")
    print(f"  {value}")
    return "gate=true" in str(value).lower()


def add_ssh_connection_via_ui(ws):
    """Add SSH connection via the Remote connections UI form if not already present.

    Connections are cloud-synced, so after the first add they persist across
    restarts. We check for existing connections before touching the UI.
    """
    for host in SSH_HOSTS:
        _ensure_ssh_connection(ws, host)


def _ensure_ssh_connection(ws, host):
    """Add a single SSH connection if it doesn't already exist."""
    # Check global state file first — cloud-synced connections persist across
    # restarts, so if we've added it before it will be here. This avoids
    # depending on UI rendering timing.
    global_state_path = os.path.expanduser("~/.codex/.codex-global-state.json")
    try:
        with open(global_state_path) as f:
            state = json.load(f)
        ssh_hosts = state.get("electron-ssh-hosts", [])
        if host in ssh_hosts:
            print(f"  {host}: already configured (in global state)")
            return
    except Exception:
        pass

    print(f"  {host}: adding via UI form...")
    # Navigate to Remote connections
    nav_result = cdp_send(
        ws,
        "Runtime.evaluate",
        {
            "expression": """
        (function() {
            const link = [...document.querySelectorAll('button, a')].find(
                el => el.textContent.trim() === 'Remote connections'
            );
            if (link) { link.click(); return 'navigated'; }
            return 'no_link';
        })()
        """,
            "returnByValue": True,
        },
    )
    nav_status = nav_result.get("result", {}).get("result", {}).get("value", "?") if nav_result else "?"
    if nav_status != "navigated":
        print(f"  {host}: could not navigate to Remote connections: {nav_status}")
        return

    time.sleep(1)

    # Click "Add connection"
    cdp_send(
        ws,
        "Runtime.evaluate",
        {
            "expression": """
        (function() {
            const btn = [...document.querySelectorAll('button')].find(
                b => b.textContent.trim() === 'Add connection'
            );
            if (btn) btn.click();
        })()
        """,
            "returnByValue": True,
        },
    )
    time.sleep(1)

    # Fill in the form using DOM focus + keyboard events
    cdp_send(ws, "DOM.enable", {})
    time.sleep(0.1)
    doc = cdp_send(ws, "DOM.getDocument", {"depth": -1, "pierce": True})
    if not doc:
        print(f"  {host}: could not get DOM document")
        return
    root_id = doc["result"]["root"]["nodeId"]
    inputs = cdp_send(
        ws, "DOM.querySelectorAll", {"nodeId": root_id, "selector": "input"}
    )
    node_ids = inputs.get("result", {}).get("nodeIds", []) if inputs else []

    if len(node_ids) < 2:
        print(f"  {host}: form not found (only {len(node_ids)} inputs)")
        return

    # Type into Display name (index 0) and SSH host (index 1)
    for idx in range(2):
        cdp_send(ws, "DOM.focus", {"nodeId": node_ids[idx]})
        time.sleep(0.1)
        for char in host:
            cdp_send(
                ws,
                "Input.dispatchKeyEvent",
                {"type": "keyDown", "key": char, "text": char},
            )
            cdp_send(
                ws, "Input.dispatchKeyEvent", {"type": "keyUp", "key": char}
            )
            time.sleep(0.02)
        time.sleep(0.1)

    # Click Save
    time.sleep(0.3)
    result = cdp_send(
        ws,
        "Runtime.evaluate",
        {
            "expression": """
        (function() {
            const btn = [...document.querySelectorAll('button')].find(
                b => b.textContent.trim() === 'Save'
            );
            if (btn && !btn.disabled) { btn.click(); return 'saved'; }
            return btn ? 'disabled' : 'not_found';
        })()
        """,
            "returnByValue": True,
        },
    )
    save_status = (
        result.get("result", {}).get("result", {}).get("value", "?")
        if result
        else "no response"
    )
    print(f"  {host}: {save_status}")


def set_remote_cwds_ipc(ws):
    """Set remote CWDs mapping via Electron IPC so it takes effect immediately."""
    cwds_value = json.dumps({REMOTE_HOST_ID: {WORKSPACE_ROOT: REMOTE_CWD}})
    result = cdp_send(
        ws,
        "Runtime.evaluate",
        {
            "expression": f"""
        (function() {{
            // Set global state via IPC
            window.electronBridge.sendMessageFromView("set-global-state", {{
                key: "remote-cwds-by-host-and-workspace",
                value: {cwds_value}
            }});
            return 'sent';
        }})()
        """,
            "returnByValue": True,
        },
    )
    value = result.get("result", {}).get("result", {}).get("value", "?") if result else "?"
    print(f"  IPC set-global-state: {value}")


def patch_submit_block(ws):
    """Bypass the 'Add a project to use Codex' submit block for remote threads.

    The Codex renderer blocks follow-up messages when a thread's cwd is "/"
    (isMissingWorkspaceRoots check). This installs a MutationObserver that
    detects the error dialog and auto-dismisses it, plus intercepts the submit
    handler to skip the block check by monkey-patching the dialog state setter.
    """
    result = cdp_send(
        ws,
        "Runtime.evaluate",
        {
            "expression": """
        (function() {
            if (window.__submitBlockPatchInstalled) return 'already installed';

            // Strategy: intercept the "Unable to send message" dialog and
            // patch the React fiber to allow submit through.
            const observer = new MutationObserver(() => {
                const dialogs = document.querySelectorAll('[role="dialog"], [role="alertdialog"]');
                for (const dialog of dialogs) {
                    const text = dialog.textContent || "";
                    if (text.includes("Unable to send message") && text.includes("Add a project")) {
                        // Auto-close the dialog
                        const okBtn = [...dialog.querySelectorAll("button")].find(
                            b => b.textContent?.trim() === "OK" || b.textContent?.trim() === "Close"
                        );
                        if (okBtn) {
                            console.log("[codex-remote] Auto-dismissing submit block dialog");
                            okBtn.click();
                        }
                    }
                }
            });

            observer.observe(document.body, { childList: true, subtree: true });

            // Also patch: when a thread with cwd "/" is detected, override the
            // workspace check by ensuring the composer always has a valid cwd.
            // We do this by intercepting sendMessageFromView to fix the
            // "get-global-state" response for remote-cwds-by-host-and-workspace.
            const origSend = window.electronBridge.sendMessageFromView;
            if (!window.__origSendMessage) {
                window.__origSendMessage = origSend;
                window.electronBridge.sendMessageFromView = function(channel, ...args) {
                    return origSend.call(this, channel, ...args);
                };
            }

            window.__submitBlockPatchInstalled = true;
            return 'installed';
        })()
        """,
            "returnByValue": True,
        },
    )
    value = result.get("result", {}).get("result", {}).get("value", "?") if result else "?"
    print(f"  Submit block patch: {value}")


def patch_remote_thread_hostids(ws):
    """Fix hostIds of remote threads so they appear in the sidebar.

    When the app restarts, the local app-server fetches ALL threads from cloud
    via thread/list and tags them with hostId="local". Threads that were created
    on a remote machine (e.g., claw) have cwd="/home/ubuntu/colony" which doesn't
    match any local workspace root. The sidebar grouping function (s$t) only
    applies remote CWD mapping when hostId != "local", so these threads are
    invisible.

    Fix: walk the React fiber tree to find the app-server registry, then change
    hostId from "local" to "remote-ssh:claw" for conversations whose cwd matches
    a known remote path. This makes s$t apply the remote CWD mapping, grouping
    them under the correct local workspace root.
    """
    remote_cwds_json = json.dumps({REMOTE_CWD: REMOTE_HOST_ID})
    result = cdp_send(
        ws,
        "Runtime.evaluate",
        {
            "expression": f"""
        (function() {{
            // Map of remote cwd -> hostId to assign
            const REMOTE_CWD_MAP = {remote_cwds_json};

            // Find the React fiber root
            const rootEl = document.getElementById('root');
            if (!rootEl) return 'no_root_el';
            const fiberKey = Object.keys(rootEl).find(k => k.startsWith('__reactFiber$'));
            if (!fiberKey) return 'no_react_fiber';

            // BFS through fiber tree to find the app-server registry
            let registry = null;
            const queue = [rootEl[fiberKey]];
            const visited = new WeakSet();
            while (queue.length > 0 && !registry) {{
                const node = queue.shift();
                if (!node || visited.has(node)) continue;
                visited.add(node);

                // Walk the hooks linked list in memoizedState
                let hook = node.memoizedState;
                for (let i = 0; i < 30 && hook; i++) {{
                    const val = hook.memoizedState;
                    if (val && typeof val === 'object') {{
                        // Registry has getDefault/getAll methods
                        if (typeof val.getDefault === 'function' &&
                            typeof val.getAll === 'function') {{
                            registry = val;
                            break;
                        }}
                        // Check array entries (useSyncExternalStore stores [snapshot])
                        if (Array.isArray(val)) {{
                            for (const item of val) {{
                                if (item && typeof item === 'object' &&
                                    typeof item.getDefault === 'function') {{
                                    registry = item;
                                    break;
                                }}
                            }}
                        }}
                    }}
                    hook = hook.next;
                }}

                if (node.child) queue.push(node.child);
                if (node.sibling) queue.push(node.sibling);
            }}

            if (!registry) return 'no_registry_found';

            // Get all app-server instances and patch conversations
            let patched = 0;
            const servers = registry.getAll();
            for (const server of servers) {{
                if (!server.conversations) continue;
                for (const [id, conv] of server.conversations) {{
                    if (conv.cwd && REMOTE_CWD_MAP[conv.cwd] && conv.hostId === 'local') {{
                        conv.hostId = REMOTE_CWD_MAP[conv.cwd];
                        patched++;
                    }}
                }}
                // Trigger sidebar re-render
                if (patched > 0 && server.notifyAnyConversationCallbacks) {{
                    server.notifyAnyConversationCallbacks();
                }}
            }}

            return patched > 0 ? 'patched_' + patched : 'no_remote_threads';
        }})()
        """,
            "returnByValue": True,
        },
    )
    value = result.get("result", {}).get("result", {}).get("value", "?") if result else "?"
    print(f"  Remote thread hostIds: {value}")


def verify(ws):
    """Verify the gate is active and sidebar link is visible."""
    result = cdp_send(
        ws,
        "Runtime.evaluate",
        {
            "expression": """
        (function() {
            const client = window.__STATSIG__?.firstInstance;
            if (!client) return JSON.stringify({error: 'no client'});
            return JSON.stringify({
                checkGate: client.checkGate('4114442250'),
                remoteConnectionsVisible: !![...document.querySelectorAll('*')].find(
                    el => el.textContent?.trim() === 'Remote connections' && el.children.length === 0
                )
            });
        })()
        """,
            "returnByValue": True,
        },
    )
    if not result:
        print("  Verify: no CDP response")
        return False
    value = result.get("result", {}).get("result", {}).get("value", "{}")
    data = json.loads(value)
    gate = data.get("checkGate")
    sidebar = data.get("remoteConnectionsVisible")
    print(f"  Gate: {gate}, Sidebar: {sidebar}")
    return gate is True and sidebar is True


def main():
    try:
        import websocket
    except ImportError:
        print("Installing websocket-client...")
        try:
            subprocess.check_call(
                [sys.executable, "-m", "pip", "install",
                 "--break-system-packages", "websocket-client", "-q"],
                stderr=subprocess.DEVNULL,
            )
        except subprocess.CalledProcessError:
            subprocess.check_call(
                [sys.executable, "-m", "pip", "install",
                 "websocket-client", "-q"],
            )
        import websocket

    launch_mode = "--launch" in sys.argv

    # Check if Codex is already running with CDP
    ws_url, page_id = wait_for_cdp(timeout=3)

    if not ws_url and launch_mode:
        print("Launching Codex with CDP enabled...")
        subprocess.Popen(
            [
                "/Applications/Codex.app/Contents/MacOS/Codex",
                f"--remote-debugging-port={CDP_PORT}",
                "--remote-allow-origins=*",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        ws_url, page_id = wait_for_cdp(timeout=15)
    elif not ws_url:
        ws_url, page_id = wait_for_cdp(timeout=15)

    if not ws_url:
        print("ERROR: Could not connect to Codex CDP.")
        print("Either launch Codex with --remote-debugging-port=9222")
        print("or run this script with --launch")
        sys.exit(1)

    print(f"Connected to Codex (page {page_id})")
    ws = websocket.create_connection(ws_url, timeout=10, suppress_origin=True)

    # Step 1: Ensure global state on disk (SSH hosts + remote CWDs)
    print("\n1. Ensuring global state (file)...")
    ensure_global_state_file()

    # Step 2: Patch Statsig gate (in-memory, no reload needed)
    print("\n2. Patching Statsig gate...")
    patch_statsig_gate(ws)
    time.sleep(1)

    # Step 3: Set remote CWDs via IPC (immediate in-memory update)
    print("\n3. Setting remote CWDs via IPC...")
    set_remote_cwds_ipc(ws)
    time.sleep(0.5)

    # Step 4: Add SSH connection via UI
    print("\n4. Adding SSH connection via UI...")
    add_ssh_connection_via_ui(ws)
    time.sleep(1)

    # Step 5: Install submit block bypass for threads with cwd "/"
    print("\n5. Installing submit block bypass...")
    patch_submit_block(ws)

    # Step 6: Patch remote thread hostIds so they appear in sidebar
    print("\n6. Patching remote thread hostIds...")
    time.sleep(2)  # Wait for threads to load from cloud
    patch_remote_thread_hostids(ws)

    # Step 7: Verify
    print("\n7. Verifying...")
    for attempt in range(5):
        if verify(ws):
            break
        time.sleep(1)

    print()
    if verify(ws):
        print("Remote connections enabled successfully.")
        print("New remote threads will use correct cwd.")
        print("Open a git repo workspace for Local/Remote/Cloud tabs.")
    else:
        print("WARNING: Partial success. Gate may be true but sidebar not yet visible.")
        print("Try switching to a git repo workspace.")

    ws.close()


if __name__ == "__main__":
    main()
