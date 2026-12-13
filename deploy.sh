#!/bin/bash
# From THIS Mac: push code (never state/profiles) to the posting box.
#   ./deploy.sh user@10.0.0.x
set -euo pipefail
DEST="${1:?usage: ./deploy.sh user@host}"
cd "$(dirname "$0")"
rsync -az --delete \
  --exclude '.venv' --exclude 'profiles/' --exclude 'state.db*' \
  --exclude 'inbox/*' --exclude 'inbox_done/' --exclude '*.log' \
  ./ "$DEST:~/x-ring/"
ssh "$DEST" 'cd ~/x-ring && chmod +x install.sh feed.py login.py && ./install.sh'
echo "deployed. next on the box: ./.venv/bin/python login.py <handle>"
