# HANDOFF — set up the X ring on this Mac

You are the agent on the **posting box** (`NEW's MacBook Pro`, tailnet `100.100.4.116`).
Another Hermes on Ethan's new Mac (`ethans-macbook-pro`) built this project and
will drive it remotely over Tailscale once SSH is up. Your job: make this Mac
reachable, install the worker, and prove it runs. Then stop.

Ethan is at the other keyboard. He can answer for sudo prompts.

## 0. Ground rules

- Work only under `~/x-ring`. Do not touch `~/.hermes` except to create the
  `xring` profile at step 4.
- Do not restart or stop the gateway from inside a running gateway process.
- Do not delete `profiles/` or `state.db` if they already exist.
- Report facts you verified; never claim a step passed without its check.

## 1. Make this Mac reachable (needs sudo, ask Ethan to type it if needed)

```
sudo systemsetup -setremotelogin on
sudo launchctl enable system/com.openssh.sshd
sudo launchctl bootstrap system /System/Library/LaunchDaemons/ssh.plist 2>/dev/null || true
sudo tailscale set --ssh || sudo tailscale up --ssh
```

If `systemsetup` reports success but sshd still doesn't bind, tell Ethan to flip
System Settings → General → Sharing → Remote Login on by hand, then continue.

Checks:

```
nc -z -G 2 127.0.0.1 22 && echo PORT22_UP
tailscale status --json | grep -c sshHostKeys   # must be > 0
```

## 2. Authorize the controller's key

```
mkdir -p ~/.ssh && chmod 700 ~/.ssh
echo 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIN4Yco/aR9Tl/yTuJ6vrQKaPAODnIYjkDpnj3aZpZVOe hermes-xring' >> ~/.ssh/authorized_keys
chmod 600 ~/.ssh/authorized_keys
```

## 3. Never sleep

```
sudo pmset -a sleep 0 disksleep 0 displaysleep 10
caffeinate -dims >/dev/null 2>&1 &
```

## 4. Install the worker

```
xcode-select -p >/dev/null || xcode-select --install    # wait for the dialog
[ -x "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" ] || echo "NO CHROME — install it"
git clone https://github.com/ethanjcampos-beep/x-ring.git ~/x-ring   # skip if it exists: cd ~/x-ring && git pull
cd ~/x-ring && chmod +x install.sh && ./install.sh
```

`install.sh` builds the venv, creates the DB, loads the LaunchAgent, and starts
the worker. Expected: `state = running` from `launchctl print`.

## 5. Operator agent

```
cd ~/x-ring && ./setup-agent.sh
```

That creates the separate `xring` Hermes profile with its own SOUL, playbook and
cron, and leaves the Telegram wiring instructions on screen. Do **not** start a
second gateway on the default profile while finishing.

## 6. Verify and report

```
launchctl print gui/$(id -u)/com.ethan.xring.worker | grep -E 'state|pid'
./scripts/health.sh; echo "health_exit=$?"
tail -5 worker.log
nc -z -G 2 127.0.0.1 22 && echo PORT22_UP
tailscale status --json | grep -c sshHostKeys
tailscale ip -4
```

Report in this shape, no prose:

```
port22=<UP|DOWN> sshHostKeys=<n> tailscale_ip=<ip> worker=<state> health_exit=<n>
chrome=<yes|no> profile_created=<yes|no> cron=<n jobs>
blocker=<none|what>
```

`worker=DEAD` with `health_exit=1` right after install means the LaunchAgent
failed — paste the last 20 lines of `worker.log` and `launchd.err.log` instead
of guessing.

## 7. What happens next (not yours)

Ethan logs the 20 accounts in one at a time with
`cd ~/x-ring && ./.venv/bin/python login.py <handle>` in a visible Chrome. Then
the controller starts feeding content and pokes you for status.
