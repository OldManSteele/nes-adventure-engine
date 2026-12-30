"""Task 15A.2 part 2b: the per-message verify of the Ability and key item popups with the real messages of games/dust_and_iron (Canteen, Lantern, Red_Key, Dynamite, Lasso), each in a Horizontal_Scrolling Room (`street`)
and in a Vertical_Scrolling Room (`well`). The ROM is `nesbuild build <copy of games/dust_and_iron with its starting Room and one Item placed> --game`; the run is test_message_popup.py's (lua/game_message_popup.lua). Per message and Room:
  * the Room is visible around the box (the picture while the popup shows equals the one before outside the box, Sprites masked);
  * the text tiles match: the box holds the text of text.yaml (through the character map), the border and the model of popup_model.py;
  * the Room picture after equals the picture before, and the Camera is unchanged;
  * the Player is frozen for the hold and no frame lags.
Negative case: a message line of 27 Tiles stops the game build with the exact Config_Error.
Long tests: none (ten builds and runs of a few seconds each)."""
from __future__ import annotations
import io
import json
import shutil
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from harness.popup_model import render, rom_chr
from nesbuild.build import build_project
from nesbuild.charmap import charmap_of, text_to_tiles
import test_message_popup as tmp
from test_game_rom import FROZEN, MESSAGE_FRAMES

HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "dust_and_iron"
emulator = pytest.mark.emulator
# message key: (Item name, Ability text key, text)
MESSAGES = {"canteen": ("canteen", "msg.canteen", "CANTEEN"), "lantern": ("lantern", "msg.lantern", "LANTERN"), "red_key": ("red_key", "msg.red_key", "RED KEY"),
            "dynamite": ("dynamite", "msg.dynamite", "DYNAMITE"), "lasso": ("lasso_item", "msg.lasso", "LASSO")}
ROOMS = {"h": ("street", (24, 144), (88, 160)), "v": ("well", (48, 416), (88, 432))}
def dust_project(root, message, room_key):
    room, entry, item = ROOMS[room_key]
    dst = root / "dust_and_iron"
    shutil.copytree(PROJECT, dst)
    (dst / "config" / "starting_state.yaml").write_text(f"room: {room}\nentry_x: {entry[0]}\nentry_y: {entry[1]}\nmax_health: 20\nmain_weapon: pocketknife\n")
    path = dst / "maps" / f"{room}.json"
    data = json.loads(path.read_text())
    for layer in data["layers"]:
        if layer["type"] == "objectgroup":
            layer["objects"].append({"id": 99, "class": "Item", "name": MESSAGES[message][0], "x": item[0], "y": item[1], "width": 0, "height": 0, "visible": True})
    path.write_text(json.dumps(data, indent=1))
    return dst
@pytest.fixture(scope="module", params=[(m, r) for m in MESSAGES for r in ("h", "v")], ids=lambda p: f"{p[0]}-{p[1]}")
def case(request, tmp_path_factory):
    message, room_key = request.param
    root = tmp_path_factory.mktemp(f"dust_popup_{message}_{room_key}")
    project = dust_project(root, message, room_key)
    assert build_project(project, root / "build", game=True, out=io.StringIO(), err=io.StringIO()) == 0
    out = root / "build" / "dust_and_iron-game"
    prelude = f"local FROZEN, DURING_AT, AFTER_WAIT, SETTLE = {FROZEN}, {tmp.DURING_AT}, {tmp.AFTER_WAIT}, {tmp.SETTLE}\n"
    rom = out / "dust_and_iron-game.nes"
    result = run_rom(rom, load_symbols(out / "dust_and_iron-game.lbl"), prelude + (HARNESS_DIR / "lua" / "game_message_popup.lua").read_text(), save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return message, room_key, (result, rom)
def lines_of(message):
    text = yaml.safe_load((PROJECT / "config" / "text.yaml").read_text())
    key = MESSAGES[message][1]
    return [text_to_tiles(MESSAGES[message][2], "strings." + key, "text.yaml", charmap_of({"text.yaml": text}))]
@emulator
def test_the_room_is_visible_around_the_box_for_each_message(case):
    message, room_key, run = case
    before, during, after, rom = tmp.shots(run)
    top, bottom = tmp.band_of(during.vars)
    assert 32 < top and bottom < 240 and bottom - top >= 32, (top, bottom)
    assert (before.vars["camera_x"], before.vars["camera_y"], before.vars["camera_nt"]) == (during.vars["camera_x"], during.vars["camera_y"], during.vars["camera_nt"])
    assert during.vars["rl_type"] == (2 if room_key == "v" else 1), during.vars
    bad = [(x, y) for y in range(32, 240) if not top <= y < bottom for x in range(256) if (x, y) not in before.mask and (x, y) not in during.mask and before.png[y][x] != during.png[y][x]]
    assert not bad, (len(bad), bad[:8])
    assert any(before.png[y][x] != during.png[y][x] for y in range(top, bottom) for x in range(256))
@emulator
def test_the_text_tiles_match_for_each_message(case):
    message, room_key, run = case
    before, during, after, rom = tmp.shots(run)
    v = during.vars
    lines = lines_of(message)
    assert v["lines"] == 1 and v["state"] == 2, v
    want = tmp.expected_cells(v, lines)
    want.update({o + (0x400 if v["vert"] else 0x800): t for o, t in list(want.items())})
    assert [(hex(o), during.nt[o], t) for o, t in want.items() if during.nt[o] != t][:6] == []
    model = render(during.nt, during.pal, (v["camera_x"], v["camera_y"], v["camera_nt"]), bool(v["vert"]), rom_chr(rom), v["r0"], v["r1"], band=tmp.band_of(v))
    colours: dict = {}
    bad = [(x, y) for y in range(240) for x in range(256) if (x, y) not in during.mask and colours.setdefault(model[y][x], during.png[y][x]) != during.png[y][x]]
    assert not bad, (len(bad), bad[:8])
@emulator
def test_the_room_picture_after_equals_the_picture_before_for_each_message(case):
    message, room_key, run = case
    before, during, after, rom = tmp.shots(run)
    assert after.vars["state"] == 0 and after.vars["run"] == 0
    assert (before.vars["camera_x"], before.vars["camera_y"], before.vars["camera_nt"]) == (after.vars["camera_x"], after.vars["camera_y"], after.vars["camera_nt"])
    bad = [(x, y) for y in range(32, 240) for x in range(256) if (x, y) not in before.mask and (x, y) not in after.mask and before.png[y][x] != after.png[y][x]]
    assert not bad, (len(bad), bad[:8])
@emulator
def test_the_player_is_frozen_for_the_hold_and_no_frame_lags_for_each_message(case):
    message, room_key, run = case
    fr = tmp.series(run[0])
    frozen = [f for f in fr if int(f["st"]) == FROZEN]
    assert len(frozen) >= MESSAGE_FRAMES
    assert all((f["x"], f["y"]) == (frozen[0]["x"], frozen[0]["y"]) for f in frozen)
    assert int(fr[-1]["st"]) != FROZEN
    assert not any(int(f["lag"]) for f in fr), [i for i, f in enumerate(fr) if int(f["lag"])]
def test_a_message_line_of_27_tiles_stops_the_game_build_with_the_exact_config_error(tmp_path):
    dst = tmp_path / "dust_and_iron"
    shutil.copytree(PROJECT, dst)
    path = dst / "config" / "text.yaml"
    long = "X" * 27
    lines = path.read_text().splitlines()
    n = next(i for i, l in enumerate(lines) if l.strip().startswith("msg.canteen:"))
    lines[n] = f"  msg.canteen: {long}"
    path.write_text("\n".join(lines) + "\n")
    out, err = io.StringIO(), io.StringIO()
    assert build_project(dst, tmp_path / "build", game=True, out=out, err=err) != 0
    assert f'config/text.yaml:{n + 1}: strings.msg.canteen: expected line 1 of at most 26 Tiles, inside the border of the Message_Popup (R45.25), found "{long}" is 27 Tiles wide' in err.getvalue() + out.getvalue()
