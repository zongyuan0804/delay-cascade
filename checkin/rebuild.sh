#!/usr/bin/env bash
# Refresh the live numbers, rebuild the deck, export the PDF (via Keynote).
#   bash checkin/rebuild.sh
set -euo pipefail
cd "$(dirname "$0")/.."
source env.sh
.venv/bin/python analysis/live_stats.py > /dev/null
export PPTX_SKILL="${PPTX_SKILL:-$HOME/Library/Application Support/Claude/local-agent-mode-sessions/skills-plugin/d11063db-c603-46c7-ad3e-94b5887f4fbf/a2ba15c2-768b-44f7-b80a-62cfb58b40d9/skills/pptx}"
NODE_PATH=checkin/node_modules node checkin/build_deck.js
IN="$PWD/checkin/Week8_Checkin_Delay_Cascade.pptx"; OUT="$PWD/checkin/Week8_Checkin_Delay_Cascade.pdf"
rm -f "$OUT"
open -a Keynote; sleep 6
osascript <<EOF
with timeout of 240 seconds
tell application "Keynote"
  activate
  delay 3
  set d to open POSIX file "$IN"
  delay 2
  export d to POSIX file "$OUT" as PDF
  close d saving no
  quit
end tell
end timeout
EOF
echo "wrote $OUT"
