# Imani – automatic video maker and poster (free setup)

Makes **and posts** videos for **Imani: Dialogje Islame**, in the style of top Islamic history channels:
animated documentary maps, cinematic scenes, a strong hook, captions with highlighted key words.

| When | What | Goes public |
|---|---|---|
| Every day | 1 Short (9:16): **history story** most days, **Quran reflection** Wed + Fri | 18:00 |
| Every Friday | 1 long video (16:9, 6–8 min): history episode with chapters | 19:30 |

## How a video is made

1. **Topic:** a history topic from `topics_history.json` (Hijra, Andalus, Xhamia e Mbretit, Ethem Beu, Shqipëria 1967…) or a Quran theme from `topics.json`. Recently used topics are skipped.
2. **Script, scene by scene (Gemini, free):** a hook headline, then 1–2 sentences per scene with a new picture every 3–5 seconds. A **second AI pass** checks the facts, removes any invented quotes or hadiths, and fixes the Albanian. Quran verses are always fetched word for word (Sherif Ahmeti + Arabic), never written by the AI.
3. **Voice (Azure, free):** Albanian neural voice. Captions show years as digits ("1461"); the voice says them in words.
4. **Pictures:**
   - **Maps:** NASA satellite terrain in a dark teal grade, countries highlighted in gold, animated gold routes, place names, and a big gold year.
   - **Cinematic scenes:** AI images (Cloudflare, free) with slow camera movement.
5. **Never shown:** prophets, Sahaba, angels or God. Three safety layers:
   - the AI is told the rule;
   - image descriptions that mention such figures are replaced with safe scenes;
   - an AI vision check rejects any finished image with winged figures, visible faces or text.
6. **Text styles:**
   - captions in Montserrat ExtraBold, with key words on a white box;
   - hooks and long-video thumbnails in Lora serif, with key words in gold.
7. **Sound:** generated rain, ocean, wind or stream sound. No music, no copyright.
8. **Posting:** SEO title, description (chapters, hashtags, subscribe link), tags, designed thumbnail, AI-content label, and a scheduled time.

## Free accounts you need

| Key (GitHub secret) | Where | Free amount |
|---|---|---|
| `GEMINI_API_KEY` | aistudio.google.com → *Get API key* | free tier |
| `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION` | portal.azure.com → **Speech** resource → tier **Free F0** | 500,000 characters/month |
| `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN` | dash.cloudflare.com → *Workers AI* → *Use REST API* → create a token with **Workers AI** permission; the Account ID is shown on the same page | 10,000 "neurons"/day ≈ 170 images/day |
| `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN` | see *Connect YouTube* below | free |

A Short uses about 6–8 images and a long video about 35–45, so the free image allowance is enough.
**Fridays use the most:** the Short and the long video together need about 50 images, still well under the limit.

## Connect YouTube (once, ~20 minutes)

1. **Verify your channel by phone:** youtube.com/verify. Custom thumbnails need this.
2. **Create a Google Cloud project:** console.cloud.google.com → *New project*.
3. **Turn on the API:** *APIs & Services → Library → YouTube Data API v3 → Enable*.
4. **Set up the login screen:** *OAuth consent screen* → **External** → add yourself as a test user → **Publish app**. The status must say *In production*; in "Testing" the login expires every 7 days.
5. **Create the login key:** *Credentials → Create credentials → OAuth client ID → Desktop app → Download JSON*. Rename the file to `client_secret.json`.
6. **On your computer:**
   ```
   pip install requests
   python get_token.py
   ```
   A browser opens: log in, choose the Imani channel and allow access. The script prints 3 values.
7. **Add those 3 values as GitHub secrets.**

### If videos stay private

YouTube may lock uploads from new API projects to private. `upload.py` checks every video after upload. If one is locked, the run fails and GitHub emails you.

The fix is free: fill in the *YouTube API Services – Audit and Quota Extension Form* (support.google.com/youtube/contact/yt_api_form) and describe your app as "a private tool that uploads my own channel's videos". Until it's approved, download the videos from the Actions run and upload them by hand, using `metadata.json`.

## Setup on GitHub

1. Create a **private** repository and upload this folder.
2. Add all the secrets above: *Settings → Secrets and variables → Actions*.
3. Go to *Actions → Imani auto videos → Run workflow* to test. You can pick `short` or `long` and, optionally, a format (`history` or `reflection`).

**First run:** it downloads the NASA map data once (about 70 MB) and saves it for later runs. Every run also keeps a copy of its videos for 30 days.

## Customize

| What | Where |
|---|---|
| Which format on which day | `config.json` → `weekly_plan` |
| History topics + facts | `topics_history.json`. `anchors` are facts the script must respect |
| Quran themes + verses | `topics.json` |
| Places that can appear on maps | `imani/places.py` |
| Voice, speed | `config.json` → `voice`, `voice_rate` |
| Background sound | `config.json` → `ambience`, `ambience_volume` |
| Publish times, playlists | `config.json` → `youtube` |
| Image safety check on/off | `config.json` → `image_vision_check` |

## Copyright

| Part | Status |
|---|---|
| Maps: NASA Blue Marble, Natural Earth | ✅ Public domain |
| AI images (FLUX.1 schnell via Cloudflare) | ✅ Generated for you; the model's licence allows commercial use |
| Voice (Azure), sound, captions, scripts | ✅ |
| Fonts: Montserrat, Lora, Amiri | ✅ Open Font License (licence files in `fonts/`) |
| Arabic Quran text (Tanzil) | ✅ With credit, unchanged |
| **Albanian translation (Sherif Ahmeti, via Tanzil)** | ⚠️ Non-commercial only. If you monetize, ask the publisher for permission. Used only in reflection videos |

## Test without keys or posting

```bash
pip install -r requirements.txt
python run.py short --demo --format history     # placeholder images + stand-in map, no voice
python run.py short --demo --format reflection
python upload.py --dry-run                       # shows exactly what would be posted
```
