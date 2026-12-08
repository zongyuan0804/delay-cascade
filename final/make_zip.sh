#!/usr/bin/env bash
# Submission zip: every tracked file (code, SQL, JSON, figures, decks) + the recorded demo clips and the
# Keynote deck with the clips embedded. No data/, no .venv, no env.sh (none of them are tracked).
set -euo pipefail; cd "$(dirname "$0")/.."
OUT="$PWD/Delay_Cascade_submission.zip"; rm -f "$OUT"
git archive --format=zip --prefix=delay-cascade/ -o "$OUT" HEAD
TMP=$(mktemp -d); mkdir -p "$TMP/delay-cascade/final/demo_clips"
cp final/demo_clips/*.mp4 final/demo_clips/clips.json "$TMP/delay-cascade/final/demo_clips/"
[ -e final/Delay_Cascade_Final_video.key ] && cp final/Delay_Cascade_Final_video.key "$TMP/delay-cascade/final/"
(cd "$TMP" && zip -qr "$OUT" delay-cascade)
rm -rf "$TMP"
unzip -l "$OUT" | grep -E -i "env\.sh$|\.venv/|/data/" | grep -v "env.example.sh" && { echo "unexpected file in zip"; exit 1; }
ls -lh "$OUT"
