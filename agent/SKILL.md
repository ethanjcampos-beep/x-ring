# Operating the ring (agent playbook)

All commands run in `~/x-ring` with `./.venv/bin/python`.

## Queue content
```
./.venv/bin/python feed.py bank.txt --per-account 1        # local, previews counts
./.venv/bin/python feed.py bank.txt --per-account 1 --push ~/x-ring/inbox/
```
`feed.py` writes per-account queue files; the worker ingests `inbox/` within
~45 s and spreads them across the day by `daily_cap`. Bank blocks are separated
by a line with `---`; an optional first line `media: /abs/path` attaches media.

## Status
```
sqlite3 state.db "select state,count(*) from posts group by 1"
sqlite3 state.db "select substr(id,1,8),account,kind,state from ring where state<>'done' limit 20"
sqlite3 state.db "select account,x_id,substr(text,1,40) from posts where state='done' order by rowid desc limit 10"
tail -30 worker.log
```

## Boost one post manually
```
sqlite3 state.db "insert into ring(id,account,target_id,kind,due_at) values('r_manual_1','HANDLE','POST_ID','repost',datetime('now'))"
```
kinds: `repost`, `like`, `quote` (quote needs `comment`). `due_at` is UTC ISO —
use `datetime('now','+15 minutes')` for a delayed action.

## Pause / resume an account
```
sqlite3 state.db "update accounts set state='paused' where handle='HANDLE'"
```

## Retry failures
```
sqlite3 state.db "update posts set state='queued',tries=0,seeded=1 where state='failed'"
```

## Warm-up ladder (new accounts)
days 1–3: `daily_cap 1`, state `new`, no ring.
days 4–7: `daily_cap 2`, state `warming`, ring only on other warm accounts.
day 8+: `daily_cap 4`, state `active`.

## Worker control
```
launchctl kickstart -k gui/$(id -u)/com.ethan.xring.worker   # restart
launchctl print gui/$(id -u)/com.ethan.xring.worker | grep state
./.venv/bin/python worker.py --once                          # single pass, blocking
```
