"""Task 15 part B7: the palette around the Canteen pickup of games/popup_world (`--popup` and `--game`). The Sprite palettes stayed grey after the Canteen message of the --popup ROM: popup.c's
text table was in bank 7 and message.c, in bank 8, read the wrong bank. lua/dust_grey.lua settles the Player, pokes him next to the Item and records $3F00 to $3F1F, the PPUMASK shadow and the Player
state each frame for 420 frames. All 32 palette bytes and the PPUMASK 60 frames after the pickup equal the ones before it. (Split from test_dust_grey_game.py when the trim of 2026-12 retired
games/dust_and_iron; the dust_and_iron cases went to unused/tests.)
Long tests: none (about 30 seconds: two builds, two runs)."""
from __future__ import annotations
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
LUA = (HARNESS_DIR / "lua" / "dust_grey.lua").read_text()
FRAMES = 420
pytestmark = pytest.mark.emulator
POPUP = HARNESS_DIR.parent / "games" / "popup_world"
POPUP_CANTEEN = (200, 136)       # next to the canteen of Room hub
@pytest.fixture(scope="module", params=["popup", "game"])
def popup_build(request, tmp_path_factory):
    root = tmp_path_factory.mktemp("popup_grey_" + request.param)
    dst = root / "popup_world"
    shutil.copytree(POPUP, dst)
    (dst / "config" / "starting_state.yaml").write_text("room: hub\nentry_x: 96\nentry_y: 136\nmax_health: 20\nmain_weapon: short_blade\n")
    assert build_project(dst, root / "build", **{("popup" if request.param == "popup" else "game"): True}) == 0
    return request.param, root / "build" / f"popup_world-{request.param}"
def test_the_palette_after_the_canteen_of_popup_world_equals_the_palette_before_it(popup_build):
    """Task 15 part B7: all 32 palette bytes and the PPUMASK 60 frames after the end of the pickup equal the ones before it (the Sprite palettes were grey in the --popup ROM)."""
    kind, built = popup_build
    name = f"popup_world-{kind}"
    prelude = {"SETTLE": 20, "TX": POPUP_CANTEEN[0], "TY": POPUP_CANTEEN[1], "MASK1": 0, "FRAMES": FRAMES, "SHOTS": 0}
    script = "".join(f"{k} = {v}\n" for k, v in prelude.items()) + LUA.replace("rd8('env_pal')", "0")
    result = run_rom(built / f"{name}.nes", load_symbols(built / f"{name}.lbl"), script, save_ram=bytes(8192), timeout_s=200, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    before = result.info["pal0"].split(":")
    frames = [f.split(":") for f in result.info["pal"].split(",")]
    last = frames[-1]
    assert last[2] not in ("7", "6"), last
    assert len(before[0]) == 64 and len(last[0]) == 64
    assert any(f[2] == "7" for f in frames), "the Message_Popup was shown (the Player frozen)"
    assert last[0] == before[0], (kind, before, last)                       # all 32 bytes, Sprite palettes included
    assert last[1] == before[1], (kind, before, last)                       # the PPUMASK
    for f in frames:
        assert not int(f[1], 16) & 0xE1, f
        assert f[0][:24] == "0f" * 12 or f[0][:24] == before[0][:24], f      # the black message screen or the Room's palettes
        assert f[0][32:] != "00" * 16, f                                                                    # the Sprite palettes are never all zero
