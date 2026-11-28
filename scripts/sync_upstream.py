"""Report upstream ootrr commits that are new since the last sync.

Examples:
  python scripts/sync_upstream.py --upstream ../ootrr --branch nightly
      Print the commits since the recorded sync point, grouped by subsystem.
  python scripts/sync_upstream.py --upstream ../ootrr --branch nightly --mark-synced
      Record the current upstream HEAD as synced.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "tools" / "upstream_state.json"

# Module-to-subsystem map from ootrr's tools/repath_patch.py.
GAME = frozenset({"bfevfl", "bfres", "byml", "catalog", "chest_slot", "dungeon_text",
                  "entrance_swap", "entrances", "flags", "items", "json", "msbt",
                  "placement", "romfs", "sarc", "save", "tex", "zs"})
LOGIC = frozenset({"fill", "logic_items", "logic_json", "logic_val", "rules",
                   "search", "spoiler", "tier_chain", "world"})
COSMETICS = frozenset({"colors", "cosmetic", "sfx", "slink"})


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True, text=True, encoding="utf-8",
    )
    if result.returncode != 0:
        sys.exit(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout


def subsystem_of(path: str) -> str:
    if not path.startswith("randomizer/"):
        return "other"
    parts = path.split("/")
    module = parts[-1].removesuffix(".rs")
    if module in GAME:
        return "game"
    if module in LOGIC:
        return "logic"
    if module in COSMETICS:
        return "cosmetics"
    return "core"


def load_state() -> dict:
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {}


def save_state(state: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def new_commits(repo: Path, branch: str, since: str | None) -> list[tuple[str, str, list[str]]]:
    head = git(repo, "rev-parse", f"origin/{branch}").strip()
    span = [f"{since}..{head}"] if since else [f"-30", head]
    log = git(repo, "log", "--name-only", "--format=%x1e%H %s", *span)
    commits = []
    for block in log.split("\x1e"):
        block = block.strip()
        if not block:
            continue
        header, *files = block.splitlines()
        sha, _, subject = header.partition(" ")
        commits.append((sha, subject, [f for f in files if f]))
    return commits


def group(commits: list[tuple[str, str, list[str]]]) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {}
    for sha, subject, files in commits:
        subsystems = sorted({subsystem_of(f) for f in files}) or ["other"]
        for name in subsystems:
            groups.setdefault(name, []).append(f"{sha[:9]} {subject}")
    return groups


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--upstream", type=Path, required=True, help="path to the ootrr clone")
    parser.add_argument("--branch", default="nightly", help="upstream branch to compare")
    parser.add_argument("--mark-synced", action="store_true", help="record upstream HEAD as synced")
    args = parser.parse_args()

    repo = args.upstream.resolve()
    git(repo, "fetch", "--quiet", "origin", args.branch)
    head = git(repo, "rev-parse", f"origin/{args.branch}").strip()

    state = load_state()
    since = state.get(args.branch)
    if args.mark_synced:
        state[args.branch] = head
        save_state(state)
        print(f"Recorded {args.branch} at {head[:9]}")
        return

    commits = new_commits(repo, args.branch, since)
    if not commits:
        print(f"No new commits on {args.branch} since {since or 'start'}.")
        return
    for name, lines in sorted(group(commits).items()):
        print(f"## {name} ({len(lines)})")
        for line in lines:
            print(f"- {line}")


if __name__ == "__main__":
    main()
