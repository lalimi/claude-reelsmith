# Paper whiteboard scenes

The hand-drawn explainer look: light paper with a dot grid and vignette, navy ink handwriting, red marker
circles and arrows, green highlighter, stickers (emoji with a white outline, photos in a white frame, a phone),
white UI cards, and a camera that glides across a big canvas while things draw themselves in. Subtitles on
the board are dark with the key word under the green marker; on footage they stay white.

```bash
node tools/whiteboard/render.mjs scene.json board.mp4            # video
node tools/whiteboard/render.mjs scene.json stills --stills 1,4,7 # check frames first
```

## scene.json

```json
{
  "dur": 8, "canvas": {"w": 1500, "h": 2600}, "subY": 1370,
  "camera": [{"t": 0, "x": 700, "y": 800, "z": 1.1}, {"t": 3.7, "x": 700, "y": 1330, "z": 1.0, "move": 1.0}],
  "items": [
    {"type": "pill", "t": 0.1, "x": 470, "y": 500, "text": "1985"},
    {"type": "text", "t": 0.4, "d": 0.8, "x": 600, "y": 620, "text": "Університет Огайо", "size": 72, "rot": -2},
    {"type": "arrow", "t": 2.0, "d": 0.4, "from": [560, 700], "to": [450, 880]},
    {"type": "card", "t": 2.4, "x": 430, "y": 990, "w": 320, "label": "повна ціна", "big": "$15"},
    {"type": "circle", "t": 4.9, "x": 450, "y": 1215, "rx": 140, "ry": 62},
    {"type": "highlight", "t": 6.3, "x": 720, "y": 1800, "w": 780, "h": 74},
    {"type": "sticker", "t": 5.2, "x": 600, "y": 1430, "img": "photo.jpg", "w": 560, "rot": -4}
  ],
  "subs": [{"t": 0, "e": 2.1, "text": "хто заплатив *повну ціну*, ходив частіше"}]
}
```

- Coordinates are canvas pixels; the camera keyframe `x, y` is the canvas point at the centre of the 1080×1920
  frame and `z` its zoom (1 = canvas pixel per frame pixel). The camera holds, then glides to the next keyframe
  during its last `move` seconds. Keep what matters inside `x ± 540/z`, `y ± 960/z`, and off the subtitle line.
- Give items an `id` and point arrows at them instead of guessing coordinates: `"from": "#paid:right", "to":
  "#card:left"` or `{"id": "title", "side": "bottom", "at": 0.3, "gap": 22}`. The renderer measures the real
  word/card after the fonts load, so the arrow starts just after the word, at its middle, and lands at the
  middle of the card. `underline` takes `"under": "#id"` the same way.
- Every item has `t` (appears) and `d` (draw time). Strokes draw on; text writes left to right; stickers and
  cards pop in.
- Items: `text` {text, size, color ink|red|green|#hex, font hand|marker, rot}, `pill` {text}, `highlight`
  {w, h} (put it before the text it sits under), `line`/`underline`/`strike` {from, to}, `arrow` {from, to, bend,
  head}, `box` {x, y, w, h}, `circle` {x, y, rx, ry}, `check` {size}, `wave` {w, h}, `bars` {values[0..1], h, barW,
  gap, accent}, `card` {label, big, value 0..1 for a progress bar, w}, `sticker` {emoji, size | img, w}, `phone`
  {img, w}.
- `subs`: `*word*` gets the green marker.
- Fonts: Marck Script (handwriting) and Caveat (marker), both with Cyrillic, from `engine/fonts/` (SIL OFL).
