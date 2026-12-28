"""The Bandit Chief of games/dust_and_iron moves and shoots in the game ROM (`nesbuild build games/dust_and_iron --game`). A project copy starts the Player in the Boss Room (starting_state.yaml, as
test_dust_save_game.py); test_harness/lua/dust_boss.lua records 600 active frames of the Boss with the Player standing still. The game ROM keeps boss_x, boss_y at the top left corner of the Boss's hitbox
(the Tiled placement is the Sprite origin; bosses.py boss_box_offsets), so the walk's support test finds the floor under the box: before, the 2 pixel gap between the box and the floor made the Chief turn
on every frame and stand still. Long tests: none (about 15 seconds)."""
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
FLOOR = 176
@pytest.fixture(scope="module")
def fight(tmp_path_factory):
    root = tmp_path_factory.mktemp("dust_boss")
    dst = root / "dust_and_iron"
    shutil.copytree(PROJECT, dst)
    (dst / "config" / "starting_state.yaml").write_text("room: boss\nentry_x: 24\nentry_y: 144\nmax_health: 20\nmain_weapon: pocketknife\n")
    assert build_project(dst, root / "build", game=True) == 0
    out = root / "build" / "dust_and_iron-game"
    result = run_rom(out / "dust_and_iron-game.nes", load_symbols(out / "dust_and_iron-game.lbl"), (HARNESS_DIR / "lua" / "dust_boss.lua").read_text(), save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result.info
def test_the_chief_stands_on_the_floor(fight):
    assert int(fight["bottom"]) == FLOOR, fight["bottom"]                         # the bottom of the hitbox is the floor top
def test_the_chief_walks_the_arena_and_turns_at_the_walls(fight):
    xs = [int(v) for v in fight["xs"].split(",")]
    assert max(xs) - min(xs) >= 150, xs                                            # 1 pixel a frame across the 14 open columns of the arena (224 pixels less the box)
    assert 1 <= int(fight["turns"]) <= 6, fight["turns"]                           # a turn at each wall, not one on every frame
def test_the_chief_shoots(fight):
    assert int(fight["shots"]) >= 5, fight["shots"]                                # the Shooter block of the phase: a bullet every 60 frames while the Player is in range
def test_the_boss_song_plays_in_the_boss_room(fight):
    tracks = [t["name"] for t in yaml.safe_load((PROJECT / "config" / "audio.yaml").read_text())["tracks"]]
    songs = [int(v) for v in fight["songs"].split(",") if v]
    assert songs and songs[-1] == tracks.index("boss"), songs                     # bosses.yaml music: boss, started at the fade-in of the Boss Room (R46.3), not the Area song
