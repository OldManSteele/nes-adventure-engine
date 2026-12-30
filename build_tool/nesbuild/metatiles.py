"""The Metatile_Table and the Metatile_Map checks (task 7.2; R4.6, R4.7, R5.4, R9.9 to R9.13, R9.19, R10.9 to R10.11; design 5.2, 6.2).

`table_from_models` reads the Metatile_Table from `config/metatiles.yaml` (checked by `engine/schema/metatiles.schema.yaml`).
`emit_metatile_table` writes it as the 1280 bytes of design 5.2: five arrays of 256 bytes (`tile_tl`, `tile_tr`, `tile_bl`,
`tile_br`, `props`), unused entries zero. `check_dimensions` and `check_indices` check one Room against its Room_Type and
the table. Every problem is a Config_Error that names the Tiled_Map file, the line and the field."""

from __future__ import annotations

from dataclasses import dataclass

from .diagnostics import ErrorList, LDict
from .tiledload import TiledRoom

COLLISION_TYPES = {"empty": 0, "solid": 1, "platform": 2, "hazard": 3, "ladder": 4}   # props bits 0 to 2 (design 5.2)
PROP_PALETTE_SHIFT = 3                  # props bits 3 and 4: the palette attribute
PROP_DYNAMIC = 0x20                     # props bit 5: the Metatile lies in an override region (R6.34, task 8 and later)
PROP_BEHIND = 0x40                      # props bit 6: the Player walks behind it (`behind: true`, the mage game 2026-12)
TABLE_SIZE = 256                        # R9.13
TABLE_BYTES = 5 * TABLE_SIZE
MAX_INDEX_ERRORS = 10                   # a wrong map is reported with its first cells, not thousands of lines

# Room dimensions in Metatiles per Room_Type: (width low, width high, height low, height high). R10.9 to R10.11.
ROOM_SHAPES = {
    "Non_Scrolling": (16, 16, 12, 12),
    "Horizontal_Scrolling": (32, 256, 12, 12),
    "Vertical_Scrolling": (16, 16, 24, 240),
}
SCROLL_AXIS = {"Non_Scrolling": None, "Horizontal_Scrolling": "horizontal", "Vertical_Scrolling": "vertical"}
ROOM_TYPE_CODE = {"Non_Scrolling": 0, "Horizontal_Scrolling": 1, "Vertical_Scrolling": 2}


@dataclass(frozen=True)
class Metatile:
    name: str
    tiles: tuple[int, int, int, int]    # top-left, top-right, bottom-left, bottom-right Tile indices (R9.11)
    palette: int                        # the 2-bit background palette attribute
    collision: str                      # one of COLLISION_TYPES
    drift: int = 0                      # task 13B.6 (R54.1): the drift velocity in 1/256 pixel a frame, signed (negative: left); 0 = none
    behind: bool = False                # props bit 6: the Player walks behind it (the mage game, 2026-12)


@dataclass(frozen=True)
class MetatileTable:
    entries: tuple[Metatile, ...]
    file: str = "config/metatiles.yaml"
    dynamic: frozenset = frozenset()    # indices of the twin entries (R1.34, task 11.4 part B): same graphics and collision, props bit 5 set

    def __len__(self) -> int:
        return len(self.entries)

    def collision_of(self, index: int) -> str:
        return self.entries[index].collision


def drift_velocity(drift) -> int:
    """The signed 1/256 pixel velocity of a `drift` mapping of metatiles.yaml (0 for none). The Schema has checked the direction and the range (R54.1)."""
    if not drift:
        return 0
    speed = round(drift["speed"] * 256)
    return -speed if drift["direction"] == "left" else speed
def table_from_models(models: dict[str, LDict]) -> MetatileTable | None:
    """The Metatile_Table of the checked `metatiles.yaml`, or None when the project has no such file."""
    data = models.get("metatiles.yaml")
    if data is None:
        return None
    return MetatileTable(tuple(Metatile(m["name"], tuple(m["tiles"]), m["palette"], m["collision"], drift_velocity(m.get("drift")), bool(m.get("behind", False))) for m in data["metatiles"]))


def behind_in_use(models) -> bool:
    """True when a Metatile of the project has `behind: true` (the switch -D BEHIND of oam_build.s)."""
    data = models.get("metatiles.yaml")
    return bool(data) and any(m.get("behind") for m in data.get("metatiles", ()))
def props_byte(entry: Metatile, dynamic: bool = False) -> int:
    return COLLISION_TYPES[entry.collision] | (entry.palette << PROP_PALETTE_SHIFT) | (PROP_DYNAMIC if dynamic else 0) | (PROP_BEHIND if entry.behind else 0)


def emit_metatile_table(table: MetatileTable) -> bytes:
    """The `metatile_table` ROM_Data_Table: tile_tl[256], tile_tr[256], tile_bl[256], tile_br[256], props[256] (design 5.2).

    The result is always 1280 bytes. Entries beyond the table are zero (a Metatile map cannot name them: `check_indices`)."""
    arrays = [bytearray(TABLE_SIZE) for _ in range(5)]
    for i, entry in enumerate(table.entries):
        for corner in range(4):
            arrays[corner][i] = entry.tiles[corner]
        arrays[4][i] = props_byte(entry, i in table.dynamic)
    return b"".join(bytes(a) for a in arrays)


def decode_metatile_table(data: bytes) -> list[tuple[tuple[int, int, int, int], int, int, bool]]:
    """Read the 1280 bytes back: for each of the 256 entries (tiles, collision code, palette, dynamic flag)."""
    if len(data) != TABLE_BYTES:
        raise ValueError(f"a Metatile_Table is {TABLE_BYTES} bytes, got {len(data)}")
    out = []
    for i in range(TABLE_SIZE):
        props = data[4 * TABLE_SIZE + i]
        out.append(((data[i], data[TABLE_SIZE + i], data[2 * TABLE_SIZE + i], data[3 * TABLE_SIZE + i]),
                    props & 7, (props >> PROP_PALETTE_SHIFT) & 3, bool(props & PROP_DYNAMIC)))
    return out


def describe_shape(room_type: str) -> str:
    wl, wh, hl, hh = ROOM_SHAPES[room_type]
    width = f"{wl}" if wl == wh else f"{wl} to {wh}"
    height = f"{hl}" if hl == hh else f"{hl} to {hh}"
    return f"{width} Metatiles wide and {height} tall"


def check_dimensions(room: TiledRoom, errors: ErrorList) -> bool:
    """The Room's width and height lie in the range of its Room_Type (R4.7, R10.9 to R10.11). Returns True when they do."""
    wl, wh, hl, hh = ROOM_SHAPES[room.room_type]
    ok = True
    for field, value, lo, hi in (("width", room.width, wl, wh), ("height", room.height, hl, hh)):
        if lo <= value <= hi:
            continue
        ok = False
        want = f"{lo}" if lo == hi else f"{lo} to {hi}"
        errors.add_text(room.file, room.lines.get(field, 1), field,
                        f"{want} Metatiles (Room {room.name}, Room_Type {room.room_type}: {describe_shape(room.room_type)})",
                        f"{value}" + (" (the HUD_Band is 48 pixels tall since task 30, so a Room has one Metatile row less: remove one row, see build_tool/scripts/trim_room_row.py)" if field == "height" and value == hl + 1 else ""))
    return ok


def check_indices(room: TiledRoom, table: MetatileTable, errors: ErrorList) -> bool:
    """Every Metatile index of the Metatile_Map is an entry of the Metatile_Table (R4.6). Returns True when they all are."""
    n = len(table)
    bad = [i for i, m in enumerate(room.metatiles) if m >= n]
    for i in bad[:MAX_INDEX_ERRORS]:
        row, col = divmod(i, room.width)
        line = room.cell_lines[i] if i < len(room.cell_lines) else 1
        errors.add_text(room.file, line, f"{room.layer_path}.data[{i}]",
                        f"a Metatile index from 0 to {n - 1} (Room {room.name}; the Metatile_Table in {table.file} has {n} entries)",
                        f"{room.metatiles[i]} (cell value {room.metatiles[i] + room.first_gid}) at row {row}, column {col}")
    if len(bad) > MAX_INDEX_ERRORS:
        errors.add_text(room.file, room.lines.get("width", 1), f"{room.layer_path}.data", "every Metatile index inside the Metatile_Table",
                        f"{len(bad) - MAX_INDEX_ERRORS} more bad cells not listed")
    return not bad
