# x-ring

Browser-automation posting ring for a set of X accounts. One Mac runs it; the
other Mac only feeds it content.

- `worker.py` — daemon. Pulls due actions from `state.db`, posts them in a real
  Chrome window using a per-account profile in `profiles/`, then queues
  reposts/likes/quotes of each new post from other accounts with random jitter
  (3 min – 45 min) and partial coverage (4–12 accounts per post).
- `login.py` — opens one profile so you can log in by hand. Run once per account.
- `feed.py` — splits a content bank into per-account queue files, shuffles,
  rewords (hook/tail variation), and optionally `scp`s them to the box.

## Setup (on the posting machine)

1. Install Google Chrome, enable Xcode CLT if python3 is missing.
2. Put real handles in `accounts.json`.
3. `chmod +x install.sh feed.py && ./install.sh`
4. `./.venv/bin/python login.py handle1` … one at a time. Solve anything X
   throws. Log in, confirm the timeline loads, press Enter.
5. Set new accounts to `"state": "warming"`, `"daily_cap": 2` for 2 weeks.
   Aged accounts: `"state": "active"`, `"daily_cap": 4`.

## Daily use (on this Mac)

```
./feed.py bank.txt --per-account 1 --push user@box:/Users/…/x-ring/inbox/
```

Worker ingests `inbox/`, spreads posts over the next day per account cap, and
posts. Queues and results live in `state.db`:

```
sqlite3 state.db "select account,state,count(*) from posts group by 1,2"
sqlite3 state.db "select hand,kind,state from ring join accounts a on a.handle=ring.account limit 20"
tail -f worker.log
```

## Knobs

- `accounts.json`: `daily_cap` (posts/day), `ring_max` (reposts/day), `state`
  (`new` half posts, `paused` excluded).
- `X_HEADLESS=1` in the plist to run without windows (more detectable).
- Ring volume lives in `schedule_ring()` in `worker.py` — `randint(4, 12)` and
  the 12% quote / 18% like mix.

## Gotchas

- Headed Chrome needs the user session logged in. If the Mac reboots to the
  login window, the worker waits until someone logs in.
- One profile = one account, forever. Never copy a profile dir to another account.
- Cookie death looks like `state=failed, error="not logged in"` — re-run
  `login.py` for that handle.
- 3 failures per item then it stops retrying, so a dead session can't spin.
