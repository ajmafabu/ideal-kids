"""
IDEAL KIDS Tamil – voice test.
Reads the same Tamil sentences in every free Tamil voice and sends each
audio to Telegram, so the owner can choose the best one by ear.

Run on GitHub: Actions -> make videos -> mode: voices
"""
import asyncio
import time

from common import WORK, env, log, _tg

SAMPLE = ("வணக்கம் குட்டீஸ்! நான் உங்கள் நண்பன் குண்டு. "
          "இன்று அ, ஆ, இ கற்போம். அ என்றால் அணில். ஆ என்றால் ஆடு. இ என்றால் இலை. "
          "பசு நமக்கு பால் தரும். ஒன்று, இரண்டு, மூன்று! "
          "நாளை மீண்டும் சந்திப்போம்!")

# (number, voice, rate, description)
VOICES = [
    (1, "ta-IN-PallaviNeural", "-8%", "India – female (current)"),
    (2, "ta-IN-PallaviNeural", "+0%", "India – female, normal speed"),
    (3, "ta-IN-ValluvarNeural", "+0%", "India – male"),
    (4, "ta-LK-SaranyaNeural", "+0%", "Sri Lanka – female"),
    (5, "ta-LK-KumarNeural", "+0%", "Sri Lanka – male"),
    (6, "ta-MY-KaniNeural", "+0%", "Malaysia – female"),
    (7, "ta-MY-SuryaNeural", "+0%", "Malaysia – male"),
    (8, "ta-SG-VenbaNeural", "+0%", "Singapore – female"),
    (9, "ta-SG-AnbuNeural", "+0%", "Singapore – male"),
]


async def _say(text, voice, rate, path):
    import edge_tts
    await edge_tts.Communicate(text, voice, rate=rate).save(str(path))


def run_voice_test():
    folder = WORK / "voices"
    folder.mkdir(parents=True, exist_ok=True)
    chat = env("TELEGRAM_CHAT_ID")
    _tg("sendMessage", chat_id=chat,
        text="🎤 IDEAL KIDS voice test\nSame Tamil sentences in each voice. "
             "Listen and tell Claude the NUMBER you like best.\n\nText:\n" + SAMPLE)
    for num, voice, rate, desc in VOICES:
        path = folder / f"voice{num}.mp3"
        try:
            asyncio.run(_say(SAMPLE, voice, rate, path))
            with open(path, "rb") as f:
                _tg("sendAudio", chat_id=chat, title=f"{num}. {desc}",
                    performer="Ideal Kids", caption=f"{num}. {desc}\n{voice} {rate}",
                    files={"audio": (f"voice{num}.mp3", f, "audio/mpeg")})
            log(f"[voices] sent {num} {voice}")
        except Exception as e:
            log(f"[voices] {num} {voice} failed: {e}")
            _tg("sendMessage", chat_id=chat, text=f"{num}. {desc} – not available ({str(e)[:100]})")
        time.sleep(1)


if __name__ == "__main__":
    run_voice_test()
