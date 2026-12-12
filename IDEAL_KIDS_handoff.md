# IDEAL KIDS Tamil – YouTube Kids Autobot (handoff for a new chat)

Owner: Mohamed Abuthahir (basic coding; builds by directing AI). Wants one clear step at a time, simple words, full code.
Started: 12 Dec 2026. Sibling of the Wow World autobot (same method, separate accounts).

## 1. What it is
Tamil kids channel for ages 3–8, mascot **Gundu** (குண்டு), an original brown bear (yellow cap, green T-shirt with "அ").
Gundu is FIXED artwork (brand/gundu/*.png, made by brand/gundu.py), never AI-drawn, so he looks the same every time.
Pipeline: topic bank → Gemini Tamil script → Gemini "teacher review" (spelling, facts, safety) → own checks →
edge-tts Tamil voice → pictures (library → Cloudflare FLUX → Pixabay illustration → colour card) →
video (Pillow frames + FFmpeg/libass Tamil captions) → upload PRIVATE + Made for Kids → Telegram Approve/Reject → scheduled public.

## 2. Accounts
- YouTube: **Ideal Kids Tamil**, handle **@IdealKidsTamil**, channel ID **UCkQQo4LBRH5jSY0jPo23hnA**. Phone-verified. Channel set "Made for Kids".
- Google account: **idealkidstamil@gmail.com** (always use Incognito).
- Google Cloud project: **ideal-kids-autobot** – YouTube Data API v3; Auth Platform app "Ideal Kids Autobot", External, In production, no logo (avoids brand check); OAuth client Desktop "Ideal Kids Desktop".
- Gemini key: AI Studio with idealkidstamil account (own free quota).
- GitHub: **ajmafabu/ideal-kids** (PUBLIC – free Actions minutes). Website via Pages: https://ajmafabu.github.io/ideal-kids/ (+ privacy.html, terms.html).
- Telegram bot: **@Idealkidsapproverbot** ("Ideal Kids Approver"). Same chat ID as other bots.
- Cloudflare: SAME account as Wow World (shared ~60 FLUX pictures/day). Worker: **ideal-kids-doorbell** (to create).
- Voice: edge-tts ta-IN-ValluvarNeural (Indian male, chosen by ear in voice test), rate +0%, pitch +0Hz. Pallavi mispronounced. `python run.py voices` sends all Tamil voices to Telegram.

## 3. Schedule (India time)
- 8:00 AM "learn" Short (letters, numbers, colours, shapes, animals, fruits, vegetables, vehicles, body) – walks through topics.py LEARN in order.
- 6:30 PM "story" Short (moral story / good habit from topics.py STORY_VALUES, no repeat for 30 days).
- Cloudflare cron `0 14 * * *` (7:30 PM IST) → "make videos" mode tomorrow → 2 videos to Telegram.
- Planned later: Sunday long video (10–15 min) built from the week's saved scripts (data/scripts) + library pictures. Then English and Hindi channels (separate channels).

## 4. Files (repo root)
common.py (settings, error codes, Gemini auto model discovery, Telegram, YouTube) · topics.py · script_writer.py · voice_maker.py ·
pictures.py · video_maker.py · publisher.py · approver.py · run.py (`python run.py tomorrow|today|test [learn|story]`) · get_token.py ·
brand/gundu/*.png + brand/gundu.py · data/history.json, data/scripts/, data/library/ (committed back by the workflow) ·
.github/workflows/autobot.yml ("make videos") + approver.yml ("check approvals") · cloudflare/worker.js · index/privacy/terms.html, gundu.png.

## 5. Error codes (sent to Telegram with a GitHub log link)
E101 Gemini model/key · E102 Gemini limit · E103 script checks failed · E104 teacher review said no ·
E201 voice · E301 all pictures failed (colour cards) · W302 Pixabay backup used · E401 FFmpeg · E402 Gundu files missing ·
E501 upload · E502 token expired → run get_token.py again · E503 YouTube quota · E601 Telegram · E602 approve · E900 missing secret · E999 unknown.

## 6. Secrets (names only)
GitHub (ajmafabu/ideal-kids): GEMINI_API_KEY, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, YT_TOKEN_JSON, CF_ACCOUNT_ID, CF_AI_TOKEN, PIXABAY_API_KEY.
Worker ideal-kids-doorbell: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, GITHUB_TOKEN (fine-grained, repo ideal-kids, Actions read+write), GITHUB_REPO=ajmafabu/ideal-kids, TG_SECRET.
Local PC C:\Users\welcome\ideal-kids-autobot: client_secret.json, token.json (never upload).

## 7. Rules / lessons
- Made for Kids = law (COPPA): lower ad pay, no comments/notifications. Never ask kids to like/subscribe.
- YouTube July 2026: repetitive/mass-produced AI content can't be monetised → topic plan, teacher review, human approval, varied stories.
- Don't copy Masha's bear or any known character. Don't create extra accounts just for more free quota.
- Tamil text is drawn by libass (needs fonts-noto-core) – never by Pillow (Pillow breaks Tamil letters).
