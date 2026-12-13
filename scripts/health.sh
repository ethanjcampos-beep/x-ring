#!/bin/bash
# Health snapshot for the ring. Prints a short report; exit 1 if something is wrong.
cd "$(dirname "$0")/.."
W=com.ethan.xring.worker
STATE=$(launchctl print gui/$(id -u)/$W 2>/dev/null | awk '/state =/{print $3; exit}')
FAILED=$(sqlite3 state.db "select count(*) from posts where state='failed'")
QUEUED=$(sqlite3 state.db "select count(*) from posts where state='queued'")
DONE=$(sqlite3 state.db "select count(*) from posts where state='done' and date(due_at)=date('now')")
RINGFAIL=$(sqlite3 state.db "select count(*) from ring where state='failed'")
NOLOGIN=$(sqlite3 state.db "select group_concat(distinct account) from posts where state='failed' and error like '%not logged in%'")

echo "worker=${STATE:-DEAD} queued=$QUEUED done_today=$DONE failed=$FAILED ring_failed=$RINGFAIL"
[ -n "${NOLOGIN:-}" ] && echo "LOGIN LOST: $NOLOGIN"

BAD=0
[ "${STATE:-}" != "running" ] && BAD=1
[ "$FAILED" -gt 5 ] && BAD=1
[ "$QUEUED" -gt 80 ] && BAD=1
[ "$DONE" -eq 0 ] && BAD=1
exit "$BAD"
