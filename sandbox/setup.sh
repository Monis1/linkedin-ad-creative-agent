#!/usr/bin/env bash
# Inside the sandbox: build a Linux venv (.venv-linux) so it never clobbers the host's macOS .venv.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENV="$ROOT/.venv-linux"
command -v python3 >/dev/null || { echo "python3 not found in sandbox" >&2; exit 1; }
if [[ ! -x "$VENV/bin/python" ]]; then
  python3 -m venv "$VENV" || {
    echo "python3 -m venv failed; try: sudo apt-get install -y python3-venv" >&2; exit 1; }
fi
"$VENV/bin/pip" install --quiet --upgrade pip
"$VENV/bin/pip" install --quiet -r "$ROOT/requirements.txt"
"$VENV/bin/python" -c "import apify_client, dotenv; print('sandbox venv ready')"
