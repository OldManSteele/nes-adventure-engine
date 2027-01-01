"""Task 29 part C2 (R63): the Build_Tool side of weak walls (build_tool/nesbuild/weak.py, the `weak` field of engine/schema/metatiles.schema.yaml). Covers the Schema fields and the Config_Errors
(file, field path, limit), the grouping of weak cells into rectangles on small hand-built Rooms, the ids 16 + k in Room order, the gate entries and the two ROM_Data_Tables `weak_by` and `weak_to`,
the Save_Record size with and without weak walls, -D WEAK only for a --game ROM with a weak region, and that a project without a weak Metatile keeps its tables and record layout (the ROM pins
are the existing pin tests). The tests build on a copy of games/mage (named `mage`) whose own weak Metatile `cracked` is made an ordinary solid one, and add their own weak Metatiles to Room hub (games/weak_world, games/fireball_world and games/freeze_world were removed 2026-12: games/mage covers weak walls). The tests that build a project with a weak region replace `compile_all` and look at what the earlier stages wrote (the Engine side: test_harness/tests/test_weak.py). No emulator. Long tests: none."""
from __future__ import annotations
import io
import json
import shutil
from types import SimpleNamespace
import pytest
from nesbuild import rom as romlib
from nesbuild.abilities import decode_gates
from nesbuild.build import build_project
from nesbuild.diagnostics import ErrorList
from nesbuild.save import SaveLayout, layout_of
from nesbuild.tools import REPO_ROOT
from nesbuild.weak import (weapon_ids, MAX_WEAK, check_weak_regions, emit_weak_tables, group_cells, weak_count, weak_gates, weak_regions)
from test_enemies import _models
GAME = REPO_ROOT / "games" / "mage"
N = 54        # the Metatile_Table of games/mage has 54 entries (0 to 53; 34 to 53 are the study Metatiles of task 29.3): the Metatiles these tests append are N and N + 1
CRACKED = "  - {name: cracked, tiles: [10, 11, 11, 10], palette: 1, collision: solid, weak: {broken_to: sky, by: arcane_missile}}\n"
CRACKED2 = "  - {name: cracked2, tiles: [10, 11, 11, 10], palette: 2, collision: solid, weak: {broken_to: wall, by: short_blade}}\n"
GID = {"cracked": N + 1, "cracked2": N + 2}       # the cell value in Tiled is the Metatile index plus 1 (cracked is entry N)
class Stop(Exception):
    pass
@pytest.fixture
def project(tmp_path):
    """A copy of games/mage whose own weak Metatile `cracked` (entry 8) is made an ordinary solid one, so that the tests add their own weak Metatiles at the end and the project has no weak region."""
    proj = tmp_path / "mage"
    shutil.copytree(GAME, proj)
    edit(proj, "metatiles.yaml", ", weak: {broken_to: wall, by: fireball}}", "}")
    edit(proj, "metatiles.yaml", "name: cracked,", "name: cracked_plain,")
    return proj
SHORT_BLADE = "  - {name: short_blade, kind: melee, damage: 3, melee_hitbox: {width: 20, height: 16, offset_x: 8, offset_y: 4}, startup_frames: 2, active_frames: 6, recovery_frames: 8}\n"
def add_short_blade(proj):
    """games/mage has no melee Main_Weapon: the copy gets one (a Main_Weapon, so weapon id 1 after arcane_missile) and an icon row."""
    path = proj / "config" / "weapons.yaml"
    text = path.read_text()
    anchor = "projectile: arcane_missile, max_projectiles: 2, fire_sound: player_arcane_fire, hit_sound: arcane_hit_enemy}\n"
    assert anchor in text
    path.write_text(text.replace(anchor, anchor + SHORT_BLADE, 1))
    hud = proj / "config" / "hud.yaml"      # the HUD wants an icon row for every weapon
    hud.write_text(hud.read_text() + "  - {weapon: short_blade, tile: 10, x: 11}\n")
def add_metatiles(proj, text):
    path = proj / "config" / "metatiles.yaml"
    path.write_text(path.read_text() + text)
def set_cells(proj, cells):
    """cells: {(row, column): gid}."""
    path = proj / "maps" / "hub.json"
    d = json.loads(path.read_text())
    for (r, c), gid in cells.items():
        d["layers"][0]["data"][r * d["width"] + c] = gid
    path.write_text(json.dumps(d))
def edit(proj, name, old, new):
    path = proj / "config" / name
    text = path.read_text()
    assert old in text, old
    path.write_text(text.replace(old, new, 1))
def build(proj, root, monkeypatch=None, game=True):
    """(code, err, kwargs of compile_all or None). With a weak region the compile step is replaced (see the module docstring)."""
    seen: dict = {}
    def fake(*args, **kw):
        seen.update(kw)
        raise Stop
    if monkeypatch is not None:
        monkeypatch.setattr(romlib, "compile_all", fake)
    err = io.StringIO()
    try:
        code = build_project(proj, root, out=io.StringIO(), err=err, game=game)
    except Stop:
        code = 0
    text = err.getvalue()
    if code != 0 and "build failed at stage 'compile': Stop" in text:      # the replaced compile step ran: every earlier stage passed
        code = 0
    return code, text, seen
def generated(root, name):
    found = list(root.glob(f"**/{name}"))
    assert len(found) == 1, found
    return found[0]
def weak_project(proj, cells=((5, 8), (6, 8))):
    add_metatiles(proj, CRACKED)
    set_cells(proj, {c: GID["cracked"] for c in cells})
# ------------------------------------------------------------------------------------------------ the Schema and the Config_Errors (R63.1, R63.5)
def test_a_weak_wall_builds_up_to_the_compile_step(project, tmp_path, monkeypatch):
    weak_project(project)
    code, err, seen = build(project, tmp_path / "out", monkeypatch)
    assert code == 0 and seen.get("weak") is True, err
@pytest.mark.parametrize("weak, field", [
    ("{by: arcane_missile}", "metatiles[cracked].weak.broken_to"), ("{broken_to: sky}", "metatiles[cracked].weak.by"),
    ("{broken_to: sky, by: arcane_missile, extra: 1}", "metatiles[cracked].weak.extra"), ("{broken_to: '', by: arcane_missile}", "metatiles[cracked].weak.broken_to"),
    ("{broken_to: sky, by: ''}", "metatiles[cracked].weak.by"), ("{broken_to: sky, by: nothing}", "metatiles[cracked].weak.by"),
    ("{broken_to: nothing, by: arcane_missile}", "metatiles[cracked].weak.broken_to"), ("{broken_to: 3, by: arcane_missile}", "metatiles[cracked].weak.broken_to"),
])
def test_the_fields_of_weak_are_checked(project, tmp_path, weak, field):
    add_metatiles(project, f"  - {{name: cracked, tiles: [10, 11, 11, 10], palette: 1, collision: solid, weak: {weak}}}\n")
    code, err, _ = build(project, tmp_path / "out")
    assert code != 0 and "config/metatiles.yaml:" in err and field in err, err
@pytest.mark.parametrize("collision", ["empty", "platform", "hazard", "ladder"])
def test_a_weak_wall_must_be_solid(project, tmp_path, collision):
    add_metatiles(project, f"  - {{name: cracked, tiles: [10, 11, 11, 10], palette: 1, collision: {collision}, weak: {{broken_to: sky, by: arcane_missile}}}}\n")
    code, err, _ = build(project, tmp_path / "out")
    assert code != 0 and "config/metatiles.yaml:" in err and "metatiles[cracked].weak: expected a Metatile whose collision is solid (R63.1), found collision " + collision in err, err
def test_a_missing_collision_is_empty_and_refused(project, tmp_path):
    add_metatiles(project, "  - {name: cracked, tiles: [10, 11, 11, 10], palette: 1, weak: {broken_to: sky, by: arcane_missile}}\n")
    code, err, _ = build(project, tmp_path / "out")
    assert code != 0 and "metatiles[cracked].weak: expected a Metatile whose collision is solid (R63.1), found collision empty" in err, err
def test_broken_to_must_not_be_weak_itself(project, tmp_path):
    add_metatiles(project, CRACKED + "  - {name: cracked2, tiles: [10, 11, 11, 10], palette: 1, collision: solid, weak: {broken_to: cracked, by: arcane_missile}}\n")
    code, err, _ = build(project, tmp_path / "out")
    assert code != 0 and "metatiles[cracked2].weak.broken_to: expected a Metatile that is not itself weak" in err, err
def test_a_solid_broken_to_is_allowed(project, tmp_path, monkeypatch):
    add_metatiles(project, "  - {name: cracked, tiles: [10, 11, 11, 10], palette: 1, collision: solid, weak: {broken_to: brick, by: arcane_missile}}\n")
    set_cells(project, {(5, 8): GID["cracked"]})
    code, err, seen = build(project, tmp_path / "out", monkeypatch)
    assert code == 0 and seen.get("weak") is True, err
def test_by_can_name_a_melee_main_weapon(project, tmp_path, monkeypatch):
    add_short_blade(project)
    add_metatiles(project, CRACKED + CRACKED2)
    set_cells(project, {(5, 8): GID["cracked2"]})
    code, err, seen = build(project, tmp_path / "out", monkeypatch)
    assert code == 0 and seen.get("weak") is True, err
def test_weapon_ids_are_the_rows_of_weapon_table_then_the_temporary_weapons():
    models = _models(REPO_ROOT / "games" / "mage")
    from nesbuild.weapons import _sections
    mains, specials, temps = _sections(models)
    ids = weapon_ids(models)
    assert [ids[w["name"]] for _f, w in mains] == list(range(len(mains)))
    assert [ids[s["name"]] for _f, s in specials if s.get("action", "weapon") == "weapon"] == [len(mains) + i for i, (_f, s) in enumerate(specials) if s.get("action", "weapon") == "weapon"]
    assert [ids[w["name"]] for _f, w in temps] == [len(mains) + len(specials) + i for i in range(len(temps))]
    assert len(specials) >= 1
def test_more_than_four_regions_in_a_room_is_one_config_error(project, tmp_path):
    weak_project(project, [(2, 2), (2, 4), (2, 6), (2, 8), (2, 10)])
    code, err, _ = build(project, tmp_path / "out")
    assert code != 0 and "maps/hub.json:" in err and "room hub metatiles: expected at most 4 override regions (Ability_Gates, Hazard_Markers and weak wall regions) in a Room" in err and "5 override regions in Room hub (0 placed, 5 weak)" in err, err
def test_four_regions_in_a_room_is_allowed(project, tmp_path, monkeypatch):
    weak_project(project, [(2, 2), (2, 4), (2, 6), (2, 8)])
    code, err, seen = build(project, tmp_path / "out", monkeypatch)
    assert code == 0 and seen.get("weak") is True, err
def test_without_items_there_are_no_weak_regions():
    models = {"metatiles.yaml": {"metatiles": [{"name": "sky"}, {"name": "cracked", "weak": {"broken_to": "sky", "by": "pistol"}}]}}
    one = SimpleNamespace(width=2, height=1, metatiles=(1, 1), placements=[], file="maps/pit.json")
    assert weak_regions(models, {"pit": one}) == {}
    models["items.yaml"] = {}
    assert len(weak_regions(models, {"pit": one})["pit"]) == 1
def test_the_game_limit_is_sixteen_weak_regions():
    errors = ErrorList()
    many = {f"r{i}": [SimpleNamespace(row=0, index=i)] for i in range(MAX_WEAK + 1)}
    check_weak_regions({}, {n: SimpleNamespace(placements=[], file=f"maps/{n}.json") for n in many}, many, errors)
    assert len(errors.errors) == 1 and errors.errors[0].file == "config/metatiles.yaml" and errors.errors[0].field == "metatiles[].weak" and "at most 16 weak regions in the game" in errors.errors[0].expected, errors.errors
    ok = {f"r{i}": [SimpleNamespace(row=0, index=i)] for i in range(MAX_WEAK)}
    errors = ErrorList()
    check_weak_regions({}, {n: SimpleNamespace(placements=[], file=f"maps/{n}.json") for n in ok}, ok, errors)
    assert not errors.errors
def test_gates_hazards_and_weak_regions_share_the_four_regions():
    room = SimpleNamespace(placements=[SimpleNamespace(kind="Ability_Gate"), SimpleNamespace(kind="Hazard_Marker"), SimpleNamespace(kind="Enemy")], file="maps/a.json")
    for n, bad in ((2, False), (3, True)):
        errors = ErrorList()
        check_weak_regions({}, {"a": room}, {"a": [SimpleNamespace(row=3, index=i) for i in range(n)]}, errors)
        assert bool(errors.errors) == bad
        if bad:
            e = errors.errors[0]
            assert e.file == "maps/a.json" and e.field == "room a metatiles" and "at most 4 override regions" in e.expected and "5 override regions in Room a (2 placed, 3 weak)" in e.found, e
# ------------------------------------------------------------------------------------------------ the grouping into rectangles
def cells(*rows):
    """Rows of text, '.' empty, 'a' and 'b' the weak Metatiles 1 and 2, '#' a solid one that is not weak (3)."""
    return [{".": 0, "a": 1, "b": 2, "#": 3}[ch] for row in rows for ch in row], len(rows[0]), len(rows)
def group(*rows):
    data, w, h = cells(*rows)
    return group_cells(w, h, data, {1, 2})
def test_a_single_cell_is_one_region():
    assert group("...", ".a.", "...") == [(1, 1, 1, 1, 1)]
def test_a_column_of_two_is_one_region():
    assert group(".a.", ".a.", "...") == [(1, 1, 0, 1, 2)]
def test_a_run_of_three_is_one_region():
    assert group("aaa.", "....") == [(1, 0, 0, 3, 1)]
def test_runs_of_the_same_extent_merge_vertically():
    assert group("aa.", "aa.", "aa.") == [(1, 0, 0, 2, 3)]
def test_runs_of_another_extent_stay_apart():
    assert group("aa.", "aaa", ".a.") == [(1, 0, 0, 2, 1), (1, 0, 1, 3, 1), (1, 1, 2, 1, 1)]
def test_two_separate_walls_are_two_regions_in_row_then_column_order():
    assert group("a..b", "a..b", "....", "aa..") == [(1, 0, 0, 1, 2), (2, 3, 0, 1, 2), (1, 0, 3, 2, 1)]
def test_two_walls_with_a_gap_in_one_row_are_two_regions():
    assert group("a.a") == [(1, 0, 0, 1, 1), (1, 2, 0, 1, 1)]
def test_two_different_weak_metatiles_side_by_side_are_two_regions():
    assert group("aabb", "aabb") == [(1, 0, 0, 2, 2), (2, 2, 0, 2, 2)]
def test_a_weak_metatile_above_another_is_not_merged():
    assert group("aa", "bb") == [(1, 0, 0, 2, 1), (2, 0, 1, 2, 1)]
def test_a_non_weak_solid_metatile_is_no_region():
    assert group("#a#", "###") == [(1, 1, 0, 1, 1)]
def test_a_run_is_not_merged_with_a_run_two_rows_above():
    assert group("aa", "..", "aa") == [(1, 0, 0, 2, 1), (1, 0, 2, 2, 1)]
# ------------------------------------------------------------------------------------------------ ids, gates and tables
def models_for(project, extra=CRACKED + CRACKED2):
    add_short_blade(project)
    add_metatiles(project, extra)
    return _models(project)
def room(*rows):
    data, w, h = cells(*rows)
    return SimpleNamespace(width=w, height=h, metatiles=tuple(data), placements=[], file="maps/x.json")
def test_ids_are_16_plus_k_in_room_order_then_row_then_column(project):
    models = models_for(project)
    # cracked is entry N and cracked2 is N + 1
    rooms = {"b": SimpleNamespace(width=4, height=2, metatiles=(0, N + 1, 0, N, 0, 0, 0, N), placements=[], file="maps/b.json"),
             "a": SimpleNamespace(width=3, height=1, metatiles=(N, 0, N), placements=[], file="maps/a.json")}
    found = weak_regions(models, rooms, ["b", "a"])
    assert [(r.room, r.col, r.row, r.metatile, r.index, r.ability) for rs in found.values() for r in rs] == [
        ("b", 1, 0, N + 1, 0, 16), ("b", 3, 0, N, 1, 17), ("a", 0, 0, N, 2, 18), ("a", 2, 0, N, 3, 19)]
    assert [r.metatile for r in found["b"]] == [N + 1, N] and weak_count(models, rooms) == 4
def test_the_gate_entries_are_ordinary_gate_records_without_guards(project):
    models = models_for(project)
    rs = weak_regions(models, {"a": SimpleNamespace(width=4, height=3, metatiles=(0, N, N, 0) + (0, N, N, 0) + (0,) * 4, placements=[], file="maps/a.json")}, ["a"])["a"]
    blob = b"".join(__import__("nesbuild.abilities", fromlist=["emit_gates"]).emit_gates([g]) for g in weak_gates(rs))
    assert decode_gates(blob) == [{"ability": 16, "region": (16, 0, 32, 32), "guards": []}]
    assert blob == bytes([16]) + (16).to_bytes(2, "little") + (0).to_bytes(2, "little") + (32).to_bytes(2, "little") + (32).to_bytes(2, "little") + bytes([0])
def test_the_tables_hold_the_weapon_id_and_the_replacement_metatile(project):
    models = models_for(project)
    # weapon_table rows: Main_Weapons sorted by name (arcane_missile 0, short_blade 1), then the Special_Items in file order
    rooms = {"a": SimpleNamespace(width=4, height=1, metatiles=(N, 0, N + 1, N), placements=[], file="maps/a.json")}
    regions = weak_regions(models, rooms, ["a"])
    assert emit_weak_tables(models, regions, ["a"]) == (bytes([0, 1, 0]), bytes([0, 5, 0]))      # cracked: arcane_missile, sky (0); cracked2: short_blade, wall (5)
    assert emit_weak_tables(models, {}, ["a"]) is None
def test_the_tables_and_the_blob_of_a_built_project(project, tmp_path, monkeypatch):
    weak_project(project, [(5, 8), (6, 8), (2, 3)])
    out = tmp_path / "out"
    code, err, _ = build(project, out, monkeypatch)
    assert code == 0, err
    assert generated(out, "weak_by.bin").read_bytes() == bytes([0, 0]) and generated(out, "weak_to.bin").read_bytes() == bytes([0, 0])
    blob = generated(out, "room_hub.bin").read_bytes()
    assert blob[17] == 2                                    # the header byte "gates": the two weak regions (the Room has no Ability_Gate)
    first = bytes([16]) + b"".join(v.to_bytes(2, "little") for v in (48, 32, 16, 16)) + bytes([0])      # k = 0: the cell (row 2, column 3), listed before row 5
    second = bytes([17]) + b"".join(v.to_bytes(2, "little") for v in (128, 80, 16, 32)) + bytes([0])     # k = 1: the column (rows 5 and 6, column 8)
    assert first + second in blob
    assert N not in blob[blob.index(first + second) + len(first + second):][:16 * 13]      # the map holds the twin of `cracked`, not the Metatile itself
def test_a_project_without_a_weak_metatile_has_no_weak_table_and_no_define(project, tmp_path, monkeypatch):
    out = tmp_path / "out"
    code, err, seen = build(project, out, monkeypatch)
    assert code == 0 and seen.get("weak") is False, err
    assert not list(out.glob("**/weak_*.bin")) and "WEAK_COUNT" not in generated(out, "save_record.h").read_text()
def test_a_weak_metatile_that_no_map_uses_makes_no_region_and_no_define(project, tmp_path, monkeypatch):
    add_metatiles(project, CRACKED)
    out = tmp_path / "out"
    code, err, seen = build(project, out, monkeypatch)
    assert code == 0 and seen.get("weak") is False and not list(out.glob("**/weak_*.bin")), err
# ------------------------------------------------------------------------------------------------ the Save_Record (R63.4)
def test_the_abilities_field_grows_with_the_weak_regions():
    base = SaveLayout(3, 0, 3, 0)
    assert base.sizes["abilities"] == 1 and SaveLayout(3, 0, 3, 0, False, 0).sizes == base.sizes
    assert [SaveLayout(3, 0, 3, 0, False, n).sizes["abilities"] for n in (1, 2, 8, 9, 16)] == [3, 3, 3, 4, 4]
    assert SaveLayout(3, 0, 12, 0, False, 1).sizes["abilities"] == 3 and SaveLayout(3, 0, 12, 0).sizes["abilities"] == 2
    assert SaveLayout(3, 0, 3, 0, False, 2).record_size == base.record_size + 2
def test_the_record_of_a_built_weak_project_is_bigger_than_the_same_project_without(project, tmp_path, monkeypatch):
    plain = tmp_path / "plain"
    code, err, _ = build(project, plain, monkeypatch)
    assert code == 0, err
    header = generated(plain, "save_record.h").read_text()
    before = int(next(l for l in header.splitlines() if l.startswith("#define SAVE_RECORD_SIZE")).split()[2])
    before_abilities = int(next(l for l in header.splitlines() if l.startswith("#define SAVE_SIZE_ABILITIES")).split()[2])
    weak_project(project)
    weak = tmp_path / "weak"
    code, err, _ = build(project, weak, monkeypatch)
    assert code == 0, err
    header = generated(weak, "save_record.h").read_text()
    after = int(next(l for l in header.splitlines() if l.startswith("#define SAVE_RECORD_SIZE")).split()[2])
    assert after - before == 3 - before_abilities and "#define WEAK_COUNT" in header and "WEAK_COUNT           1" in header
    assert generated(weak, "save_record.inc").read_text().count("WEAK_COUNT = 1") == 1
    layout = layout_of(_models(project), {"pit": SimpleNamespace(width=16, height=13, metatiles=[N] * 3 + [0] * 205, placements=[])})
    assert layout.weak_count == 1 and layout.sizes["abilities"] == 3
# ------------------------------------------------------------------------------------------------ -D WEAK
def test_define_weak_only_in_the_game_rom(project, tmp_path, monkeypatch):
    weak_project(project)
    code, err, seen = build(project, tmp_path / "game", monkeypatch)
    assert code == 0 and seen["weak"] is True, err
    code, err, seen = build(project, tmp_path / "plain", monkeypatch, game=False)
    assert code == 0 and seen["weak"] is False, err
def test_compile_all_passes_define_weak_to_cc65_and_ca65():
    import inspect
    src = inspect.getsource(romlib.compile_all)
    assert src.count('"WEAK"') == 2 and "weak: bool = False" in src
    assert inspect.signature(romlib.compile_all).parameters["weak"].default is False
@pytest.mark.parametrize("name", ["template", "combat_world", "gate_world"])          # games/mage has a cracked wall since spell 3 part C
def test_the_existing_games_have_no_weak_region_and_the_old_record_layout(name):
    from nesbuild.weak import in_use
    models = _models(REPO_ROOT / "games" / name)
    assert not in_use(models) and emit_weak_tables(models, {}, []) is None
    assert SaveLayout(1, 0, 3, 1, False, 0) == SaveLayout(1, 0, 3, 1)       # the new field defaults to the old layout
