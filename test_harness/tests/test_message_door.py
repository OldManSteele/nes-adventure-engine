"""Task 13.5 part E: the locked Door of the --message ROM (`nesbuild build games/message_demo --message`; text-13-5.md decisions 1 and 5, R11.25, hud-13-1.md decisions 27 and 28).
One emulator run (test_harness/lua/message_door.lua) drives the ROM's own loop: the Player starts in annex, walks left through the Doorway into `yard` and on to the Door to the Door (Metatiles door_top and door_bottom at Room column 12, rows 9 and 10;
its Ability_Gate, a brick wall at column 9, wants Dynamite) and presses up, first without the Ability, then the grant (the loop's test action 7: ability_grant and gate_update, as item_apply does) and up again.
Expected values come from the project files and the character map, not from an earlier run: the message Tiles are `hud_messages.locked_door` of text.yaml converted by nesbuild.charmap
(config/charmap.yaml when there is one, else the default map), the Door Tiles and palettes from metatiles.yaml (door_top, door_bottom, and sky = Metatile 0 for an open gate) and the map yard.json.
  * without the Ability: the HUD message row (row 3 from column 2) holds exactly the Tiles of `locked_door`, the rest of rows 2 and 3 is what it was before, the message is gone after message_frames
    frames and the band is back as before; the Door stays shut (no transition, Room 0, Door Tiles and gate bit unchanged);
  * with the Ability: gate_update's gate redraw (code bank 0 under -D MESSAGES, part D) writes the open Tiles and the Attribute bytes of the gate's cells and nothing else of the Room's picture;
    up at the open Door begins the Fade_Transition into the cellar and no message is shown in the line at any frame.
Long tests: none (one run)."""
from __future__ import annotations
import json
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
from nesbuild.charmap import charmap_of, text_to_tiles
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
PROJECT = REPO / "games" / "message_demo"
emulator = pytest.mark.emulator
CONFIG = PROJECT / "config"
TEXT = yaml.safe_load((CONFIG / "text.yaml").read_text())
HUD = yaml.safe_load((CONFIG / "hud.yaml").read_text())
LINE = HUD["elements"]["message_line"]
MODELS = {"text.yaml": TEXT}
if (CONFIG / "charmap.yaml").exists():
    MODELS["charmap.yaml"] = yaml.safe_load((CONFIG / "charmap.yaml").read_text())
LOCKED_DOOR = text_to_tiles(TEXT["hud_messages"]["locked_door"], "hud_messages.locked_door", "text.yaml", charmap_of(MODELS))
METATILES = {m["name"]: m for m in yaml.safe_load((CONFIG / "metatiles.yaml").read_text())["metatiles"]}
NAMES = list(METATILES)
YARD = json.loads((PROJECT / "maps" / "yard.json").read_text())
MAP = [v - 1 for v in next(l for l in YARD["layers"] if l["type"] == "tilelayer")["data"]]        # Tiled stores the index plus 1
OBJECTS = {o["name"]: o for l in YARD["layers"] if l["type"] == "objectgroup" for o in l["objects"]}
GATE, DOOR = OBJECTS["dynamite_gate"], OBJECTS["gate"]            # the Ability_Gate (a brick wall at Room column 9, rows 9 and 10) that the Door `gate` of column 12 is guarded by
COL, ROWS = GATE["x"] // 16, range(GATE["y"] // 16, (GATE["y"] + GATE["height"]) // 16)       # the gate's column and its two rows
DOOR_COL = DOOR["x"] // 16
DOOR_X = DOOR["x"] + 6                  # walking left, the Player stops at 198 or a few pixels less: its center column (x + 8) is then inside the Door, which is 16 wide
YARD_ROOM, CELLAR_ROOM = 1, 2           # the order of the Rooms of areas.yaml: annex (the start, Room 0), yard, cellar
DYNAMITE = 3
LINE_ADDR = 0x2000 + LINE["y"] * 32 + LINE["x"]
ROW_BASE = 0x80                         # the Room's first row is Tile row 4 of the nametable
def shown(c, r, open_gate):
    return 0 if open_gate and c == COL and r in ROWS else MAP[r * YARD["width"] + c]
def tiles(m):
    return list(METATILES[NAMES[m]]["tiles"])
def palette(m):
    return METATILES[NAMES[m]].get("palette", 0)
def attr(c, r, open_gate):
    c0, r0 = c & ~1, r & ~1
    def pal(cc, rr):
        return palette(shown(cc, rr, open_gate)) if cc < YARD["width"] and rr < YARD["height"] else 0
    return pal(c0, r0) | pal(c0 + 1, r0) << 2 | pal(c0, r0 + 1) << 4 | pal(c0 + 1, r0 + 1) << 6
def cell(nt, orig, c, r):
    k = (c + orig) & 31
    base = 0x400 if k & 16 else 0
    a = base + ROW_BASE + 64 * r + 2 * (k & 15)
    return [nt[a], nt[a + 1], nt[a + 32], nt[a + 33]], nt[base + 0x3C0 + 8 * (1 + r // 2) + (k & 15) // 2]
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("message_door")
    assert build_project(PROJECT, root / "build", message=True) == 0
    out = root / "build" / "message_demo-message"
    prelude = f"local LINE_ADDR, LINE_W, DOOR_X = {LINE_ADDR}, {LINE['width']}, {DOOR_X}\n"
    result = run_rom(out / "message_demo-message.nes", load_symbols(out / "message_demo-message.lbl"), prelude + (HARNESS_DIR / "lua" / "message_door.lua").read_text(), timeout_s=280, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
KEYS = ("rl_index", "rl_orig", "tf_mode", "ph_state", "hud_mon", "hud_mst", "ability_mask", "tr_gates", "px")
def snap(run, key):
    state = dict(zip(KEYS, (int(v) for v in run.info["s_" + key].split(","))))
    return state, bytes.fromhex(run.info["nt_" + key])
def series(run, name):
    out = []
    for item in run.info["r_" + name].split(";"):
        mon, mst, tf, rl, line = item.split(":")
        out.append({"mon": int(mon), "mst": int(mst), "tf": int(tf), "rl": int(rl), "line": [int(t) for t in line.split(",")]})
    return out
def rows23(nt):
    return list(nt[0x40:0x80])
def gate_cells(run, key, open_gate):
    state, nt = snap(run, key)
    for r in ROWS:
        got_tiles, got_attr = cell(nt, state["rl_orig"], COL, r)
        want = tiles(shown(COL, r, open_gate))
        assert got_tiles == want, (key, r, got_tiles, want)
        assert got_attr == attr(COL, r, open_gate), (key, r, got_attr, attr(COL, r, open_gate))
def door_cells(run, key):
    state, nt = snap(run, key)
    for r in ROWS:
        assert cell(nt, state["rl_orig"], DOOR_COL, r)[0] == tiles(MAP[r * YARD["width"] + DOOR_COL]), (key, r)        # the Door's own picture: door_top over door_bottom, not changed by the gate
def test_the_model_itself():
    assert TEXT["hud_messages"]["locked_door"] == "DOOR LOCKED" and len(LOCKED_DOOR) == 11 and LOCKED_DOOR[4] == 0          # 11 Tiles, the space is Tile 0
    assert [NAMES[shown(COL, r, False)] for r in ROWS] == ["brick", "brick"] and tiles(shown(COL, 9, True)) == [0, 0, 0, 0]
    assert [NAMES[MAP[r * YARD["width"] + DOOR_COL]] for r in ROWS] == ["door_top", "door_bottom"] and DOOR_COL > COL
    assert tiles(shown(COL, 9, False)) == [1, 2, 3, 4] and palette(shown(COL, 9, False)) == 1 and attr(COL, 9, True) != attr(COL, 9, False)
@emulator
def test_the_player_stands_at_the_shut_door_in_the_yard(run):
    boot, _ = snap(run, "boot")
    assert boot["rl_index"] == 0 and boot["hud_mon"] == 0
    at, _ = snap(run, "at_door")
    assert at["rl_index"] == YARD_ROOM and DOOR_X - 16 <= at["px"] <= DOOR_X and at["tf_mode"] == 0 and at["hud_mon"] == 0 and at["ph_state"] == 0
    assert at["ability_mask"] & (1 << DYNAMITE) == 0 and at["tr_gates"] & 1
    gate_cells(run, "at_door", False)
    door_cells(run, "at_door")
@emulator
def test_up_at_the_locked_door_shows_exactly_the_locked_door_tiles_in_the_message_row(run):
    _, before = snap(run, "at_door")
    state, nt = snap(run, "locked")
    n = len(LOCKED_DOOR)
    assert state["hud_mon"] == n
    at = (LINE["y"] - 2) * 32 + LINE["x"]
    assert rows23(nt)[at: at + n] == LOCKED_DOOR
    expect = rows23(before)
    expect[at: at + n] = LOCKED_DOOR
    assert rows23(nt) == expect                                  # nothing else of the HUD rows changed
    frames = series(run, "locked")
    done = next(i for i, f in enumerate(frames) if f["line"][:n] == LOCKED_DOOR)
    assert done <= 6                                               # hud_message queues the Tiles in entries of at most 10, one a frame, so the line is complete a few frames after the first press
    assert all(f["line"][:n] == LOCKED_DOOR and f["mon"] == n for f in frames[done:])       # and stays so (up is held: the message is sent again each frame)
@emulator
def test_the_door_stays_shut(run):
    for f in series(run, "locked"):
        assert f["tf"] == 0 and f["rl"] == YARD_ROOM
    state, _ = snap(run, "locked")
    assert state["rl_index"] == YARD_ROOM and state["tf_mode"] == 0 and state["tr_gates"] & 1 and state["ability_mask"] & (1 << DYNAMITE) == 0
    gate_cells(run, "locked", False)
    door_cells(run, "locked")
@emulator
def test_the_message_goes_after_its_frames_and_the_band_is_as_before(run):
    _, before = snap(run, "at_door")
    state, nt = snap(run, "cleared")
    assert state["hud_mon"] == 0 and state["rl_index"] == YARD_ROOM
    assert rows23(nt) == rows23(before)
@emulator
def test_with_the_ability_the_gate_redraw_draws_the_open_door_and_nothing_else(run):
    _, before = snap(run, "cleared")
    state, nt = snap(run, "granted")
    assert state["ability_mask"] & (1 << DYNAMITE) and state["tr_gates"] == 0 and state["rl_index"] == YARD_ROOM and state["hud_mon"] == 0
    gate_cells(run, "granted", True)
    door_cells(run, "granted")
    org = state["rl_orig"]
    changed = {i for i in range(0x800) if 0x80 <= i and before[i] != nt[i]}
    allowed = set()
    for r in ROWS:
        k = (COL + org) & 31
        base = 0x400 if k & 16 else 0
        a = base + ROW_BASE + 64 * r + 2 * (k & 15)
        allowed |= {a, a + 1, a + 32, a + 33, base + 0x3C0 + 8 * (1 + r // 2) + (k & 15) // 2}
    assert changed <= allowed and changed, sorted(changed - allowed)
@emulator
def test_with_the_ability_up_opens_the_door_and_no_message_is_shown(run):
    frames = series(run, "open")
    assert all(f["mon"] == 0 and f["mst"] == 0 for f in frames)
    assert any(f["tf"] != 0 for f in frames)                       # the Fade_Transition began
    state, _ = snap(run, "entered")
    assert state["rl_index"] == CELLAR_ROOM and state["hud_mon"] == 0
