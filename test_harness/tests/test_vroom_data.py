"""Task 2.5: the Vertical_Scrolling ring model and the spike Room data (R10.11, R45.17, R45.20, design 4.3). Host only."""
from dataclasses import replace

import pytest
from hypothesis import given, settings, strategies as st

from harness import ring
from harness.roomdata import load_partner_table, load_vroom, validate_vroom


@pytest.fixture(scope="module")
def vroom():
    return load_vroom()


# ---- the spike Room obeys the Room rules (R10.11) ----

def test_spike_vertical_room_passes_every_rule(vroom):
    assert validate_vroom(vroom) == []


def test_spike_vertical_room_is_tall_enough_to_reach_every_ring_position(vroom):
    """The Camera must be able to move over 432 pixels so that every distance to the wrap point occurs, and one
    more row than the ring so that the ring wraps."""
    assert vroom.width == 16
    assert vroom.max_camera_y >= ring.RING_PIXELS
    assert vroom.height > ring.RING_SLOTS + 13


def test_every_metatile_is_used_in_the_vertical_room(vroom):
    assert set(vroom.map) == set(range(len(vroom.tl)))


def _tall(room, height):
    return replace(room, height=height, map=tuple([0] * (room.width * height)))


def test_height_boundaries(vroom):
    assert validate_vroom(_tall(vroom, 26)) == []
    assert validate_vroom(_tall(vroom, 240)) == []
    assert validate_vroom(_tall(vroom, 25)) == ["vertical room height 25 is outside 26 to 240 Metatiles"]
    assert validate_vroom(_tall(vroom, 241)) == ["vertical room height 241 is outside 26 to 240 Metatiles"]


def test_width_must_be_16(vroom):
    for width in (15, 17):
        bad = replace(vroom, width=width, map=tuple([0] * (width * vroom.height)))
        assert validate_vroom(bad) == [f"vertical room width {width} must be 16 Metatiles"]


def test_map_size_must_match_the_header(vroom):
    bad = replace(vroom, map=vroom.map[:-1])
    assert validate_vroom(bad) == [f"room map has {len(vroom.map) - 1} bytes, expected 16 x {vroom.height} = "
                                   f"{16 * vroom.height}"]


def test_map_entry_outside_the_table_is_named(vroom):
    cells = list(vroom.map)
    cells[20 * 16 + 3] = len(vroom.tl)
    assert validate_vroom(replace(vroom, map=tuple(cells))) == [
        f"map entry at column 3 row 20 is {len(vroom.tl)}, but the Metatile_Table has only {len(vroom.tl)} entries"]


# ---- the ring layout (design 4.3) ----

def test_ring_has_27_slots_and_skips_the_hud_rows():
    assert ring.RING_SLOTS == 27
    rows = []
    for s in range(ring.RING_SLOTS):
        page, first = ring.slot_tile_rows(s)
        rows += [(page, first), (page, first + 1)]
    assert len(rows) == 54 and len(set(rows)) == 54
    assert not any(p == "A" and r < 6 for p, r in rows), "a ring slot sits on a HUD tile row"
    assert all(r <= 29 for _, r in rows)
    assert sum(1 for p, _ in rows if p == "A") == 24 and sum(1 for p, _ in rows if p == "B") == 30


def test_partner_table_matches_the_physical_pairing():
    table = ring.partner_table()
    # page A slots 0 to 11 are tile rows 6 to 29: slot 0 (rows 6, 7) and slot 11 (rows 28, 29) have no partner byte-mate
    assert table[:12] == [255, 2, 1, 4, 3, 6, 5, 8, 7, 10, 9, 255]
    assert table[12:] == [13, 12, 15, 14, 17, 16, 19, 18, 21, 20, 23, 22, 25, 24, 255]


def test_the_rom_table_equals_the_generated_table():
    assert list(load_partner_table()) == ring.partner_table()


def test_pairing_follows_the_slot_not_the_room_row_parity():
    """With ring origin 1, Room row 1 is in slot 2 and pairs with row 2 (slot 3), not with row 0."""
    origin = 1
    slot = ring.slot_of(1, origin)
    assert slot == 2 and ring.partner_slot(slot) == 1
    assert ring.slot_of(0, origin) == 1 and ring.partner_slot(1) == 2     # row 0 is the upper row of its byte
    # the row on the other side of the page boundary (slot 11 to slot 12) never shares a byte
    assert ring.partner_slot(11) == ring.NO_PARTNER and ring.partner_slot(12) == 13
    assert ring.attribute_address(11) != ring.attribute_address(12)


@given(st.integers(0, ring.RING_SLOTS - 1))
@settings(max_examples=200, deadline=None)
def test_partner_is_an_involution_and_shares_one_attribute_byte(slot):
    p = ring.partner_slot(slot)
    if p == ring.NO_PARTNER:
        assert slot in (0, 11, 26)
        return
    assert ring.partner_slot(p) == slot
    assert ring.attribute_address(p) == ring.attribute_address(slot)
    assert ring.attribute_row(p)[2] != ring.attribute_row(slot)[2]          # one upper, one lower half


@given(st.integers(0, 239), st.integers(0, 26))
@settings(max_examples=300, deadline=None)
def test_thirteen_consecutive_rows_use_thirteen_different_slots(first, origin):
    slots = {ring.slot_of(first + i, origin) for i in range(13)}
    assert len(slots) == 13


# ---- the PPU walk with and without the second split ----

def ppu_lines(c, with_second_split):
    """(page, Y) of each of the 192 Playfield scanlines for ring pixel c: the PPU adds one to Y each line, wraps from
    Y 239 to Y 0 of the other page, and the second split (if used) points it at page A, Y 48 at the wrap point."""
    y, nt = ring.scroll_for(c)
    page = "A" if nt == 0 else "B"
    d = ring.distance_to_wrap(c)
    seen = []
    for i in range(ring.PLAYFIELD_LINES):
        if with_second_split and d and i == d:
            page, y = "A", 48
        seen.append((page, y))
        y += 1
        if y == ring.PAGE_PIXELS:
            y, page = 0, ("B" if page == "A" else "A")
    return seen


def expected_line(c, i):
    """(page, Y) of Playfield scanline i from the ring: ring pixel (c + i) mod 432 is the content that must be shown."""
    y, nt = ring.scroll_for((c + i) % ring.RING_PIXELS)
    return ("A" if nt == 0 else "B"), y


@pytest.mark.parametrize("c", range(ring.RING_PIXELS))
def test_with_the_second_split_every_scanline_shows_the_next_ring_pixel(c):
    got = ppu_lines(c, True)
    assert got == [expected_line(c, i) for i in range(ring.PLAYFIELD_LINES)]
    assert not any(p == "A" and y < 48 for p, y in got), "a HUD row appears in the Playfield"


@pytest.mark.parametrize("c", range(ring.PAGE_B_START + 49, ring.RING_PIXELS))
def test_without_the_second_split_the_hud_rows_leak_into_the_playfield(c):
    got = ppu_lines(c, False)
    assert any(p == "A" and y < 48 for p, y in got)


def test_distances_to_the_wrap_cover_1_to_191_once_each():
    ds = sorted(ring.distance_to_wrap(c) for c in range(ring.RING_PIXELS) if ring.distance_to_wrap(c))
    assert ds == list(range(1, 192))
    assert ring.distance_to_wrap(240) == 0 and ring.distance_to_wrap(241) == 191 and ring.distance_to_wrap(431) == 1


def test_scroll_for_boundaries():
    assert ring.scroll_for(0) == (48, 0)
    assert ring.scroll_for(191) == (239, 0)
    assert ring.scroll_for(192) == (0, 2)
    assert ring.scroll_for(431) == (239, 2)
    assert ring.ring_pixel(0, 0) == 0 and ring.ring_pixel(432, 0) == 0 and ring.ring_pixel(16, 26) == 0


# ---- the stream_buf size (design 4.4 item 8, decision DR7) follows from the Room dimension rules ----

def test_stream_buf_holds_the_larger_of_a_column_and_a_row():
    """A Vertical_Scrolling Room is 16 Metatiles wide (R10.11), so a row is 2 address bytes, 2 tile rows of 32 Tiles and
    8 attribute bytes. A column is 2 address bytes, 2 x 24 Tiles and 7 attribute bytes (12 Metatile rows, task 30)."""
    from nesbuild.tools import REPO_ROOT
    row = 2 + 2 * (2 * ring.WIDTH) + ring.WIDTH // 2
    column = 2 + 2 * 24 + 7
    assert (column, row) == (57, 74)
    text = (REPO_ROOT / "engine" / "include" / "room.h").read_text()
    size = int(__import__("re").search(r"#define STREAM_BUF_SIZE\s+(\d+)", text).group(1))
    assert size == max(column, row)
