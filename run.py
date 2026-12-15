"""
IDEAL KIDS Tamil – main robot.

LONG SHOW (the main thing now):
python run.py show               -> make the next Gundu Show (about 10 min), upload PRIVATE,
                                    send a small preview to Telegram with Approve / Reject
python run.py showtest           -> make the show, send preview + script to Telegram, NO upload

SHORTS (old, kept for later):
python run.py tomorrow           -> tomorrow's 2 Shorts, upload private, send to Telegram
python run.py today              -> same, for today's slots
python run.py test [learn|story] -> make a Short only, send preview + script text (no upload)

FOOTAGE SHOW (new: real moving clips from Pixabay, Tamil voice, no mascot):
python run.py footage            -> make the next episode (4-5 min), upload PRIVATE, send preview to Telegram
                                    with Approve / Reject
python run.py footagetest        -> make it, send preview + Tamil script to Telegram, NO upload

python run.py voices             -> send the same Tamil sample in every free Tamil voice to Telegram
"""
import shutil
import sys
import traceback
from datetime import datetime, timedelta

import common
from common import (DATA, IST, OUT, SLOTS, WARNINGS, WORK, log, slot_time_utc, tg_error, tg_text,
                    write_json)
import pictures
import publisher
import script_writer
import video_maker
import voice_maker

SCRIPTS = DATA / "scripts"
SCRIPTS.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------- Shorts (old)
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
    pics = pictures.get_all(script["lines"], work, use_library=(key == "learn"))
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


# ---------------------------------------------------------------- Gundu Show (long)
def send_long_text(text):
    """Telegram messages are limited to 4000 characters: send in parts."""
    part = ""
    for row in text.split("\n"):
        if len(part) + len(row) > 3500:
            tg_text(part)
            part = ""
        part += row + "\n"
    if part.strip():
        tg_text(part)


def make_show(day, mode):
    import audio_mixer
    import music_fetch
    import show_video
    import show_writer

    WARNINGS.clear()
    stamp = day.strftime("%Y%m%d")
    work = WORK / f"{stamp}_show"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)

    tracks = music_fetch.ensure_music()
    script = show_writer.write_show()
    lines = script["lines"]

    wav, spans, total = voice_maker.make_voice(lines, work)
    minutes = total / 60
    if not 8 <= minutes <= 16:
        common.warn("W405", f"video is {minutes:.1f} minutes")
    script["chapters"] = show_writer.chapters(lines, spans)

    pics = pictures.get_scenes(lines, work)
    mix = audio_mixer.make_mix(wav, total, lines, spans, tracks, work / "mix.wav")
    out = OUT / f"{stamp}_show.mp4"
    show_video.make_show_video(script, pics, mix, spans, total, out, work)
    preview = show_video.make_preview(out, OUT / f"{stamp}_show_preview.mp4", total)

    title, _, _ = publisher.build_meta(script)
    if mode == "showtest":
        cap = (f"🧪 SHOW TEST (not uploaded) – {minutes:.1f} min\n{title}\n"
               f"🎤 {common.VOICE}  🎵 music {len(tracks)}/3\n" + "\n".join(WARNINGS[-4:]))
        common.tg_video(preview, cap, [])
        send_long_text(show_writer.script_as_text(script))
        return script

    vid, title = publisher.upload(script, out)
    publish_utc = slot_time_utc(day, "show")
    publisher.send_for_approval(script, preview, vid, title, publish_utc)
    show_writer.remember_show(script)
    script["video_id"] = vid
    script["publish_utc"] = publish_utc.isoformat()
    write_json(SCRIPTS / f"{stamp}_show.json", script)
    return script


def run_show(mode):
    day = datetime.now(IST) + timedelta(days=1)
    log(f"\n===== Gundu Show ({mode}, {day.strftime('%d %b')}) =====")
    try:
        script = make_show(day, mode)
    except Exception as e:
        traceback.print_exc()
        tg_error(e, f"run.py {mode}")
        sys.exit(1)
    st = pictures.STATS
    tg_text(f"🐻 IDEAL KIDS {mode}: ✅ made – {script['title_ta']}\n"
            f"🖼 pictures – library {st['library']}, AI {st['cloudflare']}, "
            f"pixabay {st['pixabay']}, cards {st['card']}")


# ---------------------------------------------------------------- Footage show (real clips)
def make_footage(day, mode):
    import audio_mixer
    import footage_fetch
    import footage_video
    import footage_writer
    import music_fetch
    import show_video

    WARNINGS.clear()
    stamp = day.strftime("%Y%m%d")
    work = WORK / f"{stamp}_footage"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)

    tracks = music_fetch.ensure_music()
    index, ep = footage_writer.next_episode()
    log(f"[footage] episode {index + 1}: {ep['theme_en']}: {', '.join(i['id'] for i in ep['items'])}")
    items = footage_fetch.fetch_items(ep["items"], work)        # skips bad items (W410), E410 if < 6 left
    script = footage_writer.write_footage(ep, items)
    lines = script["lines"]

    wav, spans, total = voice_maker.make_voice(lines, work, rate="+10%", gap=0.3)   # quick, short gaps
    minutes = total / 60
    if not 3.5 <= minutes <= 6:
        common.warn("W412", f"video is {minutes:.1f} minutes")
    script["chapters"] = footage_writer.chapters(lines, spans, total)

    mix = audio_mixer.make_mix(wav, total, lines, spans, tracks, work / "mix.wav")
    out = OUT / f"{stamp}_footage.mp4"
    footage_video.make_footage_video(script, items, mix, spans, total, out, work)
    preview = show_video.make_preview(out, OUT / f"{stamp}_footage_preview.mp4", total)
    script["minutes"] = round(minutes, 2)
    script["clips"] = sum(len(i["windows"]) for i in items)

    title, _, _ = publisher.build_meta(script)
    skipped = len(ep["items"]) - len(items)
    if mode == "footagetest":
        cap = (f"🧪 FOOTAGE TEST (not uploaded) – {minutes:.1f} min\n{title}\n"
               f"🎬 {len(items)} items with clips, {skipped} skipped  🎵 music {len(tracks)}/3\n"
               + "\n".join(WARNINGS[-4:]))
        common.tg_video(preview, cap, [])
        send_long_text(footage_writer.script_as_text(script))
        return script

    vid, title = publisher.upload(script, out)
    publish_utc = slot_time_utc(day, "footage")
    publisher.send_for_approval(script, preview, vid, title, publish_utc)
    footage_writer.remember_index(script)
    script["video_id"] = vid
    script["publish_utc"] = publish_utc.isoformat()
    write_json(SCRIPTS / f"{stamp}_footage.json", script)
    return script


def run_footage(mode):
    day = datetime.now(IST) + timedelta(days=1)
    log(f"\n===== Footage show ({mode}, {day.strftime('%d %b')}) =====")
    try:
        script = make_footage(day, mode)
    except Exception as e:
        traceback.print_exc()
        tg_error(e, f"run.py {mode}")
        sys.exit(1)
    tg_text(f"🎬 IDEAL KIDS {mode}: ✅ made – {script['title_ta']}\n"
            f"{len(script['items'])} items, {script['minutes']} min")


# ---------------------------------------------------------------- start
def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "show"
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

    if mode in ("footage", "footagetest"):
        run_footage(mode)
        return

    if mode in ("show", "showtest"):
        run_show(mode)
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
              f"pixabay {st['pixabay']}, cards {st['card']}")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
