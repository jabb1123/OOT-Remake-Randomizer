"""NupChestPatcher's write API over a StagedRomfs overlay instead of an in-place NUP.

Stored bytes match what NupChestPatcher writes, so commit() equals export_mod on the same edits.
"""

from __future__ import annotations

import struct

import zstandard as zstd

from .nup_chest_patcher import (
    RESTBL_MARGIN,
    ChestSwapResult,
    NupPatchError,
    _align32,
    _apply_chest_swaps,
    _decompress,
    _detect_dict_id,
    _is_zstd_frame,
    _load_dicts_from_sarc,
    _recompress,
    _restbl_entry_offset,
    restbl_set_sizes,
)
from .staged_romfs import StagedRomfs


class StagedNupPatcher:
    """Writes romfs edits into a StagedRomfs using the same transforms as NupChestPatcher."""

    def __init__(self, staged: StagedRomfs, zsdic_pack: bytes) -> None:
        self.staged = staged
        self._dicts = _load_dicts_from_sarc(zsdic_pack)
        self.size_changes: dict[str, tuple[int, int]] = {}
        self._grown_base: dict[str, dict[str, int]] = {}

    def read_file(self, filename: str) -> bytes:
        """Decompressed bytes of a romfs file, by leaf name."""
        path = self._path_for(filename)
        compressed = self.staged.read(path)
        if _is_zstd_frame(compressed):
            return _decompress(compressed, self._dicts)
        return compressed

    def replace_file(self, filename: str, transform) -> int:
        """Apply `transform(decompressed_bytes) -> bytes` to a romfs file, by leaf name."""
        path = self._path_for(filename)
        compressed = self.staged.read(path)
        stored_raw = not _is_zstd_frame(compressed)
        original = compressed if stored_raw else _decompress(compressed, self._dicts)
        patched = transform(original)
        if stored_raw:
            recompressed = patched
        else:
            dict_id = _detect_dict_id(compressed)
            if dict_id is None:
                recompressed = zstd.ZstdCompressor(level=19).compress(patched)
            else:
                recompressed = _recompress(patched, self._dicts, dict_id)
        self.staged.replace(path, recompressed)
        self._record_size(path, len(patched))
        return 1

    def patch_scene(
        self,
        scene_bcett_filename: str,
        swap_map: dict[str, str],
        compress_level: int = 22,
        target_replacements: list[dict] | None = None,
    ) -> ChestSwapResult:
        """Chest swap on a bcett file in the overlay; mirrors NupChestPatcher.patch_scene."""
        path = self._path_for(scene_bcett_filename)
        orig_compressed = self.staged.read(path)
        orig_dict_id = _detect_dict_id(orig_compressed)
        if orig_dict_id is None:
            raise NupPatchError(f"No ZSTD dictionary in frame for {scene_bcett_filename}")
        byml = bytearray(_decompress(orig_compressed, self._dicts))
        orig_len = len(byml)

        chests_found, swaps_applied, patched_count = _apply_chest_swaps(
            byml, swap_map, target_replacements or []
        )

        new_compressed = _recompress(bytes(byml), self._dicts, orig_dict_id, compress_level)
        self.staged.replace(path, new_compressed)
        self._record_size(path, len(byml))

        return ChestSwapResult(
            scene_file=scene_bcett_filename,
            chests_found=chests_found,
            chests_patched=patched_count,
            swaps=swaps_applied,
            new_extent_offset=0,
            new_extent_size=len(new_compressed),
        )

    def add_file(self, path: str, data: bytes) -> None:
        # Overlay keys are romfs paths, so the package the NUP add targets is not needed here.
        self.staged.add(path, data)

    def add_files(self, package_index: int, files: list[tuple[str, bytes]]) -> list[str]:
        """Stage new romfs files; `package_index` is accepted for NupChestPatcher parity."""
        for path, data in files:
            self.add_file(path, data)
        return [path for path, _ in files]

    def update_resource_size_tables(self) -> int:
        """Grow RESTBL entries for every patched resource.

        Idempotent: each entry is set to its base size plus the current growth, so repeated
        calls (shop step and the final RomPatcher step) never stack the growth twice.
        """
        if not self.size_changes:
            return 0
        updated = 0
        for path in self._resource_size_tables():
            table = bytearray(zstd.ZstdDecompressor().decompress(self.staged.read(path), max_output_size=1 << 28))
            if table[:6] != b"RESTBL":
                continue
            base_sizes = self._grown_base.setdefault(path, {})
            for resource, (orig_len, new_len) in self.size_changes.items():
                if new_len <= orig_len:
                    continue
                size_off = _restbl_entry_offset(table, resource)
                if size_off is None:
                    continue
                if resource not in base_sizes:
                    base_sizes[resource] = struct.unpack_from("<I", table, size_off)[0]
                growth = _align32(new_len) - _align32(orig_len) + _align32(RESTBL_MARGIN)
                struct.pack_into("<I", table, size_off, base_sizes[resource] + growth)
                updated += 1
            self.staged.replace(path, zstd.ZstdCompressor(level=19).compress(bytes(table)))
        return updated

    def add_resource_sizes(
        self,
        sizes: dict[str, int],
        new_paths: set[str] | frozenset[str] = frozenset(),
        copies: dict[str, str] | None = None,
    ) -> int:
        """Set (and insert if missing) RESTBL sizes in every ResourceSizeTable."""
        if not sizes and not copies:
            return 0
        written = 0
        for path in self._resource_size_tables():
            table = zstd.ZstdDecompressor().decompress(self.staged.read(path), max_output_size=1 << 28)
            if table[:6] != b"RESTBL":
                continue
            table_sizes = dict(sizes)
            for dst, src in (copies or {}).items():
                if dst in table_sizes:
                    continue
                src_off = _restbl_entry_offset(table, src)
                if src_off is None:
                    raise NupPatchError(f"RESTBL has no size for {src!r} to copy to {dst!r}")
                table_sizes[dst] = struct.unpack_from("<I", table, src_off)[0]
            table = restbl_set_sizes(table, table_sizes, new_paths)
            self.staged.replace(path, zstd.ZstdCompressor(level=19).compress(table))
            written += 1
        return written

    def _resource_size_tables(self) -> list[str]:
        return sorted(
            p for p in self.staged.paths()
            if p.rsplit("/", 1)[-1].startswith("ResourceSizeTable") and p.endswith(".rsizetable.zs")
        )

    def _record_size(self, path: str, new_len: int) -> None:
        """Keep the first-seen base length for a logical file; later writes only update new_len."""
        key = path.removesuffix(".zs")
        prev_orig = self.size_changes[key][0] if key in self.size_changes else self._base_len(path)
        self.size_changes[key] = (prev_orig, new_len)

    def _base_len(self, path: str) -> int:
        """Decompressed length of the untouched NUP copy."""
        base = self.staged._read_base(path)
        return len(_decompress(base, self._dicts)) if _is_zstd_frame(base) else len(base)

    def _path_for(self, filename: str) -> str:
        """First romfs path with this leaf name, in the same package/DFS order as NupChestPatcher."""
        for p in self.staged.base_paths_in_order():
            if p.rsplit("/", 1)[-1] == filename:
                return p
        for p in sorted(self.staged.added_paths()):
            if p.rsplit("/", 1)[-1] == filename:
                return p
        raise NupPatchError(f"{filename!r} not found in NUP romfs")
