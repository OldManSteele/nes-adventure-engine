"""Reads the spike Room (engine/src/room_spike.c) so tests can compare the nametable with the map (task 2.4, P4).

The tests do not ask the ROM for its map. They read the C source, so a bug in the Engine's Streaming code cannot
hide behind a wrong copy of the data.
"""
from __future__ import annotations
import re
from dataclasses import dataclass
from pathlib import Path
from nesbuild.tools import REPO_ROOT

ROOM_SOURCE = REPO_ROOT / "engine" / "src" / "room_spike.c"
VROOM_SOURCE = REPO_ROOT / "engine" / "src" / "room_vspike.c"
ROOM_HEIGHT = 13                # Horizontal_Scrolling Rooms are 13 Metatiles tall (R10.10)
MIN_WIDTH, MAX_WIDTH = 32, 256  # and 32 to 256 wide
VROOM_WIDTH = 16               # Vertical_Scrolling Rooms are one screen wide (R10.11)
VROOM_MIN_HEIGHT, VROOM_MAX_HEIGHT = 26, 240
PALETTES_FOR_ROOMS = 3          # palettes 0 to 2; palette 3 belongs to the HUD (design 4.2)


@dataclass(frozen=True)
class Room:
    width: int
    height: int
    map: tuple[int, ...]        # row-major, one byte per Metatile (R9.10)
    tl: tuple[int, ...]         # Metatile_Table: four Tile indices and the palette of every entry
    tr: tuple[int, ...]
    bl: tuple[int, ...]
    br: tuple[int, ...]
    pal: tuple[int, ...]

    def at(self, column: int, row: int) -> int:
        return self.map[row * self.width + column]

    @property
    def max_camera(self) -> int:
        return self.width * 16 - 256

    @property
    def max_camera_y(self) -> int:
        """Vertical_Scrolling Room: the Room's extent minus one Playfield (12 Metatile rows, 192 pixels, task 30), R10.16."""
        return self.height * 16 - 192


def _strip_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


def _array(text: str, name: str) -> tuple[int, ...]:
    m = re.search(rf"\b{name}\s*\[[^\]]*\]\s*=\s*\{{(.*?)\}}\s*;", text, re.S)
    if m is None:
        raise ValueError(f"{ROOM_SOURCE.name}: no array '{name}'")
    return tuple(int(v, 0) for v in re.findall(r"0[xX][0-9A-Fa-f]+|\d+", m.group(1)))


def _scalar(text: str, name: str) -> int:
    m = re.search(rf"#define\s+{name}\s+(0[xX][0-9A-Fa-f]+|\d+)\b", text)
    if m is None:
        raise ValueError(f"{ROOM_SOURCE.name}: no value '{name}'")
    return int(m.group(1), 0)


def load_vroom(path: Path = VROOM_SOURCE, tables: Path = ROOM_SOURCE) -> Room:
    """The spike Vertical_Scrolling Room (16 wide) with the Metatile_Table of the horizontal spike Room."""
    text = _strip_comments(Path(path).read_text())
    t = _strip_comments(Path(tables).read_text())
    return Room(_scalar(text, "VROOM_WIDTH"), _scalar(text, "VROOM_HEIGHT"), _array(text, "vroom_map"),
                _array(t, "mt_tl"), _array(t, "mt_tr"), _array(t, "mt_bl"), _array(t, "mt_br"), _array(t, "mt_pal"))


def load_partner_table(path: Path = VROOM_SOURCE) -> tuple[int, ...]:
    return _array(_strip_comments(Path(path).read_text()), "ring_partner")


def load_room(path: Path = ROOM_SOURCE) -> Room:
    text = _strip_comments(Path(path).read_text())
    return Room(_scalar(text, "ROOM_WIDTH"), _scalar(text, "ROOM_HEIGHT"), _array(text, "room_map"),
                _array(text, "mt_tl"), _array(text, "mt_tr"), _array(text, "mt_bl"), _array(text, "mt_br"),
                _array(text, "mt_pal"))


def validate_room(room: Room) -> list[str]:
    """The rules of R10.10 and R9.10 to R9.13 that apply to the spike data. Returns the error texts."""
    errors = []
    if not MIN_WIDTH <= room.width <= MAX_WIDTH:
        errors.append(f"room width {room.width} is outside {MIN_WIDTH} to {MAX_WIDTH} Metatiles")
    if room.height != ROOM_HEIGHT:
        errors.append(f"room height {room.height} must be {ROOM_HEIGHT} Metatiles")
    return errors + _validate_map_and_table(room)


def validate_vroom(room: Room) -> list[str]:
    """The rules of R10.11 (16 wide, 26 to 240 tall) and R9.10 to R9.13 for a Vertical_Scrolling Room."""
    errors = []
    if room.width != VROOM_WIDTH:
        errors.append(f"vertical room width {room.width} must be {VROOM_WIDTH} Metatiles")
    if not VROOM_MIN_HEIGHT <= room.height <= VROOM_MAX_HEIGHT:
        errors.append(f"vertical room height {room.height} is outside {VROOM_MIN_HEIGHT} to {VROOM_MAX_HEIGHT} Metatiles")
    return errors + _validate_map_and_table(room)


def _validate_map_and_table(room: Room) -> list[str]:
    errors = []
    if len(room.map) != room.width * room.height:
        errors.append(f"room map has {len(room.map)} bytes, expected {room.width} x {room.height} = "
                      f"{room.width * room.height}")
    count = len(room.tl)
    if not len(room.tr) == len(room.bl) == len(room.br) == len(room.pal) == count:
        errors.append("the Metatile_Table arrays have different lengths")
        return errors
    if count > 256:
        errors.append(f"Metatile_Table has {count} entries, the most is 256")
    for i, value in enumerate(room.map):
        if value >= count:
            errors.append(f"map entry at column {i % room.width} row {i // room.width} is {value}, "
                          f"but the Metatile_Table has only {count} entries")
            break
    seen: dict[tuple[int, ...], int] = {}
    for i in range(count):
        if room.pal[i] >= PALETTES_FOR_ROOMS:
            errors.append(f"Metatile_Table entry {i} has palette {room.pal[i]}, the Room palettes are 0 to "
                          f"{PALETTES_FOR_ROOMS - 1} (palette 3 is reserved for the HUD)")
        key = (room.tl[i], room.tr[i], room.bl[i], room.br[i], room.pal[i])
        if key in seen:
            errors.append(f"Metatile_Table entries {seen[key]} and {i} have the same Tiles and palette, "
                          f"so the nametable cannot be decoded back to the map")
        seen.setdefault(key, i)
    return errors


def lua_tables(room: Room) -> str:
    """Lua source for the Room: W, MAP (flat, 1-based), TL, TR, BL, BR, PAL (index = Metatile + 1)."""
    def arr(values):
        return "{" + ",".join(str(v) for v in values) + "}"
    return (f"local W = {room.width}\nlocal MAP = {arr(room.map)}\nlocal TL, TR = {arr(room.tl)}, {arr(room.tr)}\n"
            f"local BL, BR, PAL = {arr(room.bl)}, {arr(room.br)}, {arr(room.pal)}\n")
