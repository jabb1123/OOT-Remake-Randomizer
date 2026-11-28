"""StagedNupPatcher must produce the same committed folder as NupChestPatcher + export_mod."""

import shutil
import tempfile
import unittest
from pathlib import Path

from oot_randomizer.nup_chest_patcher import NupChestPatcher
from oot_randomizer.nup_files import add_files
from oot_randomizer.nup_mod_export import export_mod
from oot_randomizer.sarc import write_sarc
from oot_randomizer.staged_nup_patcher import StagedNupPatcher
from oot_randomizer.staged_romfs import StagedRomfs

from test_nup_files import build_nup


def _tree(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


class StagedNupPatcherTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.source = build_nup(self.tmp)
        self.zsdic = write_sarc({})

    def tearDown(self):
        self._tmp.cleanup()

    def test_replace_matches_nup_patcher_export(self):
        patched = self.tmp / "patched.nup"
        shutil.copy2(self.source, patched)
        NupChestPatcher(patched, self.zsdic).replace_file("zeta.txt", lambda d: b"changed!")
        export_mod(self.source, patched, self.tmp / "exported")

        staged = StagedRomfs(self.source)
        StagedNupPatcher(staged, self.zsdic).replace_file("zeta.txt", lambda d: b"changed!")
        staged.commit(self.tmp / "staged")

        self.assertEqual(_tree(self.tmp / "staged"), _tree(self.tmp / "exported"))

    def test_add_file_matches_add_files_export(self):
        from oot_randomizer.nup_files import add_files
        patched = self.tmp / "added.nup"
        shutil.copy2(self.source, patched)
        add_files(patched, 0, [("zeta_new.txt", b"new pack")], codec="raw")
        export_mod(self.source, patched, self.tmp / "exported_add")

        staged = StagedRomfs(self.source)
        StagedNupPatcher(staged, self.zsdic).add_file("zeta_new.txt", b"new pack")
        staged.commit(self.tmp / "staged_add")

        self.assertEqual(_tree(self.tmp / "staged_add"), _tree(self.tmp / "exported_add"))

    def test_read_file_returns_decompressed_bytes(self):
        patched = StagedNupPatcher(StagedRomfs(self.source), self.zsdic)
        self.assertEqual(patched.read_file("zeta.txt"), NupChestPatcher(self.source, self.zsdic).read_file("zeta.txt"))


if __name__ == "__main__":
    unittest.main()
