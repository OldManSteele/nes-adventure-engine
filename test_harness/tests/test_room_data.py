"""Task 2.4: the spike Room's data obeys the Room and Metatile rules (R10.10, R9.10 to R9.13, R9.18). Host only."""
from dataclasses import replace
import pytest
from harness.roomdata import MAX_WIDTH, MIN_WIDTH, load_room, validate_room


@pytest.fixture(scope="module")
def room():
    return load_room()


def test_spike_room_passes_every_rule(room):
    assert validate_room(room) == []


def test_spike_room_is_horizontal_and_longer_than_the_ring(room):
    """Wider than the 32-column ring (so columns wrap) and not a multiple of 2 (so the last column has no partner)."""
    assert room.height == 13
    assert room.width > 32 and room.width % 2 == 1


def test_every_metatile_is_used_so_the_decode_check_sees_all_of_them(room):
    assert set(room.map) == set(range(len(room.tl)))


def _grow(room, width):
    return replace(room, width=width, map=tuple([0] * (width * room.height)))


def test_width_boundaries(room):
    assert validate_room(_grow(room, MIN_WIDTH)) == []
    assert validate_room(_grow(room, MAX_WIDTH)) == []
    assert validate_room(_grow(room, MIN_WIDTH - 1)) == ["room width 31 is outside 32 to 256 Metatiles"]
    assert validate_room(_grow(room, MAX_WIDTH + 1)) == ["room width 257 is outside 32 to 256 Metatiles"]


def test_height_must_be_13(room):
    bad = replace(room, height=12, map=room.map[:room.width * 12])
    assert validate_room(bad) == ["room height 12 must be 13 Metatiles"]


def test_map_size_must_match_the_header(room):
    bad = replace(room, map=room.map[:-1])
    assert validate_room(bad) == [f"room map has {len(room.map) - 1} bytes, expected {room.width} x 13 = "
                                  f"{room.width * 13}"]


def test_map_entry_outside_the_table_is_named(room):
    cells = list(room.map)
    cells[3 * room.width + 5] = len(room.tl)
    assert validate_room(replace(room, map=tuple(cells))) == [
        f"map entry at column 5 row 3 is {len(room.tl)}, but the Metatile_Table has only {len(room.tl)} entries"]


def test_palette_three_is_reserved_for_the_hud(room):
    pal = list(room.pal)
    pal[2] = 3
    assert validate_room(replace(room, pal=tuple(pal))) == [
        "Metatile_Table entry 2 has palette 3, the Room palettes are 0 to 2 (palette 3 is reserved for the HUD)"]


def test_two_metatiles_with_the_same_look_cannot_be_decoded(room):
    tl = list(room.tl)
    tl[4], pal = tl[1], list(room.pal)
    tr, bl, br = list(room.tr), list(room.bl), list(room.br)
    tr[4], bl[4], br[4], pal[4] = tr[1], bl[1], br[1], pal[1]
    bad = replace(room, tl=tuple(tl), tr=tuple(tr), bl=tuple(bl), br=tuple(br), pal=tuple(pal))
    assert validate_room(bad) == ["Metatile_Table entries 1 and 4 have the same Tiles and palette, "
                                  "so the nametable cannot be decoded back to the map"]


def test_missing_array_is_an_error(tmp_path):
    f = tmp_path / "r.c"
    f.write_text("#define ROOM_WIDTH 40\n")
    with pytest.raises(ValueError, match="no value 'ROOM_HEIGHT'"):
        load_room(f)
