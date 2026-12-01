#!/usr/bin/env bash
# Starts Ledger Lab in the background, logging to /tmp/ledger-lab.log. Safe to run more than once:
# it does nothing while the app is running or starting. If the Python packages are missing
# (for example the setup failed when the Codespace was created), it installs them first.
cd "$(dirname "$0")/.." || exit 1
# Classic TLS key exchange: see .devcontainer/openssl.cnf. Also set by devcontainer.json; this
# covers Codespaces created before that, and is inherited by the app.
[ -z "$OPENSSL_CONF" ] && [ -f .devcontainer/openssl.cnf ] && export OPENSSL_CONF="$PWD/.devcontainer/openssl.cnf"
port=8000 log=/tmp/ledger-lab.log pidfile=/tmp/ledger-lab.pid
exec 9>/tmp/ledger-lab.lock
command -v flock >/dev/null 2>&1 && flock 9
curl -s -o /dev/null "http://127.0.0.1:${port}/" && exit 0
pid=$(cat "$pidfile" 2>/dev/null)
[ -n "$pid" ] && kill -0 "$pid" 2>/dev/null && exit 0
if ! python -c "import yaml, fastapi, uvicorn, sse_starlette, jsonschema, pypdf, requests" 2>/dev/null; then
  echo "Installing Ledger Lab's Python packages. This takes a minute, once."
  # Long timeout and many retries: the Codespace's connection to pypi.org is sometimes slow.
  if ! python -m pip install --disable-pip-version-check -q --timeout 60 --retries 10 -r requirements.txt; then
    echo
    echo "Installing the packages failed: this Codespace could not download them from pypi.org."
    echo "That is a network problem, not your setup. Check the connection with:"
    echo "  curl --curves X25519 -sS -o /dev/null -w '%{http_code}\\n' https://pypi.org/simple/fastapi/"
    echo "When it prints 200, run this script again:  bash scripts/codespace_welcome.sh"
    exit 1
  fi
fi
HOST=0.0.0.0 $(command -v setsid) nohup python lab/app.py > "$log" 2>&1 9>&- &
echo $! > "$pidfile"
