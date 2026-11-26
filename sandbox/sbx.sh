#!/usr/bin/env bash
# Host-side helper for running the lead agent in a Docker Sandbox (sbx).
#   bash sandbox/sbx.sh init     one-time: network rule + Apify secret (from .env, via Keychain)
#   bash sandbox/sbx.sh claude   open Claude Code in the sandbox (then type /leads)
#   bash sandbox/sbx.sh run ...  run scraper.py non-interactively, e.g. run --mode warm
#   bash sandbox/sbx.sh shell    bash shell inside the sandbox
#   bash sandbox/sbx.sh rm       delete the sandbox (host files are untouched)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
NAME="${SBX_NAME:-leads-agent}"
PLACEHOLDER="sbx-apify-token-placeholder"
cd "$ROOT"
command -v sbx >/dev/null || { echo "sbx missing: brew install docker/tap/sbx" >&2; exit 1; }

exists() { sbx ls 2>/dev/null | awk 'NR>1{print $1}' | grep -qx "$NAME"; }
ensure() {
  exists || sbx create --name "$NAME" claude "$ROOT"
  sbx exec -w "$ROOT" "$NAME" bash sandbox/setup.sh
}

case "${1:-claude}" in
  init)
    sbx policy allow network --sandbox "$NAME" "api.apify.com" 2>/dev/null \
      || sbx policy allow network "api.apify.com"
    token="${APIFY_TOKEN:-}"
    if [[ -z "$token" && -f .env ]]; then
      token="$(sed -n 's/^APIFY_TOKEN=//p' .env | head -1)"
      [[ -z "$token" ]] && token="$(grep -m1 '^apify_api_' .env || true)"
    fi
    [[ -z "$token" ]] && { echo "No APIFY_TOKEN in env or .env" >&2; exit 1; }
    # set-custom refuses to overwrite, so drop any existing APIFY_TOKEN secret first.
    for old in $(sbx secret ls 2>/dev/null | awk '$3=="APIFY_TOKEN"{print $4}'); do
      sbx secret rm --placeholder "$old" -f >/dev/null
    done
    # A fixed placeholder keeps existing sandboxes valid when the token is rotated.
    printf '%s' "$token" | sbx secret set-custom --host api.apify.com --env APIFY_TOKEN \
      --placeholder "$PLACEHOLDER" --value-stdin
    echo "Done. The sandbox sees only a placeholder APIFY_TOKEN; the proxy injects the real one."
    ;;
  claude) ensure; sbx run --name "$NAME" ;;
  run)    shift; ensure; sbx exec -w "$ROOT" "$NAME" ./bin/py scraper.py "$@" ;;
  shell)  ensure; sbx exec -it -w "$ROOT" "$NAME" bash ;;
  rm)     sbx rm --force "$NAME" ;;
  *) sed -n '2,8p' "$0"; exit 1 ;;
esac
