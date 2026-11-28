"""Tests for StagedRomfs: the in-memory overlay must commit the same folder as export_mod."""

import shutil
import tempfile
import unittest
from pathlib import Path

from oot_randomizer.nup_chest_patcher import NupChestPatcher
from oot_randomizer.nup_files import add_files
from oot_randomizer.nup_mod_export import export_mod
from oot_randomizer.sarc import write_sarc
from oot_randomizer.staged_romfs import StagedRomfs

from test_nup_files import build_nup


def _tree(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


class StagedRomfsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.source = build_nup(self.tmp)

    def tearDown(self):
        self._tmp.cleanup()

    def test_commit_matches_export_mod_byte_for_byte(self):
        patched = self.tmp / "patched.nup"
        shutil.copy2(self.source, patched)
        NupChestPatcher(patched, write_sarc({})).replace_file("zeta.txt", lambda d: b"changed!")
        add_files(patched, 0, [("a/new.txt", b"new")])

        staged = StagedRomfs(self.source)
        staged.replace("a/b/zeta.txt", b"changed!")
        staged.add("a/new.txt", b"new")

        export_mod(self.source, patched, self.tmp / "exported")
        staged.commit(self.tmp / "staged")
        self.assertEqual(_tree(self.tmp / "staged"), _tree(self.tmp / "exported"))

    def test_read_returns_staged_bytes_then_source(self):
        staged = StagedRomfs(self.source)
        base = staged.read("a/b/zeta.txt")
        staged.replace("a/b/zeta.txt", b"changed!")
        self.assertEqual(staged.read("a/b/zeta.txt"), b"changed!")
        self.assertNotEqual(base, b"changed!")

    def test_unchanged_replace_commits_nothing(self):
        staged = StagedRomfs(self.source)
        staged.replace("a/b/zeta.txt", staged.read("a/b/zeta.txt"))
        self.assertEqual(staged.changed(), {})

    def test_add_rejects_existing_path_and_replace_rejects_missing(self):
        staged = StagedRomfs(self.source)
        with self.assertRaises(KeyError):
            staged.add("a/b/zeta.txt", b"x")
        with self.assertRaises(KeyError):
            staged.replace("a/missing.txt", b"x")


if __name__ == "__main__":
    unittest.main()
