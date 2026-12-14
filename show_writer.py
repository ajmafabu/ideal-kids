"""
IDEAL KIDS Tamil – writes one full "Gundu Show" (about 10 minutes).

Show parts (in order):
  intro   – Gundu says hello
  learn   – 6 things, each: look → say it with me → fun fact → one more thing → little game
  song    – sing-along chant of the 6 things
  story   – a gentle story about a good habit (8 scenes)
  quiz    – "what is this?" for each thing
  bye     – goodbye

Gemini writes only the learn part and the story. Every other line is fixed
Tamil written once here, so it is always correct. Each Gemini part goes through
our own checks and a second "Tamil teacher" review (spelling, facts, safety).
"""
import json
import random
import re

from common import DATA, KidsError, gemini_json, log, read_json, write_json
from script_writer import BANNED, STYLE_RULES, TAMIL, pick_topic
from show_topics import episode

HISTORY = DATA / "history.json"

SEG_NAMES = {   # on-screen label (Tamil) and YouTube chapter title
    "intro": ("வணக்கம்", "வணக்கம் | Hello"),
    "learn": ("கற்போம்", "கற்போம் | Let's learn"),
    "song": ("பாட்டு நேரம்", "பாட்டு நேரம் | Song time"),
    "story": ("கதை நேரம்", "கதை நேரம் | Story time"),
    "quiz": ("கேள்வி நேரம்", "கேள்வி நேரம் | Quiz time"),
    "bye": ("டாட்டா", "டாட்டா | Bye bye"),
}


# ---------- history ----------
def _hist():
    h = read_json(HISTORY, {})
    h.setdefault("learn_index", 0)
    h.setdefault("stories", [])
    h.setdefault("titles", [])
    h.setdefault("show_index", 0)
    return h


def remember_show(script):
    """Call after an episode is uploaded, so the next one gets the next topic."""
    from datetime import datetime
    from common import IST
    h = _hist()
    h["show_index"] += 1
    h["stories"].append({"value": script["story_value"], "date": datetime.now(IST).strftime("%Y-%m-%d")})
    h["stories"] = h["stories"][-120:]
    h["titles"] = (h["titles"] + [script["title_ta"]])[-200:]
    write_json(HISTORY, h)


# ---------- Gemini prompts ----------
SHOW_INTRO = """You are writing part of a 10-minute YouTube show for Tamil children aged 3–8.
The host is Gundu, a friendly brown bear. He talks directly to the children and calls them "குட்டீஸ்".
"""


def _learn_prompt(ep):
    if ep["items"]:
        listing = "\n".join(f'{i}. {it["en"]} = {it["ta"]}' for i, it in enumerate(ep["items"], 1))
        which = ("TEACH EXACTLY THESE 6 THINGS, in this order. Use the Tamil word given, exactly as written:\n"
                 + listing)
    else:
        which = (f"TOPIC: {ep['theme_en']}\nChoose 6 simple things that fit the topic (the most common ones "
                 f"a Tamil child sees) and teach them. Use the normal everyday Tamil word.")
    return SHOW_INTRO + f"""
THEME: {ep['theme_en']}
{which}

For EACH thing write these (simple spoken Tamil, short sentences):
- "intro": Gundu shows it with a tiny question and answer, like "இது யார் தெரியுமா? இது ____!" (max 12 words, must contain the Tamil word)
- "fact": one true, simple, fun fact (max 14 words)
- "fact2": another DIFFERENT true, simple fun fact (max 14 words)
- "extra": one more simple true thing: its sound, what it eats, or what we get from it (max 14 words)
- "game": invite the children to do an action or say its sound together (max 12 words)
- "chant": a short rhythmic sing-along line of 4–7 words that contains the Tamil word
- "picture": English description of ONE clear, cute cartoon picture of just this thing (no text, no people)
- "en": the English word for the thing (1–3 words), "word_ta": the Tamil word
""" + STYLE_RULES + """
Return ONLY this JSON:
{
  "title_ta": "short Tamil title for the whole show (max 50 characters)",
  "title_en": "short English title (max 50 characters)",
  "summary_en": "one English sentence for parents saying what the child learns",
  "theme_ta": "the theme as a short Tamil phrase, e.g. பண்ணை விலங்குகள்",
  "items": [ {"en": "", "word_ta": "", "intro": "", "fact": "", "fact2": "", "extra": "", "game": "", "chant": "", "picture": ""} ]
}
"""


def _story_prompt(value):
    return SHOW_INTRO + f"""
Write a gentle, happy story told by Gundu about this good habit / value: {value}.
- 26 to 30 lines, each line max 14 words, simple spoken Tamil.
- 10 scenes (numbered 1 to 10). Several lines can belong to one scene.
- Characters are cute cartoon animals (at most 3). A small problem, a kind solution, a happy ending.
- In the last 2 lines Gundu says the lesson simply to the children.
- Define each character's look once in "characters" and COPY that look text exactly into the "image" of every scene they appear in.
- "image" (English) is needed only on the FIRST line of each scene; leave "" on the other lines. "picture_key" is the same: only on the first line of each scene, 1–3 English words for the main thing (e.g. "rabbit").
""" + STYLE_RULES + """
Return ONLY this JSON:
{
  "story_title_ta": "Tamil name of the story",
  "characters": [ {"name_ta": "", "look": ""} ],
  "lines": [ {"text": "Tamil sentence", "scene": 1, "image": "English picture description or empty", "picture_key": "or empty"} ]
}
"""


REVIEW_HEAD = """You are a careful Tamil early-childhood teacher reviewing part of a YouTube show
for children aged 3–8 in Tamil Nadu.

Check:
1. Every Tamil word is spelled correctly and is the normal word children use.
2. Every fact (animals, fruits, colours, numbers, letters) is 100% correct.
3. Gentle and safe: nothing scary, violent, dangerous to copy, or sad.
4. Picture descriptions match the lines, with no people's faces and no text.
5. Simple spoken Tamil, short sentences.

If small fixes are needed, fix them yourself and return the FULL fixed part with exactly the same JSON keys.
Return ONLY JSON: {"ok": true/false, "problems": ["..."], "fixed": <full fixed part or null>}

PART:
"""


def _review(data):
    r = gemini_json(REVIEW_HEAD + json.dumps(data, ensure_ascii=False), temperature=0.2)
    fixed = r.get("fixed")
    if isinstance(fixed, dict) and all(k in fixed for k in data):
        return True, fixed, r.get("problems", [])
    return bool(r.get("ok")), data, r.get("problems", [])


# ---------- our own checks ----------
def _banned(text):
    low = text.lower()
    return [b.strip() for b in BANNED if b in low]


def _words(s):
    return len(str(s).split())


def _clean(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def check_learn(d, ep):
    p = []
    items = d.get("items")
    if not isinstance(items, list) or len(items) != 6:
        return [f"need exactly 6 items, got {len(items) if isinstance(items, list) else 'none'}"]
    limits = {"intro": 14, "fact": 16, "fact2": 16, "extra": 16, "game": 14, "chant": 9}
    blob = [str(d.get("title_ta", "")), str(d.get("title_en", ""))]
    for n, it in enumerate(items, 1):
        for k in ("en", "word_ta", "intro", "fact", "fact2", "extra", "game", "chant", "picture"):
            it[k] = _clean(it.get(k))
            if not it[k]:
                p.append(f"item {n} has empty '{k}'")
        if ep["items"]:      # keep our curated words exactly
            want = ep["items"][n - 1]
            if it["word_ta"] != want["ta"]:
                p.append(f"item {n}: word_ta must be exactly {want['ta']}")
            it["en"] = want["en"]
        for k, mx in limits.items():
            if it[k] and not TAMIL.search(it[k]):
                p.append(f"item {n} '{k}' has no Tamil text")
            if _words(it[k]) > mx:
                p.append(f"item {n} '{k}' too long ({_words(it[k])} words, max {mx})")
        if it["word_ta"] and it["intro"] and it["word_ta"] not in it["intro"]:
            p.append(f"item {n}: 'intro' must contain {it['word_ta']}")
        if it["word_ta"] and it["chant"] and it["word_ta"] not in it["chant"]:
            p.append(f"item {n}: 'chant' must contain {it['word_ta']}")
        if len(it["picture"]) < 12:
            p.append(f"item {n}: 'picture' too short")
        blob += [it[k] for k in ("intro", "fact", "fact2", "extra", "game", "chant", "picture")]
    title = _clean(d.get("title_ta"))
    d["title_ta"] = title
    d["title_en"] = _clean(d.get("title_en"))
    d["summary_en"] = _clean(d.get("summary_en"))
    d["theme_ta"] = _clean(d.get("theme_ta"))
    if ep.get("theme_ta"):
        d["theme_ta"] = ep["theme_ta"]
    if not title or len(title) > 60 or not TAMIL.search(title):
        p.append("Tamil title missing or longer than 60 characters")
    if not d["title_en"] or len(d["title_en"]) > 60:
        p.append("English title missing or longer than 60 characters")
    if not d["theme_ta"] or not TAMIL.search(d["theme_ta"]):
        p.append("theme_ta missing (short Tamil phrase)")
    for b in _banned(" ".join(blob)):
        p.append(f"banned word: {b}")
    if title in _hist()["titles"]:
        p.append("same title used before")
    return p


def check_story(d):
    p = []
    lines = d.get("lines")
    if not isinstance(lines, list) or not 24 <= len(lines) <= 34:
        return [f"need 26–30 story lines, got {len(lines) if isinstance(lines, list) else 'none'}"]
    d["story_title_ta"] = _clean(d.get("story_title_ta"))
    if not d["story_title_ta"] or not TAMIL.search(d["story_title_ta"]):
        p.append("story_title_ta missing")
    last, words, scenes = 0, 0, []
    for n, ln in enumerate(lines, 1):
        ln["text"] = _clean(ln.get("text"))
        ln["image"] = _clean(ln.get("image"))
        ln["picture_key"] = _clean(ln.get("picture_key")).lower()[:40]
        try:
            sc = int(ln.get("scene"))
        except Exception:
            sc = last
        ln["scene"] = sc
        if not TAMIL.search(ln["text"]):
            p.append(f"line {n} has no Tamil text")
        w = _words(ln["text"])
        words += w
        if w > 16:
            p.append(f"line {n} too long ({w} words)")
        if sc < last or sc > last + 1:
            p.append(f"line {n}: scene numbers must go 1,2,3… in order (got {sc} after {last})")
        if sc != last:
            scenes.append(sc)
            if len(ln["image"]) < 12:
                p.append(f"line {n} starts scene {sc} but has no 'image'")
        last = sc
    if len(scenes) < 8 or len(scenes) > 12:
        p.append(f"need about 10 scenes, got {len(scenes)}")
    if not 200 <= words <= 420:
        p.append(f"story has {words} words (want 250–380)")
    blob = d["story_title_ta"] + " " + " ".join(f"{l['text']} {l['image']}" for l in lines)
    for b in _banned(blob):
        p.append(f"banned word: {b}")
    return p


def _make_part(name, prompt_fn, check_fn):
    problems = []
    for attempt in range(1, 4):
        prompt = prompt_fn()
        if problems:
            prompt += "\n\nYOUR LAST TRY HAD THESE PROBLEMS, FIX THEM:\n- " + "\n- ".join(problems[:8])
        d = gemini_json(prompt)
        problems = check_fn(d)
        if problems:
            log(f"[show] {name} try {attempt} check problems: {problems}")
            continue
        ok, d2, rp = _review(d)
        if ok:
            p2 = check_fn(d2)
            if not p2:
                if rp:
                    log(f"[show] {name} reviewer fixed: {rp}")
                return d2
            problems = p2
        else:
            problems = [f"teacher review: {x}" for x in rp] or ["teacher review said no"]
        log(f"[show] {name} try {attempt} review problems: {problems}")
    code = "E104" if any(x.startswith("teacher review") for x in problems) else "E103"
    raise KidsError(code, f"show {name}: " + "; ".join(problems[:5]))


# ---------- put the show together ----------
def _L(seg, text, pose, key="", image="", big="", pause=0.0, card="", pic="", lib=False, sfx=""):
    return {"seg": seg, "text": text, "pose": pose, "picture_key": key, "image": image,
            "big": big, "pause": pause, "card": card, "pic_id": pic, "lib": lib, "sfx": sfx}


def build_lines(learn, story):
    items = learn["items"]
    L = []

    # intro (fixed Tamil)
    L.append(_L("intro", "வணக்கம் குட்டீஸ்! நான் உங்கள் நண்பன் குண்டு!", "wave", card="hello", pic="hello"))
    L.append(_L("intro", f"இன்று நாம் {learn['theme_ta']} பற்றி தெரிந்து கொள்ளலாம்!", "wave", card="hello", pic="hello"))
    L.append(_L("intro", "பாடலாம், கதை கேட்கலாம், விளையாடலாம். வாருங்கள்!", "wave", card="hello", pic="hello"))

    # learn
    for it in items:
        pid = f"item:{it['en']}"
        common = dict(key=it["en"], image=it["picture"], big=it["word_ta"], pic=pid, lib=True)
        L.append(_L("learn", it["intro"], "point", **common))
        L.append(_L("learn", f"{it['word_ta']}. நீங்களும் சொல்லுங்கள், {it['word_ta']}!", "happy", pause=2.8, **common))
        L.append(_L("learn", it["fact"], "point", **common))
        L.append(_L("learn", it["fact2"], "point", **common))
        L.append(_L("learn", it["extra"], "point", **common))
        L.append(_L("learn", it["game"], "happy", pause=3.0, **common))

    # song: chants in order, then backwards
    L.append(_L("song", "இப்போது பாட்டு நேரம்! என்னுடன் சேர்ந்து பாடுங்கள்!", "wave", card="hello", pic="hello"))
    def chants(seq):
        for it in seq:
            L.append(_L("song", it["chant"], "happy", key=it["en"], image=it["picture"], big=it["word_ta"],
                        pause=0.6, pic=f"item:{it['en']}", lib=True))

    chants(items)
    chants(items[::-1])
    L.append(_L("song", "இப்போது எல்லோரும் கை தட்டுங்கள்! தட்டுங்கள் தட்டுங்கள்!", "happy", card="hello",
                pause=4.0, pic="hello", sfx="clap"))
    chants(items)

    # story
    L.append(_L("story", "இப்போது கதை நேரம்! குட்டீஸ், கதை கேட்கலாம் வாருங்கள்!", "wave", card="hello", pic="hello"))
    scene_img, scene_key = "", ""
    n = len(story["lines"])
    for i, ln in enumerate(story["lines"]):
        if ln["image"]:
            scene_img, scene_key = ln["image"], ln["picture_key"]
        L.append(_L("story", ln["text"], "happy" if i >= n - 2 else "point",
                    key=scene_key, image=scene_img, pic=f"scene:{ln['scene']}"))

    # quiz: show the thing, ask, then answer
    L.append(_L("quiz", "இப்போது கேள்வி நேரம்! யோசித்துச் சொல்லுங்கள்!", "wave", card="hello", pic="hello"))
    order = list(items)
    random.Random(len(learn["title_ta"])).shuffle(order)
    for it in order:
        pid = f"item:{it['en']}"
        L.append(_L("quiz", "இது என்ன? யோசித்துச் சொல்லுங்கள்!", "think", key=it["en"], image=it["picture"],
                    pause=3.0, pic=pid, lib=True))
        L.append(_L("quiz", f"சரியான பதில்! இது {it['word_ta']}!", "happy", key=it["en"], image=it["picture"],
                    big=it["word_ta"], pic=pid, lib=True, sfx="ding"))

    # goodbye (fixed Tamil)
    L.append(_L("bye", "இன்றைய நிகழ்ச்சி இத்துடன் முடிந்தது.", "happy", card="bye", pic="bye"))
    L.append(_L("bye", "நீங்கள் எல்லோரும் புத்திசாலி குட்டீஸ்!", "happy", card="bye", pic="bye"))
    L.append(_L("bye", "மீண்டும் சந்திப்போம். டாட்டா!", "wave", card="bye", pic="bye", sfx="clap"))
    return L


def write_show():
    h = _hist()
    ep = episode(h["show_index"])
    value = pick_topic("story")["topic"]
    log(f"[show] episode {h['show_index'] + 1}: {ep['theme_en']} + story about '{value}'")

    learn = _make_part("learn", lambda: _learn_prompt(ep), lambda d: check_learn(d, ep))
    story = _make_part("story", lambda: _story_prompt(value), check_story)
    lines = build_lines(learn, story)
    words = sum(_words(l["text"]) for l in lines)
    log(f"[show] {len(lines)} lines, {words} words")
    return {
        "key": "show", "kind": "show", "category": ep["id"], "topic": ep["theme_en"],
        "story_value": value,
        "title_ta": learn["title_ta"], "title_en": learn["title_en"], "summary_en": learn["summary_en"],
        "story_title_ta": story["story_title_ta"],
        "items": [{"en": i["en"], "ta": i["word_ta"]} for i in learn["items"]],
        "lines": lines,
    }


# ---------- helpers used after the voice is made ----------
def _stamp(sec):
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def chapters(lines, spans):
    """YouTube chapters: first one must be 0:00, each at least 10 s."""
    out, seen = [], set()
    for ln, (start, _) in zip(lines, spans):
        if ln["seg"] not in seen:
            seen.add(ln["seg"])
            out.append((0 if not out else start, SEG_NAMES[ln["seg"]][1]))
    return [(_stamp(t), name) for t, name in out]


def script_as_text(script):
    rows = [f"📝 {script['title_ta']}  |  {script['title_en']}", f"Story: {script['story_title_ta']}", ""]
    seg = ""
    for i, ln in enumerate(script["lines"], 1):
        if ln["seg"] != seg:
            seg = ln["seg"]
            rows.append(f"— {SEG_NAMES[seg][0]} —")
        rows.append(f"{i}. {ln['text']}")
    return "\n".join(rows)
