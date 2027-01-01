"""Task 29.2 sounds (R46.13): the sounds of games/mage. `nesbuild build games/mage --game`; lua/mage_sounds.lua records every call of famistudio_sfx_play (the effect index, in the order of the `sounds` of
config/audio.yaml) while the mage is hurt by the gnome, casts each spell at it, sees it freeze and thaw, kills it, casts with no Mana and levitates. A copy of the game starts in Room start at x 560 with
30 Mana and no regeneration (the demo's Mana is unlimited). The pickups, the locked Door, the extra life and the Boss events are the SOUND_EVENT hooks of task 13.4 (tests of the sound ROMs); this test
checks that the game maps them (test_mage_audio_config) and that the new hooks of this task play.
Long tests: none (about 40 seconds: one build, one run)."""
from __future__ import annotations
import re
import shutil
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "mage"
AUDIO = yaml.safe_load((PROJECT / "config" / "audio.yaml").read_text())
NAMES = [s["name"] for s in AUDIO["sounds"]]
def idx(name: str) -> int:
    return NAMES.index(name)
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_sounds")
    out = root / "mage"
    shutil.copytree(PROJECT, out)
    state = out / "config" / "starting_state.yaml"
    state.write_text("\n".join("entry_x: 560" if l.startswith("entry_x:") else l for l in state.read_text().splitlines()) + "\n")
    game = out / "config" / "game.yaml"
    new, n = re.subn(r"^mana: \{.*\}.*$", "mana: {max: 30}", game.read_text(), flags=re.M)
    assert n == 1
    game.write_text(new)
    assert build_project(out, root / "build", game=True) == 0
    built = root / "build" / "mage-game"
    result = run_rom(built / "mage-game.nes", load_symbols(built / "mage-game.lbl"), (HARNESS_DIR / "lua" / "mage_sounds.lua").read_text(), save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
@pytest.fixture(scope="module")
def steps(run):
    calls = [int(c.split("@")[0]) for c in run.info["sfx"].split(";") if c]
    marks = ["start", "damage", "settled", "arcane", "frost", "thaw", "fireball", "lightning", "kill", "no_mana", "levitate"]
    m = {k: int(run.info["m_" + k]) for k in marks}
    out = {}
    for a, b in zip(marks, marks[1:]):
        out[b] = [NAMES[c] for c in calls[m[a]:m[b]]]
    return out
pytestmark = pytest.mark.emulator
def test_the_audio_config_maps_the_events_of_the_mage_game():
    ev = AUDIO["events"]
    assert ev["item_collect"] == "player_item_pickup" and ev["extra_life"] == "player_extra_life" and ev["ability_acquired"] == "player_tome_pickup"
    assert ev["insufficient_ammo"] == "player_no_mana" and ev["blocked"] == "player_door_locked" and ev["boss_defeat"] == "boss_defeat"
    assert {"enemy_hit", "enemy_death", "boss_hit", "boss_death", "levitate", "thaw", "lava_fireball", "damage", "death"} <= set(ev)
    assert "weapon_fire" not in ev and "low_health" not in AUDIO                  # every spell has its own fire sound; low health waits for the user
    weapons = yaml.safe_load((PROJECT / "config" / "weapons.yaml").read_text())
    spells = weapons["main_weapons"] + [s["weapon"] for s in weapons["special_items"]]
    assert [(w["fire_sound"] if "fire_sound" in w else None) for w in spells] == ["player_arcane_fire", "player_frost_fire", "player_fireball_fire", "player_lightning_fire"]
    assert [(w.get("hit_sound")) for w in spells] == ["arcane_hit_enemy", "frost_hit_enemy", "fireball_hit_enemy", None]
def test_a_hit_by_the_gnome_plays_the_damage_sound(run, steps):
    assert int(run.info["hurt"]) >= 1
    assert steps["damage"] == ["player_damage"]
def test_the_arcane_missile_has_a_fire_sound_and_a_hit_sound(run, steps):
    assert int(run.info["health_arcane"]) == 1
    assert steps["arcane"] == ["player_arcane_fire", "arcane_hit_enemy"]
def test_the_frost_bolt_has_a_fire_sound_and_a_hit_sound_when_it_freezes(run, steps):
    assert int(run.info["sel_frost"]) == 1 and int(run.info["frozen"]) == 1
    assert steps["frost"] == ["player_frost_fire", "frost_hit_enemy"]
def test_a_frozen_enemy_that_thaws_plays_the_thaw_sound(steps):
    assert steps["thaw"] == ["enemy_thaw"]
def test_the_fireball_has_a_fire_sound_and_a_detonation_sound(run, steps):
    assert int(run.info["sel_fire"]) == 2
    assert steps["fireball"][0] == "player_fireball_fire" and "fireball_hit_enemy" in steps["fireball"]
def test_the_lightning_strike_has_a_fire_sound_and_no_hit_sound(run, steps):
    assert int(run.info["sel_bolt"]) == 3
    assert steps["lightning"] == ["player_lightning_fire"]
def test_a_killing_hit_plays_the_enemy_death_sound_and_not_the_hit_sound(run, steps):
    assert int(run.info["health_kill"]) == 0
    assert steps["kill"] == ["player_arcane_fire", "enemy_death"]
def test_a_cast_with_no_mana_plays_the_no_ammo_sound(run, steps):
    assert int(run.info["sel_nomana"]) == 2
    assert steps["no_mana"] == ["player_no_mana"]
def test_the_hover_plays_the_levitate_sound(run, steps):
    assert 0 < int(run.info["hover_charge"]) < 120         # task 31.3: the hover drained part of the charge
    assert steps["levitate"] == ["player_levitate"]
@pytest.fixture(scope="module")
def cave(tmp_path_factory):
    from mage_copy import mage_with_30_mana
    root = tmp_path_factory.mktemp("mage_sounds_cave")
    assert build_project(mage_with_30_mana(root, "cave"), root / "build", game=True) == 0
    built = root / "build" / "mage-game"
    result = run_rom(built / "mage-game.nes", load_symbols(built / "mage-game.lbl"), (HARNESS_DIR / "lua" / "mage_sounds_cave.lua").read_text(), save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
def test_the_lava_fireball_plays_its_sound_when_it_launches(cave):
    assert int(cave.info["fireball_in_play"]) == 1
    played = [NAMES[int(c.split("@")[0])] for c in cave.info["sfx"].split(";") if c]
    assert "lava_fireball_launch" in played, played
