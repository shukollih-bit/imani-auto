"""Merge this run's state/*.json into the newest copy from GitHub.

Two runs can save history at the same time (for example a manual run and "Post finished
videos in a row"). A plain git rebase then stops on a conflict and the run fails. Instead,
the workflow keeps this run's files in a temporary folder, takes the newest state/ from
GitHub, and calls this script to add this run's entries to it. Nothing is lost on either side.

usage: python merge_state.py <folder with this run's state files> <state folder to update>
"""
import json
import sys
from pathlib import Path


def _key(item):
    if isinstance(item, dict) and item.get("video_id"):
        return "video:" + item["video_id"]  # the same upload: keep the newest status
    return json.dumps(item, sort_keys=True, ensure_ascii=False)


def merge_lists(theirs, mine):
    out, pos = list(theirs), {_key(x): i for i, x in enumerate(theirs)}
    for item in mine:
        k = _key(item)
        if k in pos:
            out[pos[k]] = item  # this run's version of the same entry wins
        else:
            pos[k] = len(out)
            out.append(item)
    return out


def merge(theirs, mine):
    if isinstance(theirs, list) and isinstance(mine, list):
        return merge_lists(theirs, mine)
    if isinstance(theirs, dict) and isinstance(mine, dict):
        res = dict(theirs)
        for k, v in mine.items():
            res[k] = merge(theirs[k], v) if k in theirs else v
        return res
    return mine


def main(mine_dir, state_dir):
    for f in sorted(Path(mine_dir).glob("*.json")):
        target = Path(state_dir) / f.name
        mine = json.loads(f.read_text(encoding="utf-8"))
        if target.exists():
            mine = merge(json.loads(target.read_text(encoding="utf-8")), mine)
        target.write_text(json.dumps(mine, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"[state] merged {f.name}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
