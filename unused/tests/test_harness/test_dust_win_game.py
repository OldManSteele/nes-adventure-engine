"""The end of games/dust_and_iron in the game ROM (`nesbuild build games/dust_and_iron --game`): game.yaml `win: {boss: bandit_chief}`. A project copy starts the Player in the Boss Room; the Lua
(test_harness/lua/dust_win.lua) cuts the Chief's Health to 2 when he is active and kills him with the pocketknife (the real hit and defeat path). The win condition holds the picture WIN_DELAY_FRAMES (90),
fades to black and shows the ending screen: text.yaml `win` in tile row 17 and `win_line` in row 19, the Playfield and the HUD_Band black, the audio.yaml win_jingle (the title song) playing. START is ignored
for WIN_MIN_FRAMES (120) and then shows the title. CONTINUE of the record that the defeat wrote does not end the game again. Long tests: none (about 20 seconds)."""
from __future__ import annotations
import shutil
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "dust_and_iron"
pytestmark = pytest.mark.emulator
BOSS_ROOM, WIN_DELAY_FRAMES, FM_WIN, FM_TITLE = 11, 90, 6, 3
TEXT = yaml.safe_load((PROJECT / "config" / "text.yaml").read_text())
TRACKS = [t["name"] for t in yaml.safe_load((PROJECT / "config" / "audio.yaml").read_text())["tracks"]]
def tiles(text: str) -> str:
    """Row of 32 font Tiles (ASCII code minus 32), the text centred, as the PPU holds it (hex)."""
    row = bytearray(32)
    c = (32 - len(text)) // 2
    for i, ch in enumerate(text):
        row[c + i] = 0 if ch == " " else ord(ch) - 32
    return row.hex()
@pytest.fixture(scope="module")
def ending(tmp_path_factory):
    root = tmp_path_factory.mktemp("dust_win")
    dst = root / "dust_and_iron"
    shutil.copytree(PROJECT, dst)
    (dst / "config" / "starting_state.yaml").write_text("room: boss\nentry_x: 24\nentry_y: 144\nmax_health: 20\nmain_weapon: pocketknife\n")
    assert build_project(dst, root / "build", game=True) == 0
    out = root / "build" / "dust_and_iron-game"
    result = run_rom(out / "dust_and_iron-game.nes", load_symbols(out / "dust_and_iron-game.lbl"), (HARNESS_DIR / "lua" / "dust_win.lua").read_text(), save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result.info
def test_defeating_the_chief_holds_the_picture_then_fades_to_the_ending_screen(ending):
    assert WIN_DELAY_FRAMES - 1 <= int(ending["won_frames"]) <= WIN_DELAY_FRAMES + 1, ending["won_frames"]
def test_the_ending_screen_shows_the_win_texts_on_black_with_no_hud(ending):
    assert ending["row17"] == tiles(TEXT["win"]) and ending["row19"] == tiles(TEXT["win_line"]), (ending["row17"], ending["row19"])
    assert ending["backdrop"] == "15" and ending["band"] == "0", (ending["backdrop"], ending["band"])      # the Playfield black, the HUD_Band attribute row on the black palette 0
def test_the_ending_screen_plays_the_win_jingle(ending):
    assert str(TRACKS.index("title")) in ending["songs"].split(","), ending["songs"]          # audio.yaml win_jingle: title
def test_start_is_ignored_at_first_and_then_shows_the_title(ending):
    assert ending["mode_after_early"] == str(FM_WIN), ending["mode_after_early"]
    assert ending["title_after"] == "1", ending
def test_continuing_a_won_game_does_not_end_it_again(ending):
    assert ending["cont_room"] == str(BOSS_ROOM) and ending["cont_phase"] == "0", (ending["cont_room"], ending["cont_phase"])
