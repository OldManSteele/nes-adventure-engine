"""Task 28.8: the levitate Ability in the Build_Tool (build_tool/nesbuild/levitate.py; R57.1, R57.6; design 5.23; D6 to D8 of docs/spec-proposals/mage-game-engine-features.md).
Covers the Schema of the `levitate` effect at its boundaries (`frames` 1 to 255, optional with the default 120 since task 31.2, no other key), the Config_Error of two levitate Abilities, the generated constants, the Ability table row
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
        st.write_text(old.replace(", Levitate]", "]").replace(", Levitate,", ","))       # the Starting_State list names Levitate before Slide since 2026-12
def levitate(params, name="Levitate", id=5):
    return f"  - {{name: {name}, id: {id}, effect: levitate, params: {params}, message: msg.levitate}}\n"
# ------------------------------------------------------------------------------------------------ the Schema (R57.1)
@pytest.mark.parametrize("params, ok", [
    ("{frames: 1}", True), ("{frames: 255}", True), ("{frames: 90}", True),
    ("{frames: 0}", False), ("{frames: 256}", False), ("{frames: -1}", False), ("{frames: 1.5}", False), ("{}", True),      # task 31.2: `frames` is optional (default 120)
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
    assert "#define LEVITATE_ABILITY                 5" in header and "#define LEVITATE_FRAMES                  120" in header, header
    sym = symbols(out / "mage-game.lbl")
    assert {"_ph_lev_ok", "_ph_lev_charge", "_ph_lev_full", "_phys_cfg_lev_frames", "ph_lev_hover"} <= set(sym)
    s = segment_sizes(out / "mage-game.map")
    assert s["DATA"] + s["BSS"] + s["TESTBSS"] <= RAM_LIMIT
def test_the_physics_report_gives_the_hover_duration(built):
    assert "  Levitate of Levitate: hovers for up to 120 frames (2.00 seconds) after the extra jumps, the vertical speed held at 0" in built[2]
def test_the_limit_report_has_the_levitate_rows(built):
    assert "Levitate (physics.s)" in built[2]
    assert "Levitate bar (hud_a.s)" in built[2]            # task 31.5: the Mage has a levitate_bar
def test_the_ability_table_row_of_a_levitate_ability_has_effect_4():
    models = {"abilities.yaml": {"abilities": [{"name": "Levitate", "id": 5, "effect": "levitate", "params": {"frames": 90}, "message": "msg.levitate"}]},
              "text.yaml": {"strings": {"msg.levitate": "LEVITATE"}}}
    assert decode_ability_table(emit_ability_table(models)) == [(5, 4, 0)]
# ------------------------------------------------------------------------------------------------ no Ability: no hover code, the same bytes (R57.6)
def test_a_project_without_the_ability_builds_no_hover_code(project, tmp_path):
    set_ability(project, "")
    hud = project / "config" / "hud.yaml"                  # task 31.5: a levitate_bar needs the Ability (a Config_Error otherwise)
    hud.write_text("".join(l for l in hud.read_text().splitlines(True) if not l.strip().startswith("levitate_bar:")))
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

# ------------------------------------------------------------------------------------------------ task 31.2: `frames` is optional, default 120 (2 seconds)
def built_game(project, root):
    out = io.StringIO()
    assert build_project(project, root, game=True, out=out, err=io.StringIO()) == 0
    d = root / "mage-game"
    return d, out.getvalue()
def test_frames_default_to_120_in_the_constant_and_the_report(project, tmp_path):
    set_ability(project, levitate("{}"))
    d, text = built_game(project, tmp_path / "out")
    assert re.search(r"#define LEVITATE_FRAMES\s+120\b", (d / "generated" / "config_generated.h").read_text())
    assert "  Levitate of Levitate: hovers for up to 120 frames (2.00 seconds) after the extra jumps, the vertical speed held at 0" in text
def test_an_omitted_frames_builds_the_same_rom_as_frames_120(project, tmp_path):
    set_ability(project, levitate("{}"))
    a, _ = built_game(project, tmp_path / "a")
    set_ability(project, levitate("{frames: 120}"))
    b, _ = built_game(project, tmp_path / "b")
    assert sha(a / "mage-game.nes") == sha(b / "mage-game.nes")
def test_an_explicit_frames_still_sets_the_constant_and_the_report(project, tmp_path):
    set_ability(project, levitate("{frames: 255}"))
    d, text = built_game(project, tmp_path / "out")
    assert re.search(r"#define LEVITATE_FRAMES\s+255\b", (d / "generated" / "config_generated.h").read_text())
    assert "hovers for up to 255 frames (4.25 seconds)" in text
def test_a_game_without_the_new_keys_builds_the_pinned_bytes_and_no_fill_flags(tmp_path):
    """games/mage_budget has neither `partial_fill` nor `levitate_bar` (since task 31.5 the Mage has both): its ROM keeps the pin of test_mage_budget_build (-D HUD_FILL and -D LEVITATE_BAR are off)."""
    from test_mage_budget_build import MAGE_BUDGET_SHA256_PREFIX
    from nesbuild.build import BuildContext, hud_fill_in_use, levitate_bar_in_use, stage_load
    budget = REPO_ROOT / "games" / "mage_budget"
    ctx = BuildContext(project=budget, out_dir=tmp_path / "ctx", game=True)
    stage_load(ctx)
    assert not hud_fill_in_use(ctx) and not levitate_bar_in_use(ctx)
    out = io.StringIO()
    assert build_project(budget, tmp_path / "out", game=True, out=out, err=io.StringIO()) == 0
    assert sha(next((tmp_path / "out").rglob("*-game.nes"))).startswith(MAGE_BUDGET_SHA256_PREFIX)
    assert "Levitate bar (hud_a.s)" not in out.getvalue()
def test_a_partial_fill_project_switches_the_fill_flags_and_loads_bank_11(project, tmp_path):
    from nesbuild.build import BuildContext, hud_fill_in_use, levitate_bar_in_use, stage_load
    from nesbuild import rom as romlib
    hud = project / "config" / "hud.yaml"
    text = hud.read_text()
    assert "partial_fill: true" in text and "levitate_bar:" in text          # task 31.5: the Mage has the three fine bars
    hud.write_text("".join(l for l in text.splitlines(True) if not l.strip().startswith("levitate_bar:")))       # partial_fill alone: the fill code, no Levitate bar
    ctx = BuildContext(project=project, out_dir=tmp_path / "ctx", game=True)
    stage_load(ctx)
    assert hud_fill_in_use(ctx) and not levitate_bar_in_use(ctx)
    assert romlib.game_code_banks(False, True) == (8, 9, 11) and romlib.game_code_banks() == (8, 9)
