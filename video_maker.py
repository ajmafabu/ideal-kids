"""
IDEAL KIDS Tamil – builds the 1080x1920 Short.

Picture layer (Python/Pillow): background, picture card with slow zoom,
Gundu the bear (bobbing, mouth moves while the voice talks), big-letter bubble.
Text layer (FFmpeg + libass): Tamil title, Tamil captions, big letter/number.
libass shapes Tamil letters correctly, so Tamil text always looks right.
"""
import math
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from common import BRAND, CHANNEL_NAME, GUNDU_DIR, KidsError, log

W, H, FPS = 1080, 1920, 25
CARD_X, CARD_Y, CARD = 110, 250, 860       # outer card square
BORDER = 18
INNER = CARD - 2 * BORDER
GUNDU_H = 500
GUNDU_X, GUNDU_Y = 10, 1235
BIG_C = (735, 1470)                        # centre of the big-letter bubble
BIG_R = 150
FONT = "Noto Sans Tamil"
FADE = 0.3


# ---------- static layers (made once) ----------
def _background():
    top, bot = BRAND["bg_top"], BRAND["bg_bottom"]
    bg = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(bg)
    for y in range(H):
        t = y / (H - 1)
        d.line([(0, y), (W, y)], fill=tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)))
    # soft bubbles
    over = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(over)
    for x, y, r, c in [(90, 1500, 120, BRAND["pink"]), (1000, 1250, 160, BRAND["green"]),
                       (980, 120, 90, BRAND["yellow"]), (60, 220, 60, BRAND["green"]),
                       (560, 1820, 140, BRAND["yellow"])]:
        od.ellipse((x - r, y - r, x + r, y + r), fill=c + (45,))
    bg = Image.alpha_composite(bg.convert("RGBA"), over.filter(ImageFilter.GaussianBlur(8)))
    # small brand line at the top
    try:
        f = ImageFont.truetype("DejaVuSans-Bold.ttf", 34)
    except Exception:
        f = ImageFont.load_default()
    d = ImageDraw.Draw(bg)
    logo = GUNDU_DIR / "gundu_wave_smile.png"
    if logo.exists():
        g = Image.open(logo).convert("RGBA")
        g = g.resize((int(g.width * 80 / g.height), 80), Image.LANCZOS)
        bg.alpha_composite(g, (W // 2 - 190, 24))
    d.text((W // 2 - 100, 46), CHANNEL_NAME.upper(), font=f, fill=BRAND["navy"])
    # card shadow + white frame
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((CARD_X + 6, CARD_Y + 14, CARD_X + CARD + 6, CARD_Y + CARD + 14),
                                         60, fill=(60, 40, 20, 90))
    bg = Image.alpha_composite(bg, sh.filter(ImageFilter.GaussianBlur(14)))
    ImageDraw.Draw(bg).rounded_rectangle((CARD_X, CARD_Y, CARD_X + CARD, CARD_Y + CARD), 60, fill=(255, 255, 255, 255))
    return bg.convert("RGB")


def _round_mask(size, radius):
    m = Image.new("L", (size, size), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, size - 1, size - 1), radius, fill=255)
    return m


def _bubble():
    s = BIG_R * 2 + 20
    b = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(b)
    d.ellipse((10, 14, s - 6, s - 2), fill=(60, 40, 20, 80))
    d.ellipse((6, 6, s - 10, s - 10), fill=BRAND["yellow"] + (255,), outline=BRAND["pink"] + (255,), width=10)
    return b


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
            poses[(pose, mouth)] = g
    return poses


# ---------- ASS (text) ----------
def _ass_time(t):
    t = max(0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _ass_escape(s):
    return str(s).replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")


def _make_ass(path, title, lines, spans, total):
    # colours are &HAABBGGRR
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Title,{FONT},62,&H00FFFFFF,&H00FFFFFF,&H008B3DFF,&H00000000,1,0,0,0,100,100,0,0,1,7,0,8,60,60,120,1
Style: Caption,{FONT},58,&H00FFFFFF,&H00FFFFFF,&H00502250,&H00000000,1,0,0,0,100,100,0,0,1,6,0,8,70,70,{CARD_Y + CARD + 26},1
Style: Big,{FONT},150,&H008B3DFF,&H00FFFFFF,&H00FFFFFF,&H00000000,1,0,0,0,100,100,0,0,1,6,0,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = [f"Dialogue: 2,{_ass_time(0)},{_ass_time(total)},Title,,0,0,0,,{{\\fad(300,0)}}{_ass_escape(title)}"]
    for i, ln in enumerate(lines):
        start = spans[i][0]
        end = spans[i + 1][0] if i + 1 < len(lines) else total
        ev.append(f"Dialogue: 1,{_ass_time(start)},{_ass_time(end)},Caption,,0,0,0,,"
                  f"{{\\fad(150,100)}}{_ass_escape(ln['text'])}")
        if ln.get("big"):
            n = len(ln["big"])
            size = 150 if n <= 2 else 110 if n <= 4 else 80
            ev.append(f"Dialogue: 3,{_ass_time(start)},{_ass_time(end)},Big,,0,0,0,,"
                      f"{{\\pos({BIG_C[0]},{BIG_C[1] + 8})\\fs{size}\\fscx40\\fscy40\\t(0,250,\\fscx100\\fscy100)}}"
                      f"{_ass_escape(ln['big'])}")
    Path(path).write_text(head + "\n".join(ev) + "\n", encoding="utf-8")


# ---------- main ----------
def make_video(script, picture_paths, voice_wav, spans, total, out_path, work):
    work = Path(work)
    lines = script["lines"]
    ass = work / "subs.ass"
    _make_ass(ass, script["title_ta"], lines, spans, total)

    bg = _background()
    mask = _round_mask(INNER, 44)
    bubble = _bubble()
    gundu = _load_gundu()
    pics = [Image.open(p).convert("RGB").resize((1024, 1024)) for p in picture_paths]

    # line index for any time t (gaps belong to the line before)
    starts = [s for s, _ in spans]

    def line_at(t):
        idx = 0
        for i, s in enumerate(starts):
            if t >= s:
                idx = i
        return idx

    def card_img(i, t):
        start = starts[i]
        end = starts[i + 1] if i + 1 < len(starts) else total
        p = min(1.0, max(0.0, (t - start) / max(0.1, end - start)))
        z = 1.0 + 0.10 * p                     # slow zoom in
        c = int(1024 / z)
        ox = (1024 - c) // 2 + int((i % 2 * 2 - 1) * 12 * p)  # tiny pan left/right
        oy = (1024 - c) // 2
        return pics[i].crop((ox, oy, ox + c, oy + c)).resize((INNER, INNER), Image.BILINEAR)

    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-i", str(voice_wav),
           "-vf", f"ass={ass.as_posix()}",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(out_path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    n_frames = int(total * FPS) + 1
    try:
        for f in range(n_frames):
            t = f / FPS
            i = line_at(t)
            frame = bg.copy()
            card = card_img(i, t)
            if i > 0 and t - starts[i] < FADE:
                prev = card_img(i - 1, t)
                card = Image.blend(prev, card, (t - starts[i]) / FADE)
            frame.paste(card, (CARD_X + BORDER, CARD_Y + BORDER), mask)

            if lines[i].get("big"):
                frame.paste(bubble, (BIG_C[0] - BIG_R - 10, BIG_C[1] - BIG_R - 10), bubble)

            talking = spans[i][0] <= t <= spans[i][1]
            mouth = "talk" if talking and int(t * 7) % 2 == 0 else "smile"
            g = gundu[(lines[i].get("pose", "point"), mouth)]
            bob = int(8 * math.sin(t * 2 * math.pi * 1.1))
            frame.paste(g, (GUNDU_X, GUNDU_Y + bob), g)
            proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        err = proc.stderr.read().decode("utf-8", "ignore")
        if proc.wait() != 0:
            raise KidsError("E401", err[-400:])
    except BrokenPipeError:
        err = proc.stderr.read().decode("utf-8", "ignore")
        raise KidsError("E401", f"ffmpeg stopped: {err[-400:]}")
    log(f"[video] {out_path} ({total:.1f}s, {n_frames} frames)")
    return out_path
