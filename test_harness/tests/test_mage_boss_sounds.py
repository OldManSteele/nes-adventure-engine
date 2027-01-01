"""Mage Boss sounds (R46.13): boss_hit and boss_death in games/mage, the pyromancer of Room boss_fire (Health 20). `nesbuild build <copy of games/mage> --game`; lua/mage_boss_sounds.lua records every call of
famistudio_sfx_play (the effect index, in the order of the `sounds` of config/audio.yaml; a call is made when the effect starts on its stream). The copy starts in Room cave at x 700 with the frost bolt;
the mage walks into the boss room; a frost bolt that leaves the Boss alive, then (Health set to 1) the killing bolt. The mage's audio.yaml is used as it is (boss_hit 3, boss_death 5, boss_defeat 6, the real Boss sounds).
Long tests: none (about 1 minute)."""
from __future__ import annotations
import re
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
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_boss_sounds")
    project = root / "mage"
    shutil.copytree(mage_copy.MAGE, project)
    mage_copy.start_in(project, "cave", 700, 136)
    state = project / "config" / "starting_state.yaml"
    text, n = re.subn(r"^abilities: \[.*\]", "abilities: [Frost, Slide]", state.read_text(), flags=re.M)
    assert n == 1
    state.write_text(text)
    assert build_project(project, root / "build", game=True) == 0
    built = root / "build" / "mage-game"
    result = run_rom(built / "mage-game.nes", load_symbols(built / "mage-game.lbl"), (HARNESS_DIR / "lua" / "mage_boss_sounds.lua").read_text(), save_ram=bytes(8192), timeout_s=280, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    calls = [(NAMES[int(c.split("@")[0])], int(c.split("@")[1])) for c in result.info["sfx"].split(";") if c]
    m = {k: int(result.info["m_" + k]) for k in ("start", "hit", "quiet", "kill")}
    return result, {"hit": calls[m["start"]:m["hit"]], "kill": calls[m["quiet"]:m["kill"]]}
def test_a_hit_on_the_boss_that_leaves_it_alive_plays_the_boss_hit_sound(run):
    result, steps = run
    assert int(result.info["boss_active"]) == 1 and int(result.info["sel_frost"]) == 1
    assert int(result.info["health_hit"]) < int(result.info["health_before"]) and int(result.info["health_hit"]) > 0
    assert [n for n, _ in steps["hit"]] == ["player_frost_fire", "boss_hit"], steps
def test_the_killing_hit_plays_the_boss_death_sound_and_the_fanfare_follows_it(run):
    """Measured (mage audio.yaml as it is): the killing bolt starts boss_death (priority 5) and the Boss defeat fanfare boss_defeat (priority 6) starts 59 frames later, when the Boss's defeat sequence ends. So
    boss_death is not replaced in the next frame; it is heard whole, and the fanfare follows it. The test asserts the order and that the fanfare starts at least as many frames after boss_death as boss_death lasts (read from its file: one row is one frame, see build_tool/tests/test_mage_sounds_build.py; 48 now, it was a 40-tick note), and at least 40."""
    result, steps = run
    assert int(result.info["health_kill"]) == 0
    assert [n for n, _ in steps["kill"]] == ["player_frost_fire", "boss_death", "boss_defeat"], steps
    death = (mage_copy.MAGE / "audio" / "boss_death.txt").read_text()
    length = max(int(m) for m in re.findall(r'Note Time="(\d+)" Value="Stop"', death))
    assert 40 <= length <= 52
    assert steps["kill"][2][1] - steps["kill"][1][1] >= length, steps
