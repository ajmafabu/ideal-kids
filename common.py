"""
IDEAL KIDS Tamil – shared settings and helpers.
Used by every other file. Nothing here prints secrets.
"""
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

# Windows consoles use a small character set: make printing Tamil/emoji safe everywhere
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
WORK = ROOT / "work"
OUT = ROOT / "out"
LIBRARY = DATA / "library"
GUNDU_DIR = ROOT / "brand" / "gundu"
for _d in (DATA, WORK, OUT, LIBRARY):
    _d.mkdir(parents=True, exist_ok=True)


# ---------- .env (only on your PC; GitHub uses Secrets) ----------
def _load_env():
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"'))


_load_env()


def env(name, required=True):
    v = os.environ.get(name, "").strip()
    if required and not v:
        raise KidsError("E900", f"Missing secret/setting: {name}")
    return v


# ---------- Settings ----------
CHANNEL_NAME = "Ideal Kids Tamil"
CHANNEL_ID = "UCkQQo4LBRH5jSY0jPo23hnA"
IST = timezone(timedelta(hours=5, minutes=30))

# Two Shorts a day (India time). key -> (hour, minute)
SLOTS = {
    "learn": (8, 0),    # letters, numbers, colours, shapes, animals...
    "story": (18, 30),  # moral story or good habit
}

# Owner chose voice 3 in the voice test (12 Dec 2026): Indian male, normal speed
VOICE = os.environ.get("VOICE", "ta-IN-ValluvarNeural")
VOICE_RATE = os.environ.get("VOICE_RATE", "+0%")
VOICE_PITCH = os.environ.get("VOICE_PITCH", "+0Hz")

# One long Gundu Show per episode (India time). Used by `run.py show`.
SHOW_SLOT = {"show": (17, 0), "footage": (17, 0)}

YT_CATEGORY = "27"  # Education
BRAND = {
    "bg_top": (255, 248, 231),
    "bg_bottom": (255, 228, 160),
    "pink": (255, 61, 139),
    "green": (34, 181, 115),
    "yellow": (255, 215, 51),
    "navy": (43, 34, 80),
}


# ---------- Error codes ----------
# E1xx script  E2xx voice  E3xx pictures  E4xx video  E5xx YouTube  E6xx Telegram/approve  E9xx other
ERROR_HELP = {
    "E101": "Gemini: no working model / bad API key",
    "E102": "Gemini: daily or per-minute limit reached (429)",
    "E103": "Script: failed our checks after all tries",
    "E104": "Script: kids-safety review said NO after all tries",
    "E201": "Voice: edge-tts failed for a line",
    "E301": "Pictures: no matching picture for some lines (used plain cards)",
    "W302": "Pictures: some backup (Pixabay) pictures used",
    "W403": "Show: background music not available (voice + sound effects only)",
    "E404": "Show: mixing the sound failed",
    "W405": "Show: video length is outside 8–16 minutes",
    "W410": "Footage: no good Pixabay clip for an item (item skipped)",
    "E410": "Footage: fewer than 6 items have a good clip",
    "E411": "Footage: video render failed (FFmpeg)",
    "W412": "Footage: video length is outside 3.5–6 minutes",
    "E406": "Show: could not make the small Telegram preview (50 MB limit)",
    "E407": "Show: a picture is missing for the video",
    "E401": "Video: FFmpeg failed",
    "E402": "Video: Gundu pictures missing in brand/gundu",
    "E501": "YouTube: upload failed",
    "E502": "YouTube: login token expired or revoked – run get_token.py again",
    "E503": "YouTube: daily API quota used up",
    "E601": "Telegram: could not send message/video",
    "E602": "Approve: could not schedule / publish the video",
    "E900": "Setup: missing secret or setting",
    "E999": "Unknown error",
}


class KidsError(Exception):
    def __init__(self, code, detail=""):
        self.code = code
        self.detail = str(detail)[:600]
        super().__init__(f"{code} {ERROR_HELP.get(code, '')}: {self.detail}")


# warnings collected during one run (sent to Telegram with the video)
WARNINGS = []


def warn(code, detail):
    msg = f"⚠️ {code} {ERROR_HELP.get(code, '')} – {str(detail)[:300]}"
    print(msg, flush=True)
    WARNINGS.append(msg)


def log(*a):
    print(*a, flush=True)


# ---------- JSON files ----------
def read_json(path, default):
    p = Path(path)
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return default
    return default


def write_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def slug(text, maxlen=40):
    s = re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")
    return s[:maxlen] or "x"


# ---------- Gemini (automatic model discovery) ----------
_GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"
_models_cache = []


def gemini_models():
    """Newest 'flash' models first. GEMINI_MODELS secret can force a list."""
    global _models_cache
    if _models_cache:
        return _models_cache
    forced = os.environ.get("GEMINI_MODELS", "").strip()
    if forced:
        _models_cache = [m.strip() for m in forced.split(",") if m.strip()]
        return _models_cache
    key = env("GEMINI_API_KEY")
    try:
        r = requests.get(f"{_GEMINI_BASE}/models", params={"key": key, "pageSize": 200}, timeout=30)
    except Exception as e:
        raise KidsError("E101", f"cannot reach Gemini: {e}")
    if r.status_code != 200:
        raise KidsError("E101", f"model list HTTP {r.status_code}: {r.text[:200]}")
    names = []
    for m in r.json().get("models", []):
        name = m.get("name", "").replace("models/", "")
        methods = m.get("supportedGenerationMethods", [])
        low = name.lower()
        if "generateContent" not in methods or "flash" not in low:
            continue
        if any(bad in low for bad in ("image", "tts", "audio", "live", "embedding", "thinking-exp")):
            continue
        names.append(name)

    def ver(n):
        nums = re.findall(r"\d+(?:\.\d+)?", n)
        v = float(nums[0]) if nums else 0.0
        lite = 1 if "lite" in n else 0          # prefer full flash over lite
        preview = 1 if ("preview" in n or "exp" in n) else 0
        return (-v, lite, preview, n)

    names.sort(key=ver)
    if not names:
        raise KidsError("E101", "no flash models found for this key")
    _models_cache = names[:6]
    log("Gemini models:", ", ".join(_models_cache))
    return _models_cache


def gemini_json(prompt, temperature=0.9):
    """Ask Gemini for JSON. Tries several models; returns parsed JSON."""
    key = env("GEMINI_API_KEY")
    last = ""
    hit_limit = False
    for model in gemini_models():
        for attempt in range(2):
            try:
                r = requests.post(
                    f"{_GEMINI_BASE}/models/{model}:generateContent",
                    params={"key": key},
                    json={
                        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                        "generationConfig": {
                            "temperature": temperature,
                            "responseMimeType": "application/json",
                        },
                    },
                    timeout=120,
                )
            except Exception as e:
                last = f"{model}: {e}"
                time.sleep(3)
                continue
            if r.status_code == 429:
                hit_limit = True
                last = f"{model}: 429 limit"
                time.sleep(20)
                continue
            if r.status_code != 200:
                last = f"{model}: HTTP {r.status_code} {r.text[:150]}"
                break  # try next model
            try:
                text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                text = text.strip()
                if text.startswith("```"):
                    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
                return json.loads(text)
            except Exception as e:
                last = f"{model}: bad JSON ({e})"
                continue
    raise KidsError("E102" if hit_limit else "E101", last)


# ---------- Telegram ----------
def _tg(method, **kw):
    token = env("TELEGRAM_BOT_TOKEN")
    files = kw.pop("files", None)
    try:
        r = requests.post(f"https://api.telegram.org/bot{token}/{method}", data=kw, files=files, timeout=300)
        ok = r.status_code == 200 and r.json().get("ok")
    except Exception as e:
        raise KidsError("E601", f"{method}: {e}")
    if not ok:
        raise KidsError("E601", f"{method}: HTTP {r.status_code} {r.text[:200]}")
    return r.json()["result"]


def tg_text(text):
    try:
        return _tg("sendMessage", chat_id=env("TELEGRAM_CHAT_ID"), text=text[:4000])
    except KidsError as e:
        print("Telegram failed:", e, flush=True)


def tg_video(path, caption, buttons):
    """buttons: list of (label, callback_data) on one row."""
    extra = {}
    if buttons:
        extra["reply_markup"] = json.dumps(
            {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in buttons]]})
    # big uploads sometimes get "connection reset": wait and try again (up to 4 times)
    last = None
    for attempt in range(4):
        try:
            with open(path, "rb") as f:
                return _tg(
                    "sendVideo",
                    chat_id=env("TELEGRAM_CHAT_ID"),
                    caption=caption[:1000],
                    supports_streaming="true",
                    files={"video": f},
                    **extra,
                )
        except KidsError as e:
            last = e
            if "HTTP 4" in e.detail and "HTTP 429" not in e.detail:
                raise            # a real refusal (bad file, bad chat): retrying won't help
            print(f"Telegram upload try {attempt + 1} failed: {e.detail[:120]}", flush=True)
            time.sleep(8 * (attempt + 1))
    raise last


def tg_error(err, where=""):
    run_url = ""
    if os.environ.get("GITHUB_RUN_ID"):
        run_url = (f"\n🔗 https://github.com/{os.environ.get('GITHUB_REPOSITORY')}"
                   f"/actions/runs/{os.environ['GITHUB_RUN_ID']}")
    if isinstance(err, KidsError):
        msg = f"❌ {err.code} – {ERROR_HELP.get(err.code, '')}\n{where}\n{err.detail}"
    else:
        msg = f"❌ E999 – Unknown error\n{where}\n{type(err).__name__}: {str(err)[:500]}"
    tg_text("🐻 IDEAL KIDS\n" + msg + run_url)


# ---------- YouTube ----------
YT_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]


def youtube():
    from google.auth.exceptions import RefreshError
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    raw = os.environ.get("YT_TOKEN_JSON", "").strip()
    if raw:
        info = json.loads(raw)
    elif (ROOT / "token.json").exists():
        info = json.loads((ROOT / "token.json").read_text(encoding="utf-8"))
    else:
        raise KidsError("E900", "No YT_TOKEN_JSON secret and no token.json")
    creds = Credentials.from_authorized_user_info(info, YT_SCOPES)
    try:
        if not creds.valid:
            creds.refresh(Request())
    except RefreshError as e:
        raise KidsError("E502", str(e))
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


# ---------- time helpers ----------
def slot_time_utc(day_ist, key):
    h, m = SLOTS[key] if key in SLOTS else SHOW_SLOT[key]
    local = datetime(day_ist.year, day_ist.month, day_ist.day, h, m, tzinfo=IST)
    return local.astimezone(timezone.utc)
