"""
IDEAL KIDS Tamil – Tamil voice with edge-tts (free).
Makes one audio file for the whole video and returns when each line starts/ends.

A line can have "pause": extra silence (seconds) after it, for
"say it with me" and "think" moments in the long Gundu Show.
"""
import asyncio
import subprocess
import time
import wave
from pathlib import Path

import numpy as np

from common import VOICE, VOICE_PITCH, VOICE_RATE, KidsError, log

SR = 44100
GAP = 0.45       # silence between lines (seconds)
LEAD_IN = 0.4    # silence at the very start
TAIL = 0.8       # silence at the end


async def _tts(text, path, rate=None):
    import edge_tts
    com = edge_tts.Communicate(text, VOICE, rate=rate or VOICE_RATE, pitch=VOICE_PITCH)
    await com.save(str(path))


def _read_wav(path):
    with wave.open(str(path), "rb") as w:
        if w.getframerate() != SR or w.getnchannels() != 1 or w.getsampwidth() != 2:
            raise KidsError("E201", f"unexpected wav format in {Path(path).name}")
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)


def _speak(text, mp3, wav, i, rate=None):
    """Text -> wav (44.1 kHz mono). Three tries."""
    err = ""
    for attempt in range(3):
        try:
            asyncio.run(_tts(text, mp3, rate))
            if mp3.exists() and mp3.stat().st_size > 1000:
                break
            err = "empty audio"
        except Exception as e:
            err = str(e)
        time.sleep(3 * (attempt + 1))
    else:
        raise KidsError("E201", f"line {i + 1}: {err}")
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3),
                        "-ar", str(SR), "-ac", "1", "-sample_fmt", "s16", str(wav)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise KidsError("E201", f"line {i + 1} convert: {r.stderr[-200:]}")


def make_voice(lines, folder, rate=None, gap=None):
    """rate: e.g. "+12%" (faster than the default). gap: silence between lines (default 0.45 s).
    A line may also have "min_dur": the line slot lasts at least that many seconds (fast chants)."""
    gap = GAP if gap is None else gap
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    clips, timings, cache, t = [], [], {}, LEAD_IN
    for i, ln in enumerate(lines):
        text = ln["text"]
        if text not in cache:
            mp3 = folder / f"line{i:03d}.mp3"
            wav = folder / f"line{i:03d}.wav"
            _speak(text, mp3, wav, i, rate)
            cache[text] = _read_wav(wav)
        pcm = cache[text]
        d = len(pcm) / SR
        timings.append((t, t + d))
        clips.append((int(t * SR), pcm))
        t += max(d + gap + float(ln.get("pause", 0) or 0), float(ln.get("min_dur", 0) or 0))
    total = timings[-1][1] + TAIL

    # join: put every line at its start time on a silent track
    track = np.zeros(int(total * SR) + SR, dtype=np.int16)
    for start, pcm in clips:
        track[start:start + len(pcm)] = pcm
    track = track[:int(total * SR)]
    final = folder / "voice.wav"
    with wave.open(str(final), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(track.tobytes())
    log(f"[voice] {len(lines)} lines, {total:.1f}s")
    return final, timings, total
