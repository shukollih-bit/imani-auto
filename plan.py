"""Decides what today's run should make, so the schedule can fire several times a day.
GitHub's scheduled runs are often late (sometimes many hours), so the workflow wakes up
every 2 hours and this script schedules only what hasn't been uploaded yet today:
- On config "history_days": 1 long history video + its teaser Short, same story (public 17:00)
- On the other days: 1 daily Short - Quran story, advice or dua (public 12:00)
- Sure: 1 full-surah recitation (public 19:00)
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

def style_of(r):
    """ebabil (long + teaser), hira (geography Short) or sure (recitation). Older log lines have no style:
    then long = ebabil, short = ebabil teaser."""
    if r.get("format") == "recitation" or r.get("kind") == "recitation":
        return "sure"
    return r.get("style") or "ebabil"


done = {"ebabil_long": 0, "ebabil_short": 0, "daily": 0, "sure": 0}
for r in today_logs:
    if r.get("remake"):
        continue
    st = style_of(r)
    if st == "ebabil":
        done["ebabil_long" if r.get("kind") == "long" else "ebabil_short"] += 1
    elif st in done:
        done[st] += 1

tasks = []
weekday = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"][today.weekday()]
if weekday in cfg.get("history_days", []):
    if done["ebabil_long"] < 1:
        tasks.append("long")      # long first: the teaser Short then uses the same story
    if done["ebabil_short"] < 1:
        tasks.append("short")
elif done["daily"] < 1:
    tasks.append("daily")
if done["sure"] < 1 and not cfg.get("recitation_paused"):
    tasks.append("recitation")

skip = len(tasks) == 0
# Two jobs side by side: the history pair (long first, then its teaser Short) and the recitation,
# so a problem in one never stops the other.
groups = []
hist = [t for t in tasks if t in ("long", "short")]
if hist:
    groups.append({"name": "ebabil", "tasks": " ".join(hist)})
if "daily" in tasks:
    groups.append({"name": "daily", "tasks": "daily"})
if "recitation" in tasks:
    groups.append({"name": "recitation", "tasks": "recitation"})
print(f"{today:%a %Y-%m-%d %H:%M} local: tasks={tasks or 'none'} (done today: {done})")
with open(os.environ.get("GITHUB_OUTPUT", "/dev/null"), "a") as f:
    f.write(f"tasks={' '.join(tasks)}\nkind={tasks[0] if tasks else 'short'}\ncount=1\n"
            f"skip={'true' if skip else 'false'}\ngroups={json.dumps(groups)}\n")
