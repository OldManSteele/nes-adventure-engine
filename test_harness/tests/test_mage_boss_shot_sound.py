"""The pyromancer's shot sound (2026-12, R46.13 event `enemy_fire`), in games/mage. `nesbuild build <copy of games/mage> --game`; lua/mage_boss_shot_sound.lua records every call of
famistudio_sfx_play (the effect index, in the order of the `sounds` of config/audio.yaml), the frames in which an Enemy projectile appears (proj_kind slots 4 to 7), and the drops of the mage's and the Boss's
Health. The Boss's shot goes through boss_block (boss_a.s), the Enemy Archetype update and eproj_spawn (enemy_a.s), where the hook is. The test checks:
  - (a) phase 0: no shot and no enemy_fire call; (b) phase 1 and (c) phase 2: every projectile that appears has exactly one enemy_fire call in the same frame (or within 1 frame), and no call without a projectile;
  - (d) the mage's hit on the Boss plays boss_hit (priority 4 over enemy_fire 3); (e) a bolt that hits the mage plays the damage sound (priority 5), as before.
Long tests: none (about 1 minute)."""
from __future__ import annotations
import shutil
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
import mage_copy
HARNESS_DIR = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.emulator
NAMES = [s["name"] for s in yaml.safe_load((mage_copy.MAGE / "config" / "audio.yaml").read_text())["sounds"]]
def pairs(text):
    return [(int(a), int(b)) for a, b in (x.split("@") for x in str(text).split(";") if x)]
def ints(text, sep=","):
    return [int(x) for x in str(text).split(sep) if x != ""]
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_boss_shot_sound")
    project = root / "mage"
    shutil.copytree(mage_copy.MAGE, project)
    mage_copy.start_in(project, "boss_fire", 24, 136)
    assert build_project(project, root / "build", game=True) == 0
    built = root / "build" / "mage-game"
    result = run_rom(built / "mage-game.nes", load_symbols(built / "mage-game.lbl"), (HARNESS_DIR / "lua" / "mage_boss_shot_sound.lua").read_text(), save_ram=bytes(8192), timeout_s=280, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    info = dict(result.info)
    calls = [(NAMES[i], f) for i, f in pairs(info["sfx"])]
    spawns = ints(info["spawns"])
    drops = [tuple(map(int, x.split("@"))) for x in str(info["drops"]).split(",") if x]
    bdrops = [tuple(map(int, x.split("@"))) for x in str(info["bdrops"]).split(",") if x]
    marks = {k[2:]: [int(v) for v in str(info[k]).split(",")] for k in info if k.startswith("m_")}
    return info, calls, spawns, drops, bdrops, marks
def cut(run, a, b):
    """The calls, spawns, mage drops and Boss drops between the marks a and b."""
    info, calls, spawns, drops, bdrops, m = run
    return calls[m[a][0]:m[b][0]], spawns[m[a][1]:m[b][1]], drops[m[a][2]:m[b][2]], bdrops[m[a][3]:m[b][3]]
def fires(calls):
    return [f for n, f in calls if n == "enemy_fire"]
def test_the_fight_starts_in_the_boss_room_with_the_boss_active(run):
    info = run[0]
    assert int(info["room"]) == 7 and int(info["lifecycle"]) == 2, info
def test_phase_0_fires_no_shot_and_plays_no_enemy_fire(run):
    calls, spawns, _d, _b = cut(run, "start", "a")
    assert int(run[0]["a_phase"]) == 0 and spawns == [], spawns
    assert fires(calls) == [], calls
def check_one_call_for_each_shot(run, a, b, phase, at_least):
    calls, spawns, _d, _b = cut(run, a, b)
    assert int(run[0]["b_phase" if phase == 1 else "c_phase"]) == phase
    f = fires(calls)
    assert len(spawns) >= at_least, spawns
    assert len(f) == len(spawns), (f, spawns, calls, _d)                                   # exactly one call for each shot, none without a shot
    for s, c in zip(spawns, f):
        assert abs(c - s) <= 1, (s, c, f, spawns)                               # in the frame the projectile appears, or within 1 frame
def test_phase_1_each_shot_plays_enemy_fire_once_in_the_same_frame(run):
    check_one_call_for_each_shot(run, "a", "b", 1, 5)
def test_phase_2_each_shot_plays_enemy_fire_once_in_the_same_frame(run):
    check_one_call_for_each_shot(run, "b", "c", 2, 8)
def test_a_hit_on_the_boss_still_plays_boss_hit_and_a_shot_does_not_silence_it(run):
    """(d) Each damaging hit of the mage (a drop of the Boss's Health) has a boss_hit call in the same frame or the next one; the enemy_fire calls of the same stretch are there too. When a shot
    starts enemy_fire (priority 3) in the 12 frames before the hit, boss_hit (priority 4) still starts."""
    calls, spawns, _d, bdrops = cut(run, "d0", "d")
    assert int(run[0]["d_sel"]) == 0 and len(bdrops) >= 8, (bdrops, run[0])
    hits = [n for n, f in calls if n == "boss_hit"]
    assert len(hits) == len(bdrops), (calls, bdrops)
    for (_n, f), c in zip(bdrops, [f for n, f in calls if n == "boss_hit"]):
        assert 0 <= c - f <= 2, (f, c)
    # a playing boss_hit (4) drops a shot that starts in its 14 frames (a lower priority does not replace it): every enemy_fire call is still a shot's, in its frame
    f = fires(calls)
    assert len(spawns) >= 5 and len(f) >= 2, (calls, spawns)
    assert all(any(abs(c - s) <= 1 for s in spawns) for c in f), (f, spawns)
    overlap = [(b, f) for b in [f for n, f in calls if n == "boss_hit"] for f in fires(calls) if 0 <= b - f <= 11]
    assert overlap, ("no hit came within the 12 frames of a shot sound: the test does not show priority 4 over 3", calls)
def test_a_bolt_that_hits_the_mage_plays_the_damage_sound_as_before(run):
    calls, spawns, drops, _b = cut(run, "d", "e")
    assert len(spawns) >= 4 and len(drops) >= 3, (spawns, drops)
    dmg = [f for n, f in calls if n == "player_damage"]
    assert len(dmg) == len(drops), (dmg, drops)
    for (_n, f), c in zip(drops, dmg):
        assert abs(c - f) <= 1, (f, c)
    # player_damage (priority 5) plays for 12 frames: a shot in those frames is a hook call that the Sound_Engine ignores (priority 3), so only those shots have no enemy_fire call
    f = fires(calls)
    missing = [s for s in spawns if not any(abs(c - s) <= 1 for c in f)]
    assert len(f) + len(missing) == len(spawns) and len(f) >= 1, (f, spawns)
    assert all(any(0 <= s - d < 12 for d in dmg) for s in missing), (missing, dmg)
