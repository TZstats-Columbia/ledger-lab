#!/usr/bin/env bash
# Starts Ledger Lab in the background, logging to /tmp/ledger-lab.log. Safe to run more than once:
# it does nothing while the app is running or starting. If the Python packages are missing
# (for example the setup failed when the Codespace was created), it installs them first.
cd "$(dirname "$0")/.." || exit 1
port=8000 log=/tmp/ledger-lab.log pidfile=/tmp/ledger-lab.pid
exec 9>/tmp/ledger-lab.lock
command -v flock >/dev/null 2>&1 && flock 9
curl -s -o /dev/null "http://127.0.0.1:${port}/" && exit 0
pid=$(cat "$pidfile" 2>/dev/null)
[ -n "$pid" ] && kill -0 "$pid" 2>/dev/null && exit 0
if ! python -c "import yaml, fastapi, uvicorn, sse_starlette, jsonschema, pypdf, requests" 2>/dev/null; then
  echo "Installing Ledger Lab's Python packages. This takes a minute, once."
  python -m pip install --disable-pip-version-check -q -r requirements.txt \
    || { echo "Installing the packages failed. Run:  pip install -r requirements.txt"; exit 1; }
fi
HOST=0.0.0.0 $(command -v setsid) nohup python lab/app.py > "$log" 2>&1 9>&- &
echo $! > "$pidfile"
