"""Task 15 part B6: the palette around every Item pickup of games/dust_and_iron in the game ROM (`nesbuild build games/dust_and_iron --game`), after the report "an item I loot in the far room turns the screen grey".
Project copies start in the Room under test (starting_state.yaml); lua/dust_grey.lua settles the Player, sets the key Ability bit (MASK1: Canteen bit 2, Lantern bit 3 of ability_mask byte 1) when the case has the key, pokes the
Player next to the Item, and records $3F00 to $3F1F, the PPUMASK shadow, the Player state and env_pal each frame for 420 frames.
1. The palette 60 frames after the end of a pickup equals the palette before it, in every Room and for every Item (a Room with a dark Environment and no key item keeps its dimmed set after the Ability message:
   before the fix message.c wrote the Area's lit palettes and env_pal stayed 1, so the Room stayed lit). With the key item the Room goes from dimmed to lit, the intended change.
2. No frame shows a screen whose three background palettes are all grey ($00, $10, $20, $2D, $3D), and PPUMASK never has the greyscale bit (bit 0) or an emphasis bit (bits 5 to 7) set.
3. The dimmed set `dim_mine` is a blue tint, not grey (no colour of it is on the grey ramp or the teal-grey $0C).
Task 15 part B7 (the Sprite palettes stayed grey after the Canteen message of games/popup_world --popup: popup.c's text table was in bank 7 and message.c, in bank 8, read the wrong bank, so it drew a 25 line text over $3F00):
4. All 32 palette bytes ($3F00 to $3F1F, the Sprite palettes too) and the PPUMASK 60 frames after a pickup equal the ones before it (dust_and_iron --game, every case; popup_world --popup and --game, the Canteen).
Long tests: none (about 2 minutes: nine builds, nineteen runs)."""
from __future__ import annotations
import shutil
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "dust_and_iron"
LUA = (HARNESS_DIR / "lua" / "dust_grey.lua").read_text()
pytestmark = pytest.mark.emulator
GREY = {0x00, 0x10, 0x20, 0x2D, 0x3D}
CANTEEN, LANTERN = 0x04, 0x08
FRAMES = 420
# (Room, Item, Player x, Player y next to the Item, key bit set before the pickup, the Room is dark without the key)
CASES = [
    ("desert", "lantern", 856, 72, 0, False), ("desert", "lantern", 856, 72, CANTEEN, False), ("desert", "dynamite", 192, 144, 0, False), ("desert", "dynamite", 192, 144, CANTEEN, False),
    ("mine_entrance", "red_key", 344, 72, 0, True), ("mine_entrance", "red_key", 344, 72, LANTERN, True),
    ("mine_tunnel", "dynamite_box", 416, 144, 0, True), ("mine_tunnel", "dynamite_box", 416, 144, LANTERN, True),
    ("powder", "bowie_upgrade", 176, 144, 0, False), ("powder", "lasso_item", 168, 72, 0, False),
    ("lockbox", "one_up", 176, 144, 0, False), ("lockbox", "heart", 48, 144, 0, False),
    ("cache", "health_upgrade", 176, 144, 0, False), ("square", "canteen", 40, 144, 0, False),
]
@pytest.fixture(scope="module")
def builds(tmp_path_factory):
    root = tmp_path_factory.mktemp("dust_grey")
    out = {}
    for room in sorted({c[0] for c in CASES}):
        dst = root / room / "dust_and_iron"
        shutil.copytree(PROJECT, dst)
        (dst / "config" / "starting_state.yaml").write_text(f"room: {room}\nentry_x: 96\nentry_y: 144\nmax_health: 20\nmain_weapon: pocketknife\n")
        assert build_project(dst, root / room / "build", game=True) == 0
        out[room] = root / room / "build" / "dust_and_iron-game"
    return out
def run_case(builds, room, x, y, key):
    built = builds[room]
    prelude = {"SETTLE": 20, "TX": x, "TY": y, "MASK1": key, "FRAMES": FRAMES, "SHOTS": 0}
    script = "".join(f"{k} = {v}\n" for k, v in prelude.items()) + LUA
    result = run_rom(built / "dust_and_iron-game.nes", load_symbols(built / "dust_and_iron-game.lbl"), script, save_ram=bytes(8192), timeout_s=200, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    before = result.info["pal0"].split(":")
    frames = [f.split(":") for f in result.info["pal"].split(",")]
    return before, frames
def colours(hexed):
    return [int(hexed[i:i + 2], 16) for i in range(0, len(hexed), 2)]
def all_grey(hexed):
    c = colours(hexed)
    bg = [v for i, v in enumerate(c[:12]) if i % 4 != 0]       # the three colours of each of the background palettes 0 to 2
    return all(v in GREY for v in bg)
@pytest.mark.parametrize("room, item, x, y, key, dark", CASES, ids=[f"{c[0]}-{c[1]}-{'key' if c[4] else 'nokey'}" for c in CASES])
def test_the_palette_after_a_pickup_equals_the_palette_before_it(builds, room, item, x, y, key, dark):
    before, frames = run_case(builds, room, x, y, key)
    last = frames[-1]
    assert last[2] not in ("7", "6"), last                                  # the Player is back in play (not frozen, not dead)
    assert len(before[0]) == 64 and len(last[0]) == 64                      # all 32 bytes $3F00 to $3F1F are recorded
    assert last[1] == before[1], (room, item, before, last)                 # the PPUMASK is what it was
    lit = not dark or key
    if dark and key:
        assert before[3] == "1" and last[3] == "0" and last[0] != before[0], (before, last)        # the intended change: dimmed to lit when the Lantern is held
        assert not all_grey(last[0])
        assert last[0][32:] != "00" * 16, (before, last)       # the Sprite palettes are not zeroed (the lit Sprite palettes differ from the dimmed ones, so no equality)
    else:
        assert last[0] == before[0] and last[3] == before[3], (room, item, before, last)           # nothing changes: all 32 palette bytes and the env_pal flag are what they were
    assert lit or last[3] == "1"
    for f in frames:
        mask = int(f[1], 16)
        assert not mask & 0xE1, (room, item, f)                                                     # no greyscale bit, no emphasis bit
        if f[0][:24] != "0f" * 12:
            assert not all_grey(f[0]), (room, item, f)                                              # (the black screen of the message is not grey: $0F)
        assert f[0][32:] != "00" * 16, (room, item, f)                                              # the Sprite palettes are never all zero
def test_the_dimmed_mine_set_is_a_blue_tint_not_grey():
    areas = yaml.safe_load((PROJECT / "config" / "areas.yaml").read_text())
    dim = areas["dark_palettes"][0]
    colours_used = {c for p in dim["background_palettes"] + dim["sprite_palettes"][1:] for c in p} - {15}
    assert colours_used and not colours_used & (GREY | {0x0C, 0x0B}), colours_used
    assert all(0x01 <= (c & 0x0F) <= 0x02 or (c & 0x0F) == 0x0F or c == 0x12 for c in colours_used), colours_used          # hue 1 or 2 (blue, dark blue)

POPUP = HARNESS_DIR.parent / "games" / "popup_world"
POPUP_CANTEEN = (200, 152)       # next to the canteen of Room hub
@pytest.fixture(scope="module", params=["popup", "game"])
def popup_build(request, tmp_path_factory):
    root = tmp_path_factory.mktemp("popup_grey_" + request.param)
    dst = root / "popup_world"
    shutil.copytree(POPUP, dst)
    (dst / "config" / "starting_state.yaml").write_text("room: hub\nentry_x: 96\nentry_y: 152\nmax_health: 20\nmain_weapon: short_blade\n")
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
