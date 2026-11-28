import unittest

from oot_randomizer.byml7 import dump_byml7, parse_byml7
from oot_randomizer.goods import deal_edit
from oot_randomizer.shop_goods import (
    REF,
    COMPONENTS,
    actor_file,
    apply_keeper_goods,
    shop_param_file,
    shop_ref,
    split_keeper,
)
from oot_randomizer.shop_keepers import SPLIT_KEEPER


def _pack(keeper_doc: dict, shared: bytes) -> dict[str, bytes]:
    """Minimal keeper pack: an actor param and the shared ShopParam."""
    return {
        actor_file(SPLIT_KEEPER): dump_byml7(keeper_doc),
        shop_param_file("Npc_Hylia_020_Shop"): shared,
    }


def _actor() -> dict:
    return {COMPONENTS: {"AIScheduleRef": "x"}}


class ShopGoodsSplitTests(unittest.TestCase):
    def setUp(self):
        goods = [{"Actor": f"Item_{i}", "Price": 10, "StockNum": -1} for i in range(8)]
        self.shared = dump_byml7({"GoodsList": goods})
        self.files = _pack(_actor(), self.shared)

    def test_split_copies_shared_and_sets_shop_ref(self):
        out = split_keeper(self.files)
        own = shop_param_file(SPLIT_KEEPER)
        self.assertEqual(out[own], self.shared)
        self.assertEqual(shop_ref(out, SPLIT_KEEPER), own)

    def test_split_is_idempotent(self):
        once = split_keeper(self.files)
        self.assertEqual(split_keeper(once), once)

    def test_split_refuses_existing_shop_ref(self):
        doc = _actor()
        doc[COMPONENTS][REF] = "already"
        with self.assertRaises(ValueError):
            split_keeper(_pack(doc, self.shared))

    def test_apply_edits_the_split_copy_not_shared(self):
        out = apply_keeper_goods(self.files, SPLIT_KEEPER, [deal_edit(0, "Item_A")], split=True)
        own = shop_param_file(SPLIT_KEEPER)
        self.assertNotEqual(out[own], self.shared)
        self.assertEqual(out[shop_param_file("Npc_Hylia_020_Shop")], self.shared)

    def test_apply_without_split_edits_shared_when_no_ref(self):
        out = apply_keeper_goods(self.files, SPLIT_KEEPER, [deal_edit(0, "Item_A")])
        self.assertNotEqual(out[shop_param_file("Npc_Hylia_020_Shop")], self.shared)


class ShopRefParentChainTests(unittest.TestCase):
    PARENT_REF = "Work/Actor/Npc_Base.engine__actor__ActorParam.gyml"

    def _child_with_parent(self, parent_ref: str | None, own_ref: str | None = None) -> dict:
        doc: dict = {COMPONENTS: {}}
        if parent_ref is not None:
            doc["$parent"] = parent_ref
        if own_ref is not None:
            doc[COMPONENTS][REF] = own_ref
        return doc

    def test_ref_found_through_parent_actor(self):
        files = {
            actor_file(SPLIT_KEEPER): dump_byml7(self._child_with_parent(self.PARENT_REF)),
            actor_file("Npc_Base"): dump_byml7({COMPONENTS: {REF: "?Component/ShopParam/Base.game__component__ShopParam.bgyml"}}),
        }
        self.assertEqual(shop_ref(files, SPLIT_KEEPER), "Component/ShopParam/Base.game__component__ShopParam.bgyml")

    def test_own_ref_wins_over_parent(self):
        files = {
            actor_file(SPLIT_KEEPER): dump_byml7(self._child_with_parent(self.PARENT_REF, "?Own.bgyml")),
            actor_file("Npc_Base"): dump_byml7({COMPONENTS: {REF: "?Parent.bgyml"}}),
        }
        self.assertEqual(shop_ref(files, SPLIT_KEEPER), "Own.bgyml")

    def test_absent_ref_returns_none(self):
        files = {actor_file(SPLIT_KEEPER): dump_byml7(self._child_with_parent(None))}
        self.assertIsNone(shop_ref(files, SPLIT_KEEPER))

    def test_missing_parent_file_returns_none(self):
        files = {actor_file(SPLIT_KEEPER): dump_byml7(self._child_with_parent(self.PARENT_REF))}
        self.assertIsNone(shop_ref(files, SPLIT_KEEPER))

    def test_parent_cycle_terminates(self):
        files = {
            actor_file(SPLIT_KEEPER): dump_byml7(self._child_with_parent(self.PARENT_REF)),
            actor_file("Npc_Base"): dump_byml7(self._child_with_parent("Work/Actor/" + SPLIT_KEEPER + ".engine__actor__ActorParam.gyml")),
        }
        self.assertIsNone(shop_ref(files, SPLIT_KEEPER))


if __name__ == "__main__":
    unittest.main()
