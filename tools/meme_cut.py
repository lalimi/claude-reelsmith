"""Meme cut: a two-part reel. Your clip with a setup caption, a hard cut on the music drop,
then a reaction meme with the punchline caption. 8-12 s, made to loop.

Usage:
  reelsmith meme new <dir>                 folder + template meme.json
  reelsmith meme build <dir> [--only NAME] render every variant to <dir>/out/<name>.mp4 (+ cover, sheet)
  reelsmith meme drops <audio> [N]         list the N strongest drops (energy jumps) in a track
  reelsmith meme music <out.wav> --intro guitar|spa|piano|ukulele|none --drop drama|phonk|funk|suspense|reggaeton
                       [--intro-dur 3.8] [--drop-dur 6.5]   original music, drop exactly at --intro-dur

meme.json (paths relative to the folder):
{
  "name": "autumn",
  "setup": {"clip": "src/gym.mov", "in": 1.2, "dur": 3.8, "text": "Осінь\\nНастрою немає",
            "audio": "track"},
  "punch": {"clip": "src/meme.mp4", "in": 0, "dur": 5.5, "text": "Сходила на тренування ✨",
            "audio": "track", "hit": "zoom"},
  "track": {"file": "src/song.mp3", "drop": "auto"},
  "text":  {"style": "classic", "size": 46, "y": 0.16},
  "variants": [{"name": "calm", "setup.text": "...", "punch.text": "..."}]
}
Per part: loop N (play a short GIF-like meme N extra times), crop [x,y,w,h] (cut the picture out of a letterboxed repost first), fit cover|bars|blur, zoom + x/y (framing centre 0..1), erase [[x,y,w,h], ...] (remove a caption
burned into a reposted clip, letter by letter; add "all" as a 5th item to fill a whole box, e.g. an emoji),
clean [[x,y,w,h], ...] (quick box blur-out, fine on plain backgrounds; source pixels), frost [y,h] (a frosted
full-width strip over what is left of an old caption; the new caption is centred on it), audio track|own|mix|mute, text_style/text_y/text_size to override "text".
Instead of one track, each part can carry its own "music": {"file", "start" (s, or "auto" = the strongest surge,
default for the punchline), "gain", "fade_in"}: a calm piece under the setup, a loud one from the cut.
"cut_fx": "boom" adds a low impact on the cut.
track.drop: seconds into the song where the beat drops ("auto" = strongest jump after setup.dur);
the cut lands exactly on it. Without a track, each part plays its own sound ("audio": "own").
"""
import copy, json, math, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FPS, W, H = 30, 1080, 1920
TEMPLATE = {
    "name": "meme",
    "setup": {"clip": "src/setup.mov", "in": 0, "dur": 4.0, "text": "Сетап: що всі думають / як усе починалось",
              "audio": "track"},
    "punch": {"clip": "src/meme.mp4", "in": 0, "dur": 5.5, "text": "Панчлайн ✨", "audio": "track", "hit": "zoom"},
    "track": {"file": "src/track.mp3", "drop": "auto"},
    "text": {"style": "classic", "size": 46, "y": 0.16},
    "variants": [],
}


def sh(*a, **k):
    return subprocess.run([str(x) for x in a], check=True, **k)


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
                         check=True, capture_output=True, text=True).stdout
    j = json.loads(out)
    v = next((s for s in j["streams"] if s["codec_type"] == "video"), None)
    a = any(s["codec_type"] == "audio" for s in j["streams"])
    info = {"dur": float(j["format"].get("duration", 0)), "audio": a}
    if v:
        w, h = int(v["width"]), int(v["height"])
        rot = int(v.get("tags", {}).get("rotate", 0) or 0)
        for sd in v.get("side_data_list", []) or []:
            if "rotation" in sd: rot = int(sd["rotation"])
        if abs(rot) % 180 == 90: w, h = h, w            # ffmpeg autorotates phone clips
        info.update(w=w, h=h)
    return info


# ---------------------------------------------------------------- drops
def envelope(path, sr=11025, hop=0.05):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"],
                         check=True, capture_output=True).stdout
    n = int(sr * hop)
    try:
        import numpy as np
        x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
        m = len(x) // n
        rms = np.sqrt((x[:m * n].reshape(m, n) ** 2).mean(1) + 1e-10)
        return [20 * math.log10(r) for r in rms], hop
    except ImportError:
        import array
        x = array.array("h"); x.frombytes(raw)
        env = []
        for i in range(0, len(x) - n, n):
            s = sum(v * v for v in x[i:i + n]) / n
            env.append(10 * math.log10(s / 32768 ** 2 + 1e-10))
        return env, hop


def find_drops(path, top=6, after=0.0, win=1.0, gap=2.0):
    """Strongest energy jumps: mean level of the next `win` s minus the previous `win` s."""
    env, hop = envelope(path)
    k = int(win / hop); cands = []
    for i in range(k, len(env) - k):
        t = i * hop
        if t < after: continue
        pre = sum(env[i - k:i]) / k; post = sum(env[i:i + k]) / k
        cands.append((post - pre, t, post))
    cands.sort(reverse=True); picked = []
    for jump, t, lvl in cands:
        if jump < 1.0: break
        if all(abs(t - p[1]) >= gap for p in picked):
            # snap to the loudest onset frame within ±0.15 s (the actual hit, not the window edge)
            j0 = int(t / hop); lo, hi = max(1, j0 - 3), min(len(env) - 1, j0 + 4)
            best = max(range(lo, hi), key=lambda q: env[q] - env[q - 1])
            picked.append((jump, round(best * hop, 2), lvl))
        if len(picked) >= top: break
    return picked


# ---------------------------------------------------------------- config
def deep_merge(base, over):
    out = copy.deepcopy(base)
    for k, v in over.items():
        if "." in k:
            cur = out; *path, last = k.split(".")
            for p in path: cur = cur.setdefault(p, {})
            cur[last] = v
        elif isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


CLIP_KEYS = ("in", "clean", "erase", "frost", "crop", "loop", "zoom", "x", "y", "fit")


def variant(base, v):
    """A variant = base + overrides. When it swaps a part's clip, settings tied to the old clip
    (in-point, erase boxes, crop, …) are not inherited."""
    b = copy.deepcopy(base)
    for part in ("setup", "punch"):
        new = v.get(f"{part}.clip") or (v.get(part) or {}).get("clip")
        if new and new != b[part].get("clip"):
            for k in CLIP_KEYS: b[part].pop(k, None)
    return deep_merge(b, v)


def resolve(job, p):
    p = Path(os.path.expanduser(str(p)))
    q = p if p.is_absolute() else job / p
    if not q.exists(): sys.exit(f"meme: file not found: {q}")
    return q


def lint(cfg):
    """Retention checks for this format (docs/retention.md logic, tuned to 8-12 s meme cuts)."""
    s, p = cfg["setup"], cfg["punch"]; notes = []
    total = s["dur"] + p["dur"]
    chars = len(s.get("text", "").replace("\n", " "))
    if s["dur"] < 2.0: notes.append(f"setup {s['dur']}s is too short to read; 2.5-5 s works")
    if s["dur"] > 6.5: notes.append(f"setup {s['dur']}s drags; the drop should come by 5-6 s")
    if chars and chars / s["dur"] > 15: notes.append(f"setup text {chars} chars in {s['dur']}s (> 15 chars/s): cut words or lengthen")
    if p["dur"] < 2.5: notes.append(f"punchline {p['dur']}s: give the meme at least 3 s to land")
    if total > 15: notes.append(f"total {total:.1f}s: this format loops best at 8-12 s")
    if len(p.get("text", "")) > 45: notes.append("punchline caption > 45 chars: shorter is funnier")
    return notes



# ---------------------------------------------------------------- burned-in caption eraser
def _box(a, r):
    """Separable box blur (radius r) along axes 0 and 1 via cumulative sums."""
    import numpy as np
    for ax in (0, 1):
        n = a.shape[ax]
        c = np.cumsum(np.pad(a, [(r + 1, r) if i == ax else (0, 0) for i in range(a.ndim)], mode="edge"), axis=ax)
        a = (np.take(c, range(2 * r + 1, n + 2 * r + 1), axis=ax) - np.take(c, range(0, n), axis=ax)) / (2 * r + 1)
    return a


def _fill(crop, mask, iters=60):
    """Fill masked pixels from their surroundings: normalised blur as a start, then harmonic smoothing."""
    import numpy as np
    img = crop.astype(np.float32); known = (~mask).astype(np.float32)[..., None]
    num, den = _box(img * known, 5), _box(known, 5)
    num, den = _box(num, 5), _box(den, 5)                          # two box passes ≈ a soft tent blur
    img[mask] = (num / np.maximum(den, 1e-3))[mask]
    for _ in range(iters):
        q = np.pad(img, ((1, 1), (1, 1), (0, 0)), mode="edge")
        avg = (q[:-2, 1:-1] + q[2:, 1:-1] + q[1:-1, :-2] + q[1:-1, 2:]) / 4
        img[mask] = avg[mask]
    return img.clip(0, 255).astype(np.uint8)


def erase_text(src, t0, dur, rects, out, w, h, grow=4, white=200):
    """Remove a caption burned into a clip (a reposted reel): inside each rect, pixels that stay white in
    every frame are letters; grow the mask over their shadow and refill it from the surroundings, frame by frame.
    A rect with a 5th item "all" is filled entirely (emoji, stickers)."""
    import numpy as np
    dec = ["ffmpeg", "-v", "error", "-ss", str(t0), "-t", str(dur), "-i", str(src), "-an", "-vf", f"fps={FPS}",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    boxes = []
    for r in rects:
        x, y, cw, ch = (int(v) for v in r[:4]); m = 14             # margin of context around the rect
        boxes.append(dict(x=x, y=y, w=cw, h=ch, all=len(r) > 4 and r[4] == "all",
                          X=max(0, x - m), Y=max(0, y - m), X2=min(w, x + cw + m), Y2=min(h, y + ch + m)))
    size = w * h * 3
    # pass 1: which pixels stay white the whole time
    lo = [None] * len(boxes)
    with subprocess.Popen(dec, stdout=subprocess.PIPE) as pr:
        while len(buf := pr.stdout.read(size)) == size:
            f = np.frombuffer(buf, np.uint8).reshape(h, w, 3)
            for i, b in enumerate(boxes):
                lum = f[b["y"]:b["y"] + b["h"], b["x"]:b["x"] + b["w"]].min(axis=2)
                lo[i] = lum if lo[i] is None else np.minimum(lo[i], lum)
    masks = []
    for b, l in zip(boxes, lo):
        def dilate(c, n):
            for _ in range(n):
                q = np.pad(c, 1)
                c = q[1:-1, 1:-1] | q[:-2, 1:-1] | q[2:, 1:-1] | q[1:-1, :-2] | q[1:-1, 2:] | q[:-2, :-2] | q[2:, 2:] | q[:-2, 2:] | q[2:, :-2]
            return c
        core = np.ones((b["h"], b["w"]), bool) if b["all"] else dilate(l >= white, grow)
        full = np.zeros((b["Y2"] - b["Y"], b["X2"] - b["X"]), bool)
        full[b["y"] - b["Y"]:b["y"] - b["Y"] + b["h"], b["x"] - b["X"]:b["x"] - b["X"] + b["w"]] = core
        masks.append(full)
    # pass 2: refill and re-encode (keeps the clip's own sound)
    enc = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-",
           "-ss", str(t0), "-t", str(dur), "-i", str(src), "-map", "0:v", "-map", "1:a?", "-c:v", "libx264", "-crf", "12",
           "-preset", "fast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k", "-shortest", str(out)]
    with subprocess.Popen(dec, stdout=subprocess.PIPE) as pr, subprocess.Popen(enc, stdin=subprocess.PIPE) as pw:
        while len(buf := pr.stdout.read(size)) == size:
            f = np.frombuffer(buf, np.uint8).reshape(h, w, 3).copy()
            for b, m in zip(boxes, masks):
                f[b["Y"]:b["Y2"], b["X"]:b["X2"]] = _fill(f[b["Y"]:b["Y2"], b["X"]:b["X2"]], m)
            pw.stdin.write(f.tobytes())
        pw.stdin.close()
    if pw.returncode: sys.exit("meme: erase failed")
    return out


def prepare(job, part, clip, info):
    """Apply `erase` once (cached in out/cache) and return the clip + info to cut from."""
    if not part.get("erase"): return clip, info, float(part.get("in", 0))
    import hashlib
    key = json.dumps([str(clip), clip.stat().st_mtime, part.get("in", 0), part["dur"], part["erase"]], sort_keys=True)
    out = job / "out" / "cache" / f"erase_{hashlib.sha1(key.encode()).hexdigest()[:12]}.mp4"
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        print(f"  erasing the burned-in caption from {clip.name} …")
        erase_text(clip, part.get("in", 0), part["dur"], part["erase"], out, info["w"], info["h"])
    return out, probe(out), 0.0


# ---------------------------------------------------------------- video
def framing(part, info, idx):
    """Filter chain turning input `idx` into a 1080x1920 30 fps stream for this part."""
    f = [f"[{idx}:v]setpts=PTS-STARTPTS,fps={FPS}"]
    w, h = info["w"], info["h"]
    for x, y, cw, ch in part.get("clean", []):           # erase burned-in captions
        x, y = max(1, int(x)), max(1, int(y))
        cw, ch = min(int(cw), w - x - 2), min(int(ch), h - y - 2)
        f.append(f"delogo=x={x}:y={y}:w={cw}:h={ch}")
    if part.get("frost"):                                # frosted strip over what is left of an old caption
        fy, fh = (int(v) for v in part["frost"][:2]); fh = min(fh, h - fy); fe = max(6, fh // 6)
        f.append(f"split[fa{idx}][fb{idx}];[fb{idx}]crop={w}:{fh}:0:{fy},boxblur=22:3,eq=brightness=-0.07:saturation=0.85,"
                 f"format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='255*min(1,min(Y,H-1-Y)/{fe})'[fr{idx}];"
                 f"[fa{idx}][fr{idx}]overlay=0:{fy}")
    if part.get("crop"):                                 # keep only the picture of a letterboxed / reposted meme
        x, y, cw, ch = (int(v) for v in part["crop"]); f.append(f"crop={cw}:{ch}:{x}:{y}"); w, h = cw, ch
    fit, z = part.get("fit", "cover"), float(part.get("zoom", 1.0))
    cx, cy = float(part.get("x", 0.5)), float(part.get("y", 0.5))
    if fit == "cover":
        s = max(W / w, H / h) * z
        sw, shh = 2 * math.ceil(w * s / 2), 2 * math.ceil(h * s / 2)
        ox = min(max(0, round(sw * cx - W / 2)), sw - W); oy = min(max(0, round(shh * cy - H / 2)), shh - H)
        f.append(f"scale={sw}:{shh}:flags=lanczos,crop={W}:{H}:{ox}:{oy}")
        top = 0.0
    else:
        fw = 2 * round(W * z / 2); fh = 2 * round(h * fw / w / 2)
        if fh > H: fh = H; fw = 2 * round(w * H / h / 2)
        oy = round((H - fh) * cy); top = oy / H
        if fit == "bars":
            f.append(f"scale={fw}:{fh}:flags=lanczos,pad={W}:{H}:(ow-iw)/2:{oy}:black")
        else:                                            # blur: soft cover background, sharp fit on top
            s = max(W / w, H / h)
            f.append(f"split[a{idx}][b{idx}];[a{idx}]scale={2*math.ceil(w*s/2)}:{2*math.ceil(h*s/2)},crop={W}:{H},"
                     f"boxblur=40:2,eq=brightness=-0.12[bg{idx}];[b{idx}]scale={fw}:{fh}:flags=lanczos[fg{idx}];"
                     f"[bg{idx}][fg{idx}]overlay=(W-w)/2:{oy}")
    if part.get("hit") == "zoom":                        # a fast zoom-out punch on the first frames after the cut
        f.append(f"zoompan=z='if(lt(in,8),1.14-0.0175*in,1)':d=1:x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':s={W}x{H}:fps={FPS}")
    f.append("setsar=1,format=yuv420p")
    return ",".join(f), top


def text_job(cfg, part, out, top):
    t = {"style": "classic", "size": 46, "y": 0.16, **cfg.get("text", {})}
    for k in ("style", "size", "y", "width", "weight", "anchor"):
        if f"text_{k}" in part: t[k] = part[f"text_{k}"]
    if part.get("frost") and "text_y" not in part:      # caption centred on the frosted strip
        fy, fh = part["frost"][:2]; src_h = part.get("_src_h", 1280)
        t.update(y=(fy + fh / 2) / src_h, anchor="center")
    if part.get("fit") == "bars" and "text_y" not in part and top > 0.08:
        t.update(y=top - 0.012, anchor="bottom")       # caption in the black bar, right above the picture
    return {"out": str(out), "text": part.get("text", ""), **t}


def render_captions(jobs, tmp):
    spec = tmp / "captions.json"; spec.write_text(json.dumps(jobs, ensure_ascii=False))
    env = dict(os.environ)
    if (ROOT / "node_modules").exists(): env["NODE_PATH"] = str(ROOT / "node_modules")
    sh("node", ROOT / "tools/caption_png.mjs", spec, env=env)


def build_one(job, cfg, tmp):
    s, p = cfg["setup"], cfg["punch"]
    name = cfg.get("name", "meme"); out = job / "out" / f"{name}.mp4"
    cut, total = float(s["dur"]), float(s["dur"]) + float(p["dur"])
    clips = [resolve(job, s["clip"]), resolve(job, p["clip"])]
    infos = [probe(c) for c in clips]
    for part, info, c in zip((s, p), infos, clips):
        if float(part.get("in", 0)) + float(part["dur"]) > info["dur"] * (1 + int(part.get("loop", 0))) + 0.05:
            sys.exit(f"meme: {c.name} is {info['dur']:.2f}s long, asked for {part.get('in', 0)}+{part['dur']}s")
    starts = [0.0, 0.0]
    for i, part in enumerate((s, p)):
        clips[i], infos[i], starts[i] = prepare(job, part, clips[i], infos[i])

    # inputs: 0 setup, 1 punch, 2 setup caption, 3 punch caption, [4 track]
    args = ["ffmpeg", "-v", "error", "-y"]
    for part, c, t0 in zip((s, p), clips, starts):
        args += (["-stream_loop", str(int(part["loop"]))] if part.get("loop") else []) + \
                ["-ss", str(t0), "-t", str(part["dur"]), "-i", str(c)]
    s["_src_h"], p["_src_h"] = infos[0]["h"], infos[1]["h"]
    vf_s, top_s = framing(s, infos[0], 0); vf_p, top_p = framing(p, infos[1], 1)
    caps = [tmp / f"{name}_cap0.png", tmp / f"{name}_cap1.png"]
    render_captions([text_job(cfg, s, caps[0], top_s), text_job(cfg, p, caps[1], top_p)], tmp)
    args += ["-loop", "1", "-t", str(s["dur"]), "-i", caps[0], "-loop", "1", "-t", str(p["dur"]), "-i", caps[1]]

    tr = cfg.get("track") or {}
    has_track = bool(tr.get("file")) and any(x.get("audio", "track") in ("track", "mix") for x in (s, p))
    start = 0.0
    if has_track:
        tpath = resolve(job, tr["file"])
        drop = tr.get("drop", "auto")
        if drop == "auto":
            found = find_drops(tpath, top=1, after=cut)
            if not found: sys.exit("meme: no drop found in the track; set track.drop by hand (reelsmith meme drops)")
            drop = found[0][1]; print(f"  drop: {drop:.2f}s in {tpath.name} (auto)")
        start = float(drop) - cut
        print(f"  song from {max(0, start):.1f}s → drop {float(drop):.2f}s lands on the cut at {cut:.2f}s "
              f"(adding the song in Instagram instead? start its clip at {max(0, start):.1f}s)")
        args += (["-ss", f"{start:.3f}"] if start > 0 else []) + ["-i", str(tpath)]

    fc = [f"{vf_s}[v0]", f"{vf_p}[v1]",
          f"[2:v]format=rgba,setsar=1[c0]", f"[3:v]format=rgba,setsar=1[c1]",
          "[v0][c0]overlay=0:0:shortest=1[o0]", "[v1][c1]overlay=0:0:shortest=1[o1]",
          "[o0][o1]concat=n=2:v=1:a=0,format=yuv420p[v]"]

    # audio: track over the whole timeline with per-part gain + each clip's own sound where asked
    gains = {"track": (1.0, 0.0), "own": (0.0, 1.0), "mix": (0.45, 1.0), "mute": (0.0, 0.0)}
    gs, gp = gains[s.get("audio", "track" if has_track else "own")], gains[p.get("audio", "track" if has_track else "own")]
    mix = []
    if has_track:
        pad = f"adelay={int(-start * 1000)}:all=1," if start < 0 else ""
        fc.append(f"[4:a]{pad}atrim=0:{total},asetpts=PTS-STARTPTS,aresample=48000,"
                  f"volume='if(lt(t,{cut}),{gs[0]},{gp[0]})':eval=frame[at]"); mix.append("[at]")
    for i, (g, info, part) in enumerate(((gs[1], infos[0], s), (gp[1], infos[1], p))):
        if g > 0 and info["audio"]:
            d = float(part["dur"]); delay = int(cut * 1000) if i else 0
            fc.append(f"[{i}:a]asetpts=PTS-STARTPTS,aresample=48000,atrim=0:{d},afade=t=in:d=0.01,"
                      f"afade=t=out:st={max(0, d - 0.02)}:d=0.02,volume={g},adelay={delay}:all=1[a{i}]"); mix.append(f"[a{i}]")
    # per-part music: a calm piece under the setup, a loud one from the cut (hard switch on the drop)
    n_in = 4 + (1 if has_track else 0)
    for i, part in enumerate((s, p)):
        m = part.get("music")
        if not m: continue
        mpath = resolve(job, m["file"]); d = float(part["dur"])
        mstart = m.get("start", "auto" if i else 0)
        if mstart == "auto":                             # the punch starts on the piece's strongest surge
            found = find_drops(mpath, top=1)
            mstart = found[0][1] if found else 0.0
            print(f"  {('setup', 'punchline')[i]} music: {mpath.name} from {mstart:.2f}s (auto)")
        args += ["-ss", f"{float(mstart):.3f}", "-t", f"{d + 0.1:.3f}", "-i", str(mpath)]
        fin = float(m.get("fade_in", 0.25 if i == 0 else 0.01))
        fc.append(f"[{n_in}:a]asetpts=PTS-STARTPTS,aresample=48000,atrim=0:{d},afade=t=in:d={fin},"
                  f"afade=t=out:st={max(0, d - 0.03)}:d=0.03,volume={float(m.get('gain', 1.0))},"
                  f"adelay={int(cut * 1000) if i else 0}:all=1[m{i}]"); mix.append(f"[m{i}]"); n_in += 1
    if cfg.get("cut_fx") == "boom":                      # a low impact right on the cut
        fc.append(f"aevalsrc=exprs='0.9*sin(2*PI*(38+90*exp(-t*22))*t)*exp(-t*5.5)':s=48000:d=0.7,"
                  f"aformat=channel_layouts=stereo,adelay={int(cut * 1000)}:all=1[fx]"); mix.append("[fx]")
    if not mix:
        fc.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{total}[a]")
    else:
        fc.append(f"{''.join(mix)}amix=inputs={len(mix)}:normalize=0:duration=longest,apad,atrim=0:{total},"
                  f"afade=t=out:st={total - 0.25}:d=0.25,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,alimiter=limit=0.84:level=false[a]")

    out.parent.mkdir(parents=True, exist_ok=True)
    sh(*args, "-filter_complex", ";".join(fc), "-map", "[v]", "-map", "[a]", "-t", f"{total:.3f}",
       "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(FPS),
       "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-movflags", "+faststart", out)

    cover = out.with_name(f"{name}_cover.jpg"); sheet = out.with_name(f"{name}_sheet.jpg")
    sh("ffmpeg", "-v", "error", "-y", "-ss", f"{min(total - 0.1, cut + 0.7):.2f}", "-i", out, "-frames:v", "1", "-q:v", "2", cover)
    n = 8; fps = n / total
    sh("ffmpeg", "-v", "error", "-y", "-i", out, "-vf", f"fps={fps:.4f},scale=270:-1,tile={n}x1:padding=6:color=white",
       "-frames:v", "1", "-q:v", "3", sheet)
    return out


def main():
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help", "help"): print(__doc__); return
    cmd = a[0]
    if cmd == "new":
        d = Path(a[1]); (d / "src").mkdir(parents=True, exist_ok=True)
        f = d / "meme.json"
        if not f.exists(): f.write_text(json.dumps(TEMPLATE, ensure_ascii=False, indent=2) + "\n")
        print(f"created {d}: put your clip, the meme and the song in {d}/src, edit {f}"); return
    if cmd == "drops":
        n = int(a[2]) if len(a) > 2 else 6
        print("  time    jump   level   (cut the setup so it ends on one of these)")
        for jump, t, lvl in find_drops(a[1], top=n):
            print(f"  {t:6.2f}s  +{jump:4.1f}dB  {lvl:5.1f}dB")
        return
    if cmd == "music":                                   # original calm-intro → drop tracks (tools/meme_music.py)
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import meme_music
        meme_music.main(a[1:]); return
    if cmd != "build": sys.exit(f"unknown: {cmd}\n{__doc__}")
    job = Path(a[1]).resolve(); only = a[a.index("--only") + 1] if "--only" in a else None
    base = json.loads((job / "meme.json").read_text())
    variants = base.pop("variants", []) or []
    todo = [base] + [variant(base, v) for v in variants]
    tmp = Path(tempfile.mkdtemp(prefix="meme_"))
    try:
        for cfg in todo:
            if only and cfg.get("name") != only: continue
            print(f"▶ {cfg.get('name', 'meme')}: {cfg['setup']['dur']}s setup + {cfg['punch']['dur']}s punchline")
            for n in lint(cfg): print(f"  ! {n}")
            print(f"  ✓ {build_one(job, cfg, tmp)}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
