"""
IDEAL KIDS Tamil – builds the 1920x1080 FOOTAGE video (real clips) mostly with FFmpeg.

1. every scene (one clip on screen) is cut from the prepared Pixabay window to the exact length it needs
   (a scene longer than 5.5 s is split into 2+ pieces with different parts of the clips = a cut)
2. all pieces are joined (concat), the mixed sound is added, and ONE subtitle file (.ass) is burned in:
   the BIG Tamil word that pops in (\\t scale animation) and the Tamil caption at the bottom.
   libass shapes the Tamil letters, so it needs the font "Noto Sans Tamil" (installed in the workflow).
Preview for Telegram: reuse make_preview from show_video.py.
"""
import math
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import ROOT, KidsError, log
from show_video import make_preview  # noqa: F401  (re-exported: small 640x360 copy for Telegram)

W, H, FPS = 1920, 1080, 25
FONT = "Noto Sans Tamil"
MAX_PIECE = 5.5          # nothing stays on screen longer than this without a cut
BIG_Y = 190              # centre of the big word (top of the picture)
FONTS_DIR = ROOT / "brand" / "fonts"   # optional: put NotoSansTamil-*.ttf here if the PC has no Tamil font


# ---------- subtitle file ----------
def _ass_time(sec):
    sec = max(0.0, sec)
    cs = int(round(sec * 100))
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, c = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"


def _esc(text):
    return str(text).replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")


def _big_size(text, base):
    """Longer words get a smaller font so they always fit on the screen."""
    if base:
        return base
    k = max(1, len(text))
    return int(max(105, min(200, 1650 / (k * 0.62))))


def make_ass(path, lines, starts, ends):
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,{FONT},66,&H00FFFFFF,&H00FFFFFF,&H99000000,&H99000000,-1,0,0,0,100,100,0,0,3,14,0,2,80,80,46,1
Style: Big,{FONT},190,&H0033D7FF,&H0033D7FF,&H0050222B,&H96000000,-1,0,0,0,100,100,0,0,1,11,6,5,40,40,40,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    for i, ln in enumerate(lines):
        ev.append(f"Dialogue: 1,{_ass_time(starts[i])},{_ass_time(ends[i])},Caption,,0,0,0,,"
                  f"{{\\fad(80,60)}}{_esc(ln['text'])}")
    # the big word: lines that follow each other with the same word and scene share one pop
    i = 0
    while i < len(lines):
        big = lines[i].get("big")
        if not big:
            i += 1
            continue
        j = i
        while (j + 1 < len(lines) and lines[j + 1].get("big") == big
               and lines[j + 1]["scene"] == lines[i]["scene"]):
            j += 1
        size = _big_size(big, lines[i].get("big_size", 0))
        ev.append(f"Dialogue: 2,{_ass_time(starts[i])},{_ass_time(ends[j])},Big,,0,0,0,,"
                  f"{{\\an5\\pos({W // 2},{BIG_Y})\\fs{size}\\fscx30\\fscy30\\alpha&H80&"
                  f"\\t(0,170,\\fscx125\\fscy125\\alpha&H00&)\\t(170,320,\\fscx100\\fscy100)}}{_esc(big)}")
        i = j + 1
    Path(path).write_text(head + "\n".join(ev) + "\n", encoding="utf-8")


# ---------- clip pieces ----------
def _duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                        str(path)], capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def plan_pieces(script, items, starts, ends):
    """[(window file, offset, frames)] for the whole video, frame-exact."""
    by_id = {it["id"]: it for it in items}
    lengths, uses, pieces = {}, {}, []
    scenes = script["scenes"]
    for si, sc in enumerate(scenes):
        it = by_id[sc["item"]]
        wins = it["windows"]
        order = list(wins[:2]) if sc["window"] == "a" else list(wins[:2])[::-1]
        t0 = 0.0 if si == 0 else starts[sc["first"]]
        t1 = starts[scenes[si + 1]["first"]] if si + 1 < len(scenes) else ends[-1]
        f0, f1 = round(t0 * FPS), round(t1 * FPS)
        if f1 <= f0:
            continue
        dur = (f1 - f0) / FPS
        n = max(1, math.ceil(dur / MAX_PIECE))
        for k in range(n):
            a = f0 + round((f1 - f0) * k / n)
            b = f0 + round((f1 - f0) * (k + 1) / n)
            win = order[k % len(order)]
            if win not in lengths:
                lengths[win] = _duration(win)
            c, d = lengths[win], (b - a) / FPS
            u = uses.get(win, 0)
            uses[win] = u + 1
            room = c - d
            off = (u * 1.7) % (room + 0.01) if room > 0.2 else 0.0
            pieces.append((win, round(off, 2), b - a))
    return pieces


def _render_piece(args):
    idx, win, off, frames, out = args
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-ss", f"{off:.2f}", "-i", str(win),
           "-frames:v", str(frames), "-an", "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "19", "-g", str(FPS), "-pix_fmt", "yuv420p", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise KidsError("E411", f"piece {idx}: {r.stderr[-300:]}")
    return out


# ---------- main ----------
def make_footage_video(script, items, audio, spans, total, out_path, work):
    """items: topic items with item['windows']. audio: mixed wav. Returns out_path."""
    work = Path(work)
    seg_dir = work / "pieces"
    seg_dir.mkdir(parents=True, exist_ok=True)
    lines = script["lines"]
    n = len(lines)
    starts = [spans[i][0] if i else 0.0 for i in range(n)]
    ends = [starts[i + 1] if i + 1 < n else total for i in range(n)]
    make_ass(work / "subs.ass", lines, starts, ends)

    plan = plan_pieces(script, items, starts, ends)
    jobs = [(i, w, o, f, seg_dir / f"p{i:03d}.mp4") for i, (w, o, f) in enumerate(plan)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        files = list(pool.map(_render_piece, jobs))
    frames = sum(p[2] for p in plan)
    log(f"[footage] {len(files)} pieces, {frames / FPS:.1f}s of video")

    listing = work / "list.txt"
    listing.write_text("".join(f"file 'pieces/{f.name}'\n" for f in files), encoding="utf-8")
    vf = "ass=subs.ass" + (f":fontsdir={FONTS_DIR.as_posix().replace(':', chr(92) + ':')}" if FONTS_DIR.exists() else "")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "list.txt",
           "-i", str(Path(audio).resolve()), "-vf", vf,
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-maxrate", "5500k", "-bufsize", "11000k",
           "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-b:a", "160k", "-ac", "2",
           "-shortest", "-movflags", "+faststart", str(Path(out_path).resolve())]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=str(work))     # cwd = work: short, safe paths
    if r.returncode != 0 or not Path(out_path).exists():
        raise KidsError("E411", r.stderr[-400:])
    log(f"[video] {out_path} ({total:.1f}s)")
    return out_path
