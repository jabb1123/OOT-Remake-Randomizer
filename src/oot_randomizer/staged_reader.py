"""NupReader view whose file reads return the staged overlay bytes when a file was edited."""

from __future__ import annotations

from nup.read import NupReader

from .staged_romfs import StagedRomfs


class StagedReader:
    """Delegates TOC access to a NupReader; read_file sees StagedRomfs edits first."""

    def __init__(self, reader: NupReader, staged: StagedRomfs) -> None:
        self._reader = reader
        self._staged = staged

    def __getattr__(self, name: str):
        return getattr(self._reader, name)

    def read_file(self, file_index: int) -> bytes:
        path = self._staged.path_of_index(file_index)
        if path is not None and self._staged.is_staged(path):
            return self._staged.read(path)
        return self._reader.read_file(file_index)
