"""Task 13B.6: drifting Metatiles in the Build_Tool (build_tool/nesbuild/drift.py, the `drift` field of engine/schema/metatiles.schema.yaml; R54.1, R54.5; design 3 "Drifting Metatiles";
docs/spec-proposals/drift-tiles.md). Covers the Schema of `drift` at each boundary (speed 1/256 to 2.0 in steps of 1/256, the direction), the Config_Error of a drift on a Metatile that is not solid or
platform (every other collision type), the warning for a solid Metatile above a drifting one (once for each Room), the velocity and the two ROM_Data_Tables `drift_lo` and `drift_hi` (a property
test of 200 examples), the switch -D DRIFT (only a project with a drifting Metatile: the symbols of the Engine's drift code are in its ROM and not in the ROMs of the other projects), the Build_Report
lines, the pins of the two demo ROMs (`nesbuild build games/drift_demo --arena`, `nesbuild build games/drift_slide_demo --sprites`) and that the ROMs of the projects they were copied from keep
their pins. No emulator; test_harness/tests/test_drift.py runs the ROMs. Long tests: none."""
from __future__ import annotations
import io
import json
import shutil
from pathlib import Path
import pytest
from hypothesis import given, settings, strategies as st
from nesbuild.build import build_project
from nesbuild.drift import emit_drift_tables, in_use
from nesbuild.metatiles import Metatile, MetatileTable, drift_velocity
from nesbuild.tools import REPO_ROOT
from build_helpers import RAM_LIMIT, segment_sizes, sha, symbols
from test_slide_build import SLIDE_DEMO_SHA256_PREFIX

DEMO = REPO_ROOT / "games" / "drift_demo"
SLIDE_DEMO = REPO_ROOT / "games" / "drift_slide_demo"
# Pinned on purpose: any Engine or Build_Tool change that moves a byte of a drift demo ROM must update this (first 8 hex digits of the SHA-256, like the other pins).
DRIFT_DEMO_SHA256_PREFIX = "d3e019dc"          # 2026-12 (oam_build.s span, -D ARENA: one walk of the Sprite list for x and y with biased compares, the lag frame of the mage Boss card closing: the Engine change forces a new pin); before: de5f443c task 30 (the 48-pixel HUD_Band, 12-row Rooms) and its follow-up Engine fixes of 2026-12 (the Room load turns the NMI on at a vblank, slot 0 of the vertical ring, flow_rows in data bank 1, the shared Attribute byte of a vertical Transition_Scroll, a shorter Physics_Step): the Engine change forces a new pin; before: 742122c7; task 15A.3 part A3 (oam_build.s shot_kind: the same behaviour in fewer cycles; the drift demo is an arena ROM): was 35839159; task 14.1: the original CC0 test songs of games/flow_sound replace the copies of Mars (the third-party rule); was 2216a787 (task 13B.6, the first pin)
DRIFT_SLIDE_DEMO_SHA256_PREFIX = "644baedc"    # task 30 (the 48-pixel HUD_Band, 12-row Rooms) and its follow-up Engine fixes of 2026-12 (the Room load turns the NMI on at a vblank, slot 0 of the vertical ring, flow_rows in data bank 1, the shared Attribute byte of a vertical Transition_Scroll, a shorter Physics_Step): the Engine change forces a new pin; before: db3c9208; task 13B.6: the first pin of the ROM (games/drift_slide_demo, `--sprites`)
BELT_RIGHT, BELT_LEFT = "{name: belt_right, tiles: [8, 8, 9, 9], palette: 1, collision: solid, drift: {direction: right, speed: 0.5}}", "{name: belt_left, tiles: [8, 8, 9, 9], palette: 2, collision: solid, drift: {direction: left, speed: 1.0}}"
def run(project: Path, root: Path, **kw) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = build_project(project, root, out=out, err=err, **kw)
    return code, out.getvalue(), err.getvalue()
@pytest.fixture
def project(tmp_path):
    proj = tmp_path / "drift_slide_demo"
    shutil.copytree(SLIDE_DEMO, proj)
    return proj
def edit_metatiles(proj: Path, old: str, new: str) -> None:
    path = proj / "config" / "metatiles.yaml"
    text = path.read_text()
    assert old in text, old
    path.write_text(text.replace(old, new, 1))
def build_error(proj: Path, tmp_path: Path) -> str:
    code, _out, err = run(proj, tmp_path / "out", sprites=True)
    assert code != 0, err
    return err
# ------------------------------------------------------------------------------------------------ the Schema (R54.1)
@pytest.mark.parametrize("speed, ok", [
    ("0.00390625", True), ("0.5", True), ("1", True), ("1.49609375", True),                       # 1/256 (the smallest), the middle, and the step below the walking speed 1.5 of the demo
    ("0", False), ("-0.5", False), ("2.00390625", False), ("2.5", False), ("0.001", False), ("0.002", False),     # zero, a negative one, over the cap of 2.0, and values that are not a multiple of 1/256
])
def test_the_drift_speed_is_checked_at_each_boundary(project, tmp_path, speed, ok):
    edit_metatiles(project, "speed: 0.5}", f"speed: {speed}}}")
    code, _out, err = run(project, tmp_path / "out", sprites=True)
    assert (code == 0) == ok, err
    if not ok:
        assert "config/metatiles.yaml:14: metatiles[belt_right].drift.speed: expected a number from 0.00390625 to 2.0 that is a multiple of 1/256, found " in err, err
@pytest.mark.parametrize("direction, ok", [("left", True), ("right", True), ("up", False), ("Left", False), ("", False)])
def test_the_drift_direction_is_left_or_right(project, tmp_path, direction, ok):
    edit_metatiles(project, "direction: right", f'direction: "{direction}"')
    code, _out, err = run(project, tmp_path / "out", sprites=True)
    assert (code == 0) == ok, err
    if not ok:
        assert "metatiles[belt_right].drift.direction: expected one of left, right, found " in err, err
@pytest.mark.parametrize("speed, ok", [("1.49609375", True), ("1.5", False), ("1.75", False), ("2.0", False)])
def test_a_drift_speed_must_be_below_the_walking_speed(project, tmp_path, speed, ok):
    """R54.1: the walking speed of the demo is 1.5; a belt at or above it is a Config_Error naming the speed and the walking speed (a Player could not walk against it, and a jump against it would go nowhere)."""
    edit_metatiles(project, "speed: 0.5}", f"speed: {speed}}}")
    code, _out, err = run(project, tmp_path / "out", sprites=True)
    assert (code == 0) == ok, err
    if not ok:
        assert f"config/metatiles.yaml:14: metatiles[belt_right].drift.speed: expected a speed below the Player's walking speed (1.5 pixels a frame, config/physics.yaml, R54.1), found {float(speed):g}" in err, err
def test_a_faster_walking_speed_allows_a_faster_belt_up_to_the_cap_of_2(project, tmp_path):
    physics = project / "config" / "physics.yaml"
    physics.write_text(physics.read_text().replace("walking_speed: 1.5", "walking_speed: 3.0", 1))
    edit_metatiles(project, "speed: 0.5}", "speed: 2.0}")
    assert run(project, tmp_path / "out", sprites=True)[0] == 0
    edit_metatiles(project, "speed: 2.0}", "speed: 2.00390625}")
    assert "drift.speed: expected a number from 0.00390625 to 2.0" in build_error(project, tmp_path / "again")
def test_a_drift_without_a_speed_or_a_direction_is_a_config_error(project, tmp_path):
    edit_metatiles(project, "drift: {direction: right, speed: 0.5}", "drift: {direction: right}")
    err = build_error(project, tmp_path)
    assert "config/metatiles.yaml:14: metatiles[belt_right].drift.speed: expected a number from 0.00390625 to 2.0 that is a multiple of 1/256, found missing" in err, err
    edit_metatiles(project, "drift: {direction: right}", "drift: {speed: 0.5}")
    assert "metatiles[belt_right].drift.direction: expected one of left, right, found missing" in build_error(project, tmp_path / "again"), "direction"
def test_an_unknown_key_in_a_drift_is_a_config_error(project, tmp_path):
    edit_metatiles(project, "speed: 0.5}", "speed: 0.5, accel: 1}")
    assert "metatiles[belt_right].drift" in build_error(project, tmp_path)
@pytest.mark.parametrize("collision, ok", [("solid", True), ("platform", True), ("empty", False), ("hazard", False), ("ladder", False)])
def test_a_drift_is_only_on_a_solid_or_platform_metatile(project, tmp_path, collision, ok):
    """R54.1: a drift on any other collision type is a Config_Error naming the file, the Metatile and the field (the demo's belt_right is solid; the unused entries are not placed in a Room)."""
    edit_metatiles(project, "collision: solid, drift: {direction: right, speed: 0.5}", f"collision: {collision}, drift: {{direction: right, speed: 0.5}}")
    code, _out, err = run(project, tmp_path / "out", sprites=True)
    if ok:
        assert code == 0, err
    else:
        assert code != 0 and f"config/metatiles.yaml:14: metatiles[belt_right].drift: expected a Metatile whose collision is solid or platform (R54.1), found collision {collision}" in err, err
def test_a_metatile_without_collision_has_none_so_a_drift_on_it_is_a_config_error(project, tmp_path):
    edit_metatiles(project, "{name: sky, tiles: [0, 0, 0, 0]}", "{name: sky, tiles: [0, 0, 0, 0], drift: {direction: left, speed: 1}}")
    assert "config/metatiles.yaml:4: metatiles[sky].drift: expected a Metatile whose collision is solid or platform (R54.1), found collision empty" in build_error(project, tmp_path)
# ------------------------------------------------------------------------------------------------ the warning (R54.5)
def start_map(proj: Path) -> tuple[dict, dict]:
    m = json.loads((proj / "maps" / "start.json").read_text())
    return m, next(l for l in m["layers"] if l["type"] == "tilelayer")
def test_a_solid_metatile_above_a_drifting_one_is_a_warning_naming_the_room_and_the_cell(project, tmp_path):
    """Room start, belt_right on row 10 (task 30: row 11 before), columns 32 to 35: a brick (cell 3) on row 9 above columns 33 and 34 is one warning for the Room (the first cell and 1 more), and the build still succeeds."""
    m, lay = start_map(project)
    w = m["width"]
    for c in (33, 34):
        lay["data"][9 * w + c] = 3
    (project / "maps" / "start.json").write_text(json.dumps(m))
    code, _out, err = run(project, tmp_path / "out", sprites=True)
    assert code == 0, err
    lines = [l for l in err.splitlines() if "R54.5" in l]
    assert lines == ["warning: maps/start.json:1: layers[0].data[513]: expected an empty Metatile above each drifting Metatile, for the water of a stream (Room start, R54.5), "
                     "found a solid Metatile above the drifting Metatile at row 10, column 33 and 1 more"], lines
def test_no_warning_without_a_solid_metatile_above_a_drifting_one(project, tmp_path):
    code, _out, err = run(project, tmp_path / "out", sprites=True)
    assert code == 0 and "R54.5" not in err, err
def test_a_platform_or_empty_metatile_above_a_drifting_one_is_no_warning(project, tmp_path):
    m, lay = start_map(project)
    w = m["width"]
    lay["data"][9 * w + 33] = 4                                                    # plank (platform) above
    (project / "maps" / "start.json").write_text(json.dumps(m))
    code, _out, err = run(project, tmp_path / "out", sprites=True)
    assert code == 0 and "R54.5" not in err, err
# ------------------------------------------------------------------------------------------------ the velocity and the tables
def table_of(drifts: list[int]) -> MetatileTable:
    return MetatileTable(tuple(Metatile(f"m{i}", (0, 0, 0, 0), 0, "solid" if d else "empty", d) for i, d in enumerate(drifts)))
def test_the_velocity_is_signed_in_256ths_of_a_pixel():
    assert drift_velocity(None) == 0 and drift_velocity({"direction": "right", "speed": 0.5}) == 128 and drift_velocity({"direction": "left", "speed": 1.5}) == -384
    assert drift_velocity({"direction": "left", "speed": 0.00390625}) == -1 and drift_velocity({"direction": "right", "speed": 2.0}) == 512
def test_the_demo_tables_hold_the_drift_of_each_metatile_as_low_and_high_bytes(tmp_path):
    code, _out, err = run(DEMO, tmp_path, arena=True)
    assert code == 0, err
    data = tmp_path / "drift_demo-arena" / "data"
    lo, hi = (data / "drift_lo.bin").read_bytes(), (data / "drift_hi.bin").read_bytes()
    assert len(lo) == len(hi) == 14                                                  # one byte for each of the 14 Metatiles of the demo
    values = [(h << 8 | l) - (65536 if h & 0x80 else 0) for l, h in zip(lo, hi)]
    assert values == [0] * 9 + [128, -256, 192, 0, -1], values                       # belt_right, belt_left, belt_plank, water, stream
@given(st.lists(st.tuples(st.sampled_from(["left", "right"]), st.integers(1, 512)), min_size=1, max_size=40), st.integers(0, 2**16))
@settings(max_examples=200, deadline=None)
def test_the_two_tables_give_back_the_signed_velocity_of_every_entry(drifts, seed):
    """200 examples: for each entry the high and low bytes read as a 16 bit two's complement value are the velocity (the Engine reads them so), and no drift is 0."""
    velocities = [drift_velocity({"direction": d, "speed": s / 256}) if (i + seed) % 3 else 0 for i, (d, s) in enumerate(drifts)]
    lo, hi = emit_drift_tables(table_of(velocities))
    assert len(lo) == len(hi) == len(velocities)
    assert [(h << 8 | l) - (65536 if h & 0x80 else 0) for l, h in zip(lo, hi)] == velocities
def test_in_use_is_true_only_with_a_drifting_metatile():
    assert not in_use({}) and not in_use({"metatiles.yaml": {"metatiles": [{"name": "a", "collision": "solid"}]}})
    assert in_use({"metatiles.yaml": {"metatiles": [{"name": "a", "collision": "solid", "drift": {"direction": "left", "speed": 1}}]}})
# ------------------------------------------------------------------------------------------------ the ROMs
@pytest.fixture(scope="module")
def demos(tmp_path_factory):
    root = tmp_path_factory.mktemp("drift")
    outs = {}
    for name in ("a", "b"):
        code, out, err = run(DEMO, root / name, arena=True)
        assert code == 0, err
        code2, out2, err2 = run(SLIDE_DEMO, root / name, sprites=True)
        assert code2 == 0, err2
        outs[name] = (root / name / "drift_demo-arena", root / name / "drift_slide_demo-sprites", out, out2)
    return outs
def test_the_drift_demo_roms_are_the_same_in_two_builds_and_match_their_pins(demos):
    (a1, s1, _o, _p), (a2, s2, _q, _r) = demos["a"], demos["b"]
    assert sha(a1 / "drift_demo-arena.nes") == sha(a2 / "drift_demo-arena.nes") and sha(a1 / "drift_demo-arena.nes").startswith(DRIFT_DEMO_SHA256_PREFIX)
    assert sha(s1 / "drift_slide_demo-sprites.nes") == sha(s2 / "drift_slide_demo-sprites.nes") and sha(s1 / "drift_slide_demo-sprites.nes").startswith(DRIFT_SLIDE_DEMO_SHA256_PREFIX)
def test_the_drift_code_is_in_the_demo_roms_and_the_ram_is_inside_the_limit(demos):
    arena, slide, _o, _p = demos["a"]
    for out, name in ((arena, "drift_demo-arena"), (slide, "drift_slide_demo-sprites")):
        sym = symbols(out / f"{name}.lbl")
        assert {"_ph_drift", "_drift_lo", "_drift_hi"} <= set(sym), name
        s = segment_sizes(out / f"{name}.map")
        assert s["DATA"] + s["BSS"] + s["TESTBSS"] <= RAM_LIMIT
def test_the_build_report_names_each_drifting_metatile(demos):
    out = demos["a"][2]
    for line in ("  Drift of Metatile belt_right: right at 0.5 pixels a frame", "  Drift of Metatile belt_left: left at 1 pixels a frame",
                 "  Drift of Metatile belt_plank: right at 0.75 pixels a frame", "  Drift of Metatile stream: left at 0.00390625 pixels a frame"):
        assert line in out, line
def test_the_slide_demo_it_was_copied_from_keeps_its_pin_and_has_no_drift_code(tmp_path):
    """No drifting Metatile, no -D DRIFT: the slide demo (the base of games/drift_slide_demo) is byte for byte what it was. (The arena, the base of games/drift_demo, was retired in the trim of 2026-12.)"""
    code, _o, err = run(REPO_ROOT / "games" / "slide_demo", tmp_path, sprites=True)
    assert code == 0, err
    assert sha(tmp_path / "slide_demo-sprites" / "slide_demo-sprites.nes").startswith(SLIDE_DEMO_SHA256_PREFIX)
    for name in ("slide_demo-sprites",):
        sym = symbols(tmp_path / name / f"{name}.lbl")
        assert not {"_ph_drift", "_drift_lo", "_drift_hi"} & set(sym), name
        assert not (tmp_path / name / "data" / "drift_lo.bin").exists()
