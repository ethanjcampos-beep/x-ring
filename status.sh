#!/bin/bash
# From THIS Mac: status of the ring on the posting box.
#   ./status.sh user@10.0.0.x
set -euo pipefail
DEST="${1:?usage: ./status.sh user@host}"
ssh "$DEST" 'cd ~/x-ring && \
  launchctl print gui/$(id -u)/com.ethan.xring.worker 2>/dev/null | grep -E "^\s+(state|pid)" ; \
  sqlite3 state.db "select state,count(*) from posts group by 1" ; \
  echo "-- last 12 log --" ; tail -12 worker.log'
