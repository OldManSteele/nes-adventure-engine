"""Independent model of the Vertical_Scrolling ring (design 4.3, R45.17, R45.20, R10.18, R10.19; task 2.5).

Nothing here is read from the ROM. The tests compare the ROM and the emulator's PPU with this model.

Physical layout. Horizontal mirroring gives two nametable pages of 30 tile rows each: page A ($2000, also $2400) and
page B ($2800, also $2C00). Rows 0 to 5 of page A hold the HUD_Band (task 30). The content ring is page A rows 6 to 29
followed by page B rows 0 to 29: 54 tile rows, 27 slots of two tile rows (one Metatile row). Slots 0 to 11 are in page A,
12 to 26 in page B. Room row r lives in slot (r + ring_origin) mod 27.
"""
from __future__ import annotations

RING_SLOTS = 27
PAGE_A_SLOTS = 12           # slots 0 to 11: page A tile rows 6 to 29
HUD_TILE_ROWS = 6
PLAYFIELD_LINES = 192       # 24 tile rows, scanlines 48 to 239
HUD_LINES = 48
RING_PIXELS = RING_SLOTS * 16           # 432
PAGE_B_START = PAGE_A_SLOTS * 16        # 192: first ring pixel in page B
PAGE_PIXELS = 240                       # a nametable page is 30 tile rows
NO_PARTNER = 255
MIN_HEIGHT, MAX_HEIGHT, WIDTH = 24, 240, 16     # R10.11


def slot_of(row: int, origin: int) -> int:
    return (row + origin) % RING_SLOTS


def slot_tile_rows(slot: int) -> tuple[str, int]:
    """(page, first tile row of the page) of a slot's two tile rows."""
    if slot < PAGE_A_SLOTS:
        return "A", HUD_TILE_ROWS + 2 * slot
    return "B", 2 * (slot - PAGE_A_SLOTS)


def slot_address(slot: int) -> int:
    """PPU address of the first Tile of the slot's first tile row."""
    page, row = slot_tile_rows(slot)
    return (0x2000 if page == "A" else 0x2800) + row * 32


def attribute_row(slot: int) -> tuple[str, int, int]:
    """(page, attribute row 0 to 7, half) of the Attribute_Table byte that holds the slot. half 0 = upper two tile rows
    of the byte's four, 1 = lower two. Derived from the tile rows, not from the slot numbers."""
    page, row = slot_tile_rows(slot)
    return page, row // 4, (row // 2) % 2


def attribute_address(slot: int) -> int:
    page, k, _ = attribute_row(slot)
    return (0x23C0 if page == "A" else 0x2BC0) + 8 * k


def partner_slot(slot: int) -> int:
    """The other slot that shares an Attribute_Table byte with this slot, or NO_PARTNER. Found by looking at which
    slots share a byte, so the table is a consequence of the layout and not a copy of a rule written in code."""
    page, k, half = attribute_row(slot)
    for other in range(RING_SLOTS):
        if other != slot and attribute_row(other)[:2] == (page, k):
            return other
    return NO_PARTNER


def partner_table() -> list[int]:
    return [partner_slot(s) for s in range(RING_SLOTS)]


def ring_pixel(cam_y: int, origin: int) -> int:
    """Ring pixel (0 to 431) of the first Playfield scanline, for Room pixel row cam_y."""
    return (cam_y + 16 * origin) % RING_PIXELS


def scroll_for(c: int) -> tuple[int, int]:
    """(PPU Y scroll, nametable select) of the first Playfield scanline for ring pixel c. Nametable 0 is page A, 2 is page B."""
    if c < PAGE_B_START:
        return HUD_LINES + c, 0
    return c - PAGE_B_START, 2


def distance_to_wrap(c: int) -> int:
    """Playfield scanlines before the window reaches the wrap point (end of page B), or 0 if it does not straddle it.
    1 to 191 for ring pixels 431 down to 241."""
    d = RING_PIXELS - c
    return d if d < PLAYFIELD_LINES else 0


def visible_rows(cam_y: int, height: int) -> range:
    """Room rows that are at least partly in the window, plus none ahead: what Streaming keeps resident (13 rows)."""
    first = cam_y >> 4
    return range(first, min(first + 13, height))


def validate_vertical_room(width: int, height: int, map_len: int) -> list[str]:
    errors = []
    if width != WIDTH:
        errors.append(f"vertical room width {width} must be {WIDTH} Metatiles")
    if not MIN_HEIGHT <= height <= MAX_HEIGHT:
        errors.append(f"vertical room height {height} is outside {MIN_HEIGHT} to {MAX_HEIGHT} Metatiles")
    if map_len != width * height:
        errors.append(f"room map has {map_len} bytes, expected {width} x {height} = {width * height}")
    return errors
