#!/usr/bin/env bash
# Publish gold JSON -> analysis/, draw figures, build the final deck, export the PDF (Keynote).
#   bash final/rebuild.sh            (add --no-pdf to skip Keynote)
set -euo pipefail
cd "$(dirname "$0")/.."
cp data/gold/spark_run.json analysis/spark_run_full.json
cp data/gold/model_metrics.json analysis/model_metrics.json
cp data/gold/expected_schedule.json analysis/expected_schedule.json
cp data/silver/dims_summary.json analysis/dims_summary.json
.venv/bin/python analysis/final_figures.py
export PPTX_SKILL="${PPTX_SKILL:-$HOME/Library/Application Support/Claude/local-agent-mode-sessions/skills-plugin/d11063db-c603-46c7-ad3e-94b5887f4fbf/a2ba15c2-768b-44f7-b80a-62cfb58b40d9/skills/pptx}"
NODE_PATH=checkin/node_modules node final/build_deck.js
[ "${1:-}" = "--no-pdf" ] && exit 0
IN="$PWD/final/Delay_Cascade_Final.pptx"; OUT="$PWD/final/Delay_Cascade_Final.pdf"
rm -f "$OUT"
open -a Keynote; sleep 6
osascript <<OSA
with timeout of 300 seconds
tell application "Keynote"
  activate
  delay 3
  set d to open POSIX file "$IN"
  delay 3
  export d to POSIX file "$OUT" as PDF
  close d saving no
  quit
end tell
end timeout
OSA
echo "wrote $OUT"
