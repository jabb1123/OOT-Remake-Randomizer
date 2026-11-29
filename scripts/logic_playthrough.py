#!/usr/bin/env python3
"""Replay a randomizer spoiler log through the world logic, one sphere at a time.

A sphere is the set of locations that become reachable once every item from the earlier
spheres is held. Reading the spheres in order gives a path to the goal. `--checked` and
`--have` resume from a partial run, so you can see what is still reachable mid-game.

Examples:
    python scripts/logic_playthrough.py SPOILER.txt
    python scripts/logic_playthrough.py SPOILER.txt --checked "InsideTheDekuTree Static room 0 #0 (Item_Dungeon_Map)"
    python scripts/logic_playthrough.py SPOILER.txt --have Item_Sword_Kokiri --option bombchus_in_logic=true --all
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from oot_randomizer import progressive  # noqa: E402
from oot_randomizer import world_logic as wl  # noqa: E402

VANILLA_SUFFIX = re.compile(r"\s+\(vanilla:.*\)\s*$")


def resolve_item(name: str) -> str:
    """Friendly, actor or progressive-copy name -> the name the logic engine counts."""
    if progressive.is_copy(name):
        return name
    actor = wl.resolve_item(name)
    if actor is None:
        raise SystemExit(f"unknown item {name!r}")
    return actor


def parse_spoiler(path: Path) -> dict[str, str]:
    """Map each placed location to the item it holds. Unknown item names are kept verbatim."""
    placements: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw.startswith(("* ", "  ")):
            continue
        line = VANILLA_SUFFIX.sub("", raw[2:])
        # The item follows the last ": "; locations can contain ": " and "(npc item)" themselves.
        if ": " not in line:
            continue
        loc, item = line.rsplit(": ", 1)
        item = item.strip()
        placements[loc.strip()] = item if progressive.is_copy(item) else (wl.resolve_item(item) or item)
    return placements


def is_progression(item: str, world: wl.World) -> bool:
    return (item in world.referenced_items or progressive.is_copy(item)
            or progressive.family_of_tier(item) is not None)


@dataclass
class Sphere:
    index: int
    locations: list[str]
    events: list[str]
    goal: bool
    ages: list[str]


@dataclass
class Playthrough:
    spheres: list[Sphere]
    final: wl.SearchResult
    goal_sphere: int | None


def playthrough(world: wl.World, placements: dict[str, str], options: dict,
                checked: set[str], extra: Counter, full: bool) -> Playthrough:
    """Expand reachability one sphere at a time until nothing new opens up.

    Each pass re-runs `explore` with only the already-collected locations' items placed, so a
    location's item only counts once the location itself has been reached.
    """
    collected = set(checked)
    seen_events: set[str] = set()
    spheres: list[Sphere] = []
    goal_sphere = None
    while True:
        subset = {loc: placements[loc] for loc in collected if loc in placements}
        res = world.explore(subset, options, extra_items=extra)
        new_locs = sorted(res.locations - collected)
        new_events = sorted(res.events - seen_events)
        goal = world.goal_met(res, options)
        if not new_locs and not new_events:
            break
        sphere = Sphere(len(spheres) + 1, new_locs, new_events, goal, res.ages)
        spheres.append(sphere)
        collected |= set(new_locs)
        seen_events |= res.events
        if goal:
            goal_sphere = sphere.index
            if not full:
                break
    return Playthrough(spheres, res, goal_sphere)


def parse_options(pairs: list[str]) -> dict:
    options: dict = {}
    for pair in pairs:
        key, sep, value = pair.partition("=")
        if not sep:
            raise SystemExit(f"--option expects NAME=VALUE, got {pair!r}")
        options[key] = value.lower() in ("1", "true", "yes", "on")
    return options


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spoiler", type=Path, help="randomized spoiler log (.txt)")
    ap.add_argument("--world", type=Path, default=wl.DEFAULT_WORLD_PATH, help="logic world file or directory")
    ap.add_argument("--checked", action="append", default=[], metavar="LOCATION",
                    help="location already collected; its item is granted (repeatable)")
    ap.add_argument("--have", action="append", default=[], metavar="ITEM",
                    help="item already held but not tied to a location (repeatable)")
    ap.add_argument("--option", action="append", default=[], metavar="NAME=VALUE",
                    help="logic option, e.g. bombchus_in_logic=true (repeatable)")
    ap.add_argument("--all", action="store_true", help="list every reached location, not only progression items")
    ap.add_argument("--full", action="store_true", help="keep exploring after the goal is met")
    args = ap.parse_args(argv)

    world = wl.load_world(args.world)
    if world.errors:
        print("logic errors:", *world.errors, sep="\n  ")
        return 2

    placements = parse_spoiler(args.spoiler)
    options = parse_options(args.option)
    checked = set(args.checked)
    for loc in checked:
        if loc not in placements and loc not in world.location_region:
            raise SystemExit(f"unknown location {loc!r}")
    extra = Counter(resolve_item(name) for name in args.have)

    print(f"spoiler: {args.spoiler.name}")
    print(f"logic: {args.world}  start age: {world.start_age}  options: {options or '{}'}")
    if checked or extra:
        print(f"resuming with {len(checked)} checked location(s) and {sum(extra.values())} extra item(s)")

    run = playthrough(world, placements, options, checked, extra, args.full)
    for sphere in run.spheres:
        header = f"Sphere {sphere.index}: {len(sphere.locations)} new location(s)"
        if sphere.events:
            header += f"  events: {', '.join(sphere.events)}"
        print(header)
        for loc in sphere.locations:
            item = placements.get(loc)
            if item is None or (not args.all and not is_progression(item, world)):
                continue
            region = world.location_region.get(loc, "(unlisted)")
            print(f"    {region:<24} {loc} => {item}")
        if sphere.goal:
            print(f"  >> GOAL reachable (ages: {', '.join(sphere.ages)})")

    if run.goal_sphere is not None:
        print(f"\nGoal reachable after sphere {run.goal_sphere}.")
        return 0

    print("\nGoal NOT reachable from this state.")
    locked = sorted(loc for loc, item in placements.items()
                    if loc in world.location_region and loc not in run.final.locations
                    and is_progression(item, world))
    print(f"{len(locked)} progression-holding location(s) still locked:")
    for loc in locked:
        print(f"    {world.location_region[loc]:<24} {loc} => {placements[loc]}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
