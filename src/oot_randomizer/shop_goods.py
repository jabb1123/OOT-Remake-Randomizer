"""Keeper GoodsList writes for shopkeeper packs, with ootrr's Kakariko split.

Verified layout of a keeper pack (Pack/Actor/<keeper>.pack.zs):
  Actor/<keeper>.engine__actor__ActorParam.bgyml   Components.ShopRef (absent in vanilla)
  Component/ShopParam/<shop>.game__component__ShopParam.bgyml   GoodsList

Port of ootrr shelf/split.rs: the Kakariko adult keeper gets its own ShopParam copy.
"""

from __future__ import annotations

from collections.abc import Mapping

from .byml7 import parse_byml7, dump_byml7
from .goods import GoodsEdit, edit_shop_param
from .shop_keepers import SPLIT_KEEPER
from .shops import ref_to_pack_path

COMPONENTS = "Components"
REF = "ShopRef"
SHOP_PARAM_DIR = "Component/ShopParam/"
SHOP_PARAM_EXT = ".game__component__ShopParam.bgyml"
ACTOR_EXT = ".engine__actor__ActorParam.bgyml"
ACTOR_DIR = "Actor/"
SHARED_SHOP = "Npc_Hylia_020_Shop"


def actor_file(keeper: str) -> str:
    """Pack-relative path of a keeper's actor param."""
    return f"{ACTOR_DIR}{keeper}{ACTOR_EXT}"


def shop_param_file(shop: str) -> str:
    """Pack-relative path of a ShopParam, named after its shop."""
    return f"{SHOP_PARAM_DIR}{shop}{SHOP_PARAM_EXT}"


def shop_ref(files: Mapping[str, bytes], keeper: str) -> str | None:
    """ShopRef of a keeper's actor, following $parent within the pack (None if absent)."""
    seen: set[str] = set()
    path: str | None = actor_file(keeper)
    while path and path in files and path not in seen:
        seen.add(path)
        doc = parse_byml7(files[path])
        comps = doc.get(COMPONENTS)
        ref = comps.get(REF) if isinstance(comps, dict) else None
        if isinstance(ref, str) and ref:
            return ref.removeprefix("?")
        path = _parent_pack_path(doc.get("$parent"))
    return None


def _parent_pack_path(parent: object) -> str | None:
    """Pack-relative path of a $parent actor reference (Work/Actor/X.gyml -> Actor/X.bgyml)."""
    if not isinstance(parent, str) or not parent.startswith("Work/"):
        return None
    return ref_to_pack_path(parent)


def split_keeper(files: dict[str, bytes], keeper: str = SPLIT_KEEPER) -> dict[str, bytes]:
    """Give a keeper its own ShopParam copy and point its ShopRef there. Idempotent (split.rs)."""
    own = shop_param_file(keeper)
    if own in files:
        return files
    shared = shop_param_file(SHARED_SHOP)
    if shared not in files:
        raise ValueError(f"{keeper} pack does not hold {shared}")
    actor_path = actor_file(keeper)
    raw = files[actor_path]
    doc = parse_byml7(raw)
    if dump_byml7(doc) != raw:
        raise ValueError(f"{keeper} actor param does not round trip")
    comps = doc.get(COMPONENTS)
    if not isinstance(comps, dict):
        raise ValueError(f"{keeper} actor param has no {COMPONENTS}")
    if REF in comps:
        raise ValueError(f"{keeper} already names its own goods list")
    comps[REF] = own
    out = dict(files)
    out[actor_path] = dump_byml7(doc)
    out[own] = files[shared]
    return out


def apply_keeper_goods(files: dict[str, bytes], keeper: str, edits: list[GoodsEdit], *,
                       split: bool = False) -> dict[str, bytes]:
    """Return a keeper pack's files with `edits` applied to the GoodsList it reads.

    With `split`, the keeper first gets its own ShopParam copy (SPLIT_KEEPER only).
    """
    if split:
        files = split_keeper(files, keeper)
    target = shop_ref(files, keeper)
    if target is None:
        target = shop_param_file(SHARED_SHOP)
    if target not in files:
        raise ValueError(f"{keeper} reads {target}, which the pack does not hold")
    out = dict(files)
    out[target] = edit_shop_param(files[target], edits)
    return out
