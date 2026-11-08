"""Finding installed Soul Blocks.

Reaper looks for block folders (folders with a ``soul.toml``) in:

1. the Crypt, ``~/.reaper/crypt/<block>/``: where ``reaper harvest`` (Phase 2)
   will install blocks;
2. the folders listed in ``REAPER_BLOCK_PATH`` (separated by ``;`` on Windows and
   ``:`` elsewhere, like ``PATH``). Each entry is either a block folder itself or a
   folder of block folders, e.g. this repo's ``blocks/``. This is for developing
   and testing blocks without installing them (D25).

If two blocks have the same name, the first one found wins and the other is
reported as a duplicate.
"""

from __future__ import annotations

import difflib
import os
from dataclasses import dataclass
from pathlib import Path

from reaper.home import Home
from reaper.manifest import MANIFEST_FILE, Manifest, ManifestError, load_manifest

BLOCK_PATH_ENV = "REAPER_BLOCK_PATH"


@dataclass(frozen=True)
class BlockEntry:
    """A block folder Reaper found. ``manifest`` is None if it is broken."""

    name: str
    folder: Path
    source: str  # "crypt" or "REAPER_BLOCK_PATH"
    manifest: Manifest | None = None
    error: str | None = None  # why it can't be used

    @property
    def ok(self) -> bool:
        return self.manifest is not None and self.error is None


class UnknownBlock(LookupError):
    """No block with that name."""


def block_path_dirs() -> list[Path]:
    """The folders listed in ``REAPER_BLOCK_PATH``, in order."""
    value = os.environ.get(BLOCK_PATH_ENV, "")
    return [Path(part).expanduser().resolve() for part in value.split(os.pathsep) if part.strip()]


def _block_folders(root: Path) -> list[Path]:
    """``root`` itself if it is a block folder, else its child block folders."""
    if (root / MANIFEST_FILE).is_file():
        return [root]
    if not root.is_dir():
        return []
    return sorted(p for p in root.iterdir() if (p / MANIFEST_FILE).is_file())


class Registry:
    """All the blocks Reaper can see, by name."""

    def __init__(self, home: Home, extra_dirs: list[Path] | None = None) -> None:
        self.home = home
        self.extra_dirs = block_path_dirs() if extra_dirs is None else extra_dirs
        self.entries: list[BlockEntry] = []
        self._by_name: dict[str, BlockEntry] = {}
        self._scan()

    def _scan(self) -> None:
        places = [(self.home.crypt, "crypt")] + [(d, BLOCK_PATH_ENV) for d in self.extra_dirs]
        for root, source in places:
            for folder in _block_folders(root):
                entry = self._load(folder, source)
                if entry.name in self._by_name:
                    first = self._by_name[entry.name]
                    entry = BlockEntry(
                        entry.name,
                        folder,
                        source,
                        error=f"duplicate: a block named '{entry.name}' was already found "
                        f"in {first.folder}, which is the one Reaper uses",
                    )
                else:
                    self._by_name[entry.name] = entry
                self.entries.append(entry)

    @staticmethod
    def _load(folder: Path, source: str) -> BlockEntry:
        try:
            manifest = load_manifest(folder)
        except ManifestError as e:
            return BlockEntry(folder.name, folder, source, error=str(e))
        return BlockEntry(manifest.name, folder, source, manifest=manifest)

    def get(self, name: str) -> BlockEntry:
        """The block called ``name``. Raises :class:`UnknownBlock` with a suggestion."""
        entry = self._by_name.get(name)
        if entry is not None:
            return entry
        close = difflib.get_close_matches(name, list(self._by_name), n=1)
        hint = f" (did you mean '{close[0]}'?)" if close else ""
        raise UnknownBlock(f"no Soul Block named '{name}'{hint}. Run 'reaper list' to see them.")

    @property
    def names(self) -> list[str]:
        return sorted(self._by_name)
