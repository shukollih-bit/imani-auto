#!/usr/bin/env python3
"""Upload every finished video in out/ that hasn't been uploaded yet.

  python upload.py            # upload + schedule
  python upload.py --dry-run  # show what would be sent, upload nothing

For each video: upload → custom thumbnail → playlist → check it isn't locked private.
Scheduling: if today's publish time (config.json → youtube.publish_time) is still
ahead, the video is uploaded private and YouTube publishes it at that time.
"""
import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

LOG = ROOT / "state" / "uploads.json"


def publish_at(kind, ycfg, day_offset=0):
    """Today's publish time (+day_offset days for extra videos in a batch, so they go out one per day)."""
    tz = ZoneInfo(ycfg.get("timezone", "Europe/Belgrade"))
    hh, mm = map(int, ycfg["publish_time"][kind].split(":"))
    now = dt.datetime.now(tz)
    target = now.replace(hour=hh, minute=mm, second=0, microsecond=0) + dt.timedelta(days=day_offset)
    if target - now < dt.timedelta(minutes=15):
        if day_offset == 0:
            return None  # today's time already passed → publish immediately
        target += dt.timedelta(days=1)
    return target.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def body_for(meta, ycfg, when):
    status = {
        "privacyStatus": "private" if when else "public",
        "selfDeclaredMadeForKids": ycfg.get("made_for_kids", False),
        "containsSyntheticMedia": ycfg.get("contains_synthetic_media", True),
        "embeddable": True,
        "publicStatsViewable": True,
        "license": "youtube",
    }
    if when:
        status["publishAt"] = when
    return {
        "snippet": {
            "title": meta["title"],
            "description": meta["description"],
            "tags": meta["tags"],
            "categoryId": meta.get("categoryId", "27"),
            "defaultLanguage": ycfg.get("language", "sq"),
            "defaultAudioLanguage": ycfg.get("language", "sq"),
        },
        "status": status,
    }


def surah_video(log, n):
    """The long video of surah n: the chosen best one (surah_videos.json), else the newest that is already public."""
    f = ROOT / "surah_videos.json"
    best = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    if best.get(str(n)):
        return best[str(n)]
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return next((r["video_id"] for r in reversed(log) if r.get("surah") == n and r.get("video_id")
                 and (r.get("status") == "public" or (r.get("publish_at") or "9") <= now)), None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "out"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--start", help="post in a row from this local time, e.g. 2026-12-15T08:00")
    ap.add_argument("--gap-hours", type=float, default=2.0)
    args = ap.parse_args()

    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    ycfg = cfg["youtube"]
    folders = sorted(p for p in Path(args.out).glob("*") if (p / "metadata.json").exists() and not (p / "uploaded.json").exists())
    if not folders:
        print("Nothing to upload.")
        return

    yt = None
    if not args.dry_run:
        from imani.youtube import YouTube
        yt = YouTube()

    log = json.loads(LOG.read_text()) if LOG.exists() else []
    problems = []
    seen = {}
    n_done = 0
    # a surah theme comes back every week (Kehf) or after a few weeks with the same title: only a recent copy counts as posted
    recent = (dt.date.today() - dt.timedelta(days=5)).isoformat()
    posted = {r.get('title') for r in log if r.get('format') != 'recitation' or r.get('date', '') >= recent}
    private_only = os.environ.get("UPLOAD_PRIVATE") == "1"  # upload=private: keep it private, no schedule
    for folder in folders:
        meta = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
        from imani.writer import fix_all, has_broken_letters   # never post broken letters (Ã«)
        meta = fix_all(meta)
        if has_broken_letters(meta.get("title")) or has_broken_letters(meta.get("description")):
            print(f"::error::{folder.name}: broken letters in the title/description - not uploaded")
            continue
        kind = meta["kind"]
        if not private_only and meta["title"] in posted:
            print(f"skip (already on YouTube): {meta['title']}")
            continue
        if args.start:   # fixed slots: start, start+gap, start+2*gap ...
            tz = ZoneInfo(ycfg.get("timezone", "Europe/Belgrade"))
            slot = dt.datetime.fromisoformat(args.start).replace(tzinfo=tz) + dt.timedelta(hours=args.gap_hours * n_done)
            n_done += 1
            when = None if slot - dt.datetime.now(tz) < dt.timedelta(minutes=15) else \
                slot.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        else:
            slot_kind = "recitation" if meta.get("format") == "recitation" and "recitation" in ycfg.get("publish_time", {}) else kind
            if meta.get("style") == "hira" and "hira" in ycfg.get("publish_time", {}):
                slot_kind = "hira"
            if meta.get("style") == "daily" and "daily" in ycfg.get("publish_time", {}):
                slot_kind = "daily"
            when = publish_at(slot_kind, ycfg, seen.get(slot_kind, 0))
            seen[slot_kind] = seen.get(slot_kind, 0) + 1
        if private_only:
            when = None
            print("   (private only, not scheduled)")
        if meta.get("teaser") and meta.get("topic"):   # teaser Short: point to today's long video of the same story
            long_id = next((r["video_id"] for r in reversed(log) if r.get("topic") == meta["topic"]
                            and r.get("kind") == "long" and r.get("video_id")), None)
            if long_id and "youtu.be/" + long_id not in meta["description"]:
                meta["description"] = f"▶️ Historia e plotë: https://youtu.be/{long_id}\n\n" + meta["description"]
        if meta.get("link_surah"):   # Shorts and stories lead to the full surah
            sid = surah_video(log, meta["link_surah"])
            if sid and "youtu.be/" + sid not in meta["description"]:
                meta["description"] = f"📖 Surja e plotë: https://youtu.be/{sid}\n\n" + meta["description"]
        body = body_for(meta, ycfg, when)
        if private_only:
            body["status"]["privacyStatus"] = "private"
        print(f"\n▶ {meta['title']}  [{kind}]  publish: {when or 'now'}")
        if args.dry_run:
            print(json.dumps(body, ensure_ascii=False, indent=2))
            continue

        vid = yt.upload_video(folder / "video.mp4", body)
        print(f"  uploaded: https://youtu.be/{vid}")

        thumb_ok = False
        if (folder / "thumbnail.jpg").exists():
            try:
                thumb_ok = yt.set_thumbnail(vid, folder / "thumbnail.jpg")
            except Exception as e:
                print(f"  thumbnail skipped: {e}")

        pl = ycfg.get("playlists", {}).get(kind)
        if pl:
            try:
                yt.add_to_playlist(vid, pl)
            except Exception as e:
                print(f"  playlist skipped: {e}")

        st = yt.status(vid)
        locked = (not when) and not private_only and st.get("privacyStatus") == "private"
        if locked:
            problems.append(vid)
            print("  ⚠️ YouTube kept this video PRIVATE although it was sent as public. Your API project "
                  "probably needs YouTube's API audit (see README → 'If videos stay private').")

        rec = {"date": dt.datetime.now(ZoneInfo(ycfg.get("timezone", "Europe/Belgrade"))).date().isoformat(), "kind": kind, "format": meta.get("format", ""), "topic": meta.get("topic", ""),
               "style": meta.get("style", "sure" if meta.get("format") == "recitation" else ""),
               "teaser": bool(meta.get("teaser")), "remake": bool(meta.get("remake")), "surah": meta.get("surah", 0), "video_id": vid, "title": meta["title"],
               "publish_at": when, "thumbnail": thumb_ok, "status": st.get("privacyStatus"), "locked": locked}
        (folder / "uploaded.json").write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
        log.append(rec)
        LOG.write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")

    if problems:
        sys.exit(f"{len(problems)} video(s) locked private by YouTube: {problems}")


if __name__ == "__main__":
    main()
