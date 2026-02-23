#!/usr/bin/env bash
set -euo pipefail

PRIMARY_URL="https://ekelvin.com/snapshot-link-registry-admin"
FALLBACK_URL="https://dash3000.ekelvin.com/snapshot-link-registry-admin"

probe_url() {
  local url="$1"
  local body
  body="$(mktemp)"
  local line
  line="$(curl -L -sS --max-time 20 -o "$body" -w 'HTTP=%{http_code} FINAL=%{url_effective}' "$url" || true)"
  local marker
  if rg -q "SnapshotLinkRegistry Admin Panel" "$body"; then
    marker="panel"
  elif rg -qi "cloudflare access|sign in" "$body"; then
    marker="cloudflare_access"
  else
    marker="unknown"
  fi
  echo "$line MARKER=$marker URL=$url"
  rm -f "$body"
}

echo "DNS:getent ekelvin.com => $(getent hosts ekelvin.com || true)"
echo "DNS:DoH ekelvin.com => $(curl -sS --max-time 15 'https://dns.google/resolve?name=ekelvin.com&type=A' | jq -c '{Status,Answer}' || true)"
probe_url "$PRIMARY_URL"
probe_url "$FALLBACK_URL"
