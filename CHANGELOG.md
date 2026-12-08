# Changelog

## Unreleased (toward 1.0)
- `reel.json` format version 1: `"version": 1`, a JSON Schema (`docs/reel.schema.json`) and a reference (`docs/reel-json.md`) with the compatibility rules.
- `reelsmith check <reel-dir>`: checks reel.json and the files it points to without rendering. `reelsmith build` runs the same check first and stops with exact error locations (`segments[3] (id "D").look: …`). Unknown keys are warnings with a "did you mean" hint.
- Tests: `tests/test_check.py` (format checks) and `tests/smoke.sh` (generated clips + a whiteboard segment, `--stills` and a full build), run by GitHub Actions on every push and pull request.

## 0.3.0
- meme-cut skill and `reelsmith meme`.
- Paper whiteboard renderer (`tools/whiteboard`) with pen-drawn icons, app tiles, photo stacks, edge blur and a floating camera; `board` segments inside a reel.
- reel-script structure I.

## 0.2.2
- reel-storyboard skill: the whole edit on one HTML page before any render.

## 0.2.1
- English demo reel, typewriter, counter and timeline effects.

## 0.2.0
- Retention checks on every build, three new script structures, hook types.

## 0.1.0
- First release: reels from your own footage for Claude Code.
