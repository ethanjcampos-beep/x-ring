#!/bin/bash
# Run ON THE POSTING BOX, after the repo is cloned there.
# Creates a dedicated Hermes profile that operates the ring, plus its skill,
# SOUL and cron jobs. Does not touch the default profile.
set -euo pipefail
export PATH="$HOME/.local/bin:/usr/local/bin:/opt/homebrew/bin:$PATH"
cd "$(dirname "$0")"
ROOT="$(pwd)"
P=xring

echo "== profile"
hermes profile list | grep -qw "$P" || hermes profile create "$P" --clone \
  --description "X ring operator: queue content, watch posting health, boost posts"

PROFILE_DIR="$HOME/.hermes/profiles/$P"
[ -d "$PROFILE_DIR" ] || { echo "profile dir missing: $PROFILE_DIR"; exit 1; }

echo "== skill + soul"
mkdir -p "$PROFILE_DIR/skills/social-media/x-multi-account-posting"
cp -r "$HOME/.hermes/skills/social-media/x-multi-account-posting/." \
      "$PROFILE_DIR/skills/social-media/x-multi-account-posting/" 2>/dev/null || true
cp "$ROOT/agent/SKILL.md" "$PROFILE_DIR/skills/social-media/x-multi-account-posting/OPERATIONS.md"
cp "$ROOT/agent/SOUL.md" "$PROFILE_DIR/SOUL.md"

chmod +x "$ROOT/scripts/"*.sh

echo "== cron"
hermes -p "$P" cron create "30 8 * * *" \
  --name "daily-queue" --deliver telegram "Read ~/x-ring/bank.txt and ~/x-ring/accounts.json. Enqueue today's posts with ~/x-ring/feed.py (per-account 1, new accounts 1). Reply with a count per account and anything skipped." >/dev/null

mkdir -p "$PROFILE_DIR/scripts"
printf '#!/bin/bash\nexec %s/scripts/health.sh\n' "$ROOT" > "$PROFILE_DIR/scripts/ring-health.sh"
chmod +x "$PROFILE_DIR/scripts/ring-health.sh"
hermes -p "$P" cron create "0 */3 * * *" \
  --name "ring-health" --script ring-health.sh --no-agent --deliver telegram >/dev/null

hermes -p "$P" cron create "0 21 * * *" \
  --name "daily-report" --deliver telegram \
  "Report today: posts done/failed per account from ~/x-ring/state.db, ring actions, and any account that failed twice or more. Keep it to 8 lines." >/dev/null

hermes -p "$P" cron list || true

echo
echo "== telegram wiring (needs a bot from @BotFather on your phone)"
echo "   1. create bot, copy token"
echo "   2. hermes -p $P config set platforms.telegram.enabled true"
echo "   3. hermes -p $P config set platforms.telegram.bot_token '<token>'"
echo "   4. hermes -p $P gateway install && hermes -p $P gateway start"
echo
echo "== worker"
launchctl print gui/$(id -u)/com.ethan.xring.worker >/dev/null 2>&1 \
  && echo "worker agent already loaded" || ./install.sh
