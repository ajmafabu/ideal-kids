"""
IDEAL KIDS Tamil – builds the 1920x1080 long "Gundu Show" video.

Picture layer (OpenCV/numpy, fast): coloured background for each part of the show,
picture card that POPS in when the picture changes and then zooms slowly,
Gundu the bear on the left (bobbing, mouth moves while he talks).
Text layer (FFmpeg + libass): part name (top-left), Tamil caption (bottom),
the Tamil word in a pink box on the picture. libass shapes Tamil letters correctly.
Also makes a small preview copy for Telegram (Telegram accepts files up to 50 MB only).
"""
import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from common import BRAND, CHANNEL_NAME, GUNDU_DIR, KidsError, log
from show_writer import SEG_NAMES

W, H, FPS = 1920, 1080, 25
CARD, CARD_X, CARD_Y, BORDER = 760, 1030, 95, 16
INNER = CARD - 2 * BORDER
CARD_CX, CARD_CY = CARD_X + CARD // 2, CARD_Y + CARD // 2
GUNDU_H, GUNDU_X, GUNDU_Y = 740, 150, 110
FONT = "Noto Sans Tamil"
POP_SECONDS = 0.35

BG_COLOURS = {
    "cream": ((255, 248, 231), (255, 228, 160)),
    "sky": ((205, 235, 255), (200, 245, 225)),
    "lilac": ((240, 228, 255), (255, 215, 235)),
    "dusk": ((70, 60, 150), (150, 120, 220)),
}
SEG_BG = {"intro": "cream", "learn": "cream", "song": "lilac", "story": "sky", "quiz": "lilac", "bye": "dusk"}


# ---------- static pictures (made once) ----------
def _background(name):
    top, bot = BG_COLOURS[name]
    t = np.linspace(0, 1, H, dtype=np.float32)[:, None]
    col = np.array(top, np.float32)[None, :] + (np.array(bot, np.float32) - np.array(top, np.float32))[None, :] * t
    arr = np.repeat(col[:, None, :], W, axis=1).astype(np.uint8)
    bg = Image.fromarray(arr).convert("RGBA")

    over = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(over)
    for x, y, r, c in [(90, 950, 150, BRAND["pink"]), (930, 1010, 120, BRAND["green"]),
                       (1870, 980, 140, BRAND["yellow"]), (60, 60, 90, BRAND["green"]),
                       (950, 40, 70, BRAND["yellow"])]:
        od.ellipse((x - r, y - r, x + r, y + r), fill=c + (45,))
    bg = Image.alpha_composite(bg, over.filter(ImageFilter.GaussianBlur(8)))

    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((CARD_X + 6, CARD_Y + 14, CARD_X + CARD + 6, CARD_Y + CARD + 14),
                                         60, fill=(40, 30, 70, 100))
    bg = Image.alpha_composite(bg, sh.filter(ImageFilter.GaussianBlur(14)))
    d = ImageDraw.Draw(bg)
    d.rounded_rectangle((CARD_X, CARD_Y, CARD_X + CARD, CARD_Y + CARD), 60, fill=(255, 255, 255, 255))
    try:
        f = ImageFont.truetype("DejaVuSans-Bold.ttf", 30)
    except Exception:
        f = ImageFont.load_default()
    ink = (255, 255, 255) if name == "dusk" else BRAND["navy"]
    d.text((W - 40, 30), CHANNEL_NAME.upper(), font=f, fill=ink, anchor="ra")
    return np.ascontiguousarray(np.asarray(bg.convert("RGB")))


_mask_cache = {}


def _card_alpha(size):
    """Rounded-corner mask for a picture of size x size, as uint16 (0..256), shape (size,size,1)."""
    if size not in _mask_cache:
        big = Image.new("L", (size * 3, size * 3), 0)
        ImageDraw.Draw(big).rounded_rectangle((0, 0, size * 3 - 1, size * 3 - 1), int(size * 0.18), fill=255)
        m = np.asarray(big.resize((size, size), Image.LANCZOS), dtype=np.uint16)
        _mask_cache[size] = ((m * 256 + 127) // 255)[:, :, None]
    return _mask_cache[size]


def _load_gundu():
    poses = {}
    for pose in ("wave", "happy", "point", "think"):
        for mouth in ("smile", "talk"):
            p = GUNDU_DIR / f"gundu_{pose}_{mouth}.png"
            if not p.exists():
                p = GUNDU_DIR / f"gundu_{pose}_smile.png"
            if not p.exists():
                raise KidsError("E402", f"missing {p.name}")
            g = Image.open(p).convert("RGBA")
            g = g.resize((int(g.width * GUNDU_H / g.height), GUNDU_H), Image.LANCZOS)
            a = np.asarray(g, dtype=np.uint16)
            poses[(pose, mouth)] = (np.ascontiguousarray(a[:, :, :3]),
                                    np.ascontiguousarray(((a[:, :, 3] * 256 + 127) // 255)[:, :, None]))
    return poses


def _blend(frame, x, y, rgb16, a16):
    """Put a see-through picture on the frame (integer maths, fast)."""
    h, w = a16.shape[:2]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    sub_rgb = rgb16[y0 - y:y1 - y, x0 - x:x1 - x]
    sub_a = a16[y0 - y:y1 - y, x0 - x:x1 - x]
    roi = frame[y0:y1, x0:x1]
    frame[y0:y1, x0:x1] = ((roi.astype(np.uint16) * (256 - sub_a) + sub_rgb * sub_a) >> 8).astype(np.uint8)


# ---------- text (ASS) ----------
def _ass_time(t):
    t = max(0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _esc(s):
    return str(s).replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")


def _make_ass(path, lines, spans, total):
    # colours are &HAABBGGRR
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Label,{FONT},50,&H00FFFFFF,&H00FFFFFF,&H008B3DFF,&H00000000,1,0,0,0,100,100,0,0,3,14,0,7,50,50,28,1
Style: Caption,{FONT},66,&H00FFFFFF,&H00FFFFFF,&H00502250,&H00000000,1,0,0,0,100,100,0,0,1,6,0,2,90,90,48,1
Style: Big,{FONT},120,&H00FFFFFF,&H00FFFFFF,&H008B3DFF,&H00000000,1,0,0,0,100,100,0,0,3,18,0,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    n = len(lines)
    ends = [spans[i + 1][0] if i + 1 < n else total for i in range(n)]
    # part name, shown for the whole part
    i = 0
    while i < n:
        j = i
        while j + 1 < n and lines[j + 1]["seg"] == lines[i]["seg"]:
            j += 1
        ev.append(f"Dialogue: 2,{_ass_time(spans[i][0] if i else 0)},{_ass_time(ends[j])},Label,,0,0,0,,"
                  f"{{\\fad(250,0)}} {_esc(SEG_NAMES[lines[i]['seg']][0])} ")
        i = j + 1
    for i, ln in enumerate(lines):
        start, end = (spans[i][0] if i else 0), ends[i]
        ev.append(f"Dialogue: 1,{_ass_time(start)},{_ass_time(end)},Caption,,0,0,0,,"
                  f"{{\\fad(120,100)}}{_esc(ln['text'])}")
        if ln.get("big"):
            k = max(1, len(ln["big"]))
            size = min(130, int(1250 / k))
            ev.append(f"Dialogue: 3,{_ass_time(start)},{_ass_time(end)},Big,,0,0,0,,"
                      f"{{\\pos({CARD_CX},{CARD_Y + CARD - 105})\\fs{size}\\fscx40\\fscy40"
                      f"\\t(0,250,\\fscx100\\fscy100)}} {_esc(ln['big'])} ")
    Path(path).write_text(head + "\n".join(ev) + "\n", encoding="utf-8")


# ---------- main ----------
def _ease_out_back(x):
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def make_show_video(script, pic_paths, audio_wav, spans, total, out_path, work):
    """pic_paths: {pic_id: image file}. Returns out_path."""
    work = Path(work)
    lines = script["lines"]
    n = len(lines)
    ass = work / "subs.ass"
    _make_ass(ass, lines, spans, total)

    bgs = {name: _background(name) for name in BG_COLOURS}
    gundu = _load_gundu()
    ids = list(dict.fromkeys(ln["pic_id"] for ln in lines))
    missing = [i for i in ids if i not in pic_paths]
    if missing:
        raise KidsError("E407", f"no picture for: {', '.join(missing[:5])}")
    pics = {}
    for pid in ids:
        im = cv2.imread(str(pic_paths[pid]), cv2.IMREAD_COLOR)
        if im is None:
            raise KidsError("E407", f"cannot read picture {pic_paths[pid]}")
        im = cv2.cvtColor(im, cv2.COLOR_BGR2RGB)
        pics[pid] = cv2.resize(im, (1024, 1024), interpolation=cv2.INTER_AREA)

    starts = [spans[i][0] if i else 0.0 for i in range(n)]
    ends = [starts[i + 1] if i + 1 < n else total for i in range(n)]
    # a scene = lines in a row that share one picture
    scene_of, scenes = [], []
    for i, ln in enumerate(lines):
        if scenes and scenes[-1]["pic"] == ln["pic_id"]:
            scenes[-1]["end"] = ends[i]
        else:
            scenes.append({"pic": ln["pic_id"], "start": starts[i], "end": ends[i]})
        scene_of.append(len(scenes) - 1)

    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-i", str(audio_wav),
           "-vf", f"ass={ass.as_posix()}",
           "-c:v", "libx264", "-preset", "veryfast", "-tune", "animation", "-crf", "24",
           "-maxrate", "3500k", "-bufsize", "7000k", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "160k", "-ac", "2", "-shortest", "-movflags", "+faststart", str(out_path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    n_frames = int(total * FPS) + 1
    li = 0
    try:
        for f in range(n_frames):
            t = f / FPS
            while li + 1 < n and t >= starts[li + 1]:
                li += 1
            ln = lines[li]
            frame = bgs[SEG_BG.get(ln["seg"], "cream")].copy()

            # ---- picture: pops in at the start of a scene, then zooms slowly ----
            sc = scenes[scene_of[li]]
            since = t - sc["start"]
            life = max(0.5, sc["end"] - sc["start"])
            s = 1.0 if since >= POP_SECONDS else 0.55 + 0.45 * _ease_out_back(max(0.0, since) / POP_SECONDS)
            size = max(40, int(INNER * min(s, 1.045)))
            z = 1.0 + 0.06 * min(1.0, since / life)
            c = int(1024 / z)
            o = (1024 - c) // 2
            shift = int((scene_of[li] % 2 * 2 - 1) * 10 * min(1.0, since / life))
            ox = min(max(0, o + shift), 1024 - c)
            img = cv2.resize(pics[sc["pic"]][o:o + c, ox:ox + c], (size, size), interpolation=cv2.INTER_AREA)
            _blend(frame, CARD_CX - size // 2, CARD_CY - size // 2, img.astype(np.uint16), _card_alpha(size))

            # ---- Gundu ----
            talking = spans[li][0] <= t <= spans[li][1]
            mouth = "talk" if talking and int(t * 7) % 2 == 0 else "smile"
            rgb16, a16 = gundu[(ln.get("pose", "point"), mouth)]
            bob = int((8 if talking else 14) * np.sin(t * 2 * np.pi * (1.1 if talking else 0.7)))
            _blend(frame, GUNDU_X, GUNDU_Y + bob, rgb16, a16)

            proc.stdin.write(memoryview(frame))
        proc.stdin.close()
        err = proc.stderr.read().decode("utf-8", "ignore")
        if proc.wait() != 0:
            raise KidsError("E401", err[-400:])
    except BrokenPipeError:
        err = proc.stderr.read().decode("utf-8", "ignore")
        raise KidsError("E401", f"ffmpeg stopped: {err[-400:]}")
    log(f"[video] {out_path} ({total:.1f}s, {n_frames} frames)")
    return out_path


def make_preview(full_path, out_path, total):
    """Small copy for Telegram (limit 50 MB). Not for YouTube."""
    target = 20e6      # small file = upload to Telegram is fast and does not get cut
    vb = int(target * 8 / max(total, 1) / 1000 - 48)         # video kbit/s
    vb = max(100, min(vb, 700))
    for attempt in range(3):
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(full_path),
               "-vf", "scale=640:360", "-r", "15", "-c:v", "libx264", "-preset", "veryfast",
               "-b:v", f"{vb}k", "-maxrate", f"{int(vb * 1.4)}k", "-bufsize", f"{vb * 3}k",
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "48k", "-ac", "1",
               "-movflags", "+faststart", str(out_path)]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            raise KidsError("E406", r.stderr[-300:])
        size = Path(out_path).stat().st_size
        log(f"[preview] {size / 1e6:.1f} MB at {vb} kbit/s")
        if size < 30e6:
            return out_path
        vb = int(vb * 0.7)
    raise KidsError("E406", f"preview still bigger than 30 MB ({size / 1e6:.0f} MB)")
