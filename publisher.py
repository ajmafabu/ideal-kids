"""
IDEAL KIDS Tamil – uploads the Short as PRIVATE + Made for Kids,
then sends it to Telegram with ✅ Approve / ❌ Reject buttons.
Button data: a|VIDEO_ID|YYYYMMDDTHHMM (UTC)  or  r|VIDEO_ID   (no database needed)
"""
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

from common import (CHANNEL_NAME, IST, WARNINGS, YT_CATEGORY, KidsError, log, tg_video, youtube)

AI_LINE = ("Made with care by Ideal Kids Tamil. Script, voice and pictures are made with help "
           "from AI tools, and every video is checked by a person before it is published.")


def build_meta(script):
    title = f"{script['title_ta']} | {script.get('title_en', '')}".strip(" |")
    title = (title[:85] + " #shorts") if len(title) > 85 else title + " #shorts"
    desc = "\n".join([
        script["title_ta"],
        script.get("summary_en", ""),
        "",
        "வணக்கம் குட்டீஸ்! Gundu the bear teaches little ones (age 3–8) in simple Tamil.",
        "",
        AI_LINE,
        "",
        "#tamilkids #kidslearning #tamilrhymes #shorts",
    ])
    tags = ["tamil kids", "kids learning tamil", "tamil for kids", "Gundu bear",
            "Ideal Kids Tamil", script.get("category", ""), "tamil shorts"]
    return title, desc[:4900], [t for t in tags if t]


def upload(script, video_path):
    title, desc, tags = build_meta(script)
    body = {
        "snippet": {
            "title": title,
            "description": desc,
            "tags": tags,
            "categoryId": YT_CATEGORY,
            "defaultLanguage": "ta",
            "defaultAudioLanguage": "ta",
        },
        "status": {
            "privacyStatus": "private",
            "selfDeclaredMadeForKids": True,
            "embeddable": True,
        },
    }
    yt = youtube()
    try:
        req = yt.videos().insert(part="snippet,status", body=body,
                                 media_body=MediaFileUpload(str(video_path), chunksize=-1, resumable=True))
        resp = None
        while resp is None:
            _, resp = req.next_chunk()
    except HttpError as e:
        txt = str(e)
        code = "E503" if "quota" in txt.lower() else "E501"
        raise KidsError(code, txt[:400])
    except KidsError:
        raise
    except Exception as e:
        raise KidsError("E501", str(e))
    vid = resp["id"]
    log(f"[upload] https://youtu.be/{vid}  ({title})")
    return vid, title


def send_for_approval(script, video_path, vid, title, publish_utc):
    when_ist = publish_utc.astimezone(IST).strftime("%a %d %b, %I:%M %p")
    caption = (f"🐻 {CHANNEL_NAME} – {script['key'].upper()}\n"
               f"{title}\n"
               f"📅 Publish: {when_ist} (India)\n"
               f"🔗 https://youtu.be/{vid}\n")
    if WARNINGS:
        caption += "\n" + "\n".join(WARNINGS[-4:])
    buttons = [("✅ Approve", f"a|{vid}|{publish_utc.strftime('%Y%m%dT%H%M')}"),
               ("❌ Reject", f"r|{vid}")]
    tg_video(video_path, caption, buttons)
    log("[telegram] sent for approval")
