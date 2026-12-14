"""
IDEAL KIDS Tamil – pictures, with automatic backups.

Greeting / question / goodbye lines (pose wave, think, happy) get fixed cheerful
cards made here – no API needed, never wrong.
Teaching lines: picture library -> Cloudflare FLUX -> Pixabay (only if its tags
really match the thing) -> plain theme card.
"No picture is better than a wrong picture" for children who are learning.
"""
import base64
import io
import math
import random
import time
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFilter

from common import LIBRARY, env, log, slug, warn

STYLE = (", flat vector cartoon illustration for small children, bold clean outlines, "
         "bright cheerful colours, simple shapes, sharp details, one main subject in the centre, "
         "plain light background, no text, no letters, no words, no watermark, no people")
SIZE = 1024
CARD_POSES = {"wave": "hello", "think": "think", "happy": "bye"}

_state = {"cf_dead": "", "pixabay_dead": ""}
STATS = {"library": 0, "cloudflare": 0, "pixabay": 0, "card": 0}


# ---------- helpers ----------
def _square(img):
    """Square 1024 RGB. See-through parts become white (fixes striped pictures)."""
    if img.mode in ("RGBA", "LA", "P", "PA"):
        img = img.convert("RGBA")
        white = Image.new("RGBA", img.size, (255, 255, 255, 255))
        img = Image.alpha_composite(white, img)
    img = img.convert("RGB")
    w, h = img.size
    s = min(w, h)
    img = img.crop(((w - s) // 2, (h - s) // 2, (w - s) // 2 + s, (h - s) // 2 + s))
    return img.resize((SIZE, SIZE), Image.LANCZOS)


def _library_path(key):
    return LIBRARY / f"{slug(key)}.jpg"


def _from_library(key):
    if not key:
        return None
    p = _library_path(key)
    if p.exists():
        try:
            return _square(Image.open(p))
        except Exception:
            return None
    return None


def _save_library(key, img):
    if key:
        img.resize((768, 768), Image.LANCZOS).save(_library_path(key), "JPEG", quality=90)


# ---------- fixed cards (no API) ----------
def theme_card(kind):
    img = Image.new("RGB", (SIZE, SIZE))
    d = ImageDraw.Draw(img)
    tops = {"hello": ((120, 200, 255), (200, 240, 255)),
            "think": ((255, 214, 102), (255, 240, 190)),
            "bye": ((60, 50, 140), (140, 110, 220)),
            "plain": ((170, 230, 160), (230, 250, 220))}
    a, b = tops.get(kind, tops["plain"])
    for y in range(SIZE):
        t = y / SIZE
        d.line([(0, y), (SIZE, y)], fill=tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3)))
    rnd = random.Random(kind)

    def cloud(cx, cy, s):
        for dx, dy, r in [(-60, 10, 55), (0, -20, 70), (60, 10, 55), (0, 25, 60)]:
            d.ellipse((cx + dx * s - r * s, cy + dy * s - r * s, cx + dx * s + r * s, cy + dy * s + r * s),
                      fill=(255, 255, 255))

    def star(cx, cy, r, col):
        pts = []
        for k in range(10):
            ang = -math.pi / 2 + k * math.pi / 5
            rr = r if k % 2 == 0 else r * 0.45
            pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
        d.polygon(pts, fill=col)

    if kind == "hello":
        d.ellipse((700, 90, 920, 310), fill=(255, 215, 51))
        for k in range(12):
            ang = k * math.pi / 6
            d.line([(810 + 140 * math.cos(ang), 200 + 140 * math.sin(ang)),
                    (810 + 185 * math.cos(ang), 200 + 185 * math.sin(ang))], fill=(255, 215, 51), width=14)
        cols = [(255, 80, 80), (255, 160, 60), (255, 220, 60), (90, 200, 90), (70, 150, 255), (160, 100, 230)]
        for i, c in enumerate(cols):
            r = 520 - i * 38
            d.arc((512 - r, 900 - r, 512 + r, 900 + r), 180, 360, fill=c, width=38)
        cloud(220, 260, 1.2)
        cloud(500, 520, 0.9)
        d.rectangle((0, 900, SIZE, SIZE), fill=(120, 210, 110))
    elif kind == "think":
        from PIL import ImageFont
        cols = [(255, 61, 139), (34, 181, 115), (70, 150, 255), (255, 140, 40), (160, 100, 230)]
        spots = [(140, 160, 170, -12), (820, 170, 150, 10), (180, 760, 150, 8), (800, 740, 180, -8),
                 (480, 120, 110, 0), (500, 880, 100, 6)]
        for i, (x, y, size, rot) in enumerate(spots):
            try:
                f = ImageFont.truetype("DejaVuSans-Bold.ttf", size)
            except Exception:
                f = ImageFont.load_default()
            layer = Image.new("RGBA", (size * 2, size * 2), (0, 0, 0, 0))
            ImageDraw.Draw(layer).text((size * 0.55, size * 0.3), "?", font=f, fill=cols[i % len(cols)] + (255,))
            layer = layer.rotate(rot, resample=Image.BICUBIC)
            img.paste(layer, (int(x - size), int(y - size)), layer)
        d = ImageDraw.Draw(img)
        d.ellipse((362, 362, 662, 662), fill=(255, 255, 255))
        try:
            big = ImageFont.truetype("DejaVuSans-Bold.ttf", 230)
        except Exception:
            big = ImageFont.load_default()
        d.text((512, 512), "?", font=big, fill=(255, 61, 139), anchor="mm")
    elif kind == "bye":
        from PIL import ImageChops
        moon = Image.new("L", (SIZE, SIZE), 0)
        ImageDraw.Draw(moon).ellipse((620, 120, 860, 360), fill=255)
        bite = Image.new("L", (SIZE, SIZE), 0)
        ImageDraw.Draw(bite).ellipse((690, 100, 920, 330), fill=255)
        img.paste(Image.new("RGB", (SIZE, SIZE), (255, 240, 170)), (0, 0), ImageChops.subtract(moon, bite))
        d = ImageDraw.Draw(img)
        for _ in range(26):
            star(rnd.randint(40, 980), rnd.randint(40, 980), rnd.randint(10, 34), (255, 230, 120))
        cloud(300, 800, 1.3)
    else:
        for _ in range(14):
            r = rnd.randint(40, 140)
            x, y = rnd.randint(0, SIZE), rnd.randint(0, SIZE)
            d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255))
        img = img.filter(ImageFilter.GaussianBlur(3))
    return img


# ---------- sources ----------
def _cloudflare(prompt):
    if _state["cf_dead"]:
        raise RuntimeError(_state["cf_dead"])
    acc, tok = env("CF_ACCOUNT_ID", False), env("CF_AI_TOKEN", False)
    if not acc or not tok:
        _state["cf_dead"] = "no CF secrets"
        raise RuntimeError("no CF secrets")
    url = f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/@cf/black-forest-labs/flux-1-schnell"
    last = ""
    for attempt in range(2):
        r = requests.post(url, headers={"Authorization": f"Bearer {tok}"},
                          json={"prompt": prompt[:2000], "steps": 6}, timeout=120)
        if r.status_code == 200:
            img_b64 = r.json().get("result", {}).get("image")
            if img_b64:
                return Image.open(io.BytesIO(base64.b64decode(img_b64)))
            last = "no image in reply"
        else:
            last = f"HTTP {r.status_code} {r.text[:150]}"
            low = r.text.lower()
            if r.status_code == 429 or "allocation" in low or "limit" in low:
                _state["cf_dead"] = "Cloudflare daily free limit reached"
                raise RuntimeError(_state["cf_dead"])
            if r.status_code in (401, 403):
                _state["cf_dead"] = f"Cloudflare token problem ({r.status_code})"
                raise RuntimeError(_state["cf_dead"])
        time.sleep(4)
    raise RuntimeError(last)


def _pixabay(key):
    """Only returns a picture whose tags contain the main word of key."""
    if _state["pixabay_dead"]:
        raise RuntimeError(_state["pixabay_dead"])
    api = env("PIXABAY_API_KEY", False)
    if not api:
        _state["pixabay_dead"] = "no Pixabay key"
        raise RuntimeError("no Pixabay key")
    words = [w for w in key.lower().split() if len(w) > 2]
    if not words:
        raise RuntimeError("no search word")
    main = words[-1]  # 'red apple' -> 'apple'
    for query in (f"{key} cartoon", key):
        r = requests.get("https://pixabay.com/api/", params={
            "key": api, "q": query[:90], "image_type": "vector", "safesearch": "true",
            "per_page": 20}, timeout=30)
        if r.status_code != 200:
            if r.status_code in (400, 401, 403, 429):
                _state["pixabay_dead"] = f"Pixabay HTTP {r.status_code}"
            raise RuntimeError(f"Pixabay HTTP {r.status_code}")
        for hit in r.json().get("hits", []):
            tags = [t.strip().lower() for t in hit.get("tags", "").split(",")]
            if any(main == t or main in t.split() for t in tags[:4]):
                img = requests.get(hit["largeImageURL"], timeout=60)
                img.raise_for_status()
                return Image.open(io.BytesIO(img.content))
    raise RuntimeError(f"Pixabay: no picture really showing '{main}'")


# ---------- main ----------
def get_picture(line, out_path, use_library=True):
    """Returns (path, source, error_text)."""
    key = line.get("picture_key", "")
    pose = line.get("pose", "point")

    # fixed cheerful card: asked for by the line ("card"), or greeting/question/goodbye poses
    card = line.get("card") or (CARD_POSES.get(pose) if not key else None)
    if card:
        STATS["card"] += 1
        theme_card(card).save(out_path)
        return out_path, "card", ""

    errors = []
    if use_library:
        img = _from_library(key)
        if img is not None:
            STATS["library"] += 1
            img.save(out_path)
            return out_path, "library", ""

    try:
        img = _square(_cloudflare(line["image"] + STYLE))
        if use_library:
            _save_library(key, img)
        STATS["cloudflare"] += 1
        img.save(out_path)
        return out_path, "cloudflare", ""
    except Exception as e:
        errors.append(f"Cloudflare: {e}")

    if key:
        try:
            img = _square(_pixabay(key))
            STATS["pixabay"] += 1
            img.save(out_path)
            return out_path, "pixabay", "; ".join(errors)
        except Exception as e:
            errors.append(f"Pixabay: {e}")

    STATS["card"] += 1
    theme_card("plain").save(out_path)
    return out_path, "plain card", "; ".join(errors)


def get_all(lines, folder, use_library=True):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    paths, used, reasons = [], {"pixabay": [], "plain card": []}, []
    for i, ln in enumerate(lines):
        p, src, err = get_picture(ln, folder / f"pic{i:02d}.png", use_library)
        log(f"[picture] line {i+1}: {src}" + (f"  ({err})" if err else ""))
        paths.append(p)
        if src in used:
            used[src].append(str(i + 1))
            if err and err not in reasons:
                reasons.append(err)
    if used["plain card"] or used["pixabay"]:
        code = "E301" if used["plain card"] else "W302"
        parts = [f"{k} on lines {','.join(v)}" for k, v in used.items() if v]
        warn(code, "; ".join(parts) + " | why: " + " / ".join(reasons[:2]))
    return paths


def get_scenes(lines, folder):
    """For the long show: one picture per pic_id (many lines share one picture).
    Returns {pic_id: path}. Lines with "lib": True use / fill the picture library."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    paths, used, reasons = {}, {"pixabay": [], "plain card": []}, []
    for ln in lines:
        pid = ln["pic_id"]
        if pid in paths:
            continue
        safe = slug(pid.replace(":", "-"), 50)
        p, src, err = get_picture(ln, folder / f"pic_{safe}.png", bool(ln.get("lib")))
        log(f"[picture] {pid}: {src}" + (f"  ({err})" if err else ""))
        paths[pid] = p
        if src in used:
            used[src].append(pid)
            if err and err not in reasons:
                reasons.append(err)
    if used["plain card"] or used["pixabay"]:
        code = "E301" if used["plain card"] else "W302"
        parts = [f"{k}: {', '.join(v[:6])}" for k, v in used.items() if v]
        warn(code, "; ".join(parts) + " | why: " + " / ".join(reasons[:2]))
    return paths
