"""
IDEAL KIDS Tamil – pictures, with automatic backups.
Order: picture library -> Cloudflare FLUX -> Pixabay illustration -> plain colour card.
Every good picture of a common thing (picture_key) is saved to data/library
so it is reused next time and costs nothing.
"""
import base64
import io
import random
import time
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFilter

from common import LIBRARY, env, log, slug, warn

STYLE = (", cute cartoon illustration for small children, bright cheerful colours, "
         "simple clean shapes, soft lighting, plain soft background, centred, "
         "no text, no letters, no words, no watermark, no people")
SIZE = 1024

_state = {"cf_dead": "", "pixabay_dead": ""}
STATS = {"library": 0, "cloudflare": 0, "pixabay": 0, "colour": 0}


def _square(img):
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
        img.resize((768, 768), Image.LANCZOS).save(_library_path(key), "JPEG", quality=88)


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
                          json={"prompt": prompt[:2000], "steps": 4}, timeout=120)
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


def _pixabay(words):
    if _state["pixabay_dead"]:
        raise RuntimeError(_state["pixabay_dead"])
    key = env("PIXABAY_API_KEY", False)
    if not key:
        _state["pixabay_dead"] = "no Pixabay key"
        raise RuntimeError("no Pixabay key")
    r = requests.get("https://pixabay.com/api/", params={
        "key": key, "q": words[:90], "image_type": "illustration", "safesearch": "true",
        "per_page": 10, "order": "popular"}, timeout=30)
    if r.status_code != 200:
        if r.status_code in (400, 401, 403, 429):
            _state["pixabay_dead"] = f"Pixabay HTTP {r.status_code}"
        raise RuntimeError(f"Pixabay HTTP {r.status_code}")
    hits = r.json().get("hits", [])
    if not hits:
        raise RuntimeError(f"Pixabay: nothing for '{words}'")
    hit = random.choice(hits[:5])
    img = requests.get(hit["largeImageURL"], timeout=60)
    img.raise_for_status()
    return Image.open(io.BytesIO(img.content))


def _colour_card(text_hint=""):
    colours = [(255, 214, 102), (120, 200, 255), (255, 170, 200), (170, 230, 160), (200, 180, 255)]
    base = random.choice(colours)
    img = Image.new("RGB", (SIZE, SIZE), base)
    d = ImageDraw.Draw(img)
    for _ in range(14):
        r = random.randint(40, 160)
        x, y = random.randint(0, SIZE), random.randint(0, SIZE)
        c = tuple(min(255, v + 40) for v in base)
        d.ellipse((x - r, y - r, x + r, y + r), fill=c)
    return img.filter(ImageFilter.GaussianBlur(6))


def get_picture(line, out_path):
    """Returns (path, source, error_text)."""
    key = line.get("picture_key", "")
    errors = []

    img = _from_library(key)
    if img is not None:
        STATS["library"] += 1
        img.save(out_path)
        return out_path, "library", ""

    try:
        img = _square(_cloudflare(line["image"] + STYLE))
        _save_library(key, img)
        STATS["cloudflare"] += 1
        img.save(out_path)
        return out_path, "cloudflare", ""
    except Exception as e:
        errors.append(f"Cloudflare: {e}")

    words = key or " ".join(line["image"].split()[:4])
    try:
        img = _square(_pixabay(words))
        STATS["pixabay"] += 1
        img.save(out_path)
        return out_path, "pixabay", "; ".join(errors)
    except Exception as e:
        errors.append(f"Pixabay: {e}")

    STATS["colour"] += 1
    _colour_card().save(out_path)
    return out_path, "colour", "; ".join(errors)


def get_all(lines, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    paths, used, reasons = [], {"pixabay": [], "colour": []}, []
    for i, ln in enumerate(lines):
        p, src, err = get_picture(ln, folder / f"pic{i:02d}.png")
        log(f"[picture] line {i+1}: {src}" + (f"  ({err})" if err else ""))
        paths.append(p)
        if src in used:
            used[src].append(str(i + 1))
            if err and err not in reasons:
                reasons.append(err)
    if used["colour"] or used["pixabay"]:
        code = "E301" if used["colour"] else "W302"
        parts = [f"{k} on lines {','.join(v)}" for k, v in used.items() if v]
        warn(code, "; ".join(parts) + " | why: " + " / ".join(reasons[:2]))
    return paths
