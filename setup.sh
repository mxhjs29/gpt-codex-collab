#!/bin/sh
# First install only. Never upload the checkout, credentials or local config.
set -eu
cd "$(dirname "$0")"
command -v uv >/dev/null || { echo "Install uv first (see README)." >&2; exit 1; }
uv run --python 3.12 --script bridge.py </dev/null

collab_ssh() {
    ssh -T -o BatchMode=yes -o ConnectTimeout=8 -o StrictHostKeyChecking=yes \
        -o ClearAllForwardings=yes -o ForwardAgent=no -o ForwardX11=no collab-host "$@"
}

COPYFILE_DISABLE=1 tar -cf - worker.py cuda_runner.py | collab_ssh '
    set -eu
    umask 077
    test "$(uname -s)" = Linux || { echo "Linux host required" >&2; exit 1; }
    test "$(id -u)" != 0 || { echo "Use a dedicated non-root account" >&2; exit 1; }
    /usr/bin/python3 -I -c "import sqlite3, sys; sys.exit(sys.version_info < (3, 8))"
    cli="$HOME/.local/bin/codex"
    if [ ! -x "$cli" ]; then cli=$(command -v codex) || { echo "Codex not in PATH" >&2; exit 1; }; fi
    "$cli" --version </dev/null
    "$cli" login status </dev/null >/dev/null 2>&1 || { echo "Log in to Codex on the server first" >&2; exit 1; }
    dest="$HOME/.local/share/gpt-codex-collab"
    root="$HOME/collab-projects"
    for path in "$dest" "$root" "$root/example"; do
        if [ -L "$path" ]; then echo "Refusing symlink: $path" >&2; exit 1; fi
    done
    mkdir -p "$dest" "$root/example"
    staging=$(mktemp -d "$dest/install.XXXXXXXX")
    trap "rm -f \"\$staging/worker.py\" \"\$staging/cuda_runner.py\"; rmdir \"\$staging\"" EXIT
    tar -xf - -C "$staging" worker.py cuda_runner.py
    for f in worker.py cuda_runner.py; do
        if [ -L "$dest/$f" ] || { [ -e "$dest/$f" ] && ! cmp -s "$staging/$f" "$dest/$f"; }; then
            echo "Different file already installed: $f. See README before upgrading." >&2
            exit 1
        fi
    done
    for f in worker.py cuda_runner.py; do
        if [ ! -e "$dest/$f" ]; then mv "$staging/$f" "$dest/$f"; fi
    done
'

uv run --offline --python 3.12 --with mcp==1.30.0 python -B - <<'PY'
import asyncio
from bridge import server_list, codex_options

async def check():
    await server_list("example")
    catalog = await codex_options()
    if not catalog["models"]:
        raise SystemExit("No models found. Check Codex login and version.")
    print(f"OK: example/ accessible, {len(catalog['models'])} model(s) discovered. Connect your own tunnel next.")

asyncio.run(check())
PY
