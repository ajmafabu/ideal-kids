"""
IDEAL KIDS Tamil – runs when you tap a Telegram button.
TAP_DATA = a|VIDEO_ID|YYYYMMDDTHHMM  -> schedule (or publish now if time has passed)
TAP_DATA = r|VIDEO_ID                -> keep private
"""
import os
import sys
from datetime import datetime, timedelta, timezone

from googleapiclient.errors import HttpError

from common import IST, KidsError, tg_error, tg_text, youtube


def main():
    data = os.environ.get("TAP_DATA", "").strip() or (sys.argv[1] if len(sys.argv) > 1 else "")
    parts = data.split("|")
    if len(parts) < 2 or parts[0] not in ("a", "r"):
        raise KidsError("E602", f"bad button data: {data!r}")
    action, vid = parts[0], parts[1]

    if action == "r":
        tg_text(f"❌ Rejected – stays PRIVATE.\nhttps://youtu.be/{vid}\n(You can delete it in YouTube Studio.)")
        return

    when = datetime.strptime(parts[2], "%Y%m%dT%H%M").replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    status = {"selfDeclaredMadeForKids": True}
    if when > now + timedelta(minutes=10):
        status.update({"privacyStatus": "private", "publishAt": when.strftime("%Y-%m-%dT%H:%M:%S.000Z")})
        msg = f"✅ Approved – will go public {when.astimezone(IST).strftime('%a %d %b, %I:%M %p')} (India)."
    else:
        status.update({"privacyStatus": "public"})
        msg = "✅ Approved – slot time passed, so it is PUBLIC now."
    try:
        youtube().videos().update(part="status", body={"id": vid, "status": status}).execute()
    except HttpError as e:
        raise KidsError("E602", str(e)[:400])
    tg_text(f"{msg}\nhttps://youtu.be/{vid}")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        tg_error(e, "approver.py")
        raise
