"""Task 28.8: the levitate Ability in the Build_Tool (build_tool/nesbuild/levitate.py; R57.1, R57.6; design 5.23; D6 to D8 of docs/spec-proposals/mage-game-engine-features.md).
Covers the Schema of the `levitate` effect at its boundaries (`frames` 1 to 255, required, no other key), the Config_Error of two levitate Abilities, the generated constants, the Ability table row
(effect 4), the Physics_Report line, the -D LEVITATE switch (a project without the Ability builds no hover code and keeps its bytes: the pins of games/sprite_demo and games/slide_demo, which
share physics.s, and the symbols of a copy of the fixture without the Ability), the fixture games/levitate_world (`nesbuild build games/levitate_world --game`: two equal builds, the generator
writes its files byte for byte) and the RAM it links. No emulator (test_harness/tests/test_levitate.py and test_levitate_world.py run the ROMs). Long tests: none."""
from __future__ import annotations
import io
import shutil
import subprocess
import sys
import pytest
from nesbuild.abilities import decode_ability_table, emit_ability_table
from nesbuild.build import build_project
from nesbuild.tools import REPO_ROOT
from test_hud_build import RAM_LIMIT, segment_sizes, sha, symbols
from test_slide_build import SLIDE_DEMO_SHA256_PREFIX
from test_sprites_build import SPRITES_SHA256_PREFIX
PROJECT = REPO_ROOT / "games" / "levitate_world"
MAKE = REPO_ROOT / "build_tool" / "scripts" / "make_levitate_world.py"
def run(project, root, **kw):
    err = io.StringIO()
    code = build_project(project, root, out=io.StringIO(), err=err, game=True, **kw)
    return code, err.getvalue()
@pytest.fixture
def project(tmp_path):
    proj = tmp_path / "levitate_world"
    shutil.copytree(PROJECT, proj)
    return proj
def set_ability(proj, text):
    if "Levitate" not in text:                                      # the Starting_State names the Ability: drop it with the Ability
        st = proj / "config" / "starting_state.yaml"
        st.write_text(st.read_text().replace("abilities: [Levitate]\n", ""))
    (proj / "config" / "abilities.yaml").write_text("abilities:\n  - {name: Canteen, id: 10, effect: key, message: msg.canteen}\n" + text)
def levitate(params, name="Levitate", id=5):
    return f"  - {{name: {name}, id: {id}, effect: levitate, params: {params}, message: msg.levitate}}\n"
# ------------------------------------------------------------------------------------------------ the Schema (R57.1)
@pytest.mark.parametrize("params, ok", [
    ("{frames: 1}", True), ("{frames: 255}", True), ("{frames: 90}", True),
    ("{frames: 0}", False), ("{frames: 256}", False), ("{frames: -1}", False), ("{frames: 1.5}", False), ("{}", False),
    ("{frames: 10, speed: 2}", False),                              # an unknown key
])
def test_the_levitate_frames_are_checked_at_each_boundary(project, tmp_path, params, ok):
    set_ability(project, levitate(params))
    code, err = run(project, tmp_path / "out")
    assert (code == 0) == ok, err
    if not ok:
        assert "config/abilities.yaml" in err and "params" in err, err
def test_frames_out_of_range_names_the_field_and_the_range(project, tmp_path):
    set_ability(project, levitate("{frames: 256}"))
    code, err = run(project, tmp_path / "out")
    assert code != 0 and "abilities[Levitate].params.frames" in err and "256" in err, err
def test_two_levitate_abilities_are_a_config_error_naming_the_second(project, tmp_path):
    set_ability(project, levitate("{frames: 30}") + levitate("{frames: 40}", name="Float", id=6))
    code, err = run(project, tmp_path / "out")
    assert code != 0 and "config/abilities.yaml" in err and "abilities[Float].effect" in err and "at most one Ability with the effect levitate (Levitate has it)" in err, err
# ------------------------------------------------------------------------------------------------ constants, table row, report
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("levitate_world_build")
    outs = []
    for name in ("a", "b"):
        out = io.StringIO()
        assert build_project(PROJECT, root / name, game=True, out=out, err=io.StringIO()) == 0
        outs.append(out.getvalue())
    return root / "a" / "levitate_world-game", root / "b" / "levitate_world-game", outs[0]
def test_the_rom_is_the_same_in_two_builds(built):
    a, b, _ = built
    assert sha(a / "levitate_world-game.nes") == sha(b / "levitate_world-game.nes")
def test_the_constants_symbols_and_ram_are_in_the_fixture(built):
    out = built[0]
    header = (out / "generated" / "config_generated.h").read_text()
    assert "#define LEVITATE_ABILITY                 5" in header and "#define LEVITATE_FRAMES                  90" in header, header
    sym = symbols(out / "levitate_world-game.lbl")
    assert {"_ph_lev_ok", "_ph_lev_t", "_ph_lev_used", "_phys_cfg_lev_frames", "ph_lev_hover"} <= set(sym)
    s = segment_sizes(out / "levitate_world-game.map")
    assert s["DATA"] + s["BSS"] + s["TESTBSS"] <= RAM_LIMIT
def test_the_physics_report_gives_the_hover_duration(built):
    assert "  Levitate of Levitate: hovers for up to 90 frames (1.50 seconds) after the extra jumps, the vertical speed held at 0" in built[2]
def test_the_limit_report_counts_the_three_bytes(built):
    assert "Levitate (physics.s)" in built[2]
def test_the_ability_table_row_of_a_levitate_ability_has_effect_4():
    models = {"abilities.yaml": {"abilities": [{"name": "Levitate", "id": 5, "effect": "levitate", "params": {"frames": 90}, "message": "msg.levitate"}]},
              "text.yaml": {"strings": {"msg.levitate": "LEVITATE"}}}
    assert decode_ability_table(emit_ability_table(models)) == [(5, 4, 0)]
# ------------------------------------------------------------------------------------------------ no Ability: no hover code, the same bytes (R57.6)
def test_a_project_without_the_ability_builds_no_hover_code(project, tmp_path):
    set_ability(project, "")
    out = io.StringIO()
    assert build_project(project, tmp_path / "out", game=True, out=out, err=io.StringIO()) == 0
    d = tmp_path / "out" / "levitate_world-game"
    assert "Levitate" not in out.getvalue().split("Limit_Report")[0] and "LEVITATE" not in (d / "generated" / "config_generated.h").read_text()
    assert not [k for k in symbols(d / "levitate_world-game.lbl") if "lev_" in k or "levitate" in k]
    plain = (d / "levitate_world-game.nes").read_bytes()
    set_ability(project, levitate("{frames: 90}"))
    assert build_project(project, tmp_path / "out2", game=True, out=io.StringIO(), err=io.StringIO()) == 0
    assert (tmp_path / "out2" / "levitate_world-game" / "levitate_world-game.nes").read_bytes() != plain
def test_the_pinned_roms_that_share_physics_s_keep_their_bytes(tmp_path):
    """The slide demo (-D SLIDE) and the sprite demo it was copied from are pinned: the hover code is under -D LEVITATE only."""
    for game, prefix in (("slide_demo", SLIDE_DEMO_SHA256_PREFIX), ("sprite_demo", SPRITES_SHA256_PREFIX)):
        code = build_project(REPO_ROOT / "games" / game, tmp_path / game, out=io.StringIO(), err=io.StringIO(), sprites=True)
        assert code == 0
        assert sha(tmp_path / game / f"{game}-sprites" / f"{game}-sprites.nes").startswith(prefix), game
# ------------------------------------------------------------------------------------------------ the generator
def test_make_levitate_world_writes_the_files_of_the_game_project(tmp_path):
    subprocess.run([sys.executable, str(MAKE), "--out", str(tmp_path / "g")], check=True, capture_output=True)
    names = sorted(p.relative_to(PROJECT) for p in PROJECT.rglob("*") if p.is_file())
    assert names == sorted(p.relative_to(tmp_path / "g") for p in (tmp_path / "g").rglob("*") if p.is_file())
    for n in names:
        assert (PROJECT / n).read_bytes() == (tmp_path / "g" / n).read_bytes(), n
