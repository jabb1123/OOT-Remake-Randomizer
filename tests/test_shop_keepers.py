import unittest

from oot_randomizer.goods import GoodsEdit
from oot_randomizer.shop_keepers import (
    KOKIRI_KEEPERS,
    KeeperEdit,
    group_by_keeper,
    keeper_edits,
    shared_goods_conflicts,
)


class KeeperEditsTest(unittest.TestCase):
    def test_deal_goes_to_every_kokiri_keeper(self):
        edits = keeper_edits("Kokiri Shop", "child", 6, "Shop_Rando_Item_Bow", 40, 40)
        self.assertEqual([e.keeper for e in edits], list(KOKIRI_KEEPERS))
        self.assertTrue(all(e.edit.stock == 1 and e.edit.offset == 0 for e in edits))

    def test_moved_good_keeps_unlimited_stock_and_offset(self):
        (edit,) = keeper_edits("Bazaar", "child", 2, "Shop_Rando_Item_X", 25, 30, once=False)
        self.assertEqual((edit.edit.stock, edit.edit.offset), (-1, -5))

    def test_kakariko_scene_uses_adult_keeper(self):
        (edit,) = keeper_edits("Potion Shop", "adult", 4, "Shop_Rando_Item_X", 10, 10)
        self.assertEqual(edit.keeper, "Npc_Hylia_020_Shop_Adult")

    def test_unknown_shop_rejected(self):
        with self.assertRaises(KeyError):
            keeper_edits("Bombchu Shop", "child", 0, "Shop_Rando_Item_X", 10, 10)


class GroupAndConflictTest(unittest.TestCase):
    def test_group_by_keeper_collects_slots(self):
        a = GoodsEdit(slot=1, actor="Shop_Rando_A")
        b = GoodsEdit(slot=2, actor="Shop_Rando_B")
        grouped = group_by_keeper([KeeperEdit("K", a), KeeperEdit("K", b)])
        self.assertEqual(grouped, {"K": [a, b]})

    def test_same_slot_different_goods_rejected(self):
        a = GoodsEdit(slot=1, actor="Shop_Rando_A")
        b = GoodsEdit(slot=1, actor="Shop_Rando_B")
        with self.assertRaises(ValueError):
            group_by_keeper([KeeperEdit("K", a), KeeperEdit("K", b)])

    def test_shared_file_conflict_rejected(self):
        a = GoodsEdit(slot=1, actor="Shop_Rando_A")
        b = GoodsEdit(slot=1, actor="Shop_Rando_B")
        by_keeper = {"K1": [a], "K2": [b]}
        with self.assertRaises(ValueError):
            shared_goods_conflicts(by_keeper, {"K1": "shared.bgyml", "K2": "shared.bgyml"})

    def test_separate_files_do_not_conflict(self):
        a = GoodsEdit(slot=1, actor="Shop_Rando_A")
        b = GoodsEdit(slot=1, actor="Shop_Rando_B")
        shared_goods_conflicts({"K1": [a], "K2": [b]}, {})


if __name__ == "__main__":
    unittest.main()
