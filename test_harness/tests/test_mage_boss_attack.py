"""The pyromancer's ranged attack (2026-12), in games/mage. `nesbuild build <copy of games/mage> --game`; lua/mage_boss_attack.lua. The copy starts in Room boss_fire (Room 7).
Phase 0 (Health 20 to 13) has no attack; phase 1 (12 to 7) and phase 2 (6 and below) shoot a pyro_bolt (Shooter block, 2 damage, `patrol: true`: the Boss keeps pacing) every 90 and every 50 frames. The test checks:
  - (a) no Enemy projectile in 15 seconds of phase 0; (b) a bolt about every 90 frames in phase 1, flying toward the mage; (c) about every 50 in phase 2;
  - (d) a bolt that hits costs the mage exactly 2 Health (he stands still, the Boss stands still 150 pixels away; the phase only goes up, so this part is phase 2, a bolt every 50 frames, and a bolt that flies on through the invincible mage costs nothing, so no contact damage), and no hit costs more, because of the invincibility frames;
  - (f) no lag frame in the whole run, with the mage casting every spell while the Boss fires; (e) the lightning strike (stuns_bosses false) next to the Boss does not stun it and the attack goes on.
Long tests: none (about 1 minute)."""
from __future__ import annotations
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
import mage_copy
HARNESS_DIR = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.emulator
@pytest.fixture(scope="module")
def info(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_boss_attack")
    project = root / "mage"
    shutil.copytree(mage_copy.MAGE, project)
    mage_copy.start_in(project, "boss_fire", 24, 136)
    assert build_project(project, root / "build", game=True) == 0
    built = root / "build" / "mage-game"
    script = (HARNESS_DIR / "lua" / "mage_boss_attack.lua").read_text()
    result = run_rom(built / "mage-game.nes", load_symbols(built / "mage-game.lbl"), script, save_ram=bytes(8192), timeout_s=280, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return dict(result.info)
def frames(info, key):
    return [int(x) for x in str(info[key]).split(",") if x != ""]
def gaps(info, key):
    f = frames(info, key)
    return [b - a for a, b in zip(f, f[1:])]
def test_the_fight_starts_in_the_boss_room_with_the_boss_active(info):
    assert int(info["room"]) == 7 and int(info["lifecycle"]) == 2, info
def test_phase_0_fires_nothing(info):
    assert int(info["a_phase"]) == 0 and int(info["a_n"]) == 0, info
def test_phase_1_fires_about_every_90_frames_toward_the_mage(info):
    assert int(info["b_phase"]) == 1, info
    g = gaps(info, "b_frames")
    assert int(info["b_n"]) >= 5 and g, info
    assert min(g) >= 86, g                                          # never faster than the fire interval (the Shooter is `patrol: true`: it shoots only while it walks toward the mage and is in range)
    assert sum(1 for x in g if 86 <= x <= 96) >= 5, g               # and every shot of a steady run is one interval after the one before
    assert int(info["b_n8"]) >= 5 and int(info["b_toward"]) == int(info["b_n8"]), info
def test_phase_2_fires_about_every_50_frames_toward_the_mage(info):
    assert int(info["c_phase"]) == 2, info
    g = gaps(info, "c_frames")
    assert int(info["c_n"]) >= 8 and g, info
    assert min(g) >= 46, g
    assert sum(1 for x in g if 46 <= x <= 56) >= 6, g
    assert int(info["c_n8"]) >= 6 and int(info["c_toward"]) == int(info["c_n8"]), info
def test_a_bolt_that_hits_costs_exactly_2_health_and_never_more(info):
    drops = frames(info, "d_drops")
    assert int(info["d_start_health"]) == 20 and int(info["d_bolts"]) >= 4, info
    assert len(drops) >= 3 and set(drops) == {2}, info          # every hit is 2 (the Boss is 140 pixels away: no contact damage)
    assert int(info["d_start_health"]) - int(info["d_end_health"]) == 2 * len(drops), info
    assert len(drops) <= int(info["d_bolts"]), info
def test_no_lag_frame_in_the_fight_with_the_mage_casting_every_spell(info):
    assert int(info["f_bolts"]) >= 5 and int(info["f_lifecycle"]) == 2, info
    assert int(info["f_lag"]) == 0 and int(info["lag"]) == 0, info
def test_lightning_next_to_the_boss_does_not_stun_it_and_the_attack_goes_on(info):
    assert int(info["e_sel"]) == 3, info
    assert int(info["e_lifecycle"]) == 2 and int(info["e_lifecycle_after"]) == 2 and int(info["e_room"]) == 7, info
    assert int(info["e_bolts_after"]) >= 1, info
