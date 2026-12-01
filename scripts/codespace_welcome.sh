#!/usr/bin/env bash
# Runs in the terminal each time someone opens this Codespace. It writes START_HERE.md with this
# Codespace's app link, opens it as a rendered page, waits for the app and prints the link again.
cd "$(dirname "$0")/.." || exit 0
port=8000
if [ -n "$CODESPACE_NAME" ] && [ -n "$GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN" ]; then
  url="https://${CODESPACE_NAME}-${port}.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN}/"
else
  url="http://127.0.0.1:${port}/"
fi
sed "s|{{APP_URL}}|${url}|g" scripts/start_here.md > START_HERE.md
# devcontainer.json makes START_HERE.md open as a preview rather than as text.
command -v code >/dev/null && code START_HERE.md 2>/dev/null
# Start the app if it is not running yet; this also installs missing Python packages.
bash scripts/codespace_start.sh || exit 0
pid=$(cat /tmp/ledger-lab.pid 2>/dev/null)
printf 'Starting Ledger Lab'
for _ in $(seq 1 90); do
  curl -s -o /dev/null "http://127.0.0.1:${port}/" && break
  # Stop waiting as soon as the app has exited: the log below says why.
  [ -n "$pid" ] && ! kill -0 "$pid" 2>/dev/null && break
  printf '.'; sleep 1
done
echo
if curl -s -o /dev/null "http://127.0.0.1:${port}/"; then
  bold=$(printf '\033[1m'); off=$(printf '\033[0m')
  echo
  echo "  ${bold}Ledger Lab is running.${off} Open it from START_HERE.md, or here:"
  echo "  ${bold}${url}${off}"
  echo
else
  echo "Ledger Lab did not start. The last lines of its log:"
  tail -20 /tmp/ledger-lab.log 2>/dev/null
  echo "Start it again with:  bash scripts/codespace_start.sh"
  echo "If a package is missing:  pip install -r requirements.txt"
fi
