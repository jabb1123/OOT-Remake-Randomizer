"""Tests for the upstream sync helper."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import sync_upstream  # noqa: E402


class SubsystemTests(unittest.TestCase):
    def test_known_modules_map_to_subsystems(self):
        self.assertEqual(sync_upstream.subsystem_of("randomizer/game/sarc.rs"), "game")
        self.assertEqual(sync_upstream.subsystem_of("randomizer/logic/rules.rs"), "logic")
        self.assertEqual(sync_upstream.subsystem_of("randomizer/cosmetics/sfx.rs"), "cosmetics")

    def test_unknown_randomizer_module_is_core(self):
        self.assertEqual(sync_upstream.subsystem_of("randomizer/core/other.rs"), "core")

    def test_non_randomizer_path_is_other(self):
        self.assertEqual(sync_upstream.subsystem_of("site/index.html"), "other")


class GroupTests(unittest.TestCase):
    def test_commit_appears_under_each_touched_subsystem(self):
        commits = [
            ("abcdef1234", "Fix chests", ["randomizer/game/sarc.rs", "randomizer/logic/rules.rs"]),
            ("1234567890", "Docs", ["README.md"]),
        ]
        groups = sync_upstream.group(commits)
        self.assertEqual(groups["game"], ["abcdef123 Fix chests"])
        self.assertEqual(groups["logic"], ["abcdef123 Fix chests"])
        self.assertEqual(groups["other"], ["123456789 Docs"])


if __name__ == "__main__":
    unittest.main()
