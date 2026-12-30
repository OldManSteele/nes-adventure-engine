"""The fireball's explosion in games/mage (2026-12, the user's report): an explosion stays where its fireball detonated. A second fireball cast while the explosion shows does not move it; the second
fireball gets its own explosion where it detonates. `nesbuild build games/mage --game` (a copy with 30 Mana and the spells, the walker at x 600 out of the way, mage_copy.py); lua/mage_splash.lua records game_blast (x, y, t, slot) every frame.
Long tests: none (about 30 seconds: one build, one run)."""
from __future__ import annotations
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
from mage_copy import mage_with_walker_at
HARNESS_DIR = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.emulator
@pytest.fixture(scope="module")
def info(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_splash")
    assert build_project(mage_with_walker_at(root, 600), root / "build", game=True) == 0
    built = root / "build" / "mage-game"
    script = (HARNESS_DIR / "lua" / "mage_splash.lua").read_text()
    result = run_rom(built / "mage-game.nes", load_symbols(built / "mage-game.lbl"), script, save_ram=bytes(8192), timeout_s=250, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result.info
def records(info):
    return [tuple(int(v) for v in r.split(":")) for r in info["rec"].split()]       # (x, y, t, slot)
def explosions(rec):
    """The runs of frames with t > 0: (first index, [centers])."""
    runs, cur = [], None
    for i, (x, y, t, _s) in enumerate(rec):
        if t > 0 and (cur is None or t > rec[i - 1][2]):
            cur = (i, [])
            runs.append(cur)
        if t > 0:
            cur[1].append((x, y))
        else:
            cur = None
    return runs
def test_the_first_fireball_detonates(info):
    assert info["sel"] == "2" and 0 < int(info["first_detonation"]) < 120, info
def test_an_explosion_stays_where_its_fireball_detonated(info):
    runs = explosions(records(info))
    assert len(runs) >= 2, runs                                                       # the first fireball's explosion and the second's
    for start, centers in runs:
        assert len(set(centers)) == 1, (start, sorted(set(centers)))                  # one center for the whole explosion
def test_the_second_fireball_gets_its_own_explosion_where_it_detonates(info):
    runs = explosions(records(info))
    assert runs[0][1][0] != runs[1][1][0], runs[:2]                                   # cast 48 pixels further on: another place
