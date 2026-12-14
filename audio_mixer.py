"""
IDEAL KIDS Tamil – final sound of the Gundu Show.

voice  +  background music (changes with the part of the show, gets quieter
while Gundu talks)  +  little sound effects (pop, whoosh, ding, clap) made here
in code, so there is no copyright problem with them.

Music per part:  intro/learn/song/quiz -> music1 (happy)
                 story -> music2 (calm)      bye -> music3 (goodbye)
"""
import subprocess
import wave
from pathlib import Path

import numpy as np

from common import KidsError, log, warn

SR = 44100
SEG_TRACK = {"intro": 1, "learn": 1, "song": 1, "story": 2, "quiz": 1, "bye": 3}
MUSIC_LEVEL = 0.075      # music loudness (RMS) when nobody is talking
DUCK = 0.60              # how much the music goes down while Gundu talks
SFX_LEVEL = 0.22


# ---------- sound effects (made from maths, original) ----------
def _env(n, attack=0.005, decay=6.0):
    t = np.arange(n) / SR
    return np.minimum(1.0, t / attack) * np.exp(-decay * t)


def sfx_pop():
    n = int(0.16 * SR)
    t = np.arange(n) / SR
    f = 500 + 900 * (t / 0.16)
    return (np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 0.004, 22)).astype(np.float32)


def sfx_ding():
    n = int(0.8 * SR)
    t = np.arange(n) / SR
    w = np.sin(2 * np.pi * 1318 * t) + 0.5 * np.sin(2 * np.pi * 1976 * t) + 0.25 * np.sin(2 * np.pi * 2637 * t)
    return (w / 1.75 * _env(n, 0.004, 5.5)).astype(np.float32)


def sfx_whoosh():
    n = int(0.55 * SR)
    rng = np.random.default_rng(7)
    noise = rng.standard_normal(n).astype(np.float32)
    k = 40
    smooth = np.convolve(noise, np.ones(k) / k, mode="same")          # soft, low whoosh
    t = np.arange(n) / SR
    shape = np.sin(np.pi * t / 0.55) ** 2
    return (smooth * shape * 5.0).astype(np.float32)


def sfx_clap():
    rng = np.random.default_rng(11)
    out = np.zeros(int(1.4 * SR), dtype=np.float32)
    for k in range(5):
        start = int((0.05 + k * 0.22) * SR)
        n = int(0.09 * SR)
        burst = rng.standard_normal(n).astype(np.float32) * _env(n, 0.002, 40)
        out[start:start + n] += burst
    return out * 0.6


SFX = {"pop": sfx_pop, "ding": sfx_ding, "whoosh": sfx_whoosh, "clap": sfx_clap}


def events_from_lines(lines, spans):
    """[(time, kind)]: pop when the picture changes, whoosh when the part changes,
    plus any sound a line asks for (ding / clap)."""
    ev, prev_pic, prev_seg = [], None, None
    for ln, (start, _) in zip(lines, spans):
        if ln["seg"] != prev_seg and prev_seg is not None:
            ev.append((max(0, start - 0.35), "whoosh"))
        if ln.get("pic_id") != prev_pic:
            ev.append((start, "pop"))
        if ln.get("sfx"):
            ev.append((start + 0.15, ln["sfx"]))
        prev_pic, prev_seg = ln.get("pic_id"), ln["seg"]
    return ev


# ---------- helpers ----------
def _decode(path):
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-f", "f32le", "-ac", "1",
                        "-ar", str(SR), "-"], capture_output=True)
    if r.returncode != 0 or not r.stdout:
        raise KidsError("E404", f"cannot read music {Path(path).name}: {r.stderr[-150:].decode('utf-8', 'ignore')}")
    return np.frombuffer(r.stdout, dtype=np.float32).copy()


def _normalise(x, level):
    rms = float(np.sqrt(np.mean(x ** 2))) or 1e-6
    return x * (level / rms)


def _fit(track, n, fade=0.6):
    """Repeat/cut a music track to n samples, with soft fades at the start, end and loop joins."""
    out = np.zeros(n, dtype=np.float32)
    f = int(fade * SR)
    pos = 0
    while pos < n:
        piece = track[: n - pos].copy()
        m = min(f, len(piece) // 2)
        if m > 0:
            piece[:m] *= np.linspace(0, 1, m, dtype=np.float32)
            piece[-m:] *= np.linspace(1, 0, m, dtype=np.float32)
        out[pos:pos + len(piece)] = piece
        pos += len(track)
    return out


def _block_rms(x, block):
    n = len(x)
    nb = n // block + 1
    pad = np.zeros(nb * block, dtype=np.float32)
    pad[:n] = x
    return np.sqrt(np.mean(pad.reshape(nb, block) ** 2, axis=1)), nb


def _level_voice(voice, target=0.10):
    """Make the speech about the same loudness every time (edge-tts can come out quiet)."""
    rms, _ = _block_rms(voice, SR // 20)
    loud = rms[rms > 0.25 * np.percentile(rms, 95)] if rms.max() > 0 else rms
    now = float(loud.mean()) if len(loud) else 0.0
    if now < 1e-5:
        return voice
    gain = float(np.clip(target / now, 0.4, 8.0))
    log(f"[audio] voice level {now:.3f} -> x{gain:.2f}")
    return voice * gain


def _duck_curve(voice, block=SR // 20):
    """1.0 when quiet, lower while the voice is talking (smooth). Voice is already levelled."""
    n = len(voice)
    rms, nb = _block_rms(voice, block)
    talk = np.clip(rms / 0.05, 0, 1)
    talk = np.convolve(talk, np.ones(9) / 9, mode="same")           # ~0.45 s smoothing
    centers = (np.arange(nb) + 0.5) * block
    curve = np.interp(np.arange(n), centers, 1.0 - DUCK * talk)
    return curve.astype(np.float32)


def make_mix(voice_wav, total, lines, spans, tracks, out_wav):
    """tracks: {1: Path, 2: Path, 3: Path} (may be empty). Returns out_wav."""
    try:
        with wave.open(str(voice_wav), "rb") as w:
            voice = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        voice = _level_voice(voice)
        n = len(voice)
        mix = voice.copy()

        # ---- music bed: one continuous track per run of parts that share a track ----
        if tracks:
            decoded = {k: _normalise(_decode(p), MUSIC_LEVEL) for k, p in tracks.items()}
            spare = decoded[min(decoded)]
            runs = []     # (track number, start sample, end sample)
            for i, ln in enumerate(lines):
                want = SEG_TRACK.get(ln["seg"], 1)
                s = int(spans[i][0] * SR) if runs else 0
                if runs and runs[-1][0] == want:
                    continue
                if runs:
                    runs[-1] = (runs[-1][0], runs[-1][1], s)
                runs.append((want, s, n))
            bed = np.zeros(n, dtype=np.float32)
            for want, s, e in runs:
                tr = decoded.get(want, spare)
                bed[s:e] += _fit(tr, e - s)
            mix += bed * _duck_curve(voice)
        else:
            warn("W403", "no music files, only voice and sound effects")

        # ---- sound effects ----
        cache = {k: f() for k, f in SFX.items()}
        for t, kind in events_from_lines(lines, spans):
            s = int(t * SR)
            fx = cache[kind] * SFX_LEVEL
            e = min(n, s + len(fx))
            if s < n:
                mix[s:e] += fx[: e - s]

        peak = float(np.max(np.abs(mix))) or 1.0
        if peak > 0.95:
            mix *= 0.95 / peak
        with wave.open(str(out_wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((mix * 32767).astype(np.int16).tobytes())
    except KidsError:
        raise
    except Exception as e:
        raise KidsError("E404", f"{type(e).__name__}: {e}")
    log(f"[audio] mixed {n / SR:.1f}s, music tracks: {sorted(tracks) if tracks else 'none'}")
    return out_wav
