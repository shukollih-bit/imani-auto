# Imani – automatic video maker and poster (free setup)

Makes and posts videos for the YouTube channel **Imani: Dialogje Islame** (@imanishqip), in Albanian, using only free services and copyright-free material.

> **Status:** the daily schedule is **on**. Every day it makes and posts, with no one needed:
> 1 long history video + a teaser Short of the same story (both public at **17:00**), and 1 full-surah recitation (public at **19:00**).

## What it makes

| Format | What it is | Length |
|---|---|---|
| `history` Short | An Islamic history story: animated maps (where/when) + cinematic scenes | 45–58 s, 9:16 |
| `reflection` Short | One Quran verse (word for word, Sherif Ahmeti + Arabic) + a short reflection | 40–55 s, 9:16 |
| `long` | A history episode in chapters | 6–8 min, 16:9 |
| `recitation` | A whole surah, recited ayah by ayah, with the Arabic and Albanian text of each ayah on screen | the length of the surah |

**Growth plan (since 27 Dec 2026, from the YouTube Studio numbers):** the channel is found through search, so
- **Titles** are the words people type ("Sure për ...", "Surja ...", "Historia e ...", "Dua për ..."). They are fixed in `recitations.json`, `topics_history.json` (`yt_title`, `yt_short`) and `topics_shorts.json`; the AI does not invent them.
- **What we follow:** what Albanians type into YouTube (Google Trends, 12 months to Dec 2026): "sure per femije / msysh", "rukje per femije / msysh / qetsim / gjum", then "surja el bekare", "namazi" (doubles in Ramadan), "lutje / dua per sherim". Istigfar, Jasin and Kehf are searched little.
- **Titles by search:** where it fits, one full surah is titled "Rukje për X | Surja Y" (gjumë, fëmijë, mësysh, shërim, qetësim, ankth, shtëpi); wishes such as marriage or pregnancy stay "Sure për X". The thumbnail says the same ("Dëgjojeni këtë për të larguar mësyshin"). One surah, one reciter, never mixed; never a promise of healing. `bekare_home` is the full El Bekare (about 2.5 h).
- **Prayers among the messages:** every second "Mesazh për ty" is a short prayer of the Prophet (a.s.) in Albanian with its source in the description.
- **Sunday + Wednesday:** one long history video with its teaser Short (17:00), stories of the prophets and the Quran first. Days: `config.json` -> `history_days`.
- **The other days:** one Short (12:00). Mon, Tue, Thu, Sat a **"Mesazh për ty"** (15-25 s: 5 handwritten sentences to the viewer, big in the middle, over one calm moving scene; no text model, 1 picture), Fri advice (`config.json` -> `daily_short`, texts in `topics_shorts.json`). Trial from 31 Dec 2026 against the 3 picture Shorts a week; `story` and `dua` are kept but not scheduled.
- **Every day:** one surah (19:00), with a thumbnail that says everything without the title: a lead-in, the need in huge yellow letters and what to do in a red strip (`thumb` in `recitations.json`; the same for history in `topics_history.json`), beside a person seen from behind (`imani/scenes.py` THUMB, `imani/thumbs.py`). A question or a call to listen, never a promise in Allah's name.
- **Shorts open with a fixed hook** (`hook` in `topics_shorts.json` and `topics_history.json`: the spoken first sentence and the big text on the first frame). The AI writes only what follows (`KEEP` in `imani/story.py`). Numbers: **Actions -> Channel numbers and Short scripts**.
- To look without posting: **Actions -> Test the new thumbnails + daily Short**.

**How every surah video is built (since 24 Dec 2026):**
1. The same short welcome (`voice/kanali_hyrje.mp3`) and goodbye (`voice/kanali_mbyllje.mp3`), Speko voice Driton in Gheg, made **once** and reused; no credits are spent per video. To change them, edit `tools/channel_voice.py`, delete the mp3 and run **Surah setup**.
2. The text is on screen exactly when it is recited: the recording is listened to once (`imani/listen.py`, free) and the times are kept in `state/ayah_times.json`. If the text cannot be matched well, no video is made.
3. One new nature scene per surah from Cloudflare, always in the same colour style but at different times of day (`imani/scenes.py`), turned into a moving loop (`imani/living.py`). If the Cloudflare allowance is used up, Google makes the picture; if that fails too, the palm loop is used.
4. To look at one without posting: **Actions → Test surah (nothing is posted)**.

Recitation themes (`recitations.json`): 30 themes, one each day in turn (long-form only), e.g. `maryam_pregnancy`, `junus_shifa` (health), `waqiah_rizq`, `talak_rizq`, `taha_anxiety`, `mulk_sleep`, `furkan_marriage`, `feth_success`. Audio only from the approved no-claim library (`quran_library.json`).

Style references: @ilmwell (map documentaries), Sunday Roast (cinematic scenes, Montserrat captions), TrueTube.

### Daily schedule: three styles, never mixed

| Style | Video | Look | Goes public (Belgrade time) |
|---|---|---|---|
| **Hira** | 1 history Short (9:16, ~50 s), its own story | maps + painted cinematic scenes, natural vivid colours (no golden-hour look) | 12:00 |
| **Ebabil** | 1 long history video (16:9, 5–8 min) | flat 2D storybook illustrations, faceless figures, no maps, numbered chapter header + progress bar | 17:00 |
| **Ebabil** | its teaser Short (9:16, 45–60 s), same story; description links to the long video | same illustrations | 17:00 |
| **Sure** | a whole surah from the approved library (16:9) | one calm moving nature scene in the palm video's colours | 19:00 |

Three jobs run side by side (ebabil, hira, recitation): a problem in one never stops the others. Hira and Ebabil never tell the same story the same day (Ebabil takes the next topic in line, Hira the one after).

The run wakes every 2 hours (06:17–22:17, GitHub often starts scheduled runs late); `plan.py` makes only what is not on YouTube yet today, so a part that failed is tried again at the next wake-up. The history pair and the recitation run as two separate jobs: a problem in one never stops the other. Uploads go up **private with a scheduled publish time**; if that time has already passed, the video goes public at once.

## How a video is made

1. **Topic** from `topics_history.json` or `topics.json`; recently used topics are skipped (`state/history.json`).
2. **Script**, scene by scene, by an AI text model, then a second AI pass checks facts, removes invented quotes or hadiths and fixes the Albanian. Quran verses are always fetched word for word, never written by the AI.
3. **Voice**: **only Speko** (`SPEKO_API_KEY`, `config.json → voice`, now `besnik`). Text goes in short pieces with patient retries; if Speko's main voice keeps timing out, the whole video is made again with Speko's backup voice (never two voices in one video). Without `SPEKO_API_KEY` nothing is made.
4. **Pictures**: maps (Natural Earth) and AI scene images.
5. **Captions** in Montserrat ExtraBold with key words highlighted; hooks in Lora serif.
6. **Sound**: generated rain, ocean, wind or stream. No music.
7. **Posting**: SEO title, description, tags, hashtags, thumbnail, AI-content label, scheduled time.

### Free services used

| Job | Service | Notes |
|---|---|---|
| Script text | GitHub Models `openai/gpt-4.1` | Free with the workflow's own `GITHUB_TOKEN`. If it fails: Cloudflare `llama-3.3-70b`, then `gpt-4o-mini`. |
| Images | Cloudflare Workers AI `flux-1-schnell`, 4 steps | |
| Image safety check | Cloudflare `llama-4-scout` (backup: `gemma-3-12b`) | |
| Voice | Speko (router.speko.dev) | The only voice. edge-tts and Azure are not used. |
| Maps | Natural Earth | Public domain |
| Recitation audio | King Fahd Complex recordings via everyayah.com | Free for general use incl. broadcasting; credit is added to the description |

**Cloudflare limit:** 10,000 free "neurons" a day, reset at 00:00 UTC. If they run out, the run stops and nothing is posted.

## Never shown: prophets, Sahaba, angels or God

1. The AI is told the rule, and image descriptions naming such figures are replaced with safe scenes.
2. Every image prompt asks for no faces: people only as small silhouettes or seen from behind.
3. An AI vision check looks at every finished image and rejects winged or haloed figures, faces where the eyes, nose and mouth can be seen, or readable text. If a picture is rejected, the next try uses the scene's place with no people, then a safe stock scene. **A rejected picture is never used**; if all 3 tries fail, an offline backup picture is used instead.

## Running it by hand

GitHub → **Actions** → **Imani auto videos** → **Run workflow**:

| Field | Meaning |
|---|---|
| kind | `short`, `long`, `both` or `recitation` |
| count | how many |
| format | empty = weekly plan, or `history` / `reflection` |
| theme | recitation only (empty = next theme) |
| upload | `no` = only make it (download it from the run to watch first); `yes` = also upload to YouTube |

Every run keeps a copy of its videos for 30 days (bottom of the run page, "Artifacts").

**Post finished videos in a row** uploads every finished video from earlier runs that is not on YouTube yet, one after another, *gap* hours apart, starting at *start* (Belgrade time).

`state/history.json` (used topics) and `state/uploads.json` (what was posted) are saved after each run. If two runs save at the same moment, `merge_state.py` combines both instead of failing.

## Accounts and secrets

GitHub secrets (Settings → Secrets and variables → Actions):

| Secret | Used for |
|---|---|
| `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN` | images, safety check, backup text model |
| `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN` | uploading to YouTube |
| `SPEKO_API_KEY` | the voice (required) |
| `GEMINI_API_KEY`, `GOOGLE_API_KEY` | not used any more since 30 Dec 2026: Google was billed to a card (can be deleted). Pictures come only from free services |

Google side: Cloud project "Imani Auto" (hirashukolli1@gmail.com) with YouTube Data API v3 on; OAuth app **In production**, Web client "Imani uploader". Privacy policy: https://gist.github.com/shukollih-bit/5b531833afd00cbcf723249675174f70

To make a new YouTube refresh token: `pip install requests`, then `python get_token.py`, and save the 3 values it prints as the secrets above.

## If something goes wrong

Look at Actions → the run → logs of **Generate videos** and **Upload to YouTube**.

| Log says | Meaning / fix |
|---|---|
| `locked` / video stays private | Google wants an API audit: fill in the YouTube API Services Audit and Quota Extension Form. Until then, upload by hand. |
| thumbnail error | Verify the channel by phone: youtube.com/verify |
| `quotaExceeded` | YouTube's daily API limit; try again tomorrow |
| `daily free allowance used up` | Cloudflare limit; resets 00:00 UTC |
| `[llm] github:openai/gpt-4.1 failed` | The backup text model was used instead; the video is still made |
| `[imagegen] all tries rejected` | One backup picture was used; check that scene |

## Customize

| What | Where |
|---|---|
| Format per day | `config.json → weekly_plan` |
| History topics + facts | `topics_history.json` (`anchors` = facts the script must respect) |
| Quran themes + verses | `topics.json` |
| Recitation themes, reciters | `recitations.json` |
| Places on maps | `imani/places.py` |
| Voice, speed | `config.json → voice, voice_rate` |
| Background sound | `config.json → ambience, ambience_volume` |
| Publish times, playlists | `config.json → youtube` |
| Script AI model | `config.json → script_model` |
| Image safety check on/off | `config.json → image_vision_check` |

## Copyright

| Part | Status |
|---|---|
| Maps (Natural Earth) | Public domain |
| AI images (FLUX.1 schnell via Cloudflare) | Generated for the channel; the model licence allows commercial use |
| Voice, sound, captions, scripts | Made by the pipeline |
| Fonts: Montserrat, Lora, Amiri | Open Font License |
| Arabic Quran text (Tanzil) | With credit, unchanged |
| Albanian translation (Sherif Ahmeti, via Tanzil) | Non-commercial only. If the channel is monetized, ask the publisher for permission |
| Recitations (King Fahd Complex) | Free for general use incl. broadcasting, with credit |

## Test without keys or posting

```
pip install -r requirements.txt
python run.py short --demo --format history      # placeholder images, no voice
python upload.py --dry-run                        # shows exactly what would be posted
```
