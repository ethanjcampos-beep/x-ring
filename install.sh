#!/bin/bash
# Run on the box that will do the posting. Idempotent; safe to re-run.
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$(pwd)"

echo "== python + venv"
# Apple's 3.9 is the safe floor: Homebrew 3.15 fails to build greenlet wheels.
PY=/usr/bin/python3
[ -x "$PY" ] || PY=$(command -v python3)
$PY -m venv .venv 2>/dev/null || { echo "need python3 (Xcode CLT: xcode-select --install)"; exit 1; }
./.venv/bin/pip -q install --upgrade pip
./.venv/bin/pip -q install -r requirements.txt

echo "== chrome check"
[ -x "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" ] \
  || echo "!! install Google Chrome — the worker uses it, not bundled Chromium"

echo "== state db"
./.venv/bin/python -c "from common import init_db; init_db(); print('ok')"

echo "== power + login settings"
sudo pmset -a sleep 0 disksleep 0 displaysleep 10 || true
echo "   (also: System Settings > Lock Screen > 'Require password' can stay on)"

echo "== launchd agent"
mkdir -p ~/Library/LaunchAgents
sed "s|__ROOT__|$ROOT|g" com.ethan.xring.worker.plist > ~/Library/LaunchAgents/com.ethan.xring.worker.plist
launchctl bootout gui/$(id -u)/com.ethan.xring.worker 2>/dev/null || true
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.ethan.xring.worker.plist
launchctl enable gui/$(id -u)/com.ethan.xring.worker
launchctl kickstart -k gui/$(id -u)/com.ethan.xring.worker
sleep 2
launchctl print gui/$(id -u)/com.ethan.xring.worker | grep -E 'state|pid' || true

echo
echo "next: fill accounts.json with real handles, then"
echo "  ./.venv/bin/python login.py <handle>   # log in once per account"
echo "  tail -f worker.log"
