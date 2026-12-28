"""The title first and the HUD in gameplay only, in every game ROM (`nesbuild build <project> --game`; engine/src/game.c, rload.c, crt0.s), run for every project of games/ that builds one: from power on the screen comes on under the title with the Playfield black, the first
Room is never shown, and the HUD_Band is hidden (its attribute row is palette 0, black there) on the title, the Ready_Screen and the load of the New Game; it is back (palette 3) in gameplay. The harness boots the
ROM, presses START on the title and plays 60 gameplay frames (test_harness/lua/game_screens.lua). From the end of the PPU's warm-up the backdrop is black and no note plays before the title. Long tests: none (about 15 seconds each)."""
from __future__ import annotations
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
GAMES = HARNESS_DIR.parent / "games"
pytestmark = pytest.mark.emulator
BEFORE, TITLE, STARTING, PLAY = 0, 1, 2, 3
# Every project of games/ that builds a game ROM (`--game`): the template (the start of every new game), the slice and the game ROM test projects. A new game ROM project belongs in this list.
GAME_PROJECTS = ["dust_and_iron", "template", "flow_sound", "game_areas", "game_env", "game_hooks", "gate_vworld", "popup_world", "unlit_world", "levitate_world", "mana_world", "spell_world", "study_world", "fireball_world", "freeze_world", "splash_world", "weak_world", "mage_budget", "mage"]     # splash_world, weak_world: spell 3 parts B and C of task 29.2; freeze_world: task 29.2 part B; fireball_world: task 29.2; mage: task 29.1; mage_budget: task 28.10 part B1; study_world: task 28.9; spell_world: task 28.7; mana_world: task 28.6; levitate_world: task 28.8; gate_vworld: task 15 part B1; unlit_world: task 28.4 part B; popup_world: task 15A.1 (it builds a game ROM too; added in part B6)
@pytest.fixture(scope="module", params=GAME_PROJECTS)
def records(request, tmp_path_factory):
    name = request.param
    root = tmp_path_factory.mktemp(name)
    assert build_project(GAMES / name, root / "build", game=True) == 0
    out = root / "build" / f"{name}-game"
    script = (HARNESS_DIR / "lua" / "game_screens.lua").read_text()
    result = run_rom(out / f"{name}-game.nes", load_symbols(out / f"{name}-game.lbl"), script, save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    recs = [tuple(int(v) for v in r.split(":")) for r in result.info["rec"].split(",")]
    return recs, result.info
def test_the_screen_comes_on_black_under_the_title_and_the_first_room_is_never_shown(records):
    records, _ = records
    shown = [r for r in records if r[3] == 1 and r[0] in (TITLE, STARTING)]
    assert shown and records[0][3] == 0, records[:12]                            # rendering is off at power on
    title = [r for r in records if r[0] == TITLE]
    assert title and all(r[2] == 1 for r in title), title[:12]                   # every frame on the screen before START: the Playfield palettes are black
def test_the_hud_band_is_hidden_on_the_title_and_the_ready_screen(records):
    records, _ = records
    off = [r for r in records if r[0] in (TITLE, STARTING) and r[3] == 1 and r[2] == 1]
    assert off and all(r[1] == 0 for r in off), [r for r in off if r[1] != 0][:8]     # while the Playfield is black, the band is palette 0 (black)
def test_the_hud_band_is_back_in_gameplay(records):
    records, _ = records
    play = [r for r in records if r[0] == PLAY]
    assert len(play) >= 60 and all(r[1] == 1 for r in play), play[:8]           # palette 3 in every gameplay frame
def test_the_screen_is_black_and_silent_from_power_on_to_the_title(records):
    _, info = records
    assert info["boot"] == "", info["boot"]                                       # from frame 3 (the PPU's warm-up is over) the backdrop is black: the first Room's colours never reach the PPU (rload.c, crt0.s)
    assert int(info["loud"]) > int(info["on"]) > 0, (info["loud"], info["on"])     # no note before the title is on the screen: the first Area's song that audio_init starts is stopped before its first note
def test_every_project_that_builds_a_game_rom_is_checked(tmp_path):
    """Every project of games/ that builds a game ROM is in GAME_PROJECTS, so that a new game is checked too (the others stop at the pipeline or the compile: no Items, no sound events and so on)."""
    built = sorted(p.name for p in GAMES.iterdir() if (p / "config").is_dir() and build_project(p, tmp_path / p.name, game=True) == 0)
    assert built == sorted(GAME_PROJECTS), built
