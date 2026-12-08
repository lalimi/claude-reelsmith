#!/usr/bin/env bash
# End-to-end smoke test: two generated clips + one whiteboard segment -> `build --stills`, then a full build.
# Needs ffmpeg, node with `npm ci` done (Playwright Chromium), python3 with numpy. No footage, no voice, ~1-2 min.
# Usage: tests/smoke.sh [workdir]     (CHROME=/path/to/chrome to use an existing Chromium)
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="${PY:-python3}"
JOB="${1:-$(mktemp -d)}/smoke"
rm -rf "$JOB"; mkdir -p "$JOB/src" "$JOB/boards"

for c in red:testsrc2 blue:smptehdbars; do
  name="${c%%:*}"; src="${c##*:}"
  ffmpeg -v error -y -f lavfi -i "$src=size=1080x1920:rate=30" -t 2 -pix_fmt yuv420p "$JOB/src/$name.mp4"
done
cp "$ROOT/examples/whiteboard/pipeline.json" "$JOB/boards/pipeline.json"
cat > "$JOB/reel.json" <<'JSON'
{
 "version": 1,
 "hook": {"tag": "smoke test", "lines": ["does it", "<em>still build?</em>"], "out": 1.4},
 "end": {"from": 5.0, "lines": ["yes", "<em>it does</em>"], "lines_at": [5.05, 5.3]},
 "segments": [
  {"id": "A", "clip": "src/red.mp4", "ss": 0.2, "dur": 1.5},
  {"id": "W", "board": "boards/pipeline.json", "dur": 3.0, "in": "zoom"},
  {"id": "B", "clip": "src/blue.mp4", "ss": 0.0, "dur": 1.5, "look": "bw"}
 ],
 "caption": "smoke test",
 "music": "synth"
}
JSON

fail() { echo "SMOKE FAIL: $*" >&2; exit 1; }
echo "== check"; "$PY" "$ROOT/engine/check.py" "$JOB"
echo "== bad reel.json must stop the build"
mkdir -p "$JOB-bad"; echo '{"version": 1, "segments": [{"id": "A", "clip": "nope.mov", "dur": 1}]}' > "$JOB-bad/reel.json"
if "$PY" "$ROOT/engine/build.py" "$JOB-bad" --stills 2>/dev/null; then fail "build accepted a missing clip"; fi
echo "== build --stills"; "$PY" "$ROOT/engine/build.py" "$JOB" --stills
[ -s "$JOB/out/qa_sheet.jpg" ] || fail "no qa_sheet.jpg"
[ -s "$JOB/boards/W.mp4" ] || fail "board segment not rendered"
echo "== build"; "$PY" "$ROOT/engine/build.py" "$JOB"
[ -s "$JOB/out/reel.mp4" ] || fail "no reel.mp4"
d=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$JOB/out/reel.mp4")
wh=$(ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0 "$JOB/out/reel.mp4")
a=$(ffprobe -v error -select_streams a -show_entries stream=codec_name -of csv=p=0 "$JOB/out/reel.mp4")
echo "reel.mp4: ${d}s ${wh} audio=${a}"
[ "$wh" = "1080,1920" ] || fail "size $wh"
"$PY" -c "import sys; d=float(sys.argv[1]); sys.exit(0 if abs(d-6.0)<0.2 else 1)" "$d" || fail "duration $d, expected 6.0"
[ "$a" = "aac" ] || fail "no audio track"
echo "SMOKE OK"
