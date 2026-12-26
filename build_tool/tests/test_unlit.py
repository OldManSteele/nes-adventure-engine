"""Task 28.4 part A: unlit Rooms in the Build_Tool (R58.1, R58.2, R58.7; decision D10 of docs/spec-proposals/mage-game-engine-features.md; build_tool/nesbuild/unlit.py, environment.py).
An Environment of kind `unlit` gives every Metatile of an unlit Room a dim twin (palette 2, name suffix `#unlit`, no dynamic bit) and the Room blob holds the twins. The fixture is a tmp copy of games/gate_world
(Room start is unlit by its map property; hub, a lit Room, holds two Ability_Gates). Build_Tool only, no emulator. Long tests: none."""
from __future__ import annotations
import io
import json
import shutil
from pathlib import Path
import pytest
from nesbuild.build import BuildContext, build_project, config_stem, stage_load
from nesbuild.codegen import generate
from nesbuild.diagnostics import ErrorList
from nesbuild.environment import has_environments, read_environments, room_environments, unlit_rooms, NONE
from nesbuild.limits import compute_report
from nesbuild.metatiles import decode_metatile_table
from nesbuild.rooms import build_rooms, decode_room_blob
from nesbuild.schema import load_schemas
from nesbuild.tools import REPO_ROOT

GATE_WORLD = REPO_ROOT / "games" / "gate_world"
ENV = "environments:\n  - {name: cellar, kind: unlit}\n"


def edit(proj: Path, file: str, old: str, new: str) -> None:
    p = proj / file
    text = p.read_text()
    assert old in text, old
    p.write_text(text.replace(old, new))


def set_room_env(proj: Path, room: str, value: str | None) -> None:
    p = proj / "maps" / f"{room}.json"
    m = json.loads(p.read_text())
    m["properties"] = [q for q in m["properties"] if q["name"] != "environment"] + ([{"name": "environment", "type": "string", "value": value}] if value is not None else [])
    p.write_text(json.dumps(m, indent=1))


def make(tmp: Path, name: str = "p", unlit: str | None = "start", dim_ok: bool = True, env: str = ENV) -> Path:
    """A copy of gate_world. `dim_ok`: the plank and the ladder use palette 1, so that no Metatile of Room start has palette 2. `unlit`: the Room whose property names the Environment `cellar`."""
    proj = tmp / name
    shutil.copytree(GATE_WORLD, proj)
    if dim_ok:
        edit(proj, "config/metatiles.yaml", "palette: 2", "palette: 1")
    if env:
        areas = (proj / "config/areas.yaml").read_text()
        (proj / "config/areas.yaml").write_text(env + areas)
    if unlit:
        set_room_env(proj, unlit, "cellar")
    return proj


def load(proj: Path) -> BuildContext:
    ctx = BuildContext(project=proj.resolve(), out_dir=Path("."))
    stage_load(ctx)
    return ctx


def rooms_of(proj: Path, enemy_placements: bool = False):
    ctx = load(proj)
    errors = ErrorList()
    stems = {n: config_stem(n, load_schemas()) for n in ctx.models}
    return ctx, build_rooms(ctx.models, stems, ctx.rooms, errors, enemy_placements), errors


def texts(errors: ErrorList) -> list[str]:
    return [e.format() for e in errors.errors]


def blob_map(data, room: str) -> bytes:
    return decode_room_blob(data.blobs[room])["map"]


# ------------------------------------------------------------------------------------------------ the Schema
def test_the_schema_accepts_an_unlit_environment_and_names_it_in_an_area_or_a_room(tmp_path):
    proj = make(tmp_path, unlit=None)
    edit(proj, "config/areas.yaml", "    rooms: [climb, grapple]", "    environment: cellar\n    rooms: [climb, grapple]")
    ctx = load(proj)
    assert [(e.name, e.kind, e.key) for e in read_environments(ctx.models, True)] == [("cellar", "unlit", None)]
    assert unlit_rooms(ctx.models, ctx.rooms) == {"climb", "grapple"}


def test_a_key_on_an_unlit_environment_is_a_schema_error(tmp_path):
    proj = make(tmp_path, env="environments:\n  - {name: cellar, kind: unlit, key: Lasso}\n")
    with pytest.raises(Exception) as e:
        load(proj)
    assert "config/areas.yaml:2: environments[cellar].key: expected no field 'key' (it applies only when kind is drain or dark), found \"Lasso\"" in str(e.value)


@pytest.mark.parametrize("field, value", [("amount", 2), ("interval", 5), ("dark_palette", "dim")])
def test_other_drain_and_dark_fields_on_an_unlit_environment_are_schema_errors(tmp_path, field, value):
    proj = make(tmp_path, env=f"environments:\n  - {{name: cellar, kind: unlit, {field}: {value}}}\n")
    with pytest.raises(Exception) as e:
        load(proj)
    assert f"environments[cellar].{field}: expected no field '{field}'" in str(e.value)


def test_drain_and_dark_still_require_a_key(tmp_path):
    proj = make(tmp_path, env="environments:\n  - {name: cellar, kind: drain, amount: 1, interval: 1}\n")
    with pytest.raises(Exception) as e:
        load(proj)
    assert "environments[cellar].key: expected a non-empty string, found missing" in str(e.value)


# ------------------------------------------------------------------------------------------------ the Engine tables ignore unlit
def test_the_engine_tables_ignore_unlit_environments(tmp_path):
    proj = make(tmp_path)
    ctx = load(proj)
    assert not has_environments(ctx.models)
    assert room_environments(ctx.models, ctx.rooms) == [NONE] * 4
    assert unlit_rooms(ctx.models, ctx.rooms) == {"start"}
    files = generate(ctx.models, ctx.rooms)
    assert "env_generated.h" not in files


def test_unlit_environments_do_not_move_the_indices_of_the_drain_and_dark_ones(tmp_path):
    proj = make(tmp_path, env="environments:\n  - {name: cellar, kind: unlit}\n  - {name: desert, kind: drain, key: Lasso, amount: 1, interval: 9}\n")
    edit(proj, "config/abilities.yaml", "effect: weapon_unlock, message: msg.lasso", "effect: key, message: msg.lasso")
    set_room_env(proj, "hub", "desert")
    ctx = load(proj)
    assert has_environments(ctx.models)
    assert room_environments(ctx.models, ctx.rooms) == [NONE, 0, NONE, NONE]       # start (unlit): none; hub: desert, index 0
    assert "#define ENV_COUNT 1" in generate(ctx.models, ctx.rooms)["env_generated.h"]


# ------------------------------------------------------------------------------------------------ the twins and the blobs
def test_the_unlit_room_holds_the_dim_twins_and_the_lit_rooms_keep_their_maps(tmp_path):
    base_ctx, base, _ = rooms_of(make(tmp_path, "base", unlit=None))
    ctx, data, errors = rooms_of(make(tmp_path, "unlit"))
    assert data is not None, texts(errors)
    start = ctx.rooms["start"].metatiles
    used = sorted(set(start))
    assert used == [0, 1, 2, 3, 5]                                    # Metatile 0 (sky) is twinned too
    table = decode_metatile_table(data.metatile_table)
    plain = decode_metatile_table(base.metatile_table)
    twins = {s: 7 + k for k, s in enumerate(used)}                    # gate_world has 7 Metatiles; without Items the build adds no gate twins
    for s, t in twins.items():
        tiles, collision, palette, dynamic = table[t]
        assert (tiles, collision) == (plain[s][0], plain[s][1]) and palette == 2 and not dynamic
    assert table[:7] == plain[:7] and table[12:] == plain[12:]
    assert blob_map(data, "start") == bytes(twins.get(m, m) for m in start)
    assert 0 in start and blob_map(data, "start").count(0) == 0                      # no cell of an unlit Room keeps index 0
    for room in ("hub", "climb", "grapple"):
        assert blob_map(data, room) == blob_map(base, room) == bytes(ctx.rooms[room].metatiles)
    assert data.blobs["start"] != base.blobs["start"]
    assert len(data.blobs["start"]) == len(base.blobs["start"])


def test_a_project_with_only_unlit_environments_differs_from_the_plain_project_in_the_twins_and_the_unlit_map_only(tmp_path):
    _c, base, _ = rooms_of(make(tmp_path, "base", unlit=None))
    _c, data, _ = rooms_of(make(tmp_path, "unlit"))
    assert {n: b for n, b in data.blobs.items() if n != "start"} == {n: b for n, b in base.blobs.items() if n != "start"}
    assert len(data.metatile_table) == len(base.metatile_table)
    differing = [i for i in range(len(base.metatile_table)) if base.metatile_table[i] != data.metatile_table[i]]
    assert differing and all(i % 256 in range(7, 12) for i in differing)             # only the five twin entries changed (they were zero)


def test_an_area_environment_darkens_every_room_of_the_area_and_none_removes_it(tmp_path):
    proj = make(tmp_path, unlit=None)
    edit(proj, "config/areas.yaml", "    rooms: [climb, grapple]", "    environment: cellar\n    rooms: [climb, grapple]")
    set_room_env(proj, "grapple", "none")
    ctx, data, errors = rooms_of(proj)
    assert data is not None, texts(errors)
    assert unlit_rooms(ctx.models, ctx.rooms) == {"climb"}
    assert blob_map(data, "climb") != bytes(ctx.rooms["climb"].metatiles) and blob_map(data, "grapple") == bytes(ctx.rooms["grapple"].metatiles)


def test_gate_twins_come_first_and_the_unlit_twins_follow(tmp_path):
    ctx, data, errors = rooms_of(make(tmp_path), enemy_placements=True)
    assert data is not None, texts(errors)
    table = decode_metatile_table(data.metatile_table)
    gate = [i for i, (_t, _c, _p, dyn) in enumerate(table) if dyn]
    dim = [i for i, (_t, _c, pal, dyn) in enumerate(table) if i >= 7 and pal == 2 and not dyn]
    assert gate and len(dim) == 5 and min(dim) > max(gate)
    assert [len(blob_map(data, r)) for r in ("start", "hub")] == [len(ctx.rooms["start"].metatiles), len(ctx.rooms["hub"].metatiles)]
    assert set(blob_map(data, "start")) - {0} <= set(dim)


def test_two_builds_are_byte_identical(tmp_path):
    _c, a, _ = rooms_of(make(tmp_path, "a"))
    _c, b, _ = rooms_of(make(tmp_path, "b"))
    assert a.metatile_table == b.metatile_table and a.blobs == b.blobs


def test_a_project_without_an_unlit_environment_builds_the_rooms_it_built_before(tmp_path):
    """The twin code only runs for an unlit Room: the plain project's table and blobs hold no dim entry and its maps are the Tiled maps."""
    ctx, data, errors = rooms_of(make(tmp_path, env="", unlit=None, dim_ok=False))
    assert data is not None, texts(errors)
    table = decode_metatile_table(data.metatile_table)
    assert all(t == ((0, 0, 0, 0), 0, 0, False) for t in table[7:])
    assert all(blob_map(data, n) == bytes(r.metatiles) for n, r in ctx.rooms.items())


# ------------------------------------------------------------------------------------------------ Config_Errors
def test_a_metatile_with_palette_2_in_an_unlit_room_is_a_config_error(tmp_path):
    ctx, data, errors = rooms_of(make(tmp_path, dim_ok=False))
    assert data is None
    got = texts(errors)
    assert any(t.endswith("found Room start: Metatile plank uses palette 2, which an unlit Room keeps for the Dim_Palette (R58.2)") and t.startswith("maps/start.json:") for t in got), got
    assert not any("Metatile ladder" in t for t in got)         # start has no ladder cell


def test_a_metatile_with_palette_3_in_an_unlit_room_is_a_config_error(tmp_path):
    proj = make(tmp_path)
    edit(proj, "config/metatiles.yaml", "{name: brick, tiles: [1, 2, 3, 4], palette: 1", "{name: brick, tiles: [1, 2, 3, 4], palette: 3")
    _c, data, errors = rooms_of(proj)
    assert data is None
    assert any(t.endswith("found Room start: Metatile brick uses palette 3, which an unlit Room keeps for the Dim_Palette (R58.2)") for t in texts(errors)), texts(errors)


def test_palette_2_in_a_lit_room_and_palettes_0_and_1_in_an_unlit_room_are_fine(tmp_path):
    proj = make(tmp_path, dim_ok=False, unlit="start")
    set_room_env(proj, "start", None)           # the plank is in a lit Room
    ctx, data, errors = rooms_of(proj)
    assert data is not None and not unlit_rooms(ctx.models, ctx.rooms), texts(errors)
    _c, data, errors = rooms_of(make(tmp_path, "ok"))
    assert data is not None, texts(errors)


def test_an_ability_gate_in_an_unlit_room_is_a_config_error(tmp_path):
    _c, data, errors = rooms_of(make(tmp_path, unlit="hub"))
    assert data is None
    got = texts(errors)
    gate = [t for t in got if "cannot hold an Ability_Gate" in t]
    assert gate and all(t.startswith("maps/hub.json:") and t.endswith("found Room hub: an unlit Room cannot hold an Ability_Gate (decided in task 28.5: the Lights draw no dim gate twins, and a gate in a dark Room would show lit)") for t in gate), got
    assert len(gate) == 2         # lasso_gate and dynamite_gate
    assert any("placements[lasso_gate]" in t for t in got)


def _pad(proj: Path, total: int) -> None:
    """Metatile_Table of `total` entries: the seven of gate_world and unused ones."""
    p = proj / "config/metatiles.yaml"
    p.write_text(p.read_text() + "".join(f"  - {{name: pad{i}, tiles: [0, 0, 0, 0]}}\n" for i in range(total - 7)))


def test_the_twins_must_fit_the_256_entries(tmp_path):
    ok = make(tmp_path, "fits")
    _pad(ok, 251)                                           # 251 + 5 twins = 256
    ctx, data, errors = rooms_of(ok)
    assert data is not None, texts(errors)
    assert len(decode_metatile_table(data.metatile_table)) == 256
    bad = make(tmp_path, "over")
    _pad(bad, 252)                                          # 252 + 5 twins = 257
    _c, data, errors = rooms_of(bad)
    assert data is None
    assert texts(errors) == ["config/metatiles.yaml:1: metatiles: expected at most 256 Metatile_Table entries including the 5 dim twins of the unlit Rooms (R1.34, R58.7), found 257"]


def test_a_key_item_environment_check_does_not_apply_to_unlit(tmp_path):
    ctx = load(make(tmp_path))
    errors = ErrorList()
    from nesbuild.environment import check_environments
    check_environments(ctx.models, ctx.rooms, errors)
    assert not errors.errors


# ------------------------------------------------------------------------------------------------ the Limit_Report
def test_the_limit_report_counts_the_dim_twins(tmp_path):
    def row(proj):
        ctx = load(proj)
        rep = compute_report(ctx.models, ctx.rooms)
        return next(r for r in rep.rows if r.name == "Metatile_Table entries")
    plain, unlit = row(make(tmp_path, "a", unlit=None)), row(make(tmp_path, "b"))
    assert (plain.used, unlit.used) == (8, 13)         # 7 Metatiles and the 1 gate twin of Room hub, plus 5 dim twins
    assert "including 1 dynamic twins of the Metatiles inside Ability_Gate rectangles (R1.34)" in plain.note
    assert "and 5 dim twins of the Metatiles of unlit Rooms" in unlit.note


# ------------------------------------------------------------------------------------------------ a real ROM build
def test_an_unlit_only_project_builds_without_the_environment_code_and_twice_the_same(tmp_path):
    outs = []
    for name in ("a", "b"):
        err = io.StringIO()
        code = build_project(make(tmp_path, "proj_" + name), tmp_path / name, combat_world=True, boss=True, out=io.StringIO(), err=err)
        assert code == 0, err.getvalue()
        outs.append(next((tmp_path / name).glob("*/*.nes")))
        assert not list((tmp_path / name).rglob("env_generated.h"))
    assert outs[0].read_bytes() == outs[1].read_bytes()
