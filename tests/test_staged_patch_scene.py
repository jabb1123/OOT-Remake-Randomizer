"""Staged patch_scene must match NupChestPatcher.patch_scene on the retail NUP."""

import shutil
import tempfile
import unittest
from pathlib import Path

from oot_randomizer.nup_chest_patcher import NupChestPatcher
from oot_randomizer.nup_mod_export import export_mod
from oot_randomizer.staged_nup_patcher import StagedNupPatcher
from oot_randomizer.staged_romfs import StagedRomfs

ROOT = Path(__file__).resolve().parents[1]
RETAIL = ROOT.parent / "The Legend of Zelda Ocarina of Time + U2" / "The Legend of Zelda Ocarina of Time   U2.0.0.nup"
ZSDIC = ROOT / "ZsDic.pack"
SCENE = "InsideTheDekuTree_Static.bcett.byml.zs"
SWAP = {"Item_Dungeon_Compass": "Item_Range_SlingShot", "Item_Range_SlingShot": "Item_Dungeon_Compass"}


def _tree(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


@unittest.skipUnless(RETAIL.exists() and ZSDIC.exists(), "retail NUP or ZsDic.pack not present")
class StagedPatchSceneTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.zsdic = ZSDIC.read_bytes()

    def tearDown(self):
        self._tmp.cleanup()

    def test_patch_scene_matches_nup_export(self):
        patched = self.tmp / "patched.nup"
        shutil.copy2(RETAIL, patched)
        nup_result = NupChestPatcher(patched, self.zsdic).patch_scene(SCENE, SWAP)
        export_mod(RETAIL, patched, self.tmp / "exported")

        staged = StagedRomfs(RETAIL)
        staged_result = StagedNupPatcher(staged, self.zsdic).patch_scene(SCENE, SWAP)
        staged.commit(self.tmp / "staged")

        self.assertEqual(staged_result.chests_patched, nup_result.chests_patched)
        self.assertEqual(staged_result.swaps, nup_result.swaps)
        self.assertEqual(_tree(self.tmp / "staged"), _tree(self.tmp / "exported"))


if __name__ == "__main__":
    unittest.main()
