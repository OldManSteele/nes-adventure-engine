"""Task 7.7, P4 host part (R9.18): a Metatile_Map written to the nametable ring as Tile and attribute bytes and decoded back gives the
original map. The Engine itself is checked in the emulator (test_horizontal_room.py, test_vertical_room.py); here the packing rules
are written out in Python and checked on generated Rooms.

The ring geometry of the Vertical_Scrolling Room comes from the harness model `harness.ring` (slots, page and tile row of a slot,
the Attribute_Table byte and half of a slot). The Horizontal_Scrolling ring and the Tile and attribute packing exist only in the Lua
check of test_horizontal_room.py (`check_column`), so they are written here from the same rules (design 4.2, 4.3):
  * a Metatile is 2 by 2 Tiles (top-left, top-right, bottom-left, bottom-right);
  * an Attribute_Table byte holds four 2-bit palettes: bits 0-1 top-left, 2-3 top-right, 4-5 bottom-left, 6-7 bottom-right
    Metatile of a 2 by 2 Metatile block;
  * writing a Metatile row (or column) must change only its own two bits of a shared attribute byte.
Fast; no emulator."""
from __future__ import annotations

import sys
from pathlib import Path

from hypothesis import given, settings, strategies as st

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "test_harness"))
from harness import ring  # noqa: E402

EXAMPLES = settings(max_examples=200, deadline=None)


@st.composite
def table_and_map(draw, width, height):
    """A Metatile_Table whose entries differ in (Tiles, palette), so a Tile and attribute pair names one Metatile, and a map over it."""
    count = draw(st.integers(1, 12))
    entries = draw(st.lists(st.tuples(st.tuples(*[st.integers(0, 255)] * 4), st.integers(0, 2)), min_size=count, max_size=count, unique=True))
    cells = draw(st.lists(st.integers(0, count - 1), min_size=width * height, max_size=width * height))
    return entries, cells


def inverse(entries):
    return {e: i for i, e in enumerate(entries)}


# ------------------------------------------------------------------------------------------------ Vertical_Scrolling ring

def write_row(mem, entries, cells, width, r, origin):
    slot = ring.slot_of(r, origin)
    base = ring.slot_address(slot)
    _page, _k, half = ring.attribute_row(slot)
    attr = ring.attribute_address(slot)
    for c in range(width):
        (tl, tr, bl, br), pal = entries[cells[r * width + c]]
        mem[base + 2 * c], mem[base + 2 * c + 1], mem[base + 32 + 2 * c], mem[base + 32 + 2 * c + 1] = tl, tr, bl, br
        shift = 2 * (half * 2 + (c & 1))
        a = attr + c // 2
        mem[a] = (mem.get(a, 0) & ~(3 << shift) & 0xFF) | (pal << shift)


def read_row(mem, inv, width, r, origin):
    slot = ring.slot_of(r, origin)
    base = ring.slot_address(slot)
    _page, _k, half = ring.attribute_row(slot)
    attr = ring.attribute_address(slot)
    out = []
    for c in range(width):
        tiles = (mem[base + 2 * c], mem[base + 2 * c + 1], mem[base + 32 + 2 * c], mem[base + 32 + 2 * c + 1])
        pal = (mem[attr + c // 2] >> (2 * (half * 2 + (c & 1)))) & 3
        out.append(inv[(tiles, pal)])
    return out


@st.composite
def vertical_case(draw):
    height = draw(st.integers(ring.MIN_HEIGHT, 70))
    entries, cells = draw(table_and_map(ring.WIDTH, height))
    return entries, cells, height, draw(st.integers(0, ring.RING_SLOTS - 1)), draw(st.integers(0, height - 1))


@EXAMPLES
@given(vertical_case())
def test_p4_vertical_ring_decodes_to_the_map(case):
    entries, cells, height, origin, first = case
    mem: dict[int, int] = {}
    window = ring.visible_rows(first * 16, height)
    for r in range(window.stop):                              # every row up to the last visible one, as Streaming writes them; old rows are overwritten
        write_row(mem, entries, cells, ring.WIDTH, r, origin)
    inv = inverse(entries)
    for r in window:
        assert read_row(mem, inv, ring.WIDTH, r, origin) == cells[r * ring.WIDTH:(r + 1) * ring.WIDTH], (r, origin)


# ------------------------------------------------------------------------------------------------ Horizontal_Scrolling ring

HEIGHT = 13


def write_column(mem, entries, cells, width, m):
    s = m & 31
    nt = 0x2400 if s >= 16 else 0x2000
    tc = (s & 15) * 2
    for r in range(HEIGHT):
        (tl, tr, bl, br), pal = entries[cells[r * width + m]]
        base = nt + (4 + 2 * r) * 32 + tc
        mem[base], mem[base + 1], mem[base + 32], mem[base + 33] = tl, tr, bl, br
        a = nt + 0x3C0 + (1 + (r >> 1)) * 8 + (tc >> 2)
        shift = 2 * ((r & 1) * 2 + ((tc >> 1) & 1))
        mem[a] = (mem.get(a, 0) & ~(3 << shift) & 0xFF) | (pal << shift)


def read_column(mem, inv, m):
    s = m & 31
    nt = 0x2400 if s >= 16 else 0x2000
    tc = (s & 15) * 2
    out = []
    for r in range(HEIGHT):
        base = nt + (4 + 2 * r) * 32 + tc
        pal = (mem[nt + 0x3C0 + (1 + (r >> 1)) * 8 + (tc >> 2)] >> (2 * ((r & 1) * 2 + ((tc >> 1) & 1)))) & 3
        out.append(inv[((mem[base], mem[base + 1], mem[base + 32], mem[base + 33]), pal)])
    return out


@st.composite
def horizontal_case(draw):
    width = draw(st.integers(32, 72))
    entries, cells = draw(table_and_map(width, HEIGHT))
    return entries, cells, width, draw(st.integers(0, width - 1))


@EXAMPLES
@given(horizontal_case())
def test_p4_horizontal_ring_decodes_to_the_map(case):
    entries, cells, width, first = case
    mem: dict[int, int] = {}
    last = min(first + 16, width - 1)                          # the 17 columns that can be on screen (test_horizontal_room.py check_picture)
    for m in range(last + 1):
        write_column(mem, entries, cells, width, m)
    inv = inverse(entries)
    for m in range(first, last + 1):
        assert read_column(mem, inv, m) == [cells[r * width + m] for r in range(HEIGHT)], m


def test_the_model_notices_a_wrong_attribute_byte():
    """The decode is not blind: one flipped attribute byte makes the decode differ from the map."""
    entries = [((1, 2, 3, 4), 0), ((1, 2, 3, 4), 1)]                 # same Tiles, different palette: only the attribute tells them apart
    cells = [0, 1] * 8 * 13
    mem: dict[int, int] = {}
    write_column(mem, entries, cells, 16, 0)
    write_column(mem, entries, cells, 16, 1)
    good = [read_column(mem, inverse(entries), m) for m in (0, 1)]
    assert good == [[cells[r * 16 + m] for r in range(13)] for m in (0, 1)]
    mem[0x2000 + 0x3C0 + 8] ^= 0x01                                   # palette 0 becomes 1 in one quadrant
    assert [read_column(mem, inverse(entries), m) for m in (0, 1)] != good
