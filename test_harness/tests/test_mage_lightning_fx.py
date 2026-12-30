"""Spell 4: what the player sees of the lightning strike in games/mage (the user's order, 2026-12: its own icon, a ring and a screen flash). `nesbuild build games/mage --game`; lua/mage_lightning_fx.lua.
  - the strike's icon on the spell bar (column 27, Tile 96 of graphics/hud.png) shows its aura (Tile 98 or 100) while the strike is selected;
  - the cast starts the strike's ring (game_blast.t 12, strike_fx 1): 8 Sprites of Tile $5B around the center of the mage (7 in the last 3 passes: the lowest is under screen line 232 when the mage stands on the floor), growing to the edge of the square (48 pixels, radius 3 Metatiles) and gone after 12 passes;
  - the screen flash is the greyscale bit of PPUMASK in the first 3 passes after the cast, then off again (the mask returns to its value before the cast).
The test builds games/mage itself (the walker stays at x 640; no Enemy is needed to see the effects).
Long tests: none (about 10 seconds: one build, one run)."""
from __future__ import annotations
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "mage"
pytestmark = pytest.mark.emulator
@pytest.fixture(scope="module")
def info(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_lightning_fx")
    assert build_project(PROJECT, root / "build", game=True) == 0
    built = root / "build" / "mage-game"
    result = run_rom(built / "mage-game.nes", load_symbols(built / "mage-game.lbl"), (HARNESS_DIR / "lua" / "mage_lightning_fx.lua").read_text(), save_ram=bytes(8192), timeout_s=250, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    info = dict(result.info)
    info["rec"] = [tuple(int(v) for v in r.split(":")) for r in info["rec"].split(",")]      # (ppu_mask, t, strike_fx, ring Sprites, largest distance)
    return info
def test_the_strike_has_its_own_icon(info):
    assert int(info["sel"]) == 3 and int(info["icon_tile"]) in (96 + 2, 96 + 4), info        # the spell bar: the strike's icon (Tile 96 of graphics/hud.png) with aura frame A or B
def test_the_cast_draws_a_ring_of_8_sprites_that_grows_to_the_edge_of_the_square(info):
    rec = info["rec"]
    ring = [r for r in rec if r[1] > 0]
    assert len(ring) == 11 and all(r[2] == 1 for r in ring), rec                       # t 11 to 1 seen after the cast pass
    assert all(r[3] == 8 for r in ring[:8]) and all(r[3] >= 7 for r in ring[8:]), rec   # at 40 pixels and more the lowest Sprite is under screen line 232, which the OAM builder does not draw (the mage stands on the floor)
    far = [r[4] for r in ring]
    assert far == sorted(far) and far[0] < 16 and 44 <= far[-1] <= 48, far
    assert all(r[3] == 0 and r[2] == 0 for r in rec if r[1] == 0), rec                  # gone after the 12 passes
def test_the_screen_flashes_for_3_passes_then_the_mask_is_restored(info):
    rec, before = info["rec"], int(info["mask_before"])
    assert before & 1 == 0, before
    flash = [r[0] & 1 for r in rec]
    assert flash[:3] == [1, 1, 1] and not any(flash[3:]), rec
    assert all(r[0] == before for r in rec[3:]), rec
