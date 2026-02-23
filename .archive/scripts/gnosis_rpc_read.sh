#!/usr/bin/env bash
set -euo pipefail

RPC_URL="${RPC_URL:-https://rpc.gnosischain.com}"

usage() {
  cat <<'EOF'
Usage:
  gnosis_rpc_read.sh chainid
  gnosis_rpc_read.sh code <contract_address> [block_tag]
  gnosis_rpc_read.sh storage <contract_address> <slot_hex_or_dec> [block_tag]
  gnosis_rpc_read.sh call <to_address> <data_hex> [block_tag]

Examples:
  gnosis_rpc_read.sh chainid
  gnosis_rpc_read.sh code 0x1234...abcd
  gnosis_rpc_read.sh storage 0x1234...abcd 0
  gnosis_rpc_read.sh call 0x1234...abcd 0x8da5cb5b   # owner()

Notes:
  - Default RPC: https://rpc.gnosischain.com
  - Override with: RPC_URL=https://your-rpc
  - For function selectors:
      owner() => 0x8da5cb5b
      name()  => 0x06fdde03
      symbol()=> 0x95d89b41
EOF
}

rpc() {
  local method="$1"
  local params_json="$2"
  curl -sS -X POST "$RPC_URL" \
    -H 'content-type: application/json' \
    --data "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"${method}\",\"params\":${params_json}}"
}

require_hex_addr() {
  local a="${1:-}"
  [[ "$a" =~ ^0x[0-9a-fA-F]{40}$ ]] || { echo "Invalid address: $a" >&2; exit 2; }
}

to_slot_hex() {
  local slot="$1"
  if [[ "$slot" =~ ^0x[0-9a-fA-F]+$ ]]; then
    printf "%s" "$slot"
  elif [[ "$slot" =~ ^[0-9]+$ ]]; then
    printf '0x%x' "$slot"
  else
    echo "Invalid slot: $slot" >&2
    exit 2
  fi
}

cmd="${1:-}"
case "$cmd" in
  chainid)
    out="$(rpc eth_chainId '[]')"
    hex="$(echo "$out" | jq -r '.result')"
    dec="$(python3 - <<PY
h='${hex}'
print(int(h,16))
PY
)"
    echo "chainId(hex)=${hex} chainId(dec)=${dec}"
    ;;

  code)
    addr="${2:-}"; block="${3:-latest}"
    require_hex_addr "$addr"
    out="$(rpc eth_getCode "[\"$addr\",\"$block\"]")"
    echo "$out" | jq -r '.result'
    ;;

  storage)
    addr="${2:-}"; slot_raw="${3:-}"; block="${4:-latest}"
    require_hex_addr "$addr"
    [[ -n "$slot_raw" ]] || { usage; exit 2; }
    slot="$(to_slot_hex "$slot_raw")"
    out="$(rpc eth_getStorageAt "[\"$addr\",\"$slot\",\"$block\"]")"
    echo "$out" | jq -r '.result'
    ;;

  call)
    to="${2:-}"; data="${3:-}"; block="${4:-latest}"
    require_hex_addr "$to"
    [[ "$data" =~ ^0x[0-9a-fA-F]*$ ]] || { echo "Invalid data hex: $data" >&2; exit 2; }
    out="$(rpc eth_call "[{\"to\":\"$to\",\"data\":\"$data\"},\"$block\"]")"
    echo "$out" | jq -r '.result'
    ;;

  ""|-h|--help|help)
    usage
    ;;

  *)
    echo "Unknown command: $cmd" >&2
    usage
    exit 2
    ;;
esac
