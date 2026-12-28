"""Task 29.2 part B (R60 criteria 1, 2, 3, 5, 6, 7 and 8, design 5.26): freezing in games/freeze_world (`nesbuild build games/freeze_world --game`; lua/freeze.lua).
`frost_gun` (ranged, `freezes: true`) freezes the `fireball` (freeze: seconds 2, frozen_palette 2) and `fireball_slow` (freeze: {}: 10 seconds, own palette) while they fly, and does its damage to the `patrol`
(no freeze entry); the `pistol` (no `freezes`) does not freeze. The record of an Enemy is "flag:y:timer:Health:palette2" per frame (flag = EF_FROZEN of enemy_flags, timer = enemy_frz_lo/hi, palette2 = the
number of OAM entries 6 to 63 that are drawn with the sprite palette 2). The freeze frame F is the frame on which the flag first shows (the hit is in combat_frame, after enemy_frame): the Enemy is not
updated on the N frames F + 1 to F + N, and it is drawn frozen on F to F + N (N + 1 samples).
Long tests: none (about 40 seconds: one build, one run of about 1,750 frames)."""
from __future__ import annotations
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project

HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "freeze_world"
pytestmark = pytest.mark.emulator
N, N_SLOW, PLACE_Y, FROZEN_PALETTE = 120, 600, 230, 2
@pytest.fixture(scope="module")
def info(tmp_path_factory):
    root = tmp_path_factory.mktemp("freeze")
    assert build_project(PROJECT, root / "build", game=True) == 0
    built = root / "build" / "freeze_world-game"
    script = (HARNESS_DIR / "lua" / "freeze.lua").read_text()
    result = run_rom(built / "freeze_world-game.nes", load_symbols(built / "freeze_world-game.lbl"), script, save_ram=bytes(8192), timeout_s=250, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result.info
def rec(info, key):
    return [tuple(int(v) for v in r.split(":")) for r in info[key].split()]      # (flag, y, timer, health, palette2)
def test_the_three_enemies_are_in_the_pool_and_a_freezing_hit_deals_no_damage(info):
    assert info["entries"] == "0 1 2" and info["main_weapon"] == "0", info
    assert info["s1_frozen"] == "1" and info["s1_bullet_gone"] == "1", info              # the projectile is destroyed
    assert info["s1_health"] == "1" and int(info["s1_state"]) >> 5 == 2, info            # no damage; still active (the Lifecycle_State is not changed by freezing)
    assert int(info["freezable_flags_at_start"].split()[0]) & 0x80 == 0
def test_a_frozen_fireball_stays_in_place_for_exactly_seconds_times_60_frames(info):
    r = rec(info, "s1_rec")
    assert [s[2] for s in r[:2]] == [N, N - 1]                                            # the time is seconds x 60 at the freeze frame, counted down once a frame
    flagged = [i for i, s in enumerate(r) if s[0] == 1]
    assert flagged == list(range(N + 1)), (flagged[:3], flagged[-3:])                      # frozen on the freeze frame and the N frames after it
    held = {s[1] for s in r[2:N + 1]}
    assert held == {160}, held                                                            # the test put it onto the Player on sample 2: it does not move for N frames (no gravity, no movement)
    assert r[N + 1][0] == 0 and r[N + 1][1] != 160, r[N:N + 3]                           # the first frame after the time it moves again
def test_a_frozen_fireball_does_no_contact_damage_and_a_thawed_one_does(info):
    r = rec(info, "s1_rec")
    assert {s[3] for s in r[:N + 1]} == {50}, [s[3] for s in r[:N + 1]]                  # 118 frames on top of the Player
    assert r[N + 1][3] == 48, r[N:N + 3]                                                  # contact_damage 2 as soon as it is active again
def test_the_frozen_palette_is_drawn_while_frozen_only(info):
    r = rec(info, "s1_rec")
    assert all(s[4] >= 1 for s in r[:N + 1]), [s[4] for s in r[:N + 1]]
    assert all(s[4] == 0 for s in r[N + 1:]), [s[4] for s in r[N + 1:]]
def test_the_fireball_resumes_its_fall_and_completes_its_cycle(info):
    r = rec(info, "s1_rec")
    fall = [s[1] for s in r[N + 1:] if s[1] < PLACE_Y]
    assert fall == sorted(fall) and len(fall) > 5, fall                                   # it falls on (Behavior_State unchanged: flying, not restarted from the placement)
    assert info["s1_landed_y"] == str(PLACE_Y) and info["s1_hidden"] == "64" and info["s1_phase"] == "0", info
    assert 0 < int(info["s1_wait"]) <= 2 * 60, info                                       # the wait has started
    assert info["s1_restart_phase"] == "1", info                                          # and after the wait it flies again
def test_a_second_hit_restarts_the_time(info):
    r = rec(info, "s2_rec")
    assert info["s2_frozen"] == "1"
    restart = next(i for i in range(1, len(r)) if r[i][2] > r[i - 1][2])
    assert 60 <= restart <= 80 and r[restart][2] == N, (restart, r[restart - 1:restart + 1])
    flagged = [i for i, s in enumerate(r) if s[0] == 1]
    assert flagged == list(range(restart + N + 1)), (flagged[-3:], restart)             # frozen to N frames after the second hit
    assert {s[1] for s in r[:restart + N + 1]} == {163}                                   # it never moved
    assert r[restart + N + 1][1] != 163 and r[restart + N + 1][0] == 0
def test_the_default_time_is_10_seconds_and_without_a_frozen_palette_the_own_palette_is_drawn(info):
    r = rec(info, "s3_rec")
    assert info["s3_frozen"] == "1" and r[0][2] == N_SLOW
    assert [i for i, s in enumerate(r) if s[0] == 1] == list(range(N_SLOW + 1))
    assert {s[1] for s in r[:N_SLOW + 1]} == {163} and r[N_SLOW + 1][1] != 163
    assert {s[4] for s in r} == {0}                                                       # no sprite with palette 2: the Enemy keeps the palette of its Sprite
def test_the_freezing_weapon_deals_its_normal_damage_to_an_enemy_without_a_freeze_entry(info):
    assert info["s4_health_before"] == "4" and info["s4_health_after"] == "2", info       # frost_gun damage 2
    assert info["s4_frozen"] == "0" and int(info["s4_flags"]) & 0x80 == 0 and info["s4_bullet_gone"] == "1", info
def test_a_weapon_without_freezes_does_not_freeze(info):
    assert info["s5_frozen"] == "0" and info["s5_flags"] == "0" and info["s5_timer"] == "0", info
    assert info["s5_health"] == "1" and info["s5_bullet_gone"] == "1", info              # the invulnerable Fireball takes the bullet and no damage
