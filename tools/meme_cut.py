"""Meme cut: a two-part reel. Your clip with a setup caption, a hard cut on the music drop,
then a reaction meme with the punchline caption. 8-12 s, made to loop.

Usage:
  reelsmith meme new <dir>                 folder + template meme.json
  reelsmith meme build <dir> [--only NAME] render every variant to <dir>/out/<name>.mp4 (+ cover, sheet)
  reelsmith meme drops <audio> [N]         list the N strongest drops (energy jumps) in a track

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
Per part: fit cover|bars|blur, zoom + x/y (framing centre 0..1), clean [[x,y,w,h], ...] (erase burned-in
captions, source pixels), audio track|own|mix|mute, text_style/text_y/text_size to override "text".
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


# ---------------------------------------------------------------- video
def framing(part, info, idx):
    """Filter chain turning input `idx` into a 1080x1920 30 fps stream for this part."""
    f = [f"[{idx}:v]setpts=PTS-STARTPTS,fps={FPS}"]
    w, h = info["w"], info["h"]
    for x, y, cw, ch in part.get("clean", []):           # erase burned-in captions
        x, y = max(1, int(x)), max(1, int(y))
        cw, ch = min(int(cw), w - x - 2), min(int(ch), h - y - 2)
        f.append(f"delogo=x={x}:y={y}:w={cw}:h={ch}")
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
        if float(part.get("in", 0)) + float(part["dur"]) > info["dur"] + 0.05:
            sys.exit(f"meme: {c.name} is {info['dur']:.2f}s long, asked for {part.get('in', 0)}+{part['dur']}s")

    # inputs: 0 setup, 1 punch, 2 setup caption, 3 punch caption, [4 track]
    args = ["ffmpeg", "-v", "error", "-y"]
    for part, c in zip((s, p), clips):
        args += ["-ss", str(part.get("in", 0)), "-t", str(part["dur"]), "-i", str(c)]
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
    if not mix:
        fc.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{total}[a]")
    else:
        fc.append(f"{''.join(mix)}amix=inputs={len(mix)}:normalize=0:duration=longest,apad,atrim=0:{total},"
                  f"afade=t=out:st={total - 0.25}:d=0.25,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]")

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
    if cmd != "build": sys.exit(f"unknown: {cmd}\n{__doc__}")
    job = Path(a[1]).resolve(); only = a[a.index("--only") + 1] if "--only" in a else None
    base = json.loads((job / "meme.json").read_text())
    variants = base.pop("variants", []) or []
    todo = [base] + [deep_merge(base, v) for v in variants]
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
