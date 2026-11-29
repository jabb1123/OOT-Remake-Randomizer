"""Tests for the optional intro-cutscene skip flag."""

import os
import unittest
from pathlib import Path

from evfl import EventFlow
from evfl.event import ActionEvent

from oot_randomizer.byml7 import dump_byml7, parse_byml7
from oot_randomizer.cli import build_parser
from oot_randomizer.cutscene_skips import (
    INTRO_DEMO_EVENT,
    INTRO_ENTRY_POINT,
    INTRO_EVENT_FLOW,
    SKIP_LOCK_FILE,
    skip_intro_cutscene,
    unlock_all_cutscenes,
    unlock_story_cutscenes,
)
from oot_randomizer.config import RandomizerConfig

RAW_DIR = Path(
    os.environ.get(
        "OOT_RAW_EVENT_DIR",
        Path(__file__).resolve().parent.parent / "tmp" / "events" / "raw",
    )
)
RAW_OPENING = RAW_DIR / "OpeningEvent.bfevfl.zs.raw"


def _entry_names(data: bytes) -> list[str]:
    flow = EventFlow()
    flow.read(data)
    return [e.name for e in flow.flowchart.entry_points]


def _all_events(data: bytes) -> list[str]:
    flow = EventFlow()
    flow.read(data)
    return [e.name for e in flow.flowchart.events]


def _chain_events(data: bytes, entry_name: str) -> list[str]:
    """Event names reachable from an entry point, following `next` links and switch cases."""
    from evfl.event import SwitchEvent

    flow = EventFlow()
    flow.read(data)
    entry = next(e for e in flow.flowchart.entry_points if e.name == entry_name)
    names: list[str] = []
    stack = [entry.main_event.v]
    seen = set()
    while stack:
        event = stack.pop(0)
        if event is None or id(event) in seen:
            continue
        seen.add(id(event))
        names.append(event.name)
        if isinstance(event.data, ActionEvent):
            stack.append(event.data.nxt.v)
        elif isinstance(event.data, SwitchEvent):
            stack.extend(case.v for case in event.data.cases.values())
    return names


class IntroSkipFlagTests(unittest.TestCase):
    def test_skip_is_off_by_default(self):
        self.assertFalse(RandomizerConfig().skip_intro)

    def test_cli_flag_enables_skip(self):
        args = build_parser().parse_args(
            ["randomize", "--rom", "game.nup", "--skip-intro"]
        )
        self.assertTrue(args.skip_intro)

    def test_cli_skip_is_off_without_flag(self):
        args = build_parser().parse_args(["randomize", "--rom", "game.nup"])
        self.assertFalse(args.skip_intro)

    def test_targets_opening_introduction(self):
        self.assertEqual(INTRO_EVENT_FLOW, "OpeningEvent.bfevfl.zs")
        self.assertEqual(INTRO_ENTRY_POINT, "Opening_Introduction")
        self.assertEqual(INTRO_DEMO_EVENT, "Dm_Kokiri_0030")


@unittest.skipUnless(RAW_OPENING.exists(), "OpeningEvent fixture not extracted")
class IntroSkipCutsceneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = RAW_OPENING.read_bytes()
        cls.patched = skip_intro_cutscene(cls.raw)

    def test_intro_chain_reaches_demo_without_patch(self):
        self.assertIn("Event5", _chain_events(self.raw, INTRO_ENTRY_POINT))

    def test_movie_entry_starts_after_movie(self):
        flow = EventFlow()
        flow.read(self.patched)
        entry = next(
            e
            for e in flow.flowchart.entry_points
            if e.name == "Opening_LoadingKokiriForest"
        )
        self.assertEqual(entry.main_event.v.name, "Event18")

    def test_scene_caller_routes_through_flag_chain(self):
        flow = EventFlow()
        flow.read(self.patched)
        names = {e.name: e for e in flow.flowchart.events}
        scene = names["Event5"]
        callers = [
            e
            for e in flow.flowchart.events
            if isinstance(e.data, ActionEvent) and e.data.nxt.v is scene
        ]
        self.assertEqual(callers, [])
        names_by = {e.name: e for e in flow.flowchart.events}
        head = next(
            e
            for e in flow.flowchart.events
            if isinstance(e.data, ActionEvent)
            and e.data.nxt.v is not None
            and e.data.nxt.v.name == "EventIntroSkip0"
        )
        first = head.data.nxt.v
        second = first.data.nxt.v
        self.assertEqual(
            [
                first.data.params.data["GameDataName"],
                second.data.params.data["GameDataName"],
            ],
            ["HavePlayedEvent.Dm_Kokiri_0000", "HavePlayedEvent.Dm_Kokiri_0030"],
        )
        self.assertEqual(second.data.nxt.v.name, "Event25")
        self.assertEqual(names_by["Event5"].data.nxt.v.name, "Event23")

    def test_bgm_switches_forced_to_case_zero(self):
        from evfl.event import SwitchEvent

        flow = EventFlow()
        flow.read(self.patched)
        for e in flow.flowchart.events:
            if (
                isinstance(e.data, SwitchEvent)
                and str(e.data.actor_query.v) == "EventQueryIsInGameBgmSuspend"
            ):
                self.assertEqual({c.v.name for c in e.data.cases.values()}, {"Event4"})

    def test_loading_entry_point_skips_movie_only(self):
        # The movie transition is bypassed; everything after it is still reachable.
        patched = _chain_events(self.patched, "Opening_LoadingKokiriForest")
        self.assertNotIn("Event3", patched)
        self.assertIn("Event18", patched)

    def test_layout_keeps_entry_points_and_events(self):
        self.assertEqual(_entry_names(self.patched), _entry_names(self.raw))
        self.assertEqual(len(_all_events(self.patched)), len(_all_events(self.raw)) + 2)

    def test_second_patch_fails_loudly(self):
        # The caller of the scene transition was already rerouted, so a second pass must not
        # silently stack another flag chain.
        with self.assertRaises(ValueError):
            skip_intro_cutscene(self.patched)


class SkipLockTests(unittest.TestCase):
    REF = f"?Event/EventSetting/EventSettingComponent/SkipSetting/{SKIP_LOCK_FILE}"

    def test_cutscene_skip_is_off_by_default(self):
        self.assertEqual(RandomizerConfig().skip_cutscenes, "off")

    def test_cli_skip_cutscenes_choices(self):
        args = build_parser().parse_args(["randomize", "--rom", "game.nup", "--skip-cutscenes", "all"])
        self.assertEqual(args.skip_cutscenes, "all")
        with self.assertRaises(SystemExit):
            build_parser().parse_args(["randomize", "--rom", "game.nup", "--skip-cutscenes", "some"])

    def test_unlock_all_clears_global_lock(self):
        out = unlock_all_cutscenes(dump_byml7({"IsDisableSkip": True}))
        self.assertEqual(parse_byml7(out), {"IsDisableSkip": False})

    def test_unlock_all_rejects_file_without_lock(self):
        with self.assertRaises(ValueError):
            unlock_all_cutscenes(dump_byml7({"IsDisableSkip": False}))

    def test_unlock_story_drops_only_skip_component(self):
        raw = dump_byml7({
            "$parent": "x",
            "Components": {"EventPlayEnvSetting": "?a", "SkipSetting": self.REF},
        })
        out = parse_byml7(unlock_story_cutscenes(raw))
        self.assertEqual(out, {"$parent": "x", "Components": {"EventPlayEnvSetting": "?a"}})

    def test_unlock_story_rejects_list_without_skip_component(self):
        with self.assertRaises(ValueError):
            unlock_story_cutscenes(dump_byml7({"Components": {"EventPlayEnvSetting": "?a"}}))


if __name__ == "__main__":
    unittest.main()
