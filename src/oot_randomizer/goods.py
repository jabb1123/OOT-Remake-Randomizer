"""Keeper GoodsList edits so placed shelf items sell like ootrr's goods.

A keeper's ShopParam holds an 8-slot GoodsList. Each placed slot points its goods at a
Shop_Rando_<item> work actor. Deals sell once (StockNum 1). Moved goods stay unlimited, drop
their release and sold-out gates, and lose any conditional discounts.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .byml7 import dump_byml7, parse_byml7

GOODS_KEY = "GoodsList"
GOODS_COUNT = 8
UNLIMITED = -1
SOLD_ONCE = 1


@dataclass(frozen=True, slots=True)
class GoodsEdit:
    slot: int            # GoodsList index (ShopItemIndex)
    actor: str           # work actor name, e.g. Shop_Rando_Item_Bow
    offset: int = 0      # PriceOffset from the vanilla price
    stock: int = UNLIMITED


def work_actor_path(actor: str) -> str:
    """Work actor param path for `actor`, as ootrr writes it."""
    return f"Work/Actor/{actor}.engine__actor__ActorParam.gyml"


def _neutral(good: dict[str, Any]) -> None:
    """Clear the release and sold-out game-data gates on a good."""
    release = good.get("Release")
    if isinstance(release, dict):
        for key in ("IsCheckReleaseGameData", "IsCheckSoldOutGameData"):
            if key in release:
                release[key] = False


def apply_edit(good: dict[str, Any], edit: GoodsEdit) -> None:
    """Point one good at its work actor and set its stock, price and gates."""
    good["Actor"] = work_actor_path(edit.actor)
    if "StockNum" in good or edit.stock >= 0:
        good["StockNum"] = edit.stock
    if "PriceOffset" in good or edit.offset != 0:
        good["PriceOffset"] = edit.offset
    offsets = good.get("ConditionalPriceOffsetList")
    if isinstance(offsets, list):
        offsets.clear()
    _neutral(good)


def edit_shop_param(raw: bytes, edits: list[GoodsEdit]) -> bytes:
    """Return a ShopParam file with `edits` applied to its GoodsList."""
    doc = parse_byml7(raw)
    if dump_byml7(doc) != raw:
        raise ValueError("a ShopParam file does not round trip")
    goods = doc.get(GOODS_KEY)
    if not isinstance(goods, list) or len(goods) != GOODS_COUNT:
        raise ValueError(f"a ShopParam GoodsList is not {GOODS_COUNT} long")
    for edit in edits:
        if not 0 <= edit.slot < GOODS_COUNT:
            raise ValueError(f"shop slot {edit.slot} is past the end of the GoodsList")
        apply_edit(goods[edit.slot], edit)
    return dump_byml7(doc)


def deal_edit(slot: int, actor: str) -> GoodsEdit:
    """A randomized deal: sells once, no price change."""
    return GoodsEdit(slot=slot, actor=actor, offset=0, stock=SOLD_ONCE)


def moved_edit(slot: int, actor: str, offset: int) -> GoodsEdit:
    """A moved good: unlimited stock at its shuffled price."""
    return GoodsEdit(slot=slot, actor=actor, offset=offset, stock=UNLIMITED)
