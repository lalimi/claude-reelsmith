---
name: meme-cut
description: Short funny two-part reels (8–12 s, loop): the creator's own clip with a relatable setup caption, a hard cut on the music drop, then a famous reaction meme (film scene or viral clip) with the punchline caption. Use when someone sends a reel like "autumn, no mood… → went to the workout ✨ (party scene)", asks for "funny videos like this", "meme reel", "рілс з мемом", "смішне відео як у тренді", "склейка з мемом", "мем в кінці", or wants several caption jokes for one clip. Writes the jokes, finds the drop, builds every variant with `reelsmith meme`.
---

# Meme cut

Formula: **their moment** (2.5–5 s, calm or relatable) → **hard cut on the drop** → **reaction meme** (3–6 s, explosive or absurd) labelled with the punchline. The laugh comes from the contrast in energy and from the caption renaming what the meme shows. Total 8–12 s so it loops; people rewatch to reread.

## 1. Inputs (ask once)
- **Setup clip**: the creator's own footage (gym, yoga, laptop, street). Never their earlier posted reels unless they say so.
- **Punchline meme**: a clip they have, or 3 suggestions from `docs/memes.md` matched to the emotion of the joke. They download it themselves (a clean copy without someone's caption if possible; if it has one, erase it with `clean`).
- **Sound**: a song with an obvious drop (they own it or will add it in Instagram), or the meme's own sound.
- Account language and niche (from `skills/reel-script/references/facts.md` if filled).

## 2. Jokes: write 5–8 caption pairs, they pick 2–3
Patterns that work (setup / punchline):
| Pattern | Setup | Punchline |
|---|---|---|
| State → transformation | "Осінь. Настрою немає. Нічого не хочеться" | "Сходила на тренування ✨" |
| Question from others | "👥: ти так багато працюєш, коли ти встигаєш тренуватись?" | "Моя кукуха без залу" |
| Promise vs reality | "Йога: знайди свій внутрішній спокій 🧘‍♀️" | "Мій внутрішній спокій ✨" |
| Hidden thought | "На йозі, а в голові: «а раптом хтось купив мій гайд?»" | "Глянула телефон після заняття ✨" |
| POV | "POV: перший продаж прийшов о 3 ночі" | the meme, no caption or one word |
Rules: setup ≤ 15 characters per second of setup, 1–3 short lines, describes what we literally see or feel; punchline ≤ 45 characters, names the meme as "я / мій / моя …"; one emoji max per caption (✨ is the house style); no explaining the joke. Write in the creator's language and casing.

## 3. Folder and drop
```bash
reelsmith meme new reels/meme-autumn        # meme.json template + src/
reelsmith meme drops reels/meme-autumn/src/song.mp3     # strongest energy jumps, e.g. 12.40s +14 dB
```
Set `setup.dur` so the setup shows the best 3–5 s of the clip and `track.drop` to the chosen drop (or `"auto"`). The cut lands exactly on the drop. Set `punch.in` to the first frame where the meme action starts (no dead frames after the cut).

## 4. meme.json
```json
{
  "name": "spokiy",
  "setup": {"clip": "src/yoga.mov", "in": 0, "dur": 3.8, "text": "Йога: знайди свій\nвнутрішній спокій 🧘‍♀️"},
  "punch": {"clip": "src/legend.mp4", "in": 0.2, "dur": 5.5, "text": "Мій внутрішній спокій ✨", "hit": "zoom"},
  "track": {"file": "src/song.mp3", "drop": "auto"},
  "text":  {"style": "classic", "size": 44, "y": 0.125},
  "variants": [{"name": "gayd", "setup.text": "...", "punch.text": "..."}]
}
```
- `text.style`: `classic` (Instagram's own white text with soft shadow, the default look of this trend), `outline` (TikTok), `box` / `box-dark` (plates, for busy backgrounds). `y` is the top of the caption as a share of the height; keep 0.11–0.2 so it clears the Reels header and the face.
- Per part: `fit` `cover` (fill 9:16), `bars` (horizontal film scene with black bars, caption goes in the bar automatically), `blur` (blurred fill); `zoom`, `x`, `y` to reframe; `crop: [x, y, w, h]` cuts the picture out of a letterboxed repost first; `audio`: `track`, `own` (the clip's sound, e.g. the meme's scream), `mix`, `mute`; `text_style` / `text_y` / `text_size` override per part.
- Old captions burned into a clip (all coordinates in source pixels; find them on a frame grab with a grid, `drawgrid=w=40:h=40`):
  - `erase: [[x, y, w, h], …]` removes the letters themselves (pixels that stay white in every frame + their shadow) and refills them from around. Clean on walls, shutters, sky; add `"all"` as a 5th item to fill a whole box (an emoji).
  - When the caption sat over the moving person (a reposted own reel), erasing leaves ghost letters: also add `frost: [y, h]`, a frosted full-width strip over that band, and the new caption is centred on it. Ask for the original clip without text first; it is always cleaner.
  - `clean: [[x, y, w, h]]` is a quick box blur-out, fine only on flat backgrounds.
- `punch.hit: "zoom"` gives a quick zoom-out punch on the cut; leave it off for a calmer cut.
- Two pieces instead of one track (the classic "calm music → chaos" meme): `setup.music` and `punch.music` = `{"file", "start", "gain"}`; the punchline's `start` defaults to `"auto"` (the piece's strongest surge), so the loud part hits exactly on the cut. `"cut_fx": "boom"` adds a low impact on the cut. The setup can also keep its own sound (`"audio": "own"`: birds, hooves, a crowd) if it is not near-silent.
- No track and no budget: `reelsmith meme music out.wav --intro guitar|spa|piano|ukulele|none --drop drama|phonk|funk|suspense|reggaeton --intro-dur <setup.dur> --drop-dur <punch.dur + 0.6>` synthesises an original piece (no licence, no Instagram mute) with the drop exactly at the cut; use it as `"track": {"file": "out.wav", "drop": <setup.dur>}`. Pick the drop by the meme's emotion: panic → drama, chaos/villain → phonk, joy/"aha" → funk, suspicion → suspense, goofy dance → reggaeton. It is a synth, so let the creator swap in a library track by ear if they want.
- Free music when there is no track: public-domain classical recordings from Wikimedia Commons (Musopen, US military bands, old pre-1927 recordings; check the licence on the file page). Calm setups: Grieg "Morning Mood", Beethoven "Moonlight Sonata" I, Vivaldi "Spring", Satie "Gymnopédies". Punchlines: Wagner "Ride of the Valkyries", Grieg "In the Hall of the Mountain King", Offenbach "Can-can", Gounod "Funeral March of a Marionette" (suspicion), Rossini "William Tell" finale. Commons rate-limits shared IPs: honour `retry-after` and download one file at a time.
- Every entry in `variants` is a full reel with only those keys changed (dotted keys or nested objects).

## 5. Build and check
```bash
reelsmith meme build reels/meme-autumn      # every variant → out/<name>.mp4, <name>_cover.jpg, <name>_sheet.jpg
reelsmith meme build reels/meme-autumn --only gayd
```
The build warns when the setup is too dense to read, too long or the total runs over 15 s. Look at `<name>_sheet.jpg`, then grab full-size frames at 0.5 s, just before and after the cut: caption readable at phone size, not over the eyes, no remains of an old caption, the meme action starts within 0.3 s of the cut.

## 6. Posting
- Copyrighted songs: the safest route is `"audio": "mute"` on the track parts (or no `track`), then add the same song in Instagram; the build prints where to start the song clip so the drop lands on the cut.
- Film scenes are someone else's footage: keep the meme part short (≤ 6 s) and transformed by the caption; never present it as their own.
- Caption: one line of the joke's afterthought + a question ("а у вас як після залу?"), 3 hashtags. No repeating the on-screen text.
