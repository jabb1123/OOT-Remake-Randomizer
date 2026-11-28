"""In-memory RomFS overlay over a source NUP that commits only changed files as a mod folder.

Edits are keyed by romfs path, as in nup_mod_export, so no TOC or extent layout is written.
Reads return the staged bytes when present, otherwise the source file (first package copy wins).
"""

from __future__ import annotations

import shutil
from pathlib import Path

from nup.read import NupReader

from .nup_mod_export import _romfs_index


class StagedRomfs:
    """Stage replaced and added romfs files over `source`, then write them with `commit`."""

    def __init__(self, source: Path) -> None:
        self.source = Path(source)
        with NupReader(str(self.source)) as r:
            self._base_index = _romfs_index(r)
        self._index_to_path = {idx: path for path, idx in self._base_index.items()}
        self._base_cache: dict[str, bytes] = {}
        self._edits: dict[str, bytes] = {}

    def __contains__(self, path: str) -> bool:
        return path in self._edits or path in self._base_index

    def read(self, path: str) -> bytes:
        if path in self._edits:
            return self._edits[path]
        return self._read_base(path)

    def paths(self) -> list[str]:
        return sorted(set(self._base_index) | set(self._edits))

    def base_paths_in_order(self) -> list[str]:
        """Source romfs paths in first-copy package/DFS order, matching the flat patcher."""
        return list(self._base_index)

    def added_paths(self) -> list[str]:
        return [p for p in self._edits if p not in self._base_index]

    def is_staged(self, path: str) -> bool:
        return path in self._edits

    def path_of_index(self, file_index: int) -> str | None:
        """Romfs path of a source file index, or None when no base path maps to it."""
        return self._index_to_path.get(file_index)

    def _read_base(self, path: str) -> bytes:
        if path not in self._base_index:
            raise KeyError(path)
        if path not in self._base_cache:
            with NupReader(str(self.source)) as r:
                self._base_cache[path] = r.read_file(self._base_index[path])
        return self._base_cache[path]

    def replace(self, path: str, data: bytes) -> None:
        if path not in self:
            raise KeyError(f"{path!r} is not in the source romfs; use add()")
        self._edits[path] = bytes(data)

    def add(self, path: str, data: bytes) -> None:
        if path in self:
            raise KeyError(f"{path!r} already exists; use replace()")
        self._edits[path] = bytes(data)

    def changed(self) -> dict[str, bytes]:
        """Return staged files whose content differs from the source."""
        out: dict[str, bytes] = {}
        for path, data in self._edits.items():
            if path in self._base_index and self._same_as_base(path, data):
                continue
            out[path] = data
        return out

    def commit(self, mod_dir: Path) -> int:
        """Replace `mod_dir/romfs` with the changed files. Returns the number written."""
        changed = self.changed()
        romfs_root = Path(mod_dir) / "romfs"
        shutil.rmtree(romfs_root, ignore_errors=True)
        for path, data in changed.items():
            target = romfs_root.joinpath(*path.split("/"))
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        return len(changed)

    def _same_as_base(self, path: str, data: bytes) -> bool:
        return self._read_base(path) == data
