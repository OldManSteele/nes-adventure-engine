"""Task 29.2 sounds (R46.13): the events boss_hit and boss_death of a --game ROM. The mage game has no Boss yet, so the ROM is a copy of games/game_hooks (the kept game ROM with a Boss, the warden in Room hub) that starts
in the Boss Room and names three sounds; lua/boss_sounds.lua swings the short_blade at the warden: a hit that leaves it alive plays boss_hit, the killing hit plays boss_death. The copy gives
boss_death the priority 7: measured on the retired dust_and_iron ROM, the Boss is despawned (boss_defeat, priority 6) in the frame after the killing hit, which replaces a priority 5 boss_death before it is heard. Whether a mage Boss
hears its boss_death before the fanfare is decided with the first Boss (task 29.4).
Long tests: none (about 30 seconds: one build, one run)."""
from __future__ import annotations
import io
import shutil
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "game_hooks"
pytestmark = pytest.mark.emulator
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("boss_sounds")
    dst = root / "game_hooks"
    shutil.copytree(PROJECT, dst)
    cfg = dst / "config"
    (cfg / "starting_state.yaml").write_text("room: hub\nentry_x: 96\nentry_y: 136\nmax_health: 20\nmain_weapon: short_blade\n")
    death = (dst / "audio" / "death.txt").read_text()
    for new in ("swing", "bhit", "bdie"):                                   # three effects from the game's own death effect; the song name inside must differ
        (dst / "audio" / f"{new}.txt").write_text(death.replace('"death"', f'"{new}"'))
    audio = cfg / "audio.yaml"
    text = audio.read_text()
    marker = "  - {name: death, file: audio/death.txt, priority: 7}"
    assert marker in text and "\nevents:\n" in text
    text = text.replace(marker, marker + "\n  - {name: swing, file: audio/swing.txt, priority: 2}\n  - {name: bhit, file: audio/bhit.txt, priority: 3}\n  - {name: bdie, file: audio/bdie.txt, priority: 7}", 1)
    text = text.replace("\nevents:\n", "\nevents:\n  melee_swing: swing\n  boss_hit: bhit\n  boss_death: bdie\n", 1)
    audio.write_text(text)
    assert build_project(dst, root / "build", game=True, out=io.StringIO(), err=io.StringIO()) == 0
    out = root / "build" / "game_hooks-game"
    names = [s["name"] for s in yaml.safe_load(audio.read_text())["sounds"]]
    result = run_rom(out / "game_hooks-game.nes", load_symbols(out / "game_hooks-game.lbl"), (HARNESS_DIR / "lua" / "boss_sounds.lua").read_text(), save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    calls = [names[int(c.split("@")[0])] for c in result.info["sfx"].split(";") if c]
    m = {k: int(result.info["m_" + k]) for k in ("start", "hit", "kill")}
    return result, {"hit": calls[m["start"]:m["hit"]], "kill": calls[m["hit"]:m["kill"]]}
def test_a_hit_on_the_boss_that_leaves_it_alive_plays_the_boss_hit_sound(run):
    result, steps = run
    assert int(result.info["boss_active"]) == 1
    assert int(result.info["health_hit"]) < int(result.info["health_before"])
    assert steps["hit"] == ["swing", "bhit"], steps
def test_the_killing_hit_plays_the_boss_death_sound(run):
    result, steps = run
    assert int(result.info["health_kill"]) == 0
    assert steps["kill"] == ["swing", "bdie"], steps
