"""Task 29.2 part C (R60 criterion 4, design 5.26): a frozen Enemy is a solid box for the Player's collision, as a solid Metatile is (games/freeze_world --game; lua/freeze_platform.lua).
The Lua file makes the box by writing the pool entry of the `fireball` (EF_FROZEN, a timer, a position; its hitbox is the enemy_table row: 4 x 4 at the offset 2, 2) and places the Player by writing ph_x, ph_y
and ph_flags, then drives the pad. A record is "state:vx:vy:x:y:standing:coyote" per frame (vx, vy in 1/256 pixel a frame). The Player's hitbox is hbx 3, hby 2, hbw 10, hbh 22 (the feet are at y + 24,
the top row of the hitbox at y + 2). The floor is at y 176 (feet of a Player standing there: y 152), the brick ledge has its top at y 128 (feet there: y 104) and begins at x 176.
The twin ROM is the same project with the freeze entries and `freezes` taken out: no -D FREEZE, so no frozen-box code; its Player track must be the one of the freezing ROM when nothing is frozen.
Long tests: none (about 100 seconds: two builds, two runs of about 2,500 and 300 frames)."""
from __future__ import annotations
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "freeze_world"
pytestmark = pytest.mark.emulator
HBX, HBY, HBW, HBH = 3, 2, 10, 22
BOX_W, BOX_H = 4, 4
FLOOR_Y = 152                                                                     # y of a Player standing on the floor
def run_project(project: Path, root: Path, name: str) -> dict:
    assert build_project(project, root / name, game=True) == 0
    built = root / name / "freeze_world-game"
    script = (HARNESS_DIR / "lua" / "freeze_platform.lua").read_text()
    result = run_rom(built / "freeze_world-game.nes", load_symbols(built / "freeze_world-game.lbl"), script, save_ram=bytes(8192), timeout_s=280, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result.info
@pytest.fixture(scope="module")
def info(tmp_path_factory):
    root = tmp_path_factory.mktemp("freeze_platform")
    return run_project(PROJECT, root, "build")
@pytest.fixture(scope="module")
def twin(tmp_path_factory):
    root = tmp_path_factory.mktemp("freeze_platform_twin")
    project = root / "freeze_world"
    shutil.copytree(PROJECT, project)
    enemies = project / "config" / "enemies.yaml"
    enemies.write_text("".join(line for line in enemies.read_text().splitlines(keepends=True) if "freeze:" not in line))
    weapons = project / "config" / "weapons.yaml"
    weapons.write_text(weapons.read_text().replace(", freezes: true", ""))
    return run_project(project, root, "build")
def rec(info, key):
    return [tuple(int(v) for v in r.split(":")) for r in info[key].split()]      # (state, vx, vy, x, y, standing, coyote [, flag])
def cycles(info, key):
    n, mean, low, high, total = (int(v) for v in info[key].split())
    return {"n": n, "mean": mean, "min": low, "max": high, "sum": total}
def test_the_geometry_is_the_one_of_the_fixture(info):
    assert info["entries"] == "0 1 2" and info["row"] == "4 4 2 2" and info["hb"] == "3 2 10 22", info
def test_the_player_lands_on_a_frozen_fireball_and_stands_on_it(info):
    r = rec(info, "A_rec")
    left, top = (int(v) for v in info["A_box"].split())
    land = next(i for i, s in enumerate(r) if s[0] == 0)
    assert land > 5 and all(s[0] == 1 and s[5] == 0 for s in r[:land]), r[:land + 1]                 # he fell first: airborne, not standing
    assert all(s[2] > 0 for s in r[:land]), r[:land]                                                    # moving down
    standing = r[land:]
    assert len(standing) >= 200, len(standing)                                                         # for many frames
    assert all(s[0] == 0 and s[2] == 0 and s[5] == 1 for s in standing), standing[:3]                  # GROUNDED, vy 0, the standing flag
    assert {s[4] + HBY + HBH for s in standing} == {top}, {s[4] for s in standing}                       # the feet are on the top of the box
    assert top == 102 and left == 52
def test_the_player_jumps_from_a_frozen_fireball_as_from_the_floor(info):
    b, floor = rec(info, "B_rec"), rec(info, "B_floor_rec")
    assert b[0][2] < 0 and b[0][0] == 1 and b[0][5] == 0, b[0]                                         # the jump starts on the first step
    assert min(s[4] for s in b) - 78 == min(s[4] for s in floor) - FLOOR_Y < 0, (min(s[4] for s in b), min(s[4] for s in floor))   # the same rise
    assert [s[2] for s in b[:20]] == [s[2] for s in floor[:20]]                                         # the same velocities
    assert b[-1][0] == 0 and b[-1][4] == 78 and b[-1][5] == 1 and b[-1][3] == b[0][3], b[-1]            # he lands on the box again, in the same column
def test_the_sides_of_a_frozen_fireball_stop_the_player(info):
    left, top = (int(v) for v in info["C_box"].split())
    last_col = HBX + HBW - 1
    r = rec(info, "C_left_rec")                                                                       # walking right into the left side
    assert max(s[3] + last_col for s in r) == left - 1, max(s[3] for s in r)                           # the last column stops on the pixel before the box, never inside it
    assert r[-1][3] + last_col == left - 1 and r[-1][1] == 0 and r[-1][0] == 0 and r[-1][5] == 1, r[-1]  # velocity 0, still grounded
    r = rec(info, "C_right_rec")                                                                      # walking left into the right side
    assert min(s[3] + HBX for s in r) == left + BOX_W, min(s[3] for s in r)                            # the first column stops on the pixel after the box
    assert r[-1][3] + HBX == left + BOX_W and r[-1][1] == 0 and r[-1][0] == 0, r[-1]
def test_the_player_bumps_his_head_under_a_frozen_fireball(info):
    left, top, bottom = (int(v) for v in info["D_box"].split())
    r = rec(info, "D_rec")
    bump = next(i for i, s in enumerate(r) if i > 0 and s[2] >= 0 and r[i - 1][2] < 0)                  # the first step that does not move up after moving up
    assert r[bump][2] == 0 and r[bump][4] + HBY == bottom + 1, r[bump - 1:bump + 2]                   # vy zeroed, the top of the hitbox flush under the box (as under a Metatile, R17.10)
    assert min(s[4] for s in r) + HBY == bottom + 1                                                    # it never gets higher
    assert r[bump + 1][2] > 0 and r[bump + 1][4] >= r[bump][4], r[bump:bump + 2]                       # then he falls
    assert r[-1][0] == 0 and r[-1][4] == FLOOR_Y, r[-1]
def test_walking_off_the_edge_starts_a_fall_as_from_a_metatile_edge(info):
    box, ledge = rec(info, "E_rec"), rec(info, "E_ledge_rec")
    lost_b = next(i for i, s in enumerate(box) if s[5] == 0)
    lost_l = next(i for i, s in enumerate(ledge) if s[5] == 0)
    assert (box[lost_b][0], box[lost_b][2], box[lost_b][6]) == (ledge[lost_l][0], ledge[lost_l][2], ledge[lost_l][6]) == (1, 64, 4), (box[lost_b], ledge[lost_l])   # airborne, gravity, Coyote_Time loaded
    assert all(s[4] == 78 for s in box[:lost_b + 1])                                                    # he walked along the top of the box
    press = dict(kv.split("=") for kv in info["E_press"].split())
    for k in (1, 3, 6):
        assert press[f"box{k}"] == press[f"ledge{k}"], press                                           # a press K frames after leaving jumps on the same K as on a Metatile edge
    assert press["box1"] == "1" and press["box3"] == "1" and press["box6"] == "0", press              # (Coyote_Time default 4 frames)
def test_the_player_falls_when_the_freeze_ends_under_him(info):
    r = rec(info, "F_rec")
    thaw = next(i for i, s in enumerate(r) if s[7] == 0)
    assert thaw == 30 and all(s[7] == 1 for s in r[:thaw]), thaw                                        # the time was 30 frames
    assert all(s[0] == 0 and s[4] == 78 and s[5] == 1 for s in r[:thaw]), r[:3]                         # standing on it until the thaw
    fall = next(i for i, s in enumerate(r) if s[0] == 1)
    assert fall <= thaw + 1 and r[fall][6] == 4 and r[fall][2] > 0, (thaw, fall, r[fall])               # support lost within a step of the thaw, Coyote_Time loaded as for a Metatile edge
    assert r[-1][0] == 0 and r[-1][4] == FLOOR_Y, r[-1]                                                  # he lands on the floor
def test_a_ledge_is_reachable_only_from_the_frozen_fireball(info):
    floor, box = rec(info, "G_floor_rec"), rec(info, "G_box_rec")
    assert info["G_box"] == "160 150"
    assert all(s[4] + HBY + HBH > 128 for s in floor), min(s[4] for s in floor)                           # from the floor the feet never get above the ledge top (128)
    assert floor[-1][4] == FLOOR_Y and floor[-1][0] == 0, floor[-1]                                       # he ends on the floor
    assert box[-1][0] == 0 and box[-1][4] == 128 - HBY - HBH and box[-1][3] > 176 - HBX, box[-1]          # from the box he stands on the ledge
def test_a_player_overlapping_a_frozen_box_is_not_pushed_and_falls_through_it(info):
    r = rec(info, "H_rec")
    assert {s[3] for s in r} == {50}, {s[3] for s in r}                                                  # no push on x
    ys = [s[4] for s in r]
    assert ys == sorted(ys) and r[0][2] > 0 and r[-1][0] == 0 and ys[-1] == FLOOR_Y, ys                  # no push on y: he falls on, no support from the box, to the floor
def test_with_no_frozen_enemy_the_track_is_the_one_of_the_rom_without_freezing(info, twin):
    assert twin.get("twin") == "1" and "T_two" not in twin
    track = info["T_none_track"].split()
    assert len(track) == 256 and track == twin["T_none_track"].split(), "the Player's track differs from the ROM without -D FREEZE"
    assert info["T_two_track"] == info["T_none_track"], "two frozen Enemies far from the Player changed his track"
    a, b = cycles(info, "T_none"), cycles(twin, "T_none")
    assert a["n"] == b["n"] == 256
    overhead = a["mean"] - b["mean"]
    print(f"physics_step cycles (NMIs taken out): without -D FREEZE mean {b['mean']} max {b['max']}; -D FREEZE with no frozen Enemy mean {a['mean']} max {a['max']} (+{overhead} a step)")
    assert 0 <= overhead <= 120, (a, b)
def test_the_cycles_of_physics_step_with_two_frozen_enemies_are_measured(info):
    none, two, stand, side = (cycles(info, k) for k in ("T_none", "T_two", "T_stand", "T_side"))
    print(f"physics_step mean/max: no frozen {none['mean']}/{none['max']}; two frozen, Player far {two['mean']}/{two['max']}; standing on one {stand['mean']}/{stand['max']}; walking into one {side['mean']}/{side['max']}")
    assert two["max"] < 6000 and stand["max"] < 6000 and side["max"] < 6000, (two, stand, side)
