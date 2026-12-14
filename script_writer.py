"""
IDEAL KIDS Tamil – writes the Tamil script for one Short, then a second
Gemini pass checks it is correct and safe for children aged 3–8.
"""
import re
from datetime import datetime, timedelta

from common import (DATA, IST, KidsError, gemini_json, log, read_json, warn)
from topics import STORY_VALUES, learn_sequence

HISTORY = DATA / "history.json"
TAMIL = re.compile(r"[஀-௿]")

BANNED = [
    # English (matched as whole words, so "skill" does not trigger "kill")
    "kill", "blood", "dead", "die", "dying", "gun", "knife", "ghost", "monster", "devil",
    "scary", "horror", "slap", "beat", "punish", "weapon", "bomb", "fire burns", "drown",
    "sexy", "kiss", "boyfriend", "girlfriend", "alcohol", "beer", "cigarette", "http", "www.",
    "subscribe", "like and share",
    # other forms of the words above (whole-word matching needs each one listed)
    "kills", "killed", "killing", "killer", "bloody", "dies", "died", "guns", "knives", "ghosts",
    "monsters", "devils", "slaps", "slapped", "slapping", "beaten", "punishes", "punished",
    "punishing", "punishment", "weapons", "bombs", "drowns", "drowned", "drowning", "kisses",
    "kissed", "kissing", "boyfriends", "girlfriends", "cigarettes", "beers",
    # Tamil (matched as written). Only clearly violent forms.
    "கொல்லு", "கொல்வ", "கொன்று", "கொன்ற", "கொலை", "இரத்தம்", "ரத்தம்", "பேய்", "பிசாசு",
    "சாவு", "செத்து", "துப்பாக்கி", "கத்தியால்", "அடித்தான்", "அடித்தாள்", "அடித்தார்", "சப்ஸ்கிரைப்",
]
_SUBSTRING_OK = {"http", "www.", "subscribe"}      # these match even inside a longer word


def banned_hits(text):
    """List of banned words found in text (empty list = clean)."""
    low = str(text).lower()
    hits = []
    for w in BANNED:
        if re.search(r"[a-z]", w) and w not in _SUBSTRING_OK:
            if re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", low):
                hits.append(w)
        elif w in low:
            hits.append(w)
    return hits
POSES = {"wave", "point", "think", "happy"}

STYLE_RULES = """
LANGUAGE RULES (very important):
- Simple, warm, SPOKEN Tamil that a 3–8 year old child in Tamil Nadu understands.
- Short sentences (max 12 words each). No difficult literary words.
- Tamil script only in "text" (English words like "bus" may be written in Tamil script: பஸ்).
- Gundu (குண்டு) is a friendly bear who talks to the children. He calls them "குட்டீஸ்".
- Never scary, violent, sad endings, dangerous actions, or brand names.
- Never ask children to like, subscribe, comment or buy anything.
- Every fact must be 100% correct.

PICTURE RULES for "image" (English, for an AI picture maker):
- Describe ONE clear thing or scene, bright, cute, simple, friendly.
- No text, letters or numbers inside the picture.
- No real people and no human faces. If a child is needed, use a cute cartoon animal instead.
- Never show Gundu the bear in the picture (he is added separately).
"""

JSON_SHAPE = """
Return ONLY this JSON:
{
  "title_ta": "short Tamil title (max 50 characters)",
  "title_en": "short English title (max 50 characters)",
  "summary_en": "one English sentence for parents describing what the child learns",
  "lines": [
    {
      "text": "one Tamil sentence Gundu says",
      "image": "English picture description",
      "picture_key": "simple English name of the main thing if it is a common object (e.g. 'red apple', 'cow'), else empty string",
      "big": "optional: one Tamil letter, number or very short word to show BIG on screen, else empty string",
      "pose": "wave | point | think | happy"
    }
  ]
}
Line 1: Gundu greets: "வணக்கம் குட்டீஸ்!" + says today's topic. pose "wave".
Last line: a happy goodbye like "நாளை மீண்டும் சந்திப்போம்!" pose "happy".
Use pose "point" when showing something, "think" when asking the children a question.
7 to 9 lines in total. 60 to 90 Tamil words in total (about 50 seconds when spoken slowly).
"""


def _history():
    h = read_json(HISTORY, {})
    h.setdefault("learn_index", 0)
    h.setdefault("stories", [])
    h.setdefault("titles", [])
    return h


def pick_topic(key):
    h = _history()
    if key == "learn":
        seq = learn_sequence()
        cat, topic = seq[h["learn_index"] % len(seq)]
        return {"key": key, "category": cat, "topic": topic}
    # story: a value not used in the last 30 days
    cutoff = (datetime.now(IST) - timedelta(days=30)).strftime("%Y-%m-%d")
    recent = {s["value"] for s in h["stories"] if s.get("date", "") >= cutoff}
    for v in STORY_VALUES:
        if v not in recent:
            return {"key": key, "category": "story", "topic": v}
    return {"key": key, "category": "story", "topic": STORY_VALUES[len(h["stories"]) % len(STORY_VALUES)]}


def remember(script):
    """Call after a video is made, so tomorrow gets the next topic."""
    h = _history()
    today = datetime.now(IST).strftime("%Y-%m-%d")
    if script["key"] == "learn":
        h["learn_index"] += 1
    else:
        h["stories"].append({"value": script["topic"], "date": today})
        h["stories"] = h["stories"][-120:]
    h["titles"] = (h["titles"] + [script["title_ta"]])[-200:]
    from common import write_json
    write_json(HISTORY, h)


def _prompt(t):
    if t["key"] == "learn":
        task = (f"Write a 45–60 second YouTube Short for Tamil children (age 3–8).\n"
                f"TOPIC: {t['topic']}\n"
                f"Teach each item clearly: say the Tamil word slowly, then one tiny fun fact or use.\n"
                f"End with a quick question to the children (pose think) before the goodbye.")
    else:
        task = (f"Write a 45–60 second YouTube Short for Tamil children (age 3–8).\n"
                f"Gundu tells a tiny, gentle story about this value / good habit: {t['topic']}.\n"
                f"Characters are cute cartoon animals (a little rabbit, a baby elephant, a squirrel...).\n"
                f"Happy ending. Gundu says the lesson simply in one line near the end.")
    return task + "\n" + STYLE_RULES + "\n" + JSON_SHAPE


def check(s):
    """Our own checks. Returns list of problems (empty = OK)."""
    p = []
    lines = s.get("lines") or []
    if not 6 <= len(lines) <= 10:
        p.append(f"need 7–9 lines, got {len(lines)}")
    words = 0
    for i, ln in enumerate(lines, 1):
        text = str(ln.get("text", "")).strip()
        if not TAMIL.search(text):
            p.append(f"line {i} has no Tamil text")
        w = len(text.split())
        words += w
        if w > 16:
            p.append(f"line {i} too long ({w} words)")
        if not str(ln.get("image", "")).strip():
            p.append(f"line {i} has no image description")
        if ln.get("pose") not in POSES:
            ln["pose"] = "point"
        big = str(ln.get("big", "") or "").strip()
        ln["big"] = big if len(big) <= 6 else ""
        ln["picture_key"] = str(ln.get("picture_key", "") or "").strip().lower()[:40]
    if not 40 <= words <= 110:
        p.append(f"total words {words} (want 60–90)")
    title = str(s.get("title_ta", ""))
    if not title or len(title) > 60:
        p.append("Tamil title missing or longer than 60 characters")
    if len(str(s.get("title_en", ""))) > 60:
        p.append("English title longer than 60 characters")
    blob = (title + " " + " ".join(f"{l.get('text','')} {l.get('image','')}" for l in lines)).lower()
    for b in banned_hits(blob):
        p.append(f"banned word: {b}")
    if title in _history()["titles"]:
        p.append("same title used before")
    return p


REVIEW = """You are a careful Tamil early-childhood teacher reviewing a script for a
YouTube Short for children aged 3–8 in Tamil Nadu.

Check:
1. Every Tamil word is spelled correctly and is the normal word children use.
2. Every fact (names of animals, colours, numbers, letters and their example words) is correct.
3. It is gentle and safe: nothing scary, violent, dangerous to copy, or sad.
4. Picture descriptions match what Gundu says in the same line, and contain no people's faces and no text.
5. Simple spoken Tamil, short sentences.

If small fixes are needed, fix them yourself and return the full fixed script.
Return ONLY JSON: {"ok": true/false, "problems": ["..."], "fixed": <full script JSON or null>}

SCRIPT:
"""


def review(s):
    import json
    r = gemini_json(REVIEW + json.dumps(s, ensure_ascii=False), temperature=0.2)
    fixed = r.get("fixed")
    if isinstance(fixed, dict) and fixed.get("lines"):
        for k in ("key", "category", "topic"):
            fixed[k] = s.get(k)
        return True, fixed, r.get("problems", [])
    return bool(r.get("ok")), s, r.get("problems", [])


def write_script(key):
    t = pick_topic(key)
    log(f"[script] {key}: {t['topic']}")
    problems = []
    for attempt in range(1, 4):
        prompt = _prompt(t)
        if problems:
            prompt += "\n\nYOUR LAST TRY HAD THESE PROBLEMS, FIX THEM:\n- " + "\n- ".join(problems[:8])
        s = gemini_json(prompt)
        s.update(t)
        problems = check(s)
        if problems:
            log(f"[script] try {attempt} check problems: {problems}")
            continue
        ok, s2, rp = review(s)
        if ok:
            s2.update(t)
            p2 = check(s2)
            if not p2:
                if rp:
                    log(f"[script] reviewer fixed: {rp}")
                return s2
            problems = p2
        else:
            problems = [f"teacher review: {x}" for x in rp] or ["teacher review said no"]
        log(f"[script] try {attempt} review problems: {problems}")
    code = "E104" if any(x.startswith("teacher review") for x in problems) else "E103"
    raise KidsError(code, f"{key}: " + "; ".join(problems[:5]))


if __name__ == "__main__":
    import json
    import sys
    print(json.dumps(write_script(sys.argv[1] if len(sys.argv) > 1 else "learn"), ensure_ascii=False, indent=2))
