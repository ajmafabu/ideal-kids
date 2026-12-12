"""
IDEAL KIDS Tamil – Tamil voice with edge-tts (free).
Makes one audio file for the whole Short and returns when each line starts/ends.
"""
import asyncio
import subprocess
import time
from pathlib import Path

from common import VOICE, VOICE_PITCH, VOICE_RATE, KidsError, log

GAP = 0.45       # silence between lines (seconds)
LEAD_IN = 0.4    # silence at the very start
TAIL = 0.8       # silence at the end


def _duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True)
    return float(out.stdout.strip() or 0)


async def _tts(text, path):
    import edge_tts
    com = edge_tts.Communicate(text, VOICE, rate=VOICE_RATE, pitch=VOICE_PITCH)
    await com.save(str(path))


def make_voice(lines, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    parts, timings, t = [], [], LEAD_IN
    for i, ln in enumerate(lines):
        mp3 = folder / f"line{i:02d}.mp3"
        wav = folder / f"line{i:02d}.wav"
        err = ""
        for attempt in range(3):
            try:
                asyncio.run(_tts(ln["text"], mp3))
                if mp3.exists() and mp3.stat().st_size > 1000:
                    break
                err = "empty audio"
            except Exception as e:
                err = str(e)
            time.sleep(3 * (attempt + 1))
        else:
            raise KidsError("E201", f"line {i+1}: {err}")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3),
                        "-ar", "44100", "-ac", "1", str(wav)], check=True)
        d = _duration(wav)
        timings.append((t, t + d))
        parts.append(wav)
        t += d + GAP
    total = t - GAP + TAIL

    # join: lead-in silence + line + gap + line ... + tail
    inputs, filters = [], []
    n = 0
    for i, wav in enumerate(parts):
        inputs += ["-i", str(wav)]
        delay_ms = int(timings[i][0] * 1000)
        filters.append(f"[{n}:a]adelay={delay_ms}|{delay_ms}[a{n}]")
        n += 1
    mix = "".join(f"[a{k}]" for k in range(n))
    filters.append(f"{mix}amix=inputs={n}:normalize=0,apad,atrim=0:{total:.2f}[out]")
    final = folder / "voice.wav"
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs,
                        "-filter_complex", ";".join(filters), "-map", "[out]",
                        "-ar", "44100", "-ac", "1", str(final)], capture_output=True, text=True)
    if r.returncode != 0:
        raise KidsError("E201", f"joining audio: {r.stderr[-300:]}")
    log(f"[voice] {len(lines)} lines, {total:.1f}s")
    return final, timings, total
