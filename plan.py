"""Decides what today's run should make, so the schedule can fire several times a day.
GitHub's scheduled runs are often late (sometimes many hours), so the workflow wakes up
every 2 hours and this script schedules only what hasn't been uploaded yet today:
- 1 long history video (public 17:00)
- 1 teaser Short of the same story (public 17:00)
- 1 full-surah recitation (public 19:00)
Writes tasks=, kind=, count= and skip= to $GITHUB_OUTPUT."""
import datetime as dt
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).parent
cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
tz = ZoneInfo(cfg["youtube"].get("timezone", "Europe/Belgrade"))
today = dt.datetime.now(tz)

log_file = ROOT / "state" / "uploads.json"
log = json.loads(log_file.read_text()) if log_file.exists() else []
today_str = today.date().isoformat()
today_logs = [r for r in log if r.get("date") == today_str]

done_short = sum(1 for r in today_logs if r.get("kind") == "short" and r.get("format") != "recitation")
done_long = sum(1 for r in today_logs if r.get("kind") == "long" and r.get("format") != "recitation")
done_rec = sum(1 for r in today_logs if r.get("format") == "recitation" or r.get("kind") == "recitation")

tasks = []
if done_long < 1:
    tasks.append("long")      # long first: the teaser Short then uses the same story
if done_short < 1:
    tasks.append("short")
if done_rec < 1:
    tasks.append("recitation")

skip = len(tasks) == 0
# Two jobs side by side: the history pair (long first, then its teaser Short) and the recitation,
# so a problem in one never stops the other.
groups = []
hist = [t for t in tasks if t in ("long", "short")]
if hist:
    groups.append({"name": "history", "tasks": " ".join(hist)})
if "recitation" in tasks:
    groups.append({"name": "recitation", "tasks": "recitation"})
print(f"{today:%a %Y-%m-%d %H:%M} local: tasks={tasks or 'none'} "
      f"(done short={done_short}, long={done_long}, rec={done_rec})")
with open(os.environ.get("GITHUB_OUTPUT", "/dev/null"), "a") as f:
    f.write(f"tasks={' '.join(tasks)}\nkind={tasks[0] if tasks else 'short'}\ncount=1\n"
            f"skip={'true' if skip else 'false'}\ngroups={json.dumps(groups)}\n")
