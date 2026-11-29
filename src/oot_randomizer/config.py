from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class RandomizerConfig:
    seed: int = 0
    goal: str = "ganon"
    logic: str = "glitchedless"
    shuffle_items: bool = True
    shuffle_dungeons: bool = True
    shuffle_songs: bool = True
    shuffle_event_items: bool = True
    shuffle_npc_items: bool = True
    shuffle_skull_rewards: bool = True
    use_logic: bool = True
    logic_file: str | None = None
    all_locations_reachable: bool = True
    bombchus_in_logic: bool = True
    one_major_per_dungeon: bool = False
    # Shopsanity: shop shelf slots randomized per shop (0 = off, max 4).
    shop_slots_per_shop: int = 2
    # Loose overworld heart pieces hold randomized pickupable items.
    shuffle_heart_pieces: bool = True
    skip_intro: bool = False
    # Skip lock for cutscenes: "off" keeps the game's locks, "story" unlocks the opening and credits
    # movies, "all" clears the global lock. Values are listed in cutscene_skips.SKIP_CUTSCENE_MODES.
    skip_cutscenes: str = "off"
    output_path: str | None = None
    # When set, write a loose-file RomFS mod folder into this directory instead of a ROM copy.
    mod_dir: str | None = None
    item_pool_limit: int = 12
    dungeon_pool_limit: int = 6
    # Complete item families become progressive copies (progressive.py); off keeps the vanilla items.
    progressive_items: bool = False

    def normalized_seed(self) -> int:
        return self.seed if self.seed != 0 else 1
