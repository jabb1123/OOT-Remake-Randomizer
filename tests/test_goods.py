import unittest

from oot_randomizer.byml7 import dump_byml7, parse_byml7
from oot_randomizer.goods import (
    GOODS_COUNT,
    apply_edit,
    deal_edit,
    edit_shop_param,
    moved_edit,
    work_actor_path,
)


def _good(**extra):
    base = {"Actor": "Work/Actor/Shop_Vanilla.engine__actor__ActorParam.gyml", "StockNum": -1}
    base.update(extra)
    return base


def _shop_param(goods):
    return dump_byml7({"GoodsList": goods, "GoodsOffsetPosFromCamera": 0.0})


class GoodsEditTests(unittest.TestCase):
    def test_deal_sells_once_with_no_gate_and_no_discount(self):
        good = _good(
            PriceOffset=-20,
            ConditionalPriceOffsetList=[1],
            Release={"IsCheckReleaseGameData": True, "IsCheckSoldOutGameData": True},
        )
        apply_edit(good, deal_edit(4, "Item_Bow"))
        self.assertEqual(good["Actor"], work_actor_path("Item_Bow"))
        self.assertEqual(good["StockNum"], 1)
        self.assertEqual(good["PriceOffset"], 0)
        self.assertEqual(good["ConditionalPriceOffsetList"], [])
        self.assertEqual(good["Release"]["IsCheckReleaseGameData"], False)
        self.assertEqual(good["Release"]["IsCheckSoldOutGameData"], False)

    def test_moved_good_keeps_unlimited_stock_and_offset(self):
        good = _good()
        apply_edit(good, moved_edit(0, "Item_Shield_Hylian", -5))
        self.assertEqual(good["StockNum"], -1)
        self.assertEqual(good["PriceOffset"], -5)
        self.assertNotIn("Release", good)

    def test_moved_good_zero_offset_adds_no_key(self):
        good = _good()
        apply_edit(good, moved_edit(0, "Item_Shield_Hylian", 0))
        self.assertNotIn("PriceOffset", good)

    def test_edit_shop_param_applies_only_named_slots(self):
        goods = [_good() for _ in range(GOODS_COUNT)]
        raw = _shop_param(goods)
        out = parse_byml7(edit_shop_param(raw, [deal_edit(2, "Item_Bow")]))
        self.assertEqual(out["GoodsList"][2]["StockNum"], 1)
        self.assertEqual(out["GoodsList"][0]["StockNum"], -1)
        self.assertEqual(out["GoodsList"][0]["Actor"], goods[0]["Actor"])

    def test_edit_shop_param_rejects_wrong_goods_length(self):
        raw = _shop_param([_good() for _ in range(GOODS_COUNT - 1)])
        with self.assertRaises(ValueError):
            edit_shop_param(raw, [])

    def test_edit_shop_param_rejects_slot_past_end(self):
        raw = _shop_param([_good() for _ in range(GOODS_COUNT)])
        with self.assertRaises(ValueError):
            edit_shop_param(raw, [deal_edit(GOODS_COUNT, "Item_Bow")])


if __name__ == "__main__":
    unittest.main()
