"""Engine fix list item 9: START pauses the whole arena game, not only the Player. One emulator run (test_harness/lua/arena_pause.lua) places four Enemies high in the armory by RAM writes,
lets them fall, pauses with START, checks that the sum of their positions stays the same for 60 frames, resumes and checks that they move again. Needs cc65 and Mesen."""
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
ARENA = HARNESS_DIR.parent / "games" / "arena"
emulator = pytest.mark.emulator
LUA = (HARNESS_DIR / "lua" / "arena_pause.lua").read_text()
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("arena_pause")
    assert build_project(ARENA, root / "build", arena=True) == 0
    out = root / "build" / "arena-arena"
    result = run_rom(out / "arena-arena.nes", load_symbols(out / "arena-arena.lbl"), LUA, timeout_s=250, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
@emulator
def test_the_enemies_move_in_play_hold_still_while_paused_and_move_again_after_the_resume(run):
    start, moved = (int(v) for v in run.info["moving"].split(","))
    assert moved != start                                                                      # the Enemies fall while the game runs
    assert run.info["paused_flag"] == "1"
    assert run.info["held_start"] == run.info["held_end"]                                      # 60 paused frames: nobody moved
    assert run.info["resumed_flag"] == "0"
    assert int(run.info["after"]) != int(run.info["resume_sum"])                               # the Enemies move again after the resume
