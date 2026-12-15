"""
IDEAL KIDS Tamil – writes the Tamil words for one FOOTAGE episode (no mascot).

Gemini writes ONLY, for each item: one short fact line and one tiny fun line (max 8 words each),
plus the title. Tamil names and sound words come from footage_topics.py (never from Gemini).
All other lines (intro, counting, chant, quiz, goodbye) are fixed Tamil written here in code.
Gemini output goes through our own checks and a second "Tamil teacher" review, like show_writer.py.

Episode order:  intro -> each item (2 clips: name+sound+fact, fun+name) -> counting game
                -> chant (forward, backward, forward) -> quiz (what is it? / how does it sound?) -> goodbye
Rules: every spoken line max 8 words, silence between lines max 0.3 s (2 s in the quiz).
"""
import json
import random
import re
from datetime import datetime

from common import DATA, IST, KidsError, gemini_json, log, read_json, write_json
from footage_topics import episode
from script_writer import STYLE_RULES, TAMIL, banned_hits

HISTORY = DATA / "history.json"
MAX_WORDS = 8
LATIN = re.compile(r"[A-Za-z]")

NUMBERS_TA = ["ஒன்று", "இரண்டு", "மூன்று", "நான்கு", "ஐந்து", "ஆறு", "ஏழு", "எட்டு",
              "ஒன்பது", "பத்து", "பதினொன்று", "பன்னிரண்டு"]

SEG_NAMES = {   # YouTube chapter titles
    "intro": "வணக்கம் | Hello",
    "items": "பார்க்கலாம் | Let's look",
    "count": "எண்ணலாம் | Counting game",
    "chant": "பாட்டு நேரம் | Chant time",
    "quiz": "கேள்வி நேரம் | Quiz time",
    "bye": "டாட்டா | Bye bye",
}
SEG_MIX = {"intro": "intro", "items": "vehicles", "count": "count", "chant": "chant",
           "quiz": "quiz", "bye": "bye"}      # segment -> music part used by audio_mixer


# ---------- history ----------
def _hist():
    h = read_json(HISTORY, {})
    h.setdefault("footage_index", 0)
    h.setdefault("titles", [])
    return h


def remember_index(script):
    """Call after an episode is uploaded: the next one gets the next 8 items."""
    h = _hist()
    h["footage_index"] += 1
    h["titles"] = (h["titles"] + [script["title_ta"]])[-200:]
    h.setdefault("footage_done", []).append(
        {"date": datetime.now(IST).strftime("%Y-%m-%d"), "title": script["title_ta"],
         "items": [i["id"] for i in script["items"]]})
    h["footage_done"] = h["footage_done"][-60:]
    write_json(HISTORY, h)


def next_episode():
    """(index, episode dict) for the next episode to make."""
    idx = _hist()["footage_index"]
    return idx, episode(idx)


# ---------- Gemini ----------
def _prompt(ep, items):
    listing = "\n".join(f'{n}. id={it["id"]} | English={it["main"][0]} | Tamil name={it["ta"]} | sound={it["sound"]}'
                        for n, it in enumerate(items, 1))
    return f"""You are writing the words for a fast, fun YouTube video for Tamil children aged 3–8.
The video shows real moving clips of: {ep['theme_en']}. There is NO host and NO mascot, only a voice.

THINGS IN THIS VIDEO (the Tamil name is fixed, use it exactly as written):
{listing}

For EACH thing write:
- "fact": ONE true, simple fact in spoken Tamil, MAX 8 WORDS (what it does, where it goes, what it carries).
- "fun": ONE tiny fun line in spoken Tamil, MAX 8 WORDS (a happy little line, not a question to answer).
Both lines must be different, true, simple and gentle. Never scary, never about accidents, fire danger, or fighting.
""" + STYLE_RULES.split("PICTURE RULES")[0] + """
Also write: "title_ta" (short Tamil title, max 50 characters), "title_en" (English, max 50 characters),
"summary_en" (one English sentence for parents).

Return ONLY this JSON:
{
  "title_ta": "", "title_en": "", "summary_en": "",
  "items": [ {"id": "same id as above", "fact": "", "fun": ""} ]
}
"""


REVIEW = """You are a careful Tamil early-childhood teacher reviewing the words of a short YouTube video
for children aged 3–8 in Tamil Nadu. The video shows real clips of: {theme}.

Check:
1. Every Tamil word is spelled correctly and is the normal word children use.
2. Every fact is 100% correct for that thing.
3. Gentle and safe: nothing scary, violent, dangerous to copy, or sad.
4. Simple spoken Tamil, each line MAX 8 words.
If small fixes are needed, fix them yourself and return the FULL fixed part with exactly the same JSON keys
(keep every "id" unchanged).
Return ONLY JSON: {{"ok": true/false, "problems": ["..."], "fixed": <full fixed part or null>}}

PART:
"""


def _review(data, ep):
    r = gemini_json(REVIEW.format(theme=ep["theme_en"]) + json.dumps(data, ensure_ascii=False), temperature=0.2)
    fixed = r.get("fixed")
    if isinstance(fixed, dict) and all(k in fixed for k in data):
        return True, fixed, r.get("problems", [])
    return bool(r.get("ok")), data, r.get("problems", [])


# ---------- our own checks ----------
def _clean(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def _words(s):
    return len(str(s).split())


def check_text(d, items):
    p = []
    got = d.get("items")
    if not isinstance(got, list):
        return ["'items' missing"]
    by_id = {str(g.get("id")): g for g in got if isinstance(g, dict)}
    blob = [str(d.get("title_ta", "")), str(d.get("title_en", ""))]
    seen_lines = set()
    for it in items:
        g = by_id.get(it["id"])
        if not g:
            p.append(f"item '{it['id']}' missing")
            continue
        for k in ("fact", "fun"):
            g[k] = _clean(g.get(k))
            t = g[k]
            if not t:
                p.append(f"{it['id']} '{k}' is empty")
                continue
            if not TAMIL.search(t):
                p.append(f"{it['id']} '{k}' has no Tamil text")
            if LATIN.search(t):
                p.append(f"{it['id']} '{k}' has English letters (Tamil script only)")
            if _words(t) > MAX_WORDS:
                p.append(f"{it['id']} '{k}' too long ({_words(t)} words, max {MAX_WORDS})")
            if t in seen_lines:
                p.append(f"{it['id']} '{k}' repeats another line")
            seen_lines.add(t)
            blob.append(t)
    d["title_ta"] = _clean(d.get("title_ta"))
    d["title_en"] = _clean(d.get("title_en"))
    d["summary_en"] = _clean(d.get("summary_en"))
    if not d["title_ta"] or len(d["title_ta"]) > 60 or not TAMIL.search(d["title_ta"]):
        p.append("Tamil title missing or longer than 60 characters")
    if not d["title_en"] or len(d["title_en"]) > 60:
        p.append("English title missing or longer than 60 characters")
    for b in banned_hits(" ".join(blob)):
        p.append(f"banned word: {b}")
    if d["title_ta"] in _hist()["titles"]:
        p.append("same title used before")
    return p


def _gemini_text(ep, items):
    problems = []
    for attempt in range(1, 4):
        prompt = _prompt(ep, items)
        if problems:
            prompt += "\n\nYOUR LAST TRY HAD THESE PROBLEMS, FIX THEM:\n- " + "\n- ".join(problems[:8])
        d = gemini_json(prompt)
        problems = check_text(d, items)
        if problems:
            log(f"[footage] text try {attempt} check problems: {problems}")
            continue
        ok, d2, rp = _review(d, ep)
        if ok:
            p2 = check_text(d2, items)
            if not p2:
                if rp:
                    log(f"[footage] reviewer fixed: {rp}")
                return d2
            problems = p2
        else:
            problems = [f"teacher review: {x}" for x in rp] or ["teacher review said no"]
        log(f"[footage] text try {attempt} review problems: {problems}")
    code = "E104" if any(x.startswith("teacher review") for x in problems) else "E103"
    raise KidsError(code, "footage text: " + "; ".join(problems[:5]))


# ---------- put the episode together ----------
class _Builder:
    """Collects lines and scenes. A scene = one clip on screen; it covers one or more lines."""

    def __init__(self):
        self.lines, self.scenes = [], []

    def scene(self, item, window, seg):
        self.scenes.append({"item": item["id"], "window": window, "seg": seg, "first": len(self.lines)})
        return len(self.scenes) - 1

    def line(self, seg, text, big="", sfx="", pause=0.0, min_dur=0.0, big_size=0):
        self.lines.append({"seg": SEG_MIX[seg], "part": seg, "text": text, "big": big, "sfx": sfx,
                           "pause": pause, "min_dur": min_dur, "big_size": big_size,
                           "scene": len(self.scenes) - 1, "pic_id": f"s{len(self.scenes) - 1}"})


def build_lines(ep, items, text):
    b = _Builder()
    by_id = {g["id"]: g for g in text["items"]}
    n = len(items)
    first, second, last = items[0], items[1 % n], items[-1]
    quiz_sfx_item = items[0].get("sfx", "")

    # intro (fixed Tamil)
    b.scene(first, "a", "intro")
    b.line("intro", "வணக்கம் குட்டீஸ்!", sfx=quiz_sfx_item)
    b.line("intro", f"இன்று {ep['theme_ta']} பார்க்கலாம்!")
    b.scene(second, "a", "intro")
    b.line("intro", "நீங்களும் சொல்லுங்கள்!")
    b.line("intro", "தயாரா? போகலாம்!")

    # one block per item: name + sound + fact, then fun line + name again
    for k, it in enumerate(items):
        g = by_id[it["id"]]
        b.scene(it, "a", "items")
        b.line("items", f"{it['ta']}!", big=it["ta"])
        b.line("items", f"{it['sound']}!", big=it["ta"], sfx=it.get("sfx", ""))
        b.line("items", g["fact"], big=it["ta"])
        b.scene(it, "b", "items")
        b.line("items", g["fun"])
        b.line("items", f"{it['ta']}! {it['sound']}!", big=it["ta"])

    # counting game: question, short think pause, then count the clips we saw
    b.scene(last, "b", "count")
    b.line("count", f"எத்தனை {ep['theme_ta']} பார்த்தோம்?", pause=1.7)
    b.line("count", "எண்ணலாம் வாங்க!")
    for k, it in enumerate(items):
        b.scene(it, "b" if k % 2 else "a", "count")
        b.line("count", f"{NUMBERS_TA[k]}! {it['ta']}!", big=str(k + 1), min_dur=2.0, big_size=300)
    b.scene(first, "b", "count")
    b.line("count", f"{NUMBERS_TA[n - 1]} {ep['theme_ta']}!", big=str(n), sfx="ding", big_size=300)

    # chant with music: every name quickly (forward, backward, forward)
    b.scene(first, "b", "chant")
    b.line("chant", "பாட்டு நேரம்! பாடலாம்!")
    for rnd, seq in enumerate((items, items[::-1], items)):
        for it in seq:
            b.scene(it, "a" if rnd % 2 == 0 else "b", "chant")
            b.line("chant", f"{it['ta']}! {it['sound']}!", big=it["ta"], min_dur=2.0)

    # quiz: clip without the name, ask, short pause, answer with a ding
    b.scene(second, "b", "quiz")
    b.line("quiz", "இப்போது கேள்வி நேரம்!")
    order = list(items)
    random.Random(len(text["title_ta"])).shuffle(order)
    for it in order:
        b.scene(it, "a", "quiz")
        b.line("quiz", "இது என்ன?", pause=1.7)
        b.line("quiz", f"இது {it['ta']}!", big=it["ta"], sfx="ding")

    # sound quiz: "how does it sound?" -> short pause -> sound word (+ its sound effect)
    b.scene(first, "b", "quiz")
    b.line("quiz", "இப்போது சத்தம் சொல்லுங்கள்!")
    order2 = order[::-1]
    for it in order2:
        b.scene(it, "b", "quiz")
        b.line("quiz", f"{it['ta']} எப்படிச் சத்தம் போடும்?", pause=1.7)
        b.line("quiz", f"{it['sound']}!", big=it["sound"], sfx=it.get("sfx") or "ding")

    # goodbye (fixed Tamil)
    b.scene(second, "b", "bye")
    b.line("bye", "இன்றைய நிகழ்ச்சி முடிந்தது!")
    b.line("bye", "நீங்கள் புத்திசாலி குட்டீஸ்!")
    b.scene(first, "a", "bye")
    b.line("bye", "மீண்டும் சந்திப்போம். டாட்டா!", sfx="clap")
    return b.lines, b.scenes


def check_lines(lines):
    """Our own rule check on the final spoken lines (max 8 words each)."""
    for i, ln in enumerate(lines, 1):
        if _words(ln["text"]) > MAX_WORDS:
            raise KidsError("E103", f"footage line {i} has {_words(ln['text'])} words: {ln['text']}")
        if not TAMIL.search(ln["text"]):
            raise KidsError("E103", f"footage line {i} has no Tamil: {ln['text']}")
        bad = banned_hits(ln["text"])
        if bad:
            raise KidsError("E103", f"footage line {i} banned word {bad}")


def write_footage(ep, items):
    """ep: episode dict; items: topic items that got clips (6–8). Returns the script dict."""
    log(f"[footage] writing {len(items)} items: {', '.join(i['id'] for i in items)}")
    text = _gemini_text(ep, items)
    lines, scenes = build_lines(ep, items, text)
    check_lines(lines)
    log(f"[footage] {len(lines)} lines, {len(scenes)} scenes")
    return {
        "key": "footage", "kind": "footage", "category": ep["theme"], "topic": ep["theme_en"],
        "title_ta": text["title_ta"], "title_en": text["title_en"], "summary_en": text["summary_en"],
        "theme_ta": ep["theme_ta"], "theme_en": ep["theme_en"],
        "items": [{"id": i["id"], "en": i["main"][0], "ta": i["ta"], "sound": i["sound"],
                   "pixabay_id": i.get("pixabay_id")} for i in items],
        "text": text["items"], "lines": lines, "scenes": scenes,
    }


# ---------- helpers used after the voice is made ----------
def _stamp(sec):
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def chapters(lines, spans, total=0):
    """YouTube chapters: first is 0:00 and every chapter is at least 10 s long."""
    starts = []
    for ln, (start, _) in zip(lines, spans):
        if not starts or starts[-1][1] != ln["part"]:
            starts.append((start, ln["part"]))
    out = []
    for i, (t, part) in enumerate(starts):
        nxt = starts[i + 1][0] if i + 1 < len(starts) else (total or t + 99)
        if nxt - t < 10 and i + 1 < len(starts):
            continue                       # too short for a chapter: it joins the next one
        if nxt - t < 10 and out:
            continue                       # last chapter too short: it joins the one before
        out.append((0 if not out else t, SEG_NAMES[part]))
    return [(_stamp(t), name) for t, name in out]


def script_as_text(script):
    rows = [f"📝 {script['title_ta']}  |  {script['title_en']}", ""]
    part = ""
    for i, ln in enumerate(script["lines"], 1):
        if ln["part"] != part:
            part = ln["part"]
            rows.append(f"— {SEG_NAMES[part]} —")
        rows.append(f"{i}. {ln['text']}")
    return "\n".join(rows)
