"""Hit feedback in games/mage (2026-12, the user's order): a damaging hit on an Enemy holds the game for 3 frames (the hit-stop: combat.s sets hit_stop, game.c skips game_play), and the hurt Enemy
is drawn in sprite palette 0 while it is knocked_back (the hit flash, oam_build.s, the frozen palette's way). `nesbuild build games/mage --game` (a copy that starts in Room start at x 560);
lua/mage_hit.lua casts the arcane missile at the gnome (the walker) that walks toward the mage, then a second one that kills it: a kill has no hit-stop and no flash, and the
gnome plays its death poof (3 frames of 6) before its entry is freed.
Long tests: none (about 10 seconds: one build, one run)."""
from __future__ import annotations
import json
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "mage"
pytestmark = pytest.mark.emulator
HIT_STOP_FRAMES = 3
LC_ACTIVE, LC_KNOCKED = 2, 4
GNOME_PALETTE, FLASH_PALETTE = 1, 0


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_hit")
    out = root / "mage"
    shutil.copytree(PROJECT, out)
    state = out / "config" / "starting_state.yaml"
    state.write_text("\n".join("entry_x: 560" if l.startswith("entry_x:") else l for l in state.read_text().splitlines()) + "\n")
    assert build_project(out, root / "build", game=True) == 0
    built = root / "build" / "mage-game"
    result = run_rom(built / "mage-game.nes", load_symbols(built / "mage-game.lbl"), (HARNESS_DIR / "lua" / "mage_hit.lua").read_text(), save_ram=bytes(8192), timeout_s=200, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    info = {k: int(v) for k, v in result.info.items()}
    assert info["gnome_found"] == 1, info
    rows = []
    for f in range(1, 41):
        a, b = info[f"f{f:02d}"], info[f"x{f:02d}"]
        rows.append({"stop": a // 1000000, "lc": (a // 1000 % 1000) >> 5, "hp": a % 1000, "x": b // 1000, "since": b % 1000, "pals": info[f"p{f:02d}"]})
    kill = []
    for f in range(1, 51):
        a, b = info[f"k{f:02d}"], info[f"t{f:02d}"]
        kill.append({"stop": a // 1000000, "lc": (a // 1000 % 1000) >> 5, "state": a // 1000 % 1000, "hp": a % 1000, "n": b // 100000, "tiles": b % 100000, "pals": info[f"q{f:02d}"]})
    return {"hit": rows, "kill": kill}


def hit_frame(rows):
    return next(i for i, r in enumerate(rows) if r["stop"] == HIT_STOP_FRAMES)


def test_the_hit_deals_damage_and_starts_the_hit_stop(run):
    run = run["hit"]
    h = hit_frame(run)
    assert run[h]["hp"] == run[0]["hp"] - 1 and run[h]["lc"] == LC_KNOCKED, run[h]


def test_the_game_holds_for_the_hit_stop_frames(run):
    run = run["hit"]
    h = hit_frame(run)
    held = run[h:h + HIT_STOP_FRAMES + 1]
    assert [r["stop"] for r in held] == [3, 2, 1, 0], held
    assert len({(r["x"], r["since"]) for r in held}) == 1, held           # nothing moves and no gameplay frame counts
    assert run[h + HIT_STOP_FRAMES + 3]["since"] > run[h]["since"], run    # then the game goes on


def test_the_hurt_enemy_flashes_in_palette_0_and_comes_back(run):
    run = run["hit"]
    h = hit_frame(run)
    assert run[0]["pals"] == 1 << GNOME_PALETTE, run[0]
    knocked = [r for r in run[h:] if r["lc"] == LC_KNOCKED]
    assert knocked and all(r["pals"] in (1 << FLASH_PALETTE, 0) for r in knocked[2:]), knocked   # the OAM of a frame is the one built in the frame before
    assert sum(r["pals"] == 1 << FLASH_PALETTE for r in knocked) >= 4, knocked
    assert run[-1]["lc"] == LC_ACTIVE and run[-1]["pals"] == 1 << GNOME_PALETTE, run[-1]
LC_DYING, POOF_FRAMES, POOF_STEP = 5, 3, 6
def test_a_kill_has_no_hit_stop_and_no_flash(run):
    kill = run["kill"]
    assert any(r["hp"] == 0 for r in kill), kill
    assert all(r["stop"] == 0 for r in kill), kill
    assert all(r["pals"] in (0, 1 << GNOME_PALETTE) for r in kill), kill
def test_a_killed_enemy_plays_the_three_poof_frames_then_is_gone(run):
    kill = run["kill"]
    d0 = next(i for i, r in enumerate(kill) if r["state"] and r["lc"] == LC_DYING)
    dying = [r for r in kill if r["state"] and r["lc"] == LC_DYING]
    assert len(dying) == POOF_FRAMES * POOF_STEP, kill                    # the dying time is the death Animation's 18 frames
    drawn = [(r["n"], r["tiles"]) for r in kill[d0 + 1:d0 + 1 + POOF_FRAMES * POOF_STEP]]  # the OAM of a frame is the one built in the frame before
    shown = [drawn[k * POOF_STEP + 2] for k in range(POOF_FRAMES)]       # the middle of each step
    assert len(set(shown)) == POOF_FRAMES and all(n > 0 for n, _ in shown), drawn
    alive = (kill[0]["n"], kill[0]["tiles"])
    assert alive not in shown, (alive, shown)
    assert kill[d0 + POOF_FRAMES * POOF_STEP]["state"] == 0, kill         # then the entry is free
    assert kill[-1]["n"] == 0, kill[-1]
