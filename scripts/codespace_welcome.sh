#!/usr/bin/env bash
# Runs in the terminal each time someone opens this Codespace: waits for the app, then prints its link.
port=8000
# Show the instructions as a rendered page (the editor settings in devcontainer.json make .md open as a preview).
command -v code >/dev/null && code START_HERE.md 2>/dev/null
if [ -n "$CODESPACE_NAME" ] && [ -n "$GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN" ]; then
  url="https://${CODESPACE_NAME}-${port}.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN}/"
else
  url="http://127.0.0.1:${port}/"
fi
printf 'Starting Ledger Lab'
for _ in $(seq 1 90); do
  curl -s -o /dev/null "http://127.0.0.1:${port}/" && break
  printf '.'; sleep 1
done
echo
if curl -s -o /dev/null "http://127.0.0.1:${port}/"; then
  bold=$(printf '\033[1m'); off=$(printf '\033[0m')
  echo
  echo "  ${bold}Ledger Lab is running.${off} It opens in a tab next to START_HERE.md."
  echo "  Full browser tab:  ${bold}${url}${off}"
  echo
  echo "  Instructions: START_HERE.md"
  echo
  # In VS Code desktop this opens the system browser; a web browser may block it, which is harmless.
  [ -n "$BROWSER" ] && "$BROWSER" "$url" >/dev/null 2>&1 || true
else
  echo "Ledger Lab did not start. The last lines of its log:"
  tail -20 /tmp/ledger-lab.log 2>/dev/null
  echo "Start it by hand with:  HOST=0.0.0.0 python lab/app.py"
fi
