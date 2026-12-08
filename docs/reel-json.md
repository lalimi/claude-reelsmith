# reel.json, format version 1

One `reel.json` describes one reel: the footage segments in order, the voice-over, the cards and the effects. `reelsmith build` turns it into `out/reel.mp4`.

- Machine-readable schema: [`reel.schema.json`](reel.schema.json). Add `"$schema": "https://raw.githubusercontent.com/lalimi/claude-reelsmith/main/docs/reel.schema.json"` at the top of your file and VS Code completes keys and underlines mistakes.
- What every effect looks like and when to use it: [`skills/reel-builder/SKILL.md`](../skills/reel-builder/SKILL.md) and [`effects.md`](effects.md).
- Real examples: [`examples/template`](../examples/template/reel.json) (minimal), [`examples/demo-en`](../examples/demo-en/reel.json), [`examples/chernetka`](../examples/chernetka/reel.json).

## Checking a file

```bash
reelsmith check reels/my-reel            # format + do the clips, voice and boards exist
reelsmith check reels/*/ --no-files      # format only
```

`reelsmith build` runs the same check first and stops before rendering anything if there are errors. Errors name the exact place, for example `segments[3] (id "D").look: must be one of "", "memory", "bw", "burst", "board", got "sepia"`. Unknown keys are warnings, not errors: the build ignores them, and the check suggests the key you probably meant (`colours` → `colors`).

## Versions and compatibility

- `"version": 1` is the first key of the file. A file without it is read as version 1.
- Within version 1, new **optional** keys and new values (a new `look`, a new effect) can be added in any release. A key never changes its meaning, and no key becomes required. A reel.json that builds today keeps building on every 1.x release.
- A change that would break existing files gets a new format version, a note in `CHANGELOG.md` on how to convert, and a clear error from older reelsmith versions ("this reel.json is format 2, update reelsmith").

## Times

Every time is seconds from the start of the reel, or an `"@word"` anchor on the voice-over: `"@thousand"` (when that script word starts; exact match first, then prefix), `"@again#2"` (the second time it is said), `"@twice+0.3"` (0.3 s later). Anchors need both `vo` and `script`. Times inside a whiteboard scene count from the start of that segment.

## Top-level keys

Only `segments` is required.

| Key | Type | What it is |
|---|---|---|
| `version` | `1` | Format version. |
| `segments` | list | Footage in order, see below. The reel is as long as their `dur` added up. |
| `vo` | `{file, offset?, speed?, gaps?}` | Voice-over file, where it starts (s), tempo factor, breathing gaps `[[vo_time, extra_s]]`. |
| `script` | text | The voice-over text with `<em>accent</em>` words. Drives subtitles, punch-ins and `@word` anchors. |
| `lang` | text | Whisper language (`uk`, `en`, …). Omitted = auto-detect. |
| `hook` | `{tag?, lines, out?, at?, size?, top?}` | Paper card from frame 0. |
| `end` | `{from, lines?, lines_at?, sub?, sub_at?, handle?, handle_at?}` | End card. `from` must be before the reel ends. |
| `subs` | `"auto"` or `[[from, to, "html"]]` | Subtitles. Omitted = automatic from `script`. |
| `subs_words`, `subs_from`, `subs_until`, `subs_skip` | number, time, time, `[[a, b]]` | Subtitle tuning. |
| `punch` | `"auto"` or `[[from, to]]` | Punch-in zooms. Omitted = automatic on accent words. |
| `stamps` | `[{seg, text}]` | Mono pill over the listed segment ids. |
| `cover`, `cover_t` | `{from, to, title, …}`, seconds | Cover story masthead; the moment `out/cover.jpg` is taken. |
| `glass`, `checklist`, `orbit` | `{from, to, …}` | Glass title, growing checklist, text orbit around the head (`orbit.seg` = a segment with `"cut": true`). |
| `wall`, `type`, `counter`, `timeline` | `{from, to, …}` or a list of them | Headline wall, typewriter prompt, number counter, editor timeline. |
| `doodles` | `[{kind, at, to?, …}]` | Hand-drawn `text`, `circle`, `underline`, `strike`, `arrow`. |
| `music`, `music_gain` | `"synth"`, a file path or `null`; number | Music bed and its level under the voice (0.16). |
| `colors` | `{accent?, cream?, ink?}` | Palette. |
| `caption` | text | Written to `out/caption.txt`. |
| `sfx` | `[{name, t, vol?, dur?}]` | Sound effects for the CapCut draft (`docs/capcut.md`). |

## Segment keys

Every segment needs `id` (unique), `dur` (seconds, > 0) and exactly one source: `clip` (a video), `img` (a photo, macOS) or `board` (a whiteboard scene, format in [`tools/whiteboard/README.md`](../tools/whiteboard/README.md)). Paths are looked up in the reel folder, then the current directory, then the repo.

| Key | Type | What it is |
|---|---|---|
| `ss` | seconds | Where in the clip to start. |
| `crop` | `[x, y, size]` | Punch-in crop of the upright frame, 0–1. |
| `pos` | 0–1 | Horizontal framing for wide sources. |
| `rate` | > 0 | Playback speed; below 1 is slow motion. |
| `cut` | `true` | Person masks (macOS), needed by `cover` and `orbit`. |
| `in` | `"zoom"`, `"whip"` | Transition into this segment. |
| `look` | `""`, `"memory"`, `"bw"`, `"burst"`, `"board"` | Colour look. Board segments get `"board"` by default. |
| `move` | `"push"`, `"tilt-up"`, `"pull-out"`, `"none"` | Camera move. Board segments default to `"none"`. |
| `date` | text | Camera date stamp on `memory` photos. |
| `board_subs` | `true` | Keep the board scene's own subtitles instead of the reel's. |
