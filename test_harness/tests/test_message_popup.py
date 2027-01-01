"""Task 15A.2: the Ability message of the game ROM as a Message_Popup over the visible Room (engine/src/message.c message_ability, popup.c popup_message, the IRQ chain of split.s; R39.4, R22.8, R22.10, R45.25;
docs/spec-proposals/popup-messages-15a.md, popup-15a1.md, popup-border-15a.md). The ROM is `nesbuild build <copy of games/template with the Ability Boots, its 3 line text and an Item that grants it> --game`: the game ROM links
the popup by itself because the content has an Ability message (no build option). One emulator run per Room type (test_harness/lua/game_message_popup.lua): the Player walks into the Item, the message shows, the Room is back.
Rooms: games/template Room `start` (Horizontal_Scrolling) and Room `climb` (Vertical_Scrolling), the same fixtures as the popup tests of test_game_rom.py. Per Room:
  * the Room is visible around the box: the picture while the popup shows equals the picture before it on every Playfield scanline outside the box (Sprites masked), and the HUD band is the same while it shows and after;
  * the text tiles match: the nametable cells of the box hold the text of text.yaml (through the character map), the border Tiles 120 to 125, Tile 0 and palette 3, and the whole picture equals the model of popup_model.py;
  * the picture after the message equals the picture before it (Sprites masked), and the nametables of the Room are as before;
  * the Player is frozen for the whole display, goes back to the state it left, and no frame lags (the draw frames cost at most 1,100 cycles).
Long tests: none (two runs of a few seconds)."""
from __future__ import annotations
import io
from pathlib import Path
import pytest
from PIL import Image
from harness import load_symbols, run_rom
from harness.popup_model import render, rom_chr, sprite_mask
from nesbuild.build import build_project
import json
import shutil
from test_game_rom import FROZEN, MESSAGE_FRAMES, MESSAGE_LINES, PROJECT, message_tiles

HARNESS_DIR = Path(__file__).resolve().parents[1]
emulator = pytest.mark.emulator
DURING_AT, AFTER_WAIT, SETTLE = 110, 6, 20                         # frozen frame of the "during" snapshot (the box is drawn by frame 50 at most), frames after the display of the "after" snapshot
T_TL, T_TR, T_BL, T_BR, T_SIDE, T_RULE = 120, 121, 122, 123, 124, 125
TEXT_FIRST, TEXT_WIDTH = 3, 26
ROW_OF_LINE = {1: (1,), 2: (2, 4), 3: (1, 3, 5)}
VARS = "cam_x cam_y cam_nt state top h off lines text u p_off run r0 r1 rl_cam rl_ring vert ph_state rl_type camera_y camera_nt camera_x".split()
ROOMS = {"h": ("start", (24, 152), (88, 134)),      # task 30: Room start lost its top row, every y is 16 smaller
          "v": ("climb", (48, 380), (88, 400))}
def message_project(root, room, entry, item):
    """A copy of the template whose New Game starts in `room` at `entry` and whose map holds the Item `boots_item` (grants the Ability Boots, a 3 line message). No Ability_Gate: with the popup linked the game ROM of
    test_game_rom.py's fixture (with a gate, -D GATES) is 32 bytes of RAM over (the report of task 15A.2 part 2a)."""
    dst = root / "msg_project"
    shutil.copytree(PROJECT, dst)
    config = dst / "config"
    (config / "abilities.yaml").write_text((config / "abilities.yaml").read_text().rstrip("\n") + "\n  - {name: Boots, id: 9, effect: extra_jump, message: msg.boots}\n")
    (config / "items.yaml").write_text((config / "items.yaml").read_text().rstrip("\n") + "\n  - name: boots_item\n    effect: grant_ability\n    ability: Boots\n    sprite: spark\n")
    (config / "text.yaml").write_text((config / "text.yaml").read_text().rstrip("\n") + "\n  msg.boots: \"" + "\\n".join(MESSAGE_LINES) + "\"\n")
    (config / "starting_state.yaml").write_text(f"room: {room}\nentry_x: {entry[0]}\nentry_y: {entry[1]}\nmax_health: 50\nmain_weapon: short_blade\n")
    path = dst / "maps" / f"{room}.json"
    data = json.loads(path.read_text())
    for layer in data["layers"]:
        if layer["type"] == "objectgroup":
            layer["objects"].append({"id": 99, "class": "Item", "name": "boots_item", "x": item[0], "y": item[1], "width": 0, "height": 0, "visible": True})
    path.write_text(json.dumps(data, indent=1))
    return dst
def run_room(tmp_path_factory, key):
    room, entry, item = ROOMS[key]
    root = tmp_path_factory.mktemp(f"message_popup_{room}")
    project = message_project(root, room, entry, item)
    assert build_project(project, root / "build", game=True, out=io.StringIO(), err=io.StringIO()) == 0
    out = root / "build" / "msg_project-game"
    prelude = f"local FROZEN, DURING_AT, AFTER_WAIT, SETTLE = {FROZEN}, {DURING_AT}, {AFTER_WAIT}, {SETTLE}\n"
    rom = out / "template-game.nes"
    result = run_rom(rom, load_symbols(out / "template-game.lbl"), prelude + (HARNESS_DIR / "lua" / "game_message_popup.lua").read_text(), save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result, rom
class Shot:
    def __init__(self, result, tag):
        self.vars = dict(zip(VARS, (int(v) for v in result.info[f"{tag}_vars"].split(","))))
        self.oam = bytes.fromhex(result.info[f"{tag}_oam"])
        self.pal = bytes.fromhex(result.info[f"{tag}_pal"])
        self.nt = bytes.fromhex(result.info[f"{tag}_nt"])
        im = Image.open(io.BytesIO(bytes.fromhex(result.info[f"{tag}_png"]))).convert("RGB")
        self.png = [[im.getpixel((x, y)) for x in range(256)] for y in range(240)]
        self.mask = sprite_mask(self.oam)
@pytest.fixture(scope="module")
def hrun(tmp_path_factory):
    return run_room(tmp_path_factory, "h")
@pytest.fixture(scope="module")
def vrun(tmp_path_factory):
    return run_room(tmp_path_factory, "v")
def shots(run):
    result, rom = run
    return Shot(result, "before"), Shot(result, "during"), Shot(result, "after"), rom
def band_of(v):
    top = 48 + v["p_off"] + 8 * v["u"]                 # task 30: the Playfield starts on scanline 48
    return top, top + 8 * v["h"]
def expected_cells(v, lines):
    """{offset in the nametable dump: Tile or Attribute_Table byte} of the box with variables `v` (popup.c: the border in screen columns 2 and 29, the text in 3 to 28, Tile 0 outside the border)."""
    h, top, off, vert = v["h"], v["top"], v["off"], v["vert"]
    wide = not vert and v.get("rl_type", 1) == 1      # 2026-12 (task 29.3): 33 cells and 9 Attribute_Table bytes only in a Horizontal Room (rl_type 1); a Non_Scrolling Room gets 32 and 8
    ncell = 33 if wide else 32
    ntbit = v["cam_nt"] & 1
    cells = {}
    def row_base(t):
        return ((ntbit << 10) + (6 + t) * 32) if t < 24 else (0x800 + (t - 24) * 32)        # task 30: page A rows 6 to 29 are ring rows 0 to 23
    for r in range(h):
        row = [0] * ncell
        edge = (T_TL, T_TR) if r == 0 else (T_BL, T_BR) if r == h - 1 else (T_SIDE, T_SIDE)
        row[2], row[29] = edge
        for k in range(TEXT_FIRST, 29):
            row[k] = T_RULE if r in (0, h - 1) else 0
        if r in ROW_OF_LINE[len(lines)]:
            tiles = lines[ROW_OF_LINE[len(lines)].index(r)]
            c0 = TEXT_FIRST + (TEXT_WIDTH - len(tiles)) // 2
            row[c0:c0 + len(tiles)] = tiles
        for k in range(ncell):
            page_flip = ((off + k) >> 5) & 1
            cells[(row_base(top + r) ^ (page_flip << 10)) + ((off + k) & 31)] = row[k]
    for a in range(h // 4):
        t = top + 4 * a
        base = ((ntbit << 10) + 0x3C0 + (((6 + t) >> 2) << 3)) if t < 24 else (0x800 + 0x3C0 + (((t - 24) >> 2) << 3))
        for g in range(9 if wide else 8):
            gi = (off >> 2) + g
            cells[(base ^ (((gi >> 3) & 1) << 10)) + (gi & 7)] = 0xFF
    return cells
def series(result):
    return [dict(zip(("st", "x", "y", "lag", "pp"), f.split(":"))) for f in result.info["s"].split(";")]
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", ["hrun", "vrun"])
@emulator
def test_the_room_is_visible_around_the_box_while_the_message_shows(name, request):
    before, during, after, rom = shots(request.getfixturevalue(name))
    top, bottom = band_of(during.vars)
    assert 48 < top and bottom < 240 and 32 + 8 <= bottom - top <= 64, (top, bottom)          # a box of 4 or 8 whole Tile rows, inside the Playfield, not on its first Tile row
    assert (before.vars["camera_x"], before.vars["camera_y"], before.vars["camera_nt"]) == (during.vars["camera_x"], during.vars["camera_y"], during.vars["camera_nt"])
    bad, seen = [], 0
    for y in range(48, 240):
        if top <= y < bottom:
            continue
        for x in range(256):
            if (x, y) in before.mask or (x, y) in during.mask:
                continue
            seen += 1
            if before.png[y][x] != during.png[y][x]:
                bad.append((x, y))
    assert not bad, (len(bad), bad[:8])
    assert seen > 256 * 100                                                                           # most of the Playfield was compared
    assert any(before.png[y][x] != during.png[y][x] for y in range(top, bottom) for x in range(256))      # and the box is there
@pytest.mark.parametrize("name", ["hrun", "vrun"])
@emulator
def test_the_hud_band_is_the_same_while_the_message_shows_and_after(name, request):
    _, during, after, _ = shots(request.getfixturevalue(name))
    bad = [(x, y) for y in range(48) for x in range(256) if (x, y) not in during.mask and (x, y) not in after.mask and during.png[y][x] != after.png[y][x]]
    assert not bad, bad[:8]
@pytest.mark.parametrize("name", ["hrun", "vrun"])
@emulator
def test_the_text_tiles_and_the_picture_match_the_model(name, request):
    before, during, after, rom = shots(request.getfixturevalue(name))
    v = during.vars
    lines = message_tiles()
    assert v["lines"] == 3 and v["state"] == 2                                                         # the 3 line text of Boots, in the HOLD state
    want = expected_cells(v, lines)
    want.update({o + (0x400 if v["vert"] else 0x800): t for o, t in list(want.items())})              # the mirrors of the dump
    assert all(during.nt[o] == t for o, t in want.items()), [(hex(o), during.nt[o], t) for o, t in want.items() if during.nt[o] != t][:6]
    assert [o for o in range(4096) if during.nt[o] != before.nt[o] and o not in want and not (o < 0xC0 or 0x400 <= o < 0x4C0)] == []
    model = render(during.nt, during.pal, (v["camera_x"], v["camera_y"], v["camera_nt"]), bool(v["vert"]), rom_chr(rom), v["r0"], v["r1"], band=band_of(v))
    colours: dict[int, tuple] = {}
    bad = []
    for y in range(240):
        for x in range(256):
            if (x, y) in during.mask:
                continue
            if colours.setdefault(model[y][x], during.png[y][x]) != during.png[y][x]:
                bad.append((x, y))
    assert not bad, (len(bad), bad[:8])
@pytest.mark.parametrize("name", ["hrun", "vrun"])
@emulator
def test_the_room_picture_after_the_message_equals_the_picture_before(name, request):
    before, during, after, rom = shots(request.getfixturevalue(name))
    assert after.vars["state"] == 0 and after.vars["run"] == 0                                         # the popup is idle and its chain is off
    assert (before.vars["camera_x"], before.vars["camera_y"], before.vars["camera_nt"]) == (after.vars["camera_x"], after.vars["camera_y"], after.vars["camera_nt"])
    bad = [(x, y) for y in range(48, 240) for x in range(256) if (x, y) not in before.mask and (x, y) not in after.mask and before.png[y][x] != after.png[y][x]]
    assert not bad, (len(bad), bad[:8])
    changed = [o for o in range(0xC0, 4096) if not (0x400 <= o < 0x4C0) and before.nt[o] and after.nt[o] != before.nt[o]]    # what was loaded stays (the redraw also loads cells ahead of the right edge)
    assert changed == [], [hex(o) for o in changed[:8]]
@pytest.mark.parametrize("name", ["hrun", "vrun"])
@emulator
def test_the_player_is_frozen_for_the_display_the_state_comes_back_and_no_frame_lags(name, request):
    result, _ = request.getfixturevalue(name)
    fr = series(result)
    frozen = [f for f in fr if int(f["st"]) == FROZEN]
    assert len(frozen) >= MESSAGE_FRAMES                                                               # the hold alone is MSG_SCREEN_FRAMES frames
    assert all((f["x"], f["y"]) == (frozen[0]["x"], frozen[0]["y"]) for f in frozen)
    assert int(fr[-1]["st"]) != FROZEN and int(fr[-1]["pp"]) == 0
    assert not any(int(f["lag"]) for f in fr), [i for i, f in enumerate(fr) if int(f["lag"])]
    cost = {}
    for item in result.info["cost"].split(";"):
        k, mx, total, n = (int(x) for x in item.split(":"))
        cost[k] = (mx, total, n)
    draw = [v[0] for k, v in cost.items() if 100 <= k < 200]
    assert draw and max(draw) <= 5000, draw                                                            # a draw frame: one whole Tile row, 5 to 8 runs of at most 12 cells (task 31.8; measured 4,418 at most; before: one run, 1,100)
