"""Decides what today's run should make, so the schedule can fire several times a day.
GitHub's scheduled runs are often late (sometimes many hours), so the workflow wakes up
every 2 hours and this script says "make" only if today's video(s) are not uploaded yet.
Writes kind=, count= and skip= to $GITHUB_OUTPUT."""
import datetime as dt
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).parent
cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
tz = ZoneInfo(cfg["youtube"].get("timezone", "Europe/Belgrade"))
today = dt.datetime.now(tz)
wd = today.weekday()                      # Mon=0 ... Thu=3, Fri=4
if wd == 4:
    kind, count = "long", 1               # Friday: only the long video (it needs the whole free allowance)
elif wd == 3:
    kind, count = "short", 2              # Thursday: today's Short + Friday's Short
else:
    kind, count = "short", 1

log_file = ROOT / "state" / "uploads.json"
log = json.loads(log_file.read_text()) if log_file.exists() else []
done = sum(1 for r in log if r.get("date") == today.date().isoformat() and r.get("kind") == kind)
left = max(0, count - done)
skip = left == 0
print(f"{today:%a %Y-%m-%d %H:%M} local: want {count} {kind}, already uploaded {done} -> "
      + ("nothing to do" if skip else f"make {left}"))
with open(os.environ.get("GITHUB_OUTPUT", "/dev/null"), "a") as f:
    f.write(f"kind={kind}\ncount={max(left, 1)}\nskip={'true' if skip else 'false'}\n")
