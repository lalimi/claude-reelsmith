"""Original "calm intro → drop" music for meme cuts, synthesised from scratch (no samples, no licences).

  reelsmith meme music <out.wav> --intro guitar|spa|piano|ukulele|none --drop drama|phonk|funk|suspense|reggaeton
                       [--intro-dur 3.8] [--drop-dur 6.5] [--seed 1]

The drop lands exactly at --intro-dur, so in meme.json use {"track": {"file": "<out.wav>", "drop": <intro-dur>}}.
--intro none writes silence before the drop (keep the clip's own sound under the setup).
Everything is plain numpy: Karplus-Strong strings, additive keys, detuned saws, 808-style drums."""
import argparse, wave
import numpy as np

SR = 44100
rng = np.random.default_rng(1)


def midi(m): return 440.0 * 2 ** ((m - 69) / 12)


def t_(d): return np.arange(int(d * SR)) / SR


def put(dst, sig, t0, g=1.0):
    i = int(round(t0 * SR))
    if i >= len(dst) or i < 0: return
    s = sig[: len(dst) - i] * g
    dst[i:i + len(s)] += s


def fft_filter(x, lo=None, hi=None, width=200.0):
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR); m = np.ones_like(f)
    if hi: m *= 1 / (1 + np.exp((f - hi) / width))
    if lo: m *= 1 / (1 + np.exp((lo - f) / width))
    return np.fft.irfft(X * m, len(x))


def reverb(x, secs=1.1, mix=0.18):
    ir = rng.standard_normal(int(secs * SR)) * np.exp(-t_(secs) * 5.5)
    ir = fft_filter(ir, hi=6000); ir /= np.abs(ir).sum() ** 0.5 * 12
    n = len(x) + len(ir)
    wet = np.fft.irfft(np.fft.rfft(x, n) * np.fft.rfft(ir, n), n)[: len(x)]
    return x * (1 - mix) + wet * mix * 3


# ---------------------------------------------------------------- instruments
def pluck(f, d, bright=0.5, decay=0.996):
    """Karplus-Strong string (guitar / ukulele)."""
    N = max(2, int(SR / f)); n = int(d * SR)
    y = np.zeros(n + N)
    y[:N] = fft_filter(rng.uniform(-1, 1, 4 * N), hi=2000 + 6000 * bright)[:N]
    k = 1
    while k * N < n + N:
        a, b = (k - 1) * N, k * N
        prev = y[a:b]; nxt = np.roll(prev, -1)
        seg = decay * (prev * (0.5 + bright * 0.2) + nxt * (0.5 - bright * 0.2))
        y[b:b + N] = seg[: len(y[b:b + N])]
        k += 1
    y = y[:n] * np.minimum(1, (d - t_(d)) / 0.05)
    return y / (np.abs(y).max() + 1e-9)


def keys(f, d, soft=1.0):
    t = t_(d)
    s = sum(np.sin(2 * np.pi * f * h * t) * a * np.exp(-t * (1.2 + h * 0.9)) for h, a in ((1, 1), (2, .45), (3, .22), (4, .1)))
    return s * np.minimum(1, t / 0.006) * np.minimum(1, (d - t) / 0.08) * soft


def bell(f, d):
    t = t_(d)
    return sum(np.sin(2 * np.pi * f * h * t) * a * np.exp(-t * k) for h, a, k in ((1, 1, 1.6), (2.76, .4, 3), (5.4, .2, 5))) \
        * np.minimum(1, t / 0.003)


def saws(fs, d, detune=0.006, voices=5):
    t = t_(d); out = np.zeros(len(t))
    for f in fs:
        for v in range(voices):
            ff = f * (1 + detune * (v - (voices - 1) / 2) / voices * 2); ph = rng.uniform()
            out += 2 * ((t * ff + ph) % 1) - 1
    return out / (len(fs) * voices)


def pad(fs, d, cutoff=900, attack=0.8):
    t = t_(d)
    return fft_filter(saws(fs, d), hi=cutoff, width=150) * np.minimum(1, t / attack) * np.minimum(1, (d - t) / 0.4)


def brass(fs, d, bright=1.0):
    t = t_(d); x = saws(fs, d, 0.004, 3)
    x = fft_filter(x, hi=1400 + 2600 * bright) * (0.55 + 0.45 * np.exp(-t * 9)) + fft_filter(x, hi=5000) * 0.35 * np.exp(-t * 18)
    return x * np.minimum(1, t / 0.012) * np.minimum(1, (d - t) / 0.05)


def kick(d=0.45, punch=1.0):
    t = t_(d); f = 46 + 120 * np.exp(-t * 32)
    return (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 6.5) + rng.standard_normal(len(t)) * np.exp(-t * 300) * 0.3 * punch)


def snare(d=0.22):
    t = t_(d); n = fft_filter(rng.standard_normal(len(t)), lo=1200, hi=9000)
    return n * np.exp(-t * 18) * 0.9 + np.sin(2 * np.pi * 190 * t) * np.exp(-t * 30) * 0.6


def clap(d=0.25):
    t = t_(d); n = fft_filter(rng.standard_normal(len(t)), lo=900, hi=4500)
    e = np.zeros(len(t))
    for o in (0, 0.011, 0.022): e += np.exp(-np.clip(t - o, 0, None) * 160) * (t >= o)
    e += np.exp(-np.clip(t - 0.03, 0, None) * 14) * (t >= 0.03) * 0.5
    return n * e


def hat(d=0.05, open_=False):
    t = t_(0.25 if open_ else d)
    return fft_filter(rng.standard_normal(len(t)), lo=7000, width=600) * np.exp(-t * (12 if open_ else 70))


def bass808(f, d, drive=1.0, glide_from=None):
    t = t_(d); ff = np.full(len(t), f)
    if glide_from: ff = f + (glide_from - f) * np.exp(-t * 18)
    x = np.sin(2 * np.pi * np.cumsum(ff) / SR) * np.exp(-t * 1.2) * np.minimum(1, (d - t) / 0.04)
    return np.tanh(x * (1 + 3 * drive)) / np.tanh(1 + 3 * drive)


def cowbell(f=1.0, d=0.35):
    t = t_(d); sq = lambda fr: np.sign(np.sin(2 * np.pi * fr * f * t))
    return fft_filter(sq(540) + sq(800), lo=450, hi=2600) * (np.exp(-t * 30) * 0.6 + np.exp(-t * 7) * 0.4)


def boom(d=1.6):
    t = t_(d); f = 32 + 70 * np.exp(-t * 9)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 2.2) + fft_filter(rng.standard_normal(len(t)), hi=500) * np.exp(-t * 8) * 0.5


def tick(hi=True):
    t = t_(0.03)
    return fft_filter(rng.standard_normal(len(t)), lo=3000 if hi else 1800, hi=7000) * np.exp(-t * 220)


# ---------------------------------------------------------------- intros (calm)
CH = {"G": [55, 59, 62, 67], "C": [48, 55, 60, 64], "D": [50, 57, 62, 66], "Am": [45, 57, 60, 64], "F": [41, 57, 60, 65],
      "Em": [52, 59, 64, 67]}


def intro_guitar(L):
    out = np.zeros(L); bpm = 84; e = 60 / bpm / 2; prog = ["G", "C", "D", "G"]
    for i in range(int(L / SR / e) + 1):
        ch = CH[prog[(i // 8) % 4]]; note = [ch[0], ch[2], ch[3], ch[1], ch[2], ch[3], ch[2], ch[1]][i % 8]
        put(out, pluck(midi(note), 1.6, 0.45), i * e, 0.5 if i % 8 else 0.7)
    return reverb(out, 1.2, 0.2)


def intro_spa(L):
    d = L / SR + 1; out = pad([midi(m) for m in (48, 55, 64, 71)], d, 700, 1.2)[:L] * 0.5
    for k, m in enumerate((79, 76, 74, 72, 74, 79, 81)):
        put(out, bell(midi(m), 2.5), 0.3 + k * 0.62, 0.22)
    return reverb(out, 2.0, 0.35)


def intro_piano(L):
    out = np.zeros(L)
    for k, (ch, mel) in enumerate(((["Am"], [76, 72]), (["F"], [72, 69]), (["Am"], [76, 72]), (["F"], [77, 76]))):
        t0 = k * 1.9
        for m in CH[ch[0]]: put(out, keys(midi(m), 2.4), t0, 0.22)
        for j, m in enumerate(mel): put(out, keys(midi(m), 1.4), t0 + j * 0.95, 0.35)
    return reverb(out, 1.6, 0.3)


def intro_ukulele(L):
    out = np.zeros(L); beat = 60 / 100; prog = ["C", "G", "Am", "F"]
    uke = {"C": [67, 60, 64, 72], "G": [67, 62, 71, 74], "Am": [69, 60, 64, 69], "F": [69, 60, 65, 69]}
    pattern = [0, 1, 1.5, 2.5, 3, 3.5]               # down, down-up, up-down-up
    for bar in range(int(L / SR / (4 * beat)) + 1):
        notes = uke[prog[bar % 4]]
        for p in pattern:
            t0 = (bar * 4 + p) * beat; up = (p % 1) != 0
            for j, m in enumerate(reversed(notes) if up else notes):
                put(out, pluck(midi(m), 0.7, 0.7, 0.993), t0 + j * 0.012, 0.18 if up else 0.25)
    mel = [76, 79, 81, 79, 76, 74, 72, 74]
    for k, m in enumerate(mel):
        x = bell(midi(m), 0.9) * 0.6 + np.sin(2 * np.pi * midi(m) * 2 * t_(0.9)) * np.exp(-t_(0.9) * 6) * 0.3
        put(out, x, 0.15 + k * beat, 0.25)
    return reverb(out, 1.0, 0.2)


# ---------------------------------------------------------------- drops (loud)
def drop_drama(L):
    out = np.zeros(L); dm = [38, 50, 53, 57, 62]
    def hit(t0, notes, d, g=1.0):
        put(out, brass([midi(m) for m in notes], d, 1.0), t0, 0.9 * g)
        put(out, saws([midi(m + 12) for m in notes[1:]], d) * np.exp(-t_(d) * 1.5), t0, 0.35 * g)
        put(out, boom(1.6), t0, 1.1 * g)
        put(out, fft_filter(rng.standard_normal(int(1.2 * SR)), lo=3000) * np.exp(-t_(1.2) * 4), t0, 0.25 * g)
    hit(0, dm, 0.42); hit(0.5, dm, 0.42); hit(1.0, [37, 49, 53, 56, 61], 2.2, 1.15)      # dun, dun, DUUUN
    tr = saws([midi(m) for m in (50, 53, 57, 62)], L / SR) * (0.6 + 0.4 * np.sign(np.sin(2 * np.pi * 7 * t_(L / SR))))
    tr = fft_filter(tr, hi=3000) * np.clip((t_(L / SR) - 2.6) / 1.5, 0, 1)
    out += tr * 0.4
    for k in range(int((L / SR - 2.8) / 0.09)):                        # timpani roll, crescendo
        tt = 2.8 + k * 0.09; put(out, kick(0.3, 0) * (0.25 + 0.6 * k / 40), tt, 0.8)
    return reverb(out, 1.8, 0.28)


def drop_phonk(L):
    out = np.zeros(L); bpm = 130; b = 60 / bpm; s16 = b / 4
    riff = [62, 65, 69, 67, 65, 62, 60, 62, 62, 65, 69, 70, 69, 67, 65, 67]
    bass_notes = [38, 38, 41, 36]
    for bar in range(int(L / SR / (4 * b)) + 1):
        t0 = bar * 4 * b
        put(out, bass808(midi(bass_notes[bar % 4]), 4 * b, 1.2, midi(bass_notes[bar % 4] + 12)), t0, 0.8)
        for s in (0, 6, 10): put(out, kick(), t0 + s * s16, 0.95)
        for s in (4, 12): put(out, clap(), t0 + s * s16, 0.7)
        for s in range(16):
            put(out, hat(), t0 + s * s16, 0.18 if s % 2 else 0.28)
            if bar % 2 and s >= 12: put(out, hat(0.03), t0 + (s + 0.5) * s16, 0.15)
            put(out, cowbell(midi(riff[s]) / midi(62)), t0 + s * s16, 0.32)
    return out


def drop_funk(L):
    out = np.zeros(L); bpm = 118; b = 60 / bpm; e = b / 2
    chords = [[50, 53, 57, 60], [43, 47, 50, 53]]                       # Dm7, G7
    for bar in range(int(L / SR / (4 * b)) + 1):
        t0 = bar * 4 * b; ch = chords[bar % 2]
        for q in range(4):
            put(out, kick(), t0 + q * b, 0.85)
            put(out, hat(open_=True), t0 + q * b + e, 0.2)
            if q in (1, 3): put(out, clap(), t0 + q * b, 0.6)
        for k in range(8):
            m = ch[0] - 12 + (12 if k % 2 else 0)
            put(out, bass808(midi(m), e * 0.9, 0.4), t0 + k * e, 0.55)
        for st in (1.5, 3.5):
            put(out, brass([midi(m + 12) for m in ch[1:]], 0.22, 1.0), t0 + st * b, 0.5)
        put(out, pad([midi(m + 12) for m in ch], 4 * b, 2200, 0.05), t0, 0.12)
    return reverb(out, 0.8, 0.12)


def drop_suspense(L):
    out = np.zeros(L); b = 60 / 140
    for t0, m, d in ((0, 38, 0.38), (0.45, 38, 0.38), (0.9, 37, 2.0)):
        put(out, brass([midi(m), midi(m + 12), midi(m + 19)], d, 0.6), t0, 0.9)
        put(out, boom(1.4), t0, 0.9)
    for k in range(int(L / SR / (b / 2))):
        put(out, tick(k % 2 == 0), k * b / 2, 0.35)
        if k * b / 2 > 2.8:
            put(out, hat(), k * b / 2, 0.25)
            if k % 8 in (6, 7): [put(out, hat(0.02), k * b / 2 + j * b / 8, 0.15) for j in range(4)]
    for k in range(int((L / SR - 2.9) / (2 * b)) + 1):
        put(out, bass808(midi(26), 2 * b, 0.6), 2.9 + k * 2 * b, 0.6)
    out += pad([midi(m) for m in (49, 52, 56)], L / SR, 600, 1.5)[:L] * 0.18
    return reverb(out, 1.5, 0.25)


def drop_reggaeton(L):
    out = np.zeros(L); bpm = 96; b = 60 / bpm; s16 = b / 4
    prog = [[45, 52, 57, 60], [41, 48, 53, 57], [43, 50, 55, 59], [40, 47, 52, 56]]   # Am F G E
    lead = [69, 72, 76, 74, 72, 69, 67, 69]
    for bar in range(int(L / SR / (4 * b)) + 1):
        t0 = bar * 4 * b; ch = prog[bar % 4]
        for q in range(4): put(out, kick(), t0 + q * b, 0.9)
        for s in (3, 6, 11, 14): put(out, snare(), t0 + s * s16, 0.55)          # dembow
        for s in range(0, 16, 2): put(out, hat(), t0 + s * s16, 0.18)
        put(out, bass808(midi(ch[0] - 12), 4 * b, 0.5), t0, 0.6)
        for k, st in enumerate((0, 0.75, 1.5, 2, 2.75, 3.5)):
            put(out, brass([midi(m + 12) for m in ch[1:]], 0.18, 1.0), t0 + st * b, 0.3)
        for k, m in enumerate(lead):
            put(out, pluck(midi(m + 12), 0.35, 0.9, 0.99), t0 + k * b / 2, 0.3)
    return reverb(out, 0.9, 0.15)


INTROS = {"guitar": intro_guitar, "spa": intro_spa, "piano": intro_piano, "ukulele": intro_ukulele, "none": None}
DROPS = {"drama": drop_drama, "phonk": drop_phonk, "funk": drop_funk, "suspense": drop_suspense, "reggaeton": drop_reggaeton}


def norm(x, peak):
    return x / (np.abs(x).max() + 1e-9) * peak


def make(out, intro, drop, intro_dur=3.8, drop_dur=6.5, seed=1):
    global rng
    rng = np.random.default_rng(seed)
    Li, Ld = int(intro_dur * SR), int(drop_dur * SR)
    a = norm(INTROS[intro](Li)[:Li], 0.42) if INTROS.get(intro) else np.zeros(Li)
    if Li: a[-int(0.012 * SR):] *= np.linspace(1, 0, int(0.012 * SR))
    d = DROPS[drop](Ld)[:Ld]
    d = np.tanh(norm(d, 1.0) * 1.25) / np.tanh(1.25) * 0.89               # gentle glue, no audible clipping
    d[-int(0.4 * SR):] *= np.linspace(1, 0, int(0.4 * SR))
    mono = np.concatenate([a, d])
    side = fft_filter(mono, lo=2500) * 0.12                              # a little width from the highs
    st = np.stack([mono + side, mono - side], 1)
    st = np.clip(st, -1, 1)
    with wave.open(str(out), "w") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((st * 32767).astype(np.int16).tobytes())
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out"); ap.add_argument("--intro", default="piano", choices=list(INTROS))
    ap.add_argument("--drop", default="phonk", choices=list(DROPS))
    ap.add_argument("--intro-dur", type=float, default=3.8); ap.add_argument("--drop-dur", type=float, default=6.5)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args(argv)
    make(a.out, a.intro, a.drop, a.intro_dur, a.drop_dur, a.seed)
    print(f"{a.out}: {a.intro} {a.intro_dur}s → {a.drop} {a.drop_dur}s (drop at {a.intro_dur}s)")


if __name__ == "__main__":
    main()
