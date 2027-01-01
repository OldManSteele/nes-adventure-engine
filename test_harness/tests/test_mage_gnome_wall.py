"""Task 31.7: the gnome of games/mage turns at a wall (the user's play-test: it climbed the cracked wall at x 656 and spazzed out). `nesbuild build games/mage --game` (a copy whose mage
starts at x 700, behind the wall); lua/mage_gnome_wall.lua records the gnome's x, y, flags and state every frame for 1400 frames. The gnome walks left (the edge at x 484 turns it),
walks right to the cracked wall (x 652 flush), turns once and walks back. Its hitbox (offset -6, width 10) is not symmetric about x, so the mirrored box overhung the wall by 2 pixels after
the turn (enemy_a.s patrol_wall fixes it, the game ROM only).
Long tests: none (about 30 seconds: one build, one run)."""
from __future__ import annotations
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "mage"
pytestmark = pytest.mark.emulator
FRAMES = 1400
EF_LEFT = 1
@pytest.fixture(scope="module")
def rows(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_gnome_wall")
    out = root / "mage"
    shutil.copytree(PROJECT, out)
    state = out / "config" / "starting_state.yaml"
    state.write_text("\n".join("entry_x: 700" if l.startswith("entry_x:") else l for l in state.read_text().splitlines()) + "\n")
    assert build_project(out, root / "build", game=True) == 0
    built = root / "build" / "mage-game"
    result = run_rom(built / "mage-game.nes", load_symbols(built / "mage-game.lbl"), (HARNESS_DIR / "lua" / "mage_gnome_wall.lua").read_text(), save_ram=bytes(8192), timeout_s=250, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    assert int(result.info["gnome_found"]) == 1
    out_rows = []
    for f in range(1, FRAMES + 1):
        v = int(result.info[f"g{f:04d}"])
        out_rows.append({"f": f, "x": v >> 28, "y": (v >> 16) & 4095, "left": v >> 8 & EF_LEFT, "state": v & 255})
    return out_rows
def test_the_gnome_stays_on_the_floor(rows):
    assert {r["y"] for r in rows} == {144}, [r for r in rows if r["y"] != 144][:5]
def test_the_gnome_reaches_the_wall_and_walks_back(rows):
    right = next(i for i, r in enumerate(rows) if r["x"] >= 650)
    assert max(r["x"] for r in rows) <= 652, max(r["x"] for r in rows)
    assert rows[right + 100]["x"] < rows[right]["x"] - 20, (rows[right], rows[right + 100])
def test_the_direction_changes_once_per_hit(rows):
    flips = [b["f"] for a, b in zip(rows, rows[1:]) if a["left"] != b["left"]]
    assert len(flips) >= 5, flips
    assert all(b - a > 200 for a, b in zip(flips, flips[1:])), flips
