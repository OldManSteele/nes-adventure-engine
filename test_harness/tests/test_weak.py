"""Task 29 part C3 (R63): weak walls in games/weak_world (`nesbuild build games/weak_world --game`, -D WEAK; lua/weak.lua).
The wall is the Metatile `cracked` (1 x 2 Metatiles at column 10, rows 9 and 10 of `pit`, `weak: {broken_to: wall, by: launcher}`); the Main_Weapons are launcher (row 0), spark (row 1, detonates, not named in
`by`) and pebble (row 2, no detonation). The bit of the wall is bit 0 of byte 2 of the Ability_Mask (Ability id 16). One run of the fixture ROM plays the story: the other Weapons do nothing; the launcher sets the bit, the
Nametable shows `broken_to` and the Player walks through; a death, a Doorway to `yard` and back (its Checkpoint writes the Save_Record, which holds the bit), a power cycle with CONTINUE, keep it open and drawn open;
NEW GAME closes it. Two more ROMs (copies of the fixture whose `boom` is the fireball's arc, speed 60 lift 35 gravity 2, and a straight projectile of speed 127) shoot the launcher at the wall from 30 to 100 pixels
(the wall impact must reach the wall: the box of the detonation is centered on the projectile, 16 pixels of radius).
Long tests: none (about 1 minute: three builds, three runs of about 1,000 to 5,000 frames)."""
from __future__ import annotations
import re
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "weak_world"
CRACKED, WALL, SKY = 8, 5, 0                            # Metatile_Table indexes
pytestmark = pytest.mark.emulator
def run(project, root, mode):
    assert build_project(project, root / "build", game=True) == 0
    built = root / "build" / "weak_world-game"
    script = f"MODE='{mode}'\nSLOT_SIZE=28\n" + (HARNESS_DIR / "lua" / "weak.lua").read_text()
    result = run_rom(built / "weak_world-game.nes", load_symbols(built / "weak_world-game.lbl"), script, save_ram=bytes(8192), timeout_s=280, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result.info, built
def tiles(built, m):
    mt = (built / "data" / "metatile_table.bin").read_bytes()
    return ".".join(str(mt[k * 256 + m]) for k in range(4))
@pytest.fixture(scope="module")
def story(tmp_path_factory):
    return run(PROJECT, tmp_path_factory.mktemp("weak"), "story")
@pytest.fixture(scope="module")
def info(story):
    return story[0]
def pic(built, m):
    return f"{tiles(built, m)}|{tiles(built, m)}"
def test_the_wall_starts_closed_and_blocks_the_player(info, story):
    assert info["room0"] == "0" and info["mask0"] == "000000", info
    assert info["pic_closed"] == pic(story[1], CRACKED), info          # the twin of `cracked` has the same Tiles
    assert 140 <= int(info["blocked_x"]) <= 152, info                  # the Player's x stops against x 160
def test_a_weapon_without_detonation_and_a_weapon_not_named_in_by_leave_the_wall_alone(info, story):
    assert info["pebble_bit"] == "0" and info["spark_bit"] == "0" and info["spark_blocked_x"] == info["blocked_x"], info
    assert info["pebble_pic"] == info["spark_pic"] == info["pic_closed"], info
    assert int(info["pebble_frames"]) > 20 and int(info["spark_frames"]) > 20, info        # both flew to the wall (the Player faced it)
def test_the_named_weapon_sets_the_bit_draws_broken_to_and_opens_the_way(info, story):
    assert info["launch_bit"] == "1" and info["launch_mask"] == "000001", info             # the bits of the real Abilities are untouched
    assert info["launch_pic"] == pic(story[1], WALL) != pic(story[1], SKY), info
    assert info["queue_rest"] == "0", info                                                 # the redraw went through the PPU queue and it is empty at rest
    assert int(info["through_x"]) >= 200, info
def test_a_death_keeps_the_wall_open(info, story):
    assert info["death_room"] == "0" and info["death_x"] == "24", info                     # respawned at the Starting_State
    assert info["death_mask"] == "000001" and info["death_pic"] == pic(story[1], WALL), info
    assert int(info["death_through_x"]) >= 200, info
def test_a_room_change_and_back_keeps_the_wall_open_and_drawn_open(info, story):
    assert info["yard_room"] == "1" and info["yard_mask"] == "000001", info
    assert info["back_room"] == "0" and info["back_mask"] == "000001" and info["back_pic"] == pic(story[1], WALL), info
    assert info["back_queue"] == "0" and int(info["back_through_x"]) >= 200, info
def test_the_checkpoint_record_holds_the_bit_and_continue_restores_it(info, story):
    assert info["slot_changed"] == "1" and info["rs_room"] == "1", info
    h = (story[1] / "generated" / "save_record.h").read_text()
    off = int(re.search(r"SAVE_OFF_ABILITIES\s+(\d+)", h).group(1))
    size = int(re.search(r"SAVE_SIZE_ABILITIES\s+(\d+)", h).group(1))
    rec_size = int(re.search(r"SAVE_RECORD_SIZE\s+(\d+)", h).group(1))
    slot = bytes.fromhex(info["slot"])
    records = [slot[i * rec_size:(i + 1) * rec_size] for i in range(2)]
    assert size == 3 and any(r[off + 2] & 1 for r in records), (info["slot"], off)       # the written record has bit 16
    assert info["cont_rec"] == "1" and info["cont_room"] == "1" and info["cont_mask"] == "000001", info
    assert info["cont_back_room"] == "0" and info["cont_pic"] == pic(story[1], WALL) and int(info["cont_through_x"]) >= 200, info
def test_new_game_closes_the_wall_again(info, story):
    assert info["new_room"] == "0" and info["new_mask"] == "000000", info
    assert info["new_pic"] == pic(story[1], CRACKED) and 140 <= int(info["new_blocked_x"]) <= 152, info
VARIANTS = {"arc": "  - {name: boom, motion: arc, speed: 60, lift: 35, gravity: 2, lifetime: 120, sprite: spark, detonation: {fuse: 120, radius: 1}}\n",
            "fast": "  - {name: boom, motion: straight, speed: 127, sprite: spark, detonation: {radius: 1}}\n"}
@pytest.fixture(scope="module", params=sorted(VARIANTS))
def impact(request, tmp_path_factory):
    root = tmp_path_factory.mktemp("weak_" + request.param)
    proj = root / "weak_world"
    shutil.copytree(PROJECT, proj)
    path = proj / "config" / "projectiles.yaml"
    lines = path.read_text().splitlines(True)
    assert lines[1].lstrip().startswith("- {name: boom")
    lines[1] = VARIANTS[request.param]
    path.write_text("".join(lines))
    return request.param, run(proj, root, "impact")[0]
def test_a_wall_impact_from_the_fireballs_arc_and_from_the_fastest_straight_shot_reaches_the_wall(impact):
    name, info = impact
    distances = sorted(k for k in info if re.fullmatch(r"d\d+_bit", k))
    assert len(distances) == 10, info
    for k in distances:
        assert info[k] == "1", (name, k, info)                                             # from 100 to 93 pixels (every step phase) and from 60 and 30
    assert all(int(info[k]) > 0 for k in info if re.fullmatch(r"d\d+_frames", k)), info
