#!/bin/sh
# Runs the browser checks against web/site. Start the server first, from the repository root:
#   (cd web/site && python3 -m http.server 8765 --bind 127.0.0.1)
# Screenshots go to $SHOTS, or /tmp/claude-1000/web-checks. Exit status is 1 if any check fails.
set -u
cd "$(dirname "$0")"
status=0
for check in "flows.js mouse" "flows.js touch" "commands.js mouse" "commands.js touch" \
             "items.js mouse" "items.js touch" "spells.js mouse mage" "spells.js mouse priest" \
             "spells.js touch mage" "spells.js touch priest" \
             "walk.js mouse 2d" "walk.js touch 2d" "walk.js mouse board" "walk.js touch board" \
             "chase.js mouse" "chase.js touch" "hold.js" "room.js mouse" "room.js touch"; do
  echo "== $check"
  timeout 400 node $check || status=1
done
exit $status
