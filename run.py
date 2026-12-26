#!/usr/bin/env python3
"""Imani auto-video generator.

  python run.py short                      # today's Short (format from config.json → weekly_plan)
  python run.py long                       # long video
  python run.py short --format history     # force a format: history | reflection
  python run.py short --count 3
  python run.py short --demo               # offline test: no keys, placeholder images/map/voice

Keys: SPEKO_API_KEY (the only voice), GITHUB_TOKEN / Cloudflare (scripts),
CLOUDFLARE_ACCOUNT_ID + CLOUDFLARE_API_TOKEN (images). All have free tiers.
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from imani import pipeline, quran, story  # noqa: E402


class LLM:
    def __init__(self, model):
        self.model = model

    def history(self, topic, kind, teaser=False, style="ebabil"):
        return story.write_history(self.model, topic, kind, teaser=teaser, style=style)

    def reflection(self, theme, verse, kind):
        return story.write_reflection(self.model, theme, verse, kind)

    def advice(self, item):
        return story.write_advice(self.model, item)

    def dua(self, item, verse):
        return story.write_dua(self.model, item, verse)


# ---------------- offline demo ----------------
def demo_speak(text, voice, rate, out_mp3):
    from imani.tts import _estimate_words
    dur = max(1.2, len(text) * 0.065)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"anullsrc=r=24000:cl=mono:d={dur}",
                    "-c:a", "libmp3lame", str(out_mp3)], check=True)
    return _estimate_words(text, dur), dur


DEMO_HISTORY = {
    "title": "Xhamitë më të vjetra në trojet shqiptare",
    "seo_keyword": "xhamitë e vjetra shqiptare",
    "description": "Xhamitë e vjetra shqiptare ruajnë pesë shekuj histori. Nga Prishtina në Prizren e Tiranë.",
    "tags": ["xhamitë e vjetra", "historia islame shqip", "xhamia e mbretit", "ethem beu"],
    "hashtags": ["historia", "xhamia", "kosova"],
    "thumbnail_text": "Xhamia që ka parë *5 shekuj*",
    "slug": "xhamite-me-te-vjetra-demo",
    "scenes": [
        {"headline": "Kjo xhami në *Prishtinë* ka mbi *550 vjet*",
         "narration": "Në zemër të Prishtinës qëndron një xhami që ka parë më shumë se pesë shekuj histori.",
         "highlight": "pesë shekuj", "visual": {"type": "image", "prompt": "old Ottoman stone mosque with a lead dome in a Balkan town at dawn"}},
        {"narration": "Në shekullin e katërmbëdhjetë, Perandoria Osmane arriti në Ballkan.",
         "highlight": "Perandoria Osmane", "visual": {"type": "map", "places": ["edirne", "kosovo_field"], "route": ["edirne", "kosovo_field"], "zoom": "region", "year": "1389"}},
        {"narration": "Në vitin 1461, në Prishtinë u ndërtua Xhamia e Mbretit.",
         "highlight": "Xhamia e Mbretit", "visual": {"type": "map", "places": ["prishtina", "prizren", "peja"], "highlight": ["Kosovo"], "zoom": "close", "year": "1461"}},
        {"narration": "Kupola e saj e madhe u bë simbol i qytetit.",
         "highlight": "simbol i qytetit", "visual": {"type": "image", "prompt": "interior of a great stone dome with hanging oil lamps, light beams"}},
        {"narration": "Më vonë, Prizreni mori Xhaminë e Sinan Pashës, pranë lumit Lumbardh.",
         "highlight": "Sinan Pashës", "visual": {"type": "image", "prompt": "Ottoman mosque with a slender minaret beside a mountain river and stone bridge"}},
        {"narration": "Në Tiranë, Xhamia e Ethem Beut nisi të ndërtohej në vitin 1789.",
         "highlight": "Ethem Beut", "visual": {"type": "map", "places": ["tirana", "durres", "shkoder"], "highlight": ["Albania"], "zoom": "close", "year": "1789"}},
        {"narration": "Muret e saj janë zbukuruar me piktura të rralla pemësh, urash dhe ujëvarash.",
         "highlight": "piktura të rralla", "visual": {"type": "image", "prompt": "ornate painted mosque wall frescoes with trees and waterfalls, warm lamp light"}},
        {"narration": "Këto xhami nuk ishin vetëm vende faljeje, por qendra dijeje dhe bashkimi.",
         "highlight": "qendra dijeje", "visual": {"type": "image", "prompt": "people seen from behind walking toward a mosque at sunset, long shadows"}},
        {"narration": "Cilën xhami të vjetër ke vizituar ti? Shkruaje në komente.",
         "highlight": "në komente", "visual": {"type": "image", "prompt": "minaret silhouette against a starry night sky"}},
    ],
}

DEMO_REFLECTION = {
    "title": "Durimi në Islam: kur të rëndohet zemra",
    "seo_keyword": "durimi në islam",
    "description": "Durimi në Islam është forca e zemrës. Një kujtesë e shkurtër.",
    "tags": ["durimi në islam", "sabri"], "hashtags": ["durimi", "sabri", "namazi"],
    "thumbnail_text": "Allahu është *me ty*", "slug": "durimi-demo",
    "scenes": [
        {"headline": "Kur gjithçka *rëndon*, kujto këtë", "narration": "A je lodhur nga provat e jetës dhe ndihesh vetëm?",
         "highlight": "ndihesh vetëm", "visual": {"type": "image", "prompt": "lone figure seen from behind on a hill at dusk"}},
        {"narration": "", "visual": {"type": "verse", "prompt": "calm mosque interior with soft lamp light"}},
        {"narration": "Durimi nuk është dobësi. Është forca e zemrës që beson.", "highlight": "forca e zemrës",
         "visual": {"type": "image", "prompt": "single oil lamp glowing in a dark stone room"}},
        {"narration": "Kur të rëndohet dita, merr abdes dhe falu.", "highlight": "merr abdes",
         "visual": {"type": "image", "prompt": "water flowing from an old stone fountain in a mosque courtyard"}},
        {"narration": "Shpërndaje këtë me dikë që ka nevojë sot.", "highlight": "ka nevojë",
         "visual": {"type": "image", "prompt": "sunrise over misty mountains"}},
    ],
}


class DemoLLM:
    def history(self, topic, kind, teaser=False, style="ebabil"):
        return DEMO_HISTORY

    def reflection(self, theme, verse, kind):
        return DEMO_REFLECTION

    def advice(self, item):
        return DEMO_HISTORY

    def dua(self, item, verse):
        return DEMO_REFLECTION


DEMO_VERSE = {"ref": "2:153", "surah": 2, "ayah": 153, "surah_name": "Al-Baqara",
              "arabic": "يَٰٓأَيُّهَا ٱلَّذِينَ ءَامَنُوا۟ ٱسْتَعِينُوا۟ بِٱلصَّبْرِ وَٱلصَّلَوٰةِ ۚ إِنَّ ٱللَّهَ مَعَ ٱلصَّٰبِرِينَ",
              "albanian": "O ju që keni besuar, kërkoni ndihmë me durim e me të falur, se vërtetë All-llahu është me durimtarët."}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["short", "long", "both", "hira", "daily", "recitation"])  # both = long first, then its teaser Short
    ap.add_argument("--theme", help="recitation theme id from recitations.json (empty = next one)")
    ap.add_argument("--format", choices=["history", "reflection"])
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--out", default=str(ROOT / "out"))
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--topic", help="history topic id from topics_history.json (empty = next in line)")
    ap.add_argument("--remake", action="store_true",
                    help="a replacement for a broken video: not counted as today's daily video")
    args = ap.parse_args()

    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    kinds = ["long", "short"] if args.kind == "both" else [args.kind]
    if args.demo:
        os.environ["IMANI_OFFLINE"] = "1"
        quran.get_verse = lambda *a, **k: DEMO_VERSE
        llm, speak = DemoLLM(), demo_speak
    else:
        from imani import tts
        llm, speak = LLM(cfg["script_model"]), tts.speak
    def with_voice_backup(job):
        """Speko's main voice timed out again and again: make the whole video once more with the
        backup Speko voice (never a mix of two voices in one video, never a non-Speko voice)."""
        if args.demo:
            return job()
        from imani import tts
        try:
            return job()
        except tts.SpekoUnavailable as e:
            print(f"::warning::{e} - making this video again with the backup Speko voice")
            tts.USE_BACKUP = True
            try:
                return job()
            finally:
                tts.USE_BACKUP = False

    if args.kind == "recitation":
        from imani import recitation
        for _ in range(args.count):
            with_voice_backup(lambda: recitation.make(cfg, speak, args.out, theme_id=args.theme or None))
        return
    if args.kind == "daily":   # the one Short of the day: Quran story, advice or dua (topics_shorts.json)
        for _ in range(args.count):
            with_voice_backup(lambda: pipeline.make_video("short", cfg, llm, speak, args.out, demo=args.demo,
                                                          style="daily", topic=args.topic, remake=args.remake))
        return
    topic = None
    if args.topic:
        topic = next((t for t in json.loads((ROOT / "topics_history.json").read_text(encoding="utf-8"))["topics"]
                      if t["id"] == args.topic), None)
        if topic is None:
            sys.exit(f"unknown topic {args.topic}")
        args.format = "history"
    if args.kind == "hira":   # the geography history Short (Hira style)
        for _ in range(args.count):
            with_voice_backup(lambda: pipeline.make_video("short", cfg, llm, speak, args.out, demo=args.demo,
                                                          fmt="history", style="hira", topic=topic, remake=args.remake))
        return
    for kind in kinds:   # short / long / both = the Ebabil style (long video + its teaser Short)
        for _ in range(args.count):
            with_voice_backup(lambda: pipeline.make_video(kind, cfg, llm, speak, args.out, demo=args.demo,
                                                          fmt=args.format, style="ebabil", topic=topic,
                                                          remake=args.remake))


if __name__ == "__main__":
    main()
