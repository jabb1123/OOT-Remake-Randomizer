import unittest

from oot_randomizer.byml7 import dump_byml7, parse_byml7
from oot_randomizer.goods import deal_edit, work_actor_path
from oot_randomizer.sarc import read_sarc, write_sarc
from oot_randomizer.shop_goods import actor_file, apply_keeper_goods, shop_param_file
from oot_randomizer.shops import _keeper_pack_bytes


def _goods() -> bytes:
    goods = [{"Actor": f"Item_{i}", "Price": 10, "StockNum": -1} for i in range(8)]
    return dump_byml7({"GoodsList": goods})


class KeeperPackBytesTests(unittest.TestCase):
    def test_round_trip_applies_edit_to_shared_shop_param(self):
        shared = shop_param_file("Npc_Hylia_020_Shop")
        pack = write_sarc({actor_file("Npc_Hylia_020_Shop"): dump_byml7({"Components": {}}),
                           shared: _goods()})
        out = read_sarc(_keeper_pack_bytes(pack, "Npc_Hylia_020_Shop",
                                           [deal_edit(0, "Item_A")], False, apply_keeper_goods))
        first = parse_byml7(out[shared])["GoodsList"][0]
        self.assertEqual(first["Actor"], work_actor_path("Item_A"))


if __name__ == "__main__":
    unittest.main()
