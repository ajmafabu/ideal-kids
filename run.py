"""
IDEAL KIDS Tamil – main robot.

python run.py tomorrow           -> make tomorrow's 2 Shorts, upload private, send to Telegram
python run.py today              -> same, for today's slots
python run.py test [learn|story] -> make video only, send preview + script text to Telegram (no upload)
python run.py voices             -> send the same Tamil sample in every free Tamil voice to Telegram
Optional 2nd word: learn or story (make only that one).
"""
import shutil
import sys
import traceback
from datetime import datetime, timedelta

import common
from common import DATA, IST, OUT, SLOTS, WARNINGS, WORK, log, slot_time_utc, tg_error, tg_text, write_json
import pictures
import publisher
import script_writer
import video_maker
import voice_maker

SCRIPTS = DATA / "scripts"
SCRIPTS.mkdir(parents=True, exist_ok=True)


def script_as_text(script):
    rows = [f"📝 {script.get('title_ta', '')}"]
    for i, ln in enumerate(script.get("lines", []), 1):
        rows.append(f"{i}. {ln.get('text', '')}")
    return "\n".join(rows)


def make_one(key, day, mode):
    WARNINGS.clear()
    stamp = day.strftime("%Y%m%d")
    work = WORK / f"{stamp}_{key}"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)

    script = script_writer.write_script(key)
    wav, spans, total = voice_maker.make_voice(script["lines"], work)
    pics = pictures.get_all(script["lines"], work)
    out = OUT / f"{stamp}_{key}.mp4"
    video_maker.make_video(script, pics, wav, spans, total, out, work)

    if mode == "test":
        title, _, _ = publisher.build_meta(script)
        cap = f"🧪 TEST (not uploaded) – {key}\n{title}\n🎤 {common.VOICE} {common.VOICE_RATE}\n" + "\n".join(WARNINGS[-4:])
        common.tg_video(out, cap, [])
        tg_text(script_as_text(script))
        return script

    vid, title = publisher.upload(script, out)
    publish_utc = slot_time_utc(day, key)
    publisher.send_for_approval(script, out, vid, title, publish_utc)
    script_writer.remember(script)
    script["video_id"] = vid
    script["publish_utc"] = publish_utc.isoformat()
    write_json(SCRIPTS / f"{stamp}_{key}.json", script)
    return script


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "tomorrow"
    only = sys.argv[2] if len(sys.argv) > 2 else ""

    if mode == "voices":
        try:
            import voice_test
            voice_test.run_voice_test()
        except Exception as e:
            traceback.print_exc()
            tg_error(e, "run.py voices")
            sys.exit(1)
        return

    if mode not in ("tomorrow", "today", "test"):
        print(__doc__)
        sys.exit(1)
    now = datetime.now(IST)
    day = now + timedelta(days=1) if mode == "tomorrow" else now
    keys = [k for k in SLOTS if not only or k == only]
    if not keys:
        print(f"Unknown series '{only}'. Use: {', '.join(SLOTS)}")
        sys.exit(1)

    done, failed = [], []
    for key in keys:
        log(f"\n===== {key} ({mode}, {day.strftime('%d %b')}) =====")
        try:
            make_one(key, day, mode)
            done.append(key)
        except Exception as e:
            traceback.print_exc()
            tg_error(e, f"run.py {mode} – series: {key}")
            failed.append(key)

    st = pictures.STATS
    tg_text(f"🐻 IDEAL KIDS {mode}: ✅ {len(done)} made"
            + (f", ❌ {len(failed)} failed ({', '.join(failed)})" if failed else "")
            + f"\n🖼 pictures – library {st['library']}, AI {st['cloudflare']}, "
              f"pixabay {st['pixabay']}, colour {st['colour']}")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
