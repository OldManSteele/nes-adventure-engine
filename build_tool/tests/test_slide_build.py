"""Task 13A.9: the slide Ability in the Build_Tool (build_tool/nesbuild/slide.py; docs/spec-proposals/catalog-13b.md "Slide: details", decisions in docs/spec-proposals/slide-13a9.md).
Covers the Schema of the `slide` effect at its boundaries, the Config_Errors (two slide Abilities, a standing hitbox not taller than the 12 pixel slide hitbox, a speed that is not a multiple of
1/256, a low passage longer than the slide distance, a low passage that reaches a Room edge with a Doorway), the low passage finder, the generated constants, the Ability table row,
the Physics_Report line, the -D SLIDE switch (only a project with a slide Ability) and the slide demo ROM (`nesbuild build games/slide_demo --sprites`: two equal builds, its pin,
the slide symbols, RAM). The ROMs of every other project keep their pins (their own build tests). No emulator; test_harness/tests/test_slide.py and test_slide_demo.py run the ROMs.
Long tests: none."""
from __future__ import annotations
import io
import json
import shutil
from pathlib import Path
import pytest
from nesbuild.abilities import decode_ability_table, emit_ability_table
from nesbuild.build import build_project
from nesbuild.slide import LowPassage, Slide, low_passages
from nesbuild.tools import REPO_ROOT
from build_helpers import RAM_LIMIT, segment_sizes, sha, symbols
from test_sprites_build import SPRITES_SHA256_PREFIX
DEMO = REPO_ROOT / "games" / "slide_demo"
# Pinned on purpose: any Engine or Build_Tool change that moves a byte of the slide demo ROM must update this (first 8 hex digits of the SHA-256, like the other pins).
SLIDE_DEMO_SHA256_PREFIX = "b95bf2f3"      # task 30 (the 48-pixel HUD_Band, 12-row Rooms) and its follow-up Engine fixes of 2026-12 (the Room load turns the NMI on at a vblank, slot 0 of the vertical ring, flow_rows in data bank 1, the shared Attribute byte of a vertical Transition_Scroll, a shorter Physics_Step): the Engine change forces a new pin; before: 7d0a7102; task 13A.13 (area_chr_table 4 bytes per Area, the Tile_Animation tick): was 9caddc46; task 13A.9 follow-up (crt0.s maps the Shared_Sprite_Bank as R2 in the -D SPRITES ROMs, as in the arena: the Player shows its art): was a2b890ef, now 9caddc46; task 13A.9: the first pin of the ROM (a2b890ef)
SKY, GROUND, BRICK, PLANK = 1, 2, 3, 4      # the Tiled cell values of the demo's Metatiles (index + 1): sky, ground (solid), brick (solid), plank (platform)
def run(project: Path, root: Path, **kw) -> tuple[int, str]:
    err = io.StringIO()
    code = build_project(project, root, out=io.StringIO(), err=err, **kw)
    return code, err.getvalue()
@pytest.fixture
def project(tmp_path):
    proj = tmp_path / "slide_demo"
    shutil.copytree(DEMO, proj)
    return proj
def set_ability(proj: Path, text: str) -> None:
    (proj / "config" / "abilities.yaml").write_text("abilities:\n" + text)
def start_grid(proj: Path) -> tuple[dict, list[list[int]]]:
    m = json.loads((proj / "maps" / "start.json").read_text())
    lay = next(l for l in m["layers"] if l["type"] == "tilelayer")
    w = m["width"]
    return m, [lay["data"][r * w:(r + 1) * w] for r in range(m["height"])]
def write_grid(proj: Path, m: dict, grid: list[list[int]]) -> None:
    next(l for l in m["layers"] if l["type"] == "tilelayer")["data"] = [v for row in grid for v in row]
    (proj / "maps" / "start.json").write_text(json.dumps(m))
def passage(grid, first, last, top=0):
    """Bricks from row `top` down to row 8 over the columns first..last: a low passage on row 9 (the floor is row 10; task 30: 12-row Rooms, one row less than before)."""
    for c in range(first, last + 1):
        for r in range(top, 9):
            grid[r][c] = BRICK
SLIDE = "  - {name: Slide, id: 1, effect: slide, params: {duration: 16, speed: 2.5}, message: msg.slide}\n"
# ------------------------------------------------------------------------------------------------ the Schema
@pytest.mark.parametrize("params, ok", [
    ("{}", True),                                                   # the defaults: 16 frames, 2.5 pixels a frame (R18.12)
    ("{duration: 8}", True), ("{duration: 32}", True), ("{duration: 7}", False), ("{duration: 33}", False),
    ("{speed: 0.5}", True), ("{speed: 8.0}", True), ("{speed: 0.25}", False), ("{speed: 8.5}", False),
    ("{duration: 16, height: 12}", False),                          # an unknown key: the slide hitbox is 12 pixels tall (R18.13), not a parameter
])
def test_the_slide_params_are_checked_at_each_boundary(project, tmp_path, params, ok):
    set_ability(project, f"  - {{name: Slide, id: 1, effect: slide, params: {params}, message: msg.slide}}\n")
    m, grid = start_grid(project)
    for r in range(0, 11):                                          # no low passage, so a short slide (8 frames at 0.5) is not refused for its distance
        for c in range(1, 47):
            grid[r][c] = SKY
    write_grid(project, m, grid)
    code, err = run(project, tmp_path / "out")
    assert (code == 0) == ok, err
    if not ok:
        assert "config/abilities.yaml" in err and "params" in err, err
# ------------------------------------------------------------------------------------------------ the Config_Errors of slide.py
def test_two_slide_abilities_are_a_config_error_naming_the_second(project, tmp_path):
    set_ability(project, SLIDE + "  - {name: Glide, id: 2, effect: slide, message: msg.slide}\n")
    code, err = run(project, tmp_path / "out")
    assert code != 0 and "config/abilities.yaml" in err and "abilities[Glide].effect" in err and "at most one Ability with the effect slide (Slide has it)" in err, err
def test_a_standing_hitbox_not_taller_than_the_slide_hitbox_is_a_config_error(project, tmp_path):
    """The slide hitbox is 12 pixels tall (R18.13); a Player whose standing hitbox is 12 pixels tall or less cannot get lower."""
    sprites = project / "config" / "sprites.yaml"
    sprites.write_text(sprites.read_text().replace("hitbox: {width: 10, height: 22, offset_x: 3, offset_y: 2}", "hitbox: {width: 10, height: 12, offset_x: 3, offset_y: 12}", 1))
    code, err = run(project, tmp_path / "out")
    assert code != 0 and "abilities[Slide].effect" in err and "a standing Player_Hitbox taller than the 12 pixels of the slide hitbox (R18.13)" in err, err
    assert "a standing Player_Hitbox 12 pixels tall" in err, err
def test_a_slide_speed_that_is_not_a_multiple_of_1_256_is_a_config_error(project, tmp_path):
    set_ability(project, "  - {name: Slide, id: 1, effect: slide, params: {speed: 2.3}, message: msg.slide}\n")
    code, err = run(project, tmp_path / "out")
    assert code != 0 and "abilities[Slide].params.speed" in err and "multiple of 1/256" in err, err
def test_a_low_passage_longer_than_the_slide_distance_is_a_config_error_naming_the_room_and_the_passage(project, tmp_path):
    """The demo's passages are 16 and 32 pixels long, under the 40 of the slide. A third column makes the passage at columns 14 to 16 48 pixels: refused, naming the
    Room, the row, the columns and the length. A slide of 20 frames (50 pixels) accepts it again."""
    m, grid = start_grid(project)
    passage(grid, 16, 16)
    write_grid(project, m, grid)
    code, err = run(project, tmp_path / "out")
    assert code != 0 and "maps/start.json" in err and "room start low passage" in err, err
    assert "a low passage of at most 40 pixels, the slide distance of Slide (16 frames at 2.5 pixels a frame, R18.16)" in err, err
    assert "a low passage of 48 pixels in Room start, Metatile row 9, columns 14 to 16" in err, err
    assert err.count("low passage of 48 pixels") == 1, err
    set_ability(project, "  - {name: Slide, id: 1, effect: slide, params: {duration: 20, speed: 2.5}, message: msg.slide}\n")
    assert run(project, tmp_path / "out2")[0] == 0
def test_a_low_passage_at_a_room_edge_with_a_doorway_is_a_config_error(project, tmp_path):
    """Room start has its east Doorway on the right edge (column 47, rows 8 and 9). A low ceiling over columns 46 and 47 makes a passage that reaches that edge: refused.
    The left edge has no Doorway, so a passage that reaches column 0 (the Room's left edge) is accepted."""
    m, grid = start_grid(project)
    passage(grid, 46, 47)
    write_grid(project, m, grid)
    code, err = run(project, tmp_path / "out")
    assert code != 0 and "does not reach the right edge of a Room with a right Doorway" in err and "columns 46 to 47" in err, err
    shutil.copy(DEMO / "maps" / "start.json", project / "maps" / "start.json")
    m, grid = start_grid(project)
    for r in range(0, 9):
        grid[r][2] = SKY                                            # the alcove is columns 1 and 2: make it column 1, then open column 0 under row 8
    grid[9][0] = SKY
    write_grid(project, m, grid)
    assert run(project, tmp_path / "out2")[0] == 0
def test_without_a_slide_ability_a_low_gap_is_not_checked(project, tmp_path):
    (project / "config" / "abilities.yaml").unlink()
    (project / "config" / "starting_state.yaml").write_text((project / "config" / "starting_state.yaml").read_text().replace("abilities: [Slide]\n", ""))
    m, grid = start_grid(project)
    passage(grid, 14, 18)
    write_grid(project, m, grid)
    code, err = run(project, tmp_path / "out", sprites=True)
    assert code == 0, err
    sym = symbols(tmp_path / "out" / "slide_demo-sprites" / "slide_demo-sprites.lbl")
    assert "_ph_sbh" not in sym and "_ph_slide_ok" not in sym      # no -D SLIDE
# ------------------------------------------------------------------------------------------------ the low passage finder
class _Table:
    def __init__(self, kinds):
        self.entries = [type("M", (), {"collision": k})() for k in kinds]
    def __len__(self):
        return len(self.entries)
class _Room:
    def __init__(self, rows):
        self.name, self.width, self.height = "r", len(rows[0]), len(rows)
        code = {".": 0, "#": 1, "=": 2}
        self.metatiles = [code[c] for row in rows for c in row]
TABLE = _Table(["empty", "solid", "platform"])
def test_the_finder_measures_runs_on_one_floor_row_and_ends_them_at_walls_and_open_columns():
    room = _Room(["##.###..",
                  "##.###..",
                  "........",
                  "##======",
                  "########"])
    # row 2 over the floor of row 3: columns 0 and 1 have a ceiling at row 1 (16 pixels clear: low for a 22 hitbox, open for 12); column 2 is open to the top;
    # columns 3 to 5 low again; columns 6 and 7 open. Row 2 over the platforms counts the same.
    assert low_passages(room, TABLE, 22, 12) == [LowPassage("r", 2, 0, 1), LowPassage("r", 2, 3, 5)]
    assert low_passages(room, TABLE, 16, 12) == []                  # a standing hitbox of 16 fits under a one-Metatile ceiling
    assert low_passages(room, TABLE, 22, 17) == []                  # a low hitbox of 17 does not fit either: a wall, not a passage
    assert LowPassage("r", 2, 3, 5).length == 48
def test_the_slide_distance_rounds_the_fixed_point_distance_down():
    assert Slide("s", 1, 16, 2.5, 12, "f", 1).distance == 40
    assert Slide("s", 1, 7, 2.5, 12, "f", 1).distance == 17
# ------------------------------------------------------------------------------------------------ the generated data
@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    root = tmp_path_factory.mktemp("slide_demo")
    for name in ("a", "b"):
        code, err = run(DEMO, root / name, sprites=True)
        assert code == 0, err
    return root / "a" / "slide_demo-sprites", root / "b" / "slide_demo-sprites"
def test_the_slide_demo_rom_is_the_same_in_two_builds_and_matches_its_pin(demo):
    a, b = demo
    assert sha(a / "slide_demo-sprites.nes") == sha(b / "slide_demo-sprites.nes")
    assert sha(a / "slide_demo-sprites.nes").startswith(SLIDE_DEMO_SHA256_PREFIX)
def test_the_slide_constants_symbols_and_ram_are_in_the_slide_demo(demo):
    out = demo[0]
    header = (out / "generated" / "config_generated.h").read_text()
    for line in ("#define SLIDE_ABILITY                    1", "#define SLIDE_FRAMES                     16", "#define SLIDE_SPEED                      640",
                 "#define SLIDE_HEIGHT                     12"):
        assert line in header, line
    sym = symbols(out / "slide_demo-sprites.lbl")
    assert {"_ph_slide_ok", "_ph_slide_t", "_ph_sby", "_ph_sbh", "_phys_cfg_slide_frames", "_phys_cfg_slide_speed", "_phys_cfg_slide_h", "_oam_build", "_tour_run"} <= set(sym)
    s = segment_sizes(out / "slide_demo-sprites.map")
    assert s["DATA"] + s["BSS"] + s["TESTBSS"] <= RAM_LIMIT
def test_the_ability_table_row_of_a_slide_ability_has_effect_2():
    models = {"abilities.yaml": {"abilities": [{"name": "Slide", "id": 1, "effect": "slide", "message": "msg.slide"}]}, "text.yaml": {"strings": {"msg.slide": "SLIDE"}}}
    assert decode_ability_table(emit_ability_table(models)) == [(1, 2, 0)]
def test_the_physics_report_gives_the_slide_duration_speed_distance_and_both_hitboxes(tmp_path):
    code = build_project(DEMO, tmp_path, out=(out := io.StringIO()), err=io.StringIO(), sprites=True)
    assert code == 0
    assert "  Slide of Slide: 16 frames at 2.5 pixels a frame (40 pixels); hitbox 10 x 12 while sliding, 10 x 22 standing" in out.getvalue()
def test_the_sprite_demo_the_slide_demo_was_copied_from_keeps_its_pin(tmp_path):
    code, err = run(REPO_ROOT / "games" / "sprite_demo", tmp_path, sprites=True)
    assert code == 0, err
    out = tmp_path / "sprite_demo-sprites"
    assert sha(out / "sprite_demo-sprites.nes").startswith(SPRITES_SHA256_PREFIX)
    assert "_ph_sbh" not in symbols(out / "sprite_demo-sprites.lbl")
def test_slide_is_the_built_in_animation_11_that_the_oam_builder_plays_in_sliding():
    from nesbuild.sprites import BUILT_IN_ANIMATIONS
    assert BUILT_IN_ANIMATIONS.index("slide") == 11
    assert ".byte 11" in (REPO_ROOT / "engine" / "src" / "oam_build.s").read_text().split("pstate_anim:")[1].split("PSTATE_N")[0]
