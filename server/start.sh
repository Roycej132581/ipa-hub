#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")/.."
export IPA_HOME="${IPA_HOME:-$HOME/.local/share/ipa-server}"
mkdir -p "$IPA_HOME"
chmod 700 "$IPA_HOME"
if [ ! -x "$IPA_HOME/venv/bin/python" ]; then python3 -m venv "$IPA_HOME/venv"; fi
if ! cmp -s server/requirements.txt "$IPA_HOME/deps.lock"; then
  "$IPA_HOME/venv/bin/python" -m pip install -r server/requirements.txt
  cp server/requirements.txt "$IPA_HOME/deps.lock"
fi
case "${1:-web}" in
  login|once|run) exec "$IPA_HOME/venv/bin/python" server/user_api.py "$1";;
  web) ;;
  *) exit 2;;
esac
exec "$IPA_HOME/venv/bin/python" -m uvicorn server.app:app --host 127.0.0.1 --port "${IPA_PORT:-18726}" --workers 1
