#!/usr/bin/env bash
# Runs once when the Codespace is created (postCreateCommand). Python packages go first: the app
# cannot start without them. poppler (pdftotext) is optional, since the app falls back to pypdf,
# so a failing apt mirror or signing key no longer stops the setup before pip runs.
cd "$(dirname "$0")/.." || exit 1
# Classic TLS key exchange: see .devcontainer/openssl.cnf. Also set by devcontainer.json; this
# covers Codespaces created before that, and is inherited by the app.
[ -z "$OPENSSL_CONF" ] && [ -f .devcontainer/openssl.cnf ] && export OPENSSL_CONF="$PWD/.devcontainer/openssl.cnf"
python -m pip install --disable-pip-version-check --timeout 60 --retries 10 -r requirements.txt
pip_status=$?
if ! command -v pdftotext >/dev/null 2>&1; then
  { sudo apt-get update -qq || true; } && sudo apt-get install -y -qq poppler-utils \
    || echo "poppler-utils was not installed; PDFs will be read with pypdf instead."
fi
exit $pip_status
