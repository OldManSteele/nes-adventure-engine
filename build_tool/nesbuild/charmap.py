"""The character map and the text conversion (task 13.5 part B; R47.2, R47.3, design 5.13; docs/spec-proposals/text-13-5.md decision 3).
`config/charmap.yaml` (optional) says which font Tile draws each character. Without it the default map is used: the HUD font of the engine
(A to Z, 0 to 9 and the space; Tile = ASCII code - 32), so every project without the file builds byte for byte as before.
`text_to_tiles` is the one conversion that hud.py and codegen.py use.
"""
from __future__ import annotations
from typing import Any, Mapping
from .diagnostics import ErrorList

CHARMAP_FILE = "charmap.yaml"
SHOWN_FILE = "config/charmap.yaml"
DEFAULT_CHARMAP: dict[str, int] = {c: ord(c) - 32 for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 "}
DEFAULT_WORDS = "digits, capital letters and spaces (the HUD font)"


class CharmapError(Exception):
    """An unmapped character, raised by `text_to_tiles` when no ErrorList is given."""


def charmap_of(models: Mapping[str, Any]) -> dict[str, int]:
    """The map of the Game_Project: the file when there is one (it replaces the default), else DEFAULT_CHARMAP. Entries that `check_charmap` refuses are
    still read (the first definition of a character wins) so that one bad entry does not report every text."""
    data = models.get(CHARMAP_FILE)
    if not isinstance(data, Mapping):
        return dict(DEFAULT_CHARMAP)
    out: dict[str, int] = {}
    for ch, tile in (data.get("characters") or {}).items():
        out.setdefault(str(ch), int(tile))
    for r in data.get("ranges") or []:
        first, last = str(r["first"]), str(r["last"])
        for n in range(ord(first), ord(last) + 1):
            out.setdefault(chr(n), int(r["tile"]) + n - ord(first))
    return out


def words(models: Mapping[str, Any]) -> str:
    """The characters of the map in the words of an error message (the default words when the map is the default map)."""
    return DEFAULT_WORDS if charmap_of(models) == DEFAULT_CHARMAP else "the characters of config/charmap.yaml"


def unmapped(text: str, charmap: Mapping[str, int]) -> list[str]:
    """The characters of `text` that the map has no Tile for, sorted, each once."""
    return sorted({c for c in text if c not in charmap})


def text_to_tiles(text: str, key: str, file: str, charmap: Mapping[str, int] | None = None, errors: ErrorList | None = None, line: int = 1) -> list[int]:
    """The font Tiles of `text` (one Tile a character). An unmapped character (R47.3) is a Config_Error naming `file`, `key` and the character: recorded in `errors` (the
    character becomes Tile 0, so the caller can go on and report the next text) or, without `errors`, raised as CharmapError with the same words."""
    cmap = DEFAULT_CHARMAP if charmap is None else charmap
    tiles: list[int] = []
    for ch in text:
        tile = cmap.get(ch)
        if tile is None:
            expected = "a character that the character map has a Tile for (R47.3)"
            found = f'"{text}": {ch!r} is not in the character map'
            if errors is None:
                raise CharmapError(f"{file}:{line}: {key}: expected {expected}, found {found}")
            errors.add_text(file, line, key, expected, found)
            tile = 0
        tiles.append(tile)
    return tiles


def check_charmap(models: Mapping[str, Any], errors: ErrorList) -> None:
    """The checks that the Schema cannot make: a range runs forward and its Tiles stay below 256; a character is defined once."""
    data = models.get(CHARMAP_FILE)
    if not isinstance(data, Mapping):
        return
    seen: dict[str, str] = {}
    chars = data.get("characters") or {}
    for ch in chars:
        seen[str(ch)] = f"characters[{ch}]"
    ranges = data.get("ranges") or []
    for i, r in enumerate(ranges):
        line = getattr(r, "line", 1)
        first, last, tile = str(r["first"]), str(r["last"]), int(r["tile"])
        path = f"ranges[{i}]"
        if ord(last) < ord(first):
            errors.add_text(SHOWN_FILE, line, path, "last at or after first (by character code)", f"first {first!r}, last {last!r}")
            continue
        if tile + ord(last) - ord(first) > 255:
            errors.add_text(SHOWN_FILE, line, path, "Tiles that end at 255 or less", f"tile {tile} for {ord(last) - ord(first) + 1} characters")
            continue
        for n in range(ord(first), ord(last) + 1):
            c = chr(n)
            if c in seen:
                errors.add_text(SHOWN_FILE, line, path, "every character mapped once", f"{c!r} is also mapped by {seen[c]}")
            else:
                seen[c] = path
