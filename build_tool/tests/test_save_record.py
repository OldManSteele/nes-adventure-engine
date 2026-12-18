"""Task 13A.4 part A: the Save_Record layout, checksum, Sequence_Counter rule, iNES header and PRG-RAM segment (R52.1 to R52.4, R52.9; P32).
Two different Game_Configs (the schema fixture and the template) size the record; the reference implementation is nesbuild/save.py."""
import re
from pathlib import Path
import pytest
from hypothesis import given, settings, strategies as st
from nesbuild import save
from nesbuild.build import BuildContext, stage_load
from nesbuild.codegen import generate
from nesbuild.tools import REPO_ROOT

FIXTURE = Path(__file__).parent / "fixtures" / "schema" / "valid_game"
TEMPLATE = REPO_ROOT / "games" / "template"

def load(project: Path) -> BuildContext:
    ctx = BuildContext(project=project.resolve(), out_dir=Path("."))
    stage_load(ctx)
    return ctx

@pytest.fixture(scope="module")
def fixture_game():
    return load(FIXTURE)

@pytest.fixture(scope="module")
def template_game():
    return load(TEMPLATE)

def blank(layout, **kw):
    s = layout.sizes
    base = dict(seq=1, flags=bytes(range(1, s["flags"] + 1)), abilities=bytes([0x05] * s["abilities"]), ammo=tuple(range(3, 3 + s["ammo"])),
                max_health=12, max_ammo=tuple(range(20, 20 + s["max_ammo"])), wpn_main=2, rs_room=3, rs_x=0x1234, rs_y=0x00B8)
    base.update(kw)
    return save.SaveValues(**base)

def small():
    return save.SaveLayout(flag_bits=9, defeated_bits=2, ability_count=3, special_count=2)

# ---------------------------------------------------------------------------------------------- layout and sizes
def test_the_layout_follows_the_game_config_and_differs_between_two_configs(fixture_game, template_game):
    a = save.layout_of(fixture_game.models, fixture_game.rooms)
    b = save.layout_of(template_game.models, template_game.rooms)
    assert a.table() != b.table()
    for lay, ctx in ((a, fixture_game), (b, template_game)):
        assert lay.special_count == len(save.special_ammo_maxima(ctx.models))
        assert lay.sizes["abilities"] >= 1 and lay.slot_size == 2 * lay.record_size <= save.PRG_RAM_SIZE
        assert lay.sizes["ammo"] == lay.sizes["max_ammo"] == lay.special_count


def test_the_offsets_are_contiguous_with_the_checksum_last():
    lay = small()
    t = lay.table()
    assert [n for n, _o, _s in t] == list(save.FIELD_ORDER) and t[-1][0] == "checksum"
    assert t[0][1] == 0 and all(t[i][1] + t[i][2] == t[i + 1][1] for i in range(len(t) - 1))
    assert t[-1][1] + t[-1][2] == lay.record_size
    assert dict((n, s) for n, _o, s in t) == {"seq": 2, "flags": 2 + 1, "abilities": 1, "ammo": 2, "max_health": 1, "max_ammo": 2, "wpn_main": 1,
                                              "rs_room": 1, "rs_x": 2, "rs_y": 2, "checksum": 2}
    assert lay.record_size == 2 + 3 + 1 + 2 + 1 + 2 + 1 + 1 + 2 + 2 + 2


def test_the_record_holds_no_lives_health_temporary_weapon_or_position():
    assert set(save.FIELD_ORDER) == {"seq", "flags", "abilities", "ammo", "max_health", "max_ammo", "wpn_main", "rs_room", "rs_x", "rs_y", "checksum"}


def test_the_flag_field_grows_with_the_flag_counts():
    assert save.SaveLayout(0, 0, 1, 0).sizes["flags"] == 0
    assert save.SaveLayout(256, 32, 1, 0).sizes["flags"] == 36          # the Engine's collected_flags (32) plus defeated_flags (4)
    assert save.SaveLayout(257, 33, 17, 0).sizes["flags"] == 33 + 5 and save.SaveLayout(257, 33, 17, 0).sizes["abilities"] == 3


def test_the_generated_constants_for_c_and_asm_match_the_layout(fixture_game, template_game):
    for ctx in (fixture_game, template_game):
        lay = save.layout_of(ctx.models, ctx.rooms)
        files = generate(ctx.models, ctx.rooms)
        h = {m.group(1): int(m.group(2)) for m in re.finditer(r"(?m)^#define (\w+)\s+(\d+)", files[save.SAVE_HEADER_NAME])}
        inc = {m.group(1): int(m.group(2)) for m in re.finditer(r"(?m)^(\w+) = (\d+)", files[save.SAVE_INCLUDE_NAME])}
        assert h == inc and h["SAVE_RECORD_SIZE"] == lay.record_size and h["SAVE_SLOT_A"] == 0 and h["SAVE_SLOT_B"] == lay.record_size
        assert h["SAVE_SLOT_SIZE"] == 2 * lay.record_size and h["SAVE_RAM_BASE"] == 0x6000 and h["SAVE_RAM_SIZE"] == 0x2000
        for n, off, size in lay.table():
            assert h[f"SAVE_OFF_{n.upper()}"] == off and h[f"SAVE_SIZE_{n.upper()}"] == size


def test_the_generated_files_are_deterministic(fixture_game):
    assert generate(fixture_game.models, fixture_game.rooms)[save.SAVE_HEADER_NAME] == generate(fixture_game.models, fixture_game.rooms)[save.SAVE_HEADER_NAME]

# ---------------------------------------------------------------------------------------------- checksum, round trip
def test_the_checksum_is_the_two_byte_fletcher_sum_with_the_seed():
    assert save.checksum(b"") == 0xA55A
    assert save.checksum(b"\x01") == (0x5B | (((0xA5 + 0x5B) & 0xFF) << 8))


def test_a_blank_slot_has_no_valid_record():
    lay = small()
    for fill in (0x00, 0xFF):
        assert save.read_slot(lay, bytes([fill]) * lay.slot_size) is None
        assert not save.is_valid(lay, bytes([fill]) * lay.record_size)


def test_the_checksum_is_the_last_two_bytes_and_a_changed_byte_makes_the_record_invalid():
    lay = small()
    rec = save.encode(lay, blank(lay))
    assert len(rec) == lay.record_size and save.is_valid(lay, rec)
    assert int.from_bytes(rec[-2:], "little") == save.checksum(rec[:-2])
    for i in range(len(rec)):
        bad = bytearray(rec)
        bad[i] ^= 0x01
        assert not save.is_valid(lay, bytes(bad)), i


@pytest.mark.parametrize("which", ["fixture_game", "template_game"])
def test_round_trip_on_both_configs(which, request):
    ctx = request.getfixturevalue(which)
    lay = save.layout_of(ctx.models, ctx.rooms)
    v = blank(lay, seq=7)
    assert save.decode(lay, save.encode(lay, v)) == v
    slot = save.write_record(lay, bytes(lay.slot_size), v)
    idx, got = save.read_slot(lay, slot)
    assert idx == 0 and got == save.SaveValues(1, *[getattr(v, f) for f in save.SaveValues.__dataclass_fields__ if f != "seq"])


@settings(max_examples=60, deadline=None)
@given(flags=st.binary(min_size=3, max_size=3), mask=st.binary(min_size=1, max_size=1), ammo=st.lists(st.integers(0, 255), min_size=2, max_size=2),
       mx=st.lists(st.integers(0, 255), min_size=2, max_size=2), hp=st.integers(0, 255), wpn=st.integers(0, 255), room=st.integers(0, 255),
       x=st.integers(0, 65535), y=st.integers(0, 65535), seq=st.integers(0, 65535))
def test_round_trip_property(flags, mask, ammo, mx, hp, wpn, room, x, y, seq):
    lay = small()
    v = save.SaveValues(seq, flags, mask, tuple(ammo), hp, tuple(mx), wpn, room, x, y)
    assert save.decode(lay, save.encode(lay, v)) == v


def test_encode_refuses_a_wrong_size_or_range():
    lay = small()
    with pytest.raises(ValueError):
        save.encode(lay, blank(lay, flags=b"\x00"))
    with pytest.raises(ValueError):
        save.encode(lay, blank(lay, max_health=256))

# ---------------------------------------------------------------------------------------------- Sequence_Counter
def test_the_newer_counter_wins_including_wrap_around():
    assert save.is_newer(2, 1) and not save.is_newer(1, 2) and not save.is_newer(5, 5)
    assert save.is_newer(0, 0xFFFF) and save.is_newer(3, 0xFFFE) and not save.is_newer(0xFFFF, 0)
    assert save.is_newer(0x8000, 1) and save.is_newer(1, 0x8002) and not save.is_newer(0x8002, 1)


def test_read_slot_uses_the_newer_valid_record_in_either_position_and_across_the_wrap():
    lay = small()
    n = lay.record_size
    for first, second, winner in ((5, 6, 1), (6, 5, 0), (0xFFFF, 0, 1), (0, 0xFFFF, 0)):
        slot = save.encode(lay, blank(lay, seq=first, rs_room=1)) + save.encode(lay, blank(lay, seq=second, rs_room=2))
        idx, v = save.read_slot(lay, slot)
        assert idx == winner and v.rs_room == (1, 2)[winner], (first, second)
        assert len(slot) == 2 * n


def test_a_record_with_a_wrong_checksum_is_ignored_even_when_newer():
    lay = small()
    old, new = save.encode(lay, blank(lay, seq=4, rs_room=1)), bytearray(save.encode(lay, blank(lay, seq=5, rs_room=2)))
    new[-1] ^= 0xFF
    idx, v = save.read_slot(lay, old + bytes(new))
    assert idx == 0 and v.rs_room == 1
    idx, v = save.read_slot(lay, bytes(new) + old)
    assert idx == 1 and v.rs_room == 1
    assert save.read_slot(lay, bytes(new) + bytes(new)) is None


def test_a_write_goes_to_the_older_record_with_the_counter_plus_one_and_alternates():
    lay = small()
    slot, seen = bytes(lay.slot_size), []
    for i in range(1, 6):
        assert save.write_target(lay, slot) == ((i - 1) % 2, i)
        slot = save.write_record(lay, slot, blank(lay, rs_room=i))
        idx, v = save.read_slot(lay, slot)
        seen.append((idx, v.seq, v.rs_room))
    assert seen == [(0, 1, 1), (1, 2, 2), (0, 3, 3), (1, 4, 4), (0, 5, 5)]


def test_the_counter_wraps_on_a_write():
    lay = small()
    slot = save.encode(lay, blank(lay, seq=0xFFFF)) + bytes(lay.record_size)
    assert save.write_target(lay, slot) == (1, 0)
    idx, v = save.read_slot(lay, save.write_record(lay, slot, blank(lay, rs_room=9)))
    assert (idx, v.seq, v.rs_room) == (1, 0, 9)


def test_a_write_cut_after_any_byte_leaves_the_older_record_usable():
    lay = small()
    slot = save.write_record(lay, bytes(lay.slot_size), blank(lay, rs_room=1))
    full = save.write_record(lay, slot, blank(lay, rs_room=2))
    n = lay.record_size
    for cut in range(n):
        part = bytearray(slot)
        part[n:n + cut] = full[n:n + cut]
        got = save.read_slot(lay, bytes(part))
        assert got is not None and got[1].rs_room == 1, cut

# ---------------------------------------------------------------------------------------------- header and PRG-RAM segment
def test_the_header_source_sets_the_battery_bit_and_8_kb_of_prg_ram():
    text = (REPO_ROOT / "engine" / "src" / "header.s").read_text()
    assert re.search(r"\.byte \$42\s*;", text) and re.search(r"\.byte 1\s+; PRG-RAM size", text)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    from nesbuild.build import build_project
    from rom_project import write_rom_project
    root = tmp_path_factory.mktemp("save")
    game = write_rom_project(root / "game")
    assert build_project(game, root / "build") == 0
    return root / "build" / "game"


def test_the_spike_and_the_game_rom_headers_have_the_battery_bit_and_8_kb_of_prg_ram(tmp_path, built):
    from nesbuild.spike import build_spike
    roms = [build_spike(tmp_path).rom, *built.glob("*.nes")]
    assert len(roms) == 2
    for rom in roms:
        h = rom.read_bytes()[:16]
        assert h[:4] == b"NES\x1a" and h[6] & 0x02 and h[8] == 1 and (h[6] >> 4) | (h[7] & 0xF0) == 4, rom


def _prg_ram_segments(cfg: str):
    memory = re.search(r"MEMORY \{(.*?)\n\}", cfg, re.S).group(1)
    segments = re.search(r"SEGMENTS \{(.*?)\n\}", cfg, re.S).group(1)
    area = re.search(r"(?m)^\s*(\w+):\s*file = \"\",\s*start = \$6000,\s*size = \$2000", memory)
    assert area, "no memory area at $6000"
    others = [m.group(1) for m in re.finditer(r"(?m)^\s*(\w+):\s*file = [^,]*,\s*start = \$(?:6|7)", memory)]
    loaded = [m.group(1) for m in re.finditer(rf"(?m)^\s*(\w+):\s*load = {area.group(1)}\b", segments)]
    return area.group(1), loaded, others


def test_only_the_save_segment_is_loaded_into_the_prg_ram_in_the_spike_and_the_generated_link_configs(built):
    for cfg in ((REPO_ROOT / "engine" / "cfg" / "mmc3_spike.cfg").read_text(), (built / "link.cfg").read_text()):
        area, loaded, overlapping = _prg_ram_segments(cfg)
        assert (area, loaded, overlapping) == ("SAVERAM", ["SAVE"], ["SAVERAM"])
        assert not re.search(r"(?m)^\s*\w+:.*(?:run|load) = SAVERAM", cfg.replace("SAVE:     load = SAVERAM", ""))


def test_the_linked_game_rom_puts_no_code_or_data_at_6000_to_7fff(built):
    text = next(m for m in built.glob("*.map") if m.stem != "tables").read_text()
    rows = list(re.finditer(r"(?m)^(\w+)\s+([0-9A-F]{6})\s+([0-9A-F]{6})\s+([0-9A-F]{6})\s+[0-9A-F]+$", text))
    assert any(m.group(1) == "CODE" for m in rows)
    for m in rows:
        start, end = int(m.group(2), 16), int(m.group(3), 16)
        if m.group(1) not in ("HEADER", "CHARS") and int(m.group(4), 16):
            assert not (start <= 0x7FFF and end >= 0x6000), m.group(0)


def test_the_generated_save_files_are_written_by_the_build(built):
    assert (built / "generated" / save.SAVE_HEADER_NAME).exists() and (built / "generated" / save.SAVE_INCLUDE_NAME).exists()
# ------------------------------------------------------------------------------------------------ task 13A.4 part B: the Ability count
def _with_abilities(game, n):
    models = dict(game.models)
    models["abilities.yaml"] = {"abilities": [{"name": f"a{i}", "id": i % 16} for i in range(n)]}
    return models
def test_sixteen_abilities_fit_the_two_byte_mask(template_game):
    models = _with_abilities(template_game, 16)
    assert save.layout_of(models, template_game.rooms).sizes["abilities"] == 2
def test_more_than_sixteen_abilities_is_a_config_error(template_game):
    from nesbuild.diagnostics import ConfigErrors
    with pytest.raises(ConfigErrors) as e:
        save.layout_of(_with_abilities(template_game, 17), template_game.rooms)
    assert "abilities.yaml" in str(e.value) and "at most 16" in str(e.value)
@pytest.mark.parametrize("ids, size", [((), 1), ((0,), 1), ((7,), 1), ((8,), 2), ((3, 4, 7, 8), 2), ((15,), 2), ((3, 4, 7, 8, 10, 11, 12), 2)])
def test_the_ability_field_holds_the_byte_of_the_highest_ability_id(ids, size):
    """Task 13A.10 regression (a bug of 13A.4): the field had ceil(count / 8) bytes, so a project with 7 Abilities kept byte 0 only and an Ability_ID of 8 or more (games/key_world: the Canteen, id 10)
    was lost by a save and a load. The bit of an Ability is its id, so the field keeps every byte up to the highest id."""
    models = {"abilities.yaml": {"abilities": [{"name": f"a{i}", "id": i, "effect": "key", "message": "m"} for i in ids]}}
    assert save.layout_of(models, {}).sizes["abilities"] == size
