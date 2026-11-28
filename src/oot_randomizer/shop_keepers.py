"""Which shopkeeper packs sell each shop slot, and the GoodsList edits they need.

Mirrors ootrr's data/shops.json: each shop lists its keeper packs, and every keeper's goods
list is indexed by ShopItemIndex. Keepers that share one ShopParam file must agree on goods.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .goods import GoodsEdit, deal_edit, moved_edit

KOKIRI_KEEPERS: tuple[str, ...] = (
    "Npc_Kokiri_001_Shop_Adult",
    "Npc_Kokiri_001_Shop_Child",
    "Npc_Kokiri_001_Shop_Child_ShortStock",
)

# Shop name -> keeper packs that sell its shelves (ootrr data/shops.json "keepers").
# Python "Bazaar" and "Potion Shop" span Market (child) and Kakariko (adult) shelves;
# ootrr splits them into separate shops, so the keeper depends on the scene.
SHOP_KEEPERS: dict[str, tuple[str, ...]] = {
    "Kokiri Shop": KOKIRI_KEEPERS,
    "Goron Shop": ("Npc_Goron_011_Shop_Adult", "Npc_Goron_011_Shop_Child"),
    "Zora Shop": ("Npc_Zora_011_Shop_Adult", "Npc_Zora_011_Shop_Child"),
}

# (Python shop, age) -> keeper packs for shelves in that age's scenes.
SCENE_KEEPERS: dict[tuple[str, str], tuple[str, ...]] = {
    ("Bazaar", "child"): ("Npc_Hylia_018_Shop_Child",),
    ("Bazaar", "adult"): ("Npc_Hylia_018_Shop_Adult",),
    ("Potion Shop", "child"): ("Npc_Hylia_020_Shop_Child",),
    ("Potion Shop", "adult"): ("Npc_Hylia_020_Shop_Adult",),
}

# Keeper whose ShopParam is split into its own copy (ootrr shelf/split.rs).
SPLIT_KEEPER = "Npc_Hylia_020_Shop_Adult"


@dataclass(frozen=True, slots=True)
class KeeperEdit:
    keeper: str
    edit: GoodsEdit


def keeper_edits(shop: str, age: str, slot: int, actor: str, price: int, vanilla_price: int, *,
                 once: bool = True) -> list[KeeperEdit]:
    """GoodsList edits that sell `actor` in `shop` slot `slot` through the keepers for `age`."""
    if (shop, age) in SCENE_KEEPERS:
        keepers = SCENE_KEEPERS[(shop, age)]
    elif shop in SHOP_KEEPERS:
        keepers = SHOP_KEEPERS[shop]
    else:
        raise KeyError(f"no shopkeeper packs for shop {shop!r}")
    edit = deal_edit(slot, actor) if once else moved_edit(slot, actor, price - vanilla_price)
    return [KeeperEdit(k, edit) for k in keepers]


def group_by_keeper(edits: Iterable[KeeperEdit]) -> dict[str, list[GoodsEdit]]:
    """Edits per keeper pack; two edits for one slot of one keeper are an error."""
    out: dict[str, dict[int, GoodsEdit]] = {}
    for ke in edits:
        slots = out.setdefault(ke.keeper, {})
        if ke.edit.slot in slots and slots[ke.edit.slot] != ke.edit:
            raise ValueError(f"{ke.keeper} slot {ke.edit.slot} gets two different goods")
        slots[ke.edit.slot] = ke.edit
    return {k: list(v.values()) for k, v in out.items()}


def shared_goods_conflicts(by_keeper: Mapping[str, list[GoodsEdit]],
                           shared: Mapping[str, str]) -> None:
    """Raise when keepers that read one ShopParam file (keeper -> file) want different goods."""
    per_file: dict[str, dict[int, GoodsEdit]] = {}
    for keeper, edits in by_keeper.items():
        f = shared.get(keeper, keeper)
        for e in edits:
            seen = per_file.setdefault(f, {})
            if e.slot in seen and seen[e.slot] != e:
                raise ValueError(f"keepers sharing {f} want different goods in slot {e.slot}")
            seen[e.slot] = e
