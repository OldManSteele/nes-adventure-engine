"""Task 28.8: the levitate Ability in the Build_Tool (build_tool/nesbuild/levitate.py; R57.1, R57.6; design 5.23; D6 to D8 of docs/spec-proposals/mage-game-engine-features.md).
Covers the Schema of the `levitate` effect at its boundaries (`frames` 1 to 255, required, no other key), the Config_Error of two levitate Abilities, the generated constants, the Ability table row
(effect 4), the Physics_Report line, the -D LEVITATE switch (a project without the Ability builds no hover code and keeps its bytes: the pins of games/sprite_demo and games/slide_demo, which
share physics.s, and the symbols of a copy of games/mage without the Ability), games/mage (the game with the Ability: two equal builds) and the RAM it links.
The fixture games/levitate_world was removed 2026-12 because games/mage covers the hover Ability; the tests that need a project use a copy of games/mage. No emulator (test_harness/tests run the ROMs). Long tests: none."""
from __future__ import annotations
import io
import re
import shutil
import pytest
from nesbuild.abilities import decode_ability_table, emit_ability_table
from nesbuild.build import build_project
from nesbuild.tools import REPO_ROOT
from build_helpers import RAM_LIMIT, segment_sizes, sha, symbols
from test_slide_build import SLIDE_DEMO_SHA256_PREFIX
from test_sprites_build import SPRITES_SHA256_PREFIX
PROJECT = REPO_ROOT / "games" / "mage"
LEVITATE_LINE = re.compile(r"^  - \{name: Levitate,.*$\n", re.M)
def run(project, root, **kw):
    err = io.StringIO()
    code = build_project(project, root, out=io.StringIO(), err=err, game=True, **kw)
    return code, err.getvalue()
@pytest.fixture
def project(tmp_path):
    proj = tmp_path / "mage"
    shutil.copytree(PROJECT, proj)
    return proj
def set_ability(proj, text):
    """Replace the Levitate Ability of the copy of games/mage by `text` (empty: no Ability, and the Starting_State no longer names it)."""
    path = proj / "config" / "abilities.yaml"
    new, n = LEVITATE_LINE.subn("", path.read_text())
    assert n <= 1, new
    path.write_text(new + text)
    if "Levitate" not in text:
        st = proj / "config" / "starting_state.yaml"
        old = st.read_text()
        st.write_text(old.replace(", Levitate]", "]"))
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
    set_ability(project, levitate("{frames: 30}") + levitate("{frames: 40}", name="Float", id=7))
    code, err = run(project, tmp_path / "out")
    assert code != 0 and "config/abilities.yaml" in err and "abilities[Float].effect" in err and "at most one Ability with the effect levitate (Levitate has it)" in err, err
# ------------------------------------------------------------------------------------------------ constants, table row, report
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_build")
    outs = []
    for name in ("a", "b"):
        out = io.StringIO()
        assert build_project(PROJECT, root / name, game=True, out=out, err=io.StringIO()) == 0
        outs.append(out.getvalue())
    return root / "a" / "mage-game", root / "b" / "mage-game", outs[0]
def test_the_rom_is_the_same_in_two_builds(built):
    a, b, _ = built
    assert sha(a / "mage-game.nes") == sha(b / "mage-game.nes")
def test_the_constants_symbols_and_ram_are_in_the_game(built):
    out = built[0]
    header = (out / "generated" / "config_generated.h").read_text()
    assert "#define LEVITATE_ABILITY                 5" in header and "#define LEVITATE_FRAMES                  90" in header, header
    sym = symbols(out / "mage-game.lbl")
    assert {"_ph_lev_ok", "_ph_lev_t", "_ph_lev_used", "_phys_cfg_lev_frames", "ph_lev_hover"} <= set(sym)
    s = segment_sizes(out / "mage-game.map")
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
    d = tmp_path / "out" / "mage-game"
    assert "Levitate" not in out.getvalue().split("Limit_Report")[0] and "LEVITATE" not in (d / "generated" / "config_generated.h").read_text()
    assert not [k for k in symbols(d / "mage-game.lbl") if ("lev_" in k or "levitate" in k) and k != "gs_levitate"]      # gs_levitate is the sound event stub of game_sound.s (task 29.2), linked in every game ROM; the hover code is physics.s ph_lev_*
    plain = (d / "mage-game.nes").read_bytes()
    set_ability(project, levitate("{frames: 90}"))
    assert build_project(project, tmp_path / "out2", game=True, out=io.StringIO(), err=io.StringIO()) == 0
    assert (tmp_path / "out2" / "mage-game" / "mage-game.nes").read_bytes() != plain
def test_the_pinned_roms_that_share_physics_s_keep_their_bytes(tmp_path):
    """The slide demo (-D SLIDE) and the sprite demo it was copied from are pinned: the hover code is under -D LEVITATE only."""
    for game, prefix in (("slide_demo", SLIDE_DEMO_SHA256_PREFIX), ("sprite_demo", SPRITES_SHA256_PREFIX)):
        code = build_project(REPO_ROOT / "games" / game, tmp_path / game, out=io.StringIO(), err=io.StringIO(), sprites=True)
        assert code == 0
        assert sha(tmp_path / game / f"{game}-sprites" / f"{game}-sprites.nes").startswith(prefix), game
