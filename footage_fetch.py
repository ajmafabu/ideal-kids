"""
IDEAL KIDS Tamil – gets real moving clips from the Pixabay Videos API (free, no attribution needed).

For each item of the episode:
  1. search Pixabay (safesearch on, 20 results per search)
  2. accept a clip ONLY if the main English word is in its first 4 tags, it is 5–40 s long,
     it is landscape, and no tag is crash / accident / fire / police / war / gun / blood / scary
     (the word "fire" is allowed only for the fire engine)
  3. download the 1080p ("large") file, else "medium"
  4. cut a 4–6 s window a little after the start (and a second window if the clip is long),
     remove the sound, crop/scale to 1920x1080 at 25 fps
No good clip -> the item is skipped with warning W410.  Fewer than 6 items left -> error E410.
Pixabay allows about 100 requests a minute, so we sleep a little and retry on 429.
"""
import re
import subprocess
import time
from pathlib import Path

import requests

from common import KidsError, env, log, warn

API = "https://pixabay.com/api/videos/"
W, H, FPS = 1920, 1080, 25
MIN_ITEMS = 6
MIN_SECONDS, MAX_SECONDS = 5, 40
WINDOW = 5.5                  # seconds per prepared window (4–6 s)
START_AT = 0.8                # "a little after 0": skips fade-ins / first frames
BAD_TAGS = {"crash", "accident", "fire", "police", "war", "gun", "blood", "scary"}
SLEEP = 0.8                   # between requests: stays under ~100 requests a minute
UA = {"User-Agent": "ideal-kids-footage/1.0"}


def _get(url, **kw):
    """requests.get with small retries; waits when Pixabay says 429 (too many requests)."""
    last = ""
    timeout = kw.pop("timeout", 60)
    for attempt in range(4):
        try:
            r = requests.get(url, headers=UA, timeout=timeout, **kw)
        except Exception as e:
            last = str(e)
            time.sleep(3 * (attempt + 1))
            continue
        if r.status_code == 429:
            last = "429 rate limit"
            time.sleep(20 + 10 * attempt)
            continue
        if r.status_code >= 500:
            last = f"HTTP {r.status_code}"
            time.sleep(4 * (attempt + 1))
            continue
        return r
    raise RuntimeError(last or "request failed")


def _words(text):
    return re.findall(r"[a-z0-9]+", str(text).lower())


def tags_ok(tags_text, item):
    """True if the main word is in the first 4 tags and no tag is on the bad list."""
    tags = [t.strip().lower() for t in str(tags_text).split(",") if t.strip()]
    first = tags[:4]
    mains = [m.lower() for m in item["main"]]
    found = -1
    for pos, t in enumerate(first):
        words = _words(t)
        if any(all(w in words for w in _words(m)) for m in mains):
            found = pos
            break
    if found < 0:
        return -1
    bad = set(BAD_TAGS)
    if item.get("fire"):
        bad.discard("fire")
    for t in tags:
        if bad & set(_words(t)):
            return -1
    return found


def _pick_url(hit):
    v = hit.get("videos", {})
    for size in ("large", "medium"):
        u = v.get(size, {}).get("url")
        if u:
            return u, size, v[size].get("width", 0), v[size].get("height", 0)
    return None


def candidates(item):
    """Good clips for one item, best first: [(rank, hit, url, size)]."""
    key = env("PIXABAY_API_KEY")
    out, seen = [], set()
    for q in item["search"]:
        try:
            r = _get(API, params={"key": key, "q": q, "safesearch": "true", "per_page": 20})
        except RuntimeError as e:
            warn("W410", f"{item['id']}: search '{q}' failed: {e}")
            continue
        finally:
            time.sleep(SLEEP)
        if r.status_code != 200:
            warn("W410", f"{item['id']}: search '{q}' HTTP {r.status_code} {r.text[:80]}")
            continue
        for hit in r.json().get("hits", []):
            if hit["id"] in seen:
                continue
            seen.add(hit["id"])
            dur = hit.get("duration", 0)
            if not MIN_SECONDS <= dur <= MAX_SECONDS:
                continue
            pos = tags_ok(hit.get("tags", ""), item)
            if pos < 0:
                continue
            got = _pick_url(hit)
            if not got:
                continue
            url, size, w, h = got
            if w and h and h > w:                      # portrait clip: would be cropped badly
                continue
            rank = (pos, 0 if size == "large" else 1, abs(dur - 12))
            out.append((rank, hit, url, size))
        if len(out) >= 3:
            break
    out.sort(key=lambda c: c[0])
    return out


def _ffmpeg_cut(src, dst, start, length):
    vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
          f"fps={FPS},format=yuv420p,setsar=1")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{start:.2f}", "-i", str(src), "-t", f"{length:.2f}",
           "-an", "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-g", str(FPS),
           "-movflags", "+faststart", str(dst)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not Path(dst).exists():
        raise RuntimeError(r.stderr[-200:])


def _duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                        str(path)], capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def prepare(item, hit, url, folder):
    """Download one clip and cut 1–2 windows. Returns list of window files."""
    folder = Path(folder)
    src = folder / f"src_{item['id']}.mp4"
    r = _get(url, stream=True, timeout=180)
    if r.status_code != 200:
        raise RuntimeError(f"download HTTP {r.status_code}")
    with open(src, "wb") as f:
        for chunk in r.iter_content(1 << 20):
            f.write(chunk)
    dur = _duration(src) or float(hit.get("duration", 0))
    if dur < 4.5:
        raise RuntimeError(f"file is only {dur:.1f}s")
    start = START_AT if dur >= WINDOW + START_AT + 0.5 else 0.0
    length = min(WINDOW, dur - start)
    windows = []
    a = folder / f"clip_{item['id']}_a.mp4"
    _ffmpeg_cut(src, a, start, length)
    windows.append(a)
    # a second, different window when the clip is long enough
    start2 = start + WINDOW + 1.0
    if dur - start2 >= 4.5:
        b = folder / f"clip_{item['id']}_b.mp4"
        _ffmpeg_cut(src, b, start2, min(WINDOW, dur - start2))
        windows.append(b)
    src.unlink(missing_ok=True)
    return windows


def fetch_items(items, folder):
    """items: list of topic items. Returns the items that got clips, each with
    item['windows'] = [Path, ...] and item['pixabay_id']."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    used, good = set(), []
    for it in items:
        done = False
        for rank, hit, url, size in candidates(it):
            if hit["id"] in used:
                continue
            try:
                wins = prepare(it, hit, url, folder)
            except Exception as e:
                log(f"[footage] {it['id']}: clip {hit['id']} failed: {str(e)[:120]}")
                continue
            finally:
                time.sleep(SLEEP)
            used.add(hit["id"])
            it = dict(it, windows=wins, pixabay_id=hit["id"], tags=hit.get("tags", ""))
            good.append(it)
            log(f"[footage] {it['id']}: Pixabay {hit['id']} ({size}, {hit.get('duration')}s, tags: "
                f"{hit.get('tags', '')[:60]}) -> {len(wins)} window(s)")
            done = True
            break
        if not done:
            warn("W410", f"no good clip for '{it['id']}' ({it['ta']}) – skipped")
    if len(good) < MIN_ITEMS:
        raise KidsError("E410", f"only {len(good)} of {len(items)} items have a clip (need {MIN_ITEMS})")
    return good
