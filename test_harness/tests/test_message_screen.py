"""Task 13.5 part F: the Message_Screen of the --message ROM (`nesbuild build games/message_demo --message`; R39.4, R22.8, R22.10, R32.5, R45.25; text-13-5.md decisions 1, 2, 4 and 9).
One emulator run (test_harness/lua/message_screen.lua) drives the ROM's own loop: the Boss title card of `warden` shows on the first frames of annex, then the loop's test action 10 acquires the Dynamite through item_apply (the real
Ability pickup path: ability_grant, gate_update, ability_message). The controller holds RIGHT all the time, so a Player that is not frozen walks.
Expected values come from the project files, not from an earlier run: the lines are text.yaml `strings` (the title_card of the Boss; the message of the Dynamite row of abilities.yaml) converted by nesbuild.charmap, and the place is
the layout rule of message.c: a block of n lines starts at Tile row (15 - n) & 0xFE with the lines two rows apart, each line centred in the columns 2 to 29 (first column 2 + (28 - length) // 2), rows 3 to 26 at most; the screen column c is
the Tile column (Camera x & 0xE0) / 8 + c of the page that the screen starts on.
  * the drawn Tiles: each text row holds exactly the line's Tiles and Tile 0 in the rest of its 32 columns, the row under it is blank;
  * the Player (position and state) does not change for the whole display (the Ability message: 180 frames, the card: the boss_timer time) and walks again after it;
  * the Room's nametables after the display equal those before it, the HUD band (Tile rows 0 to 3 of both pages) is the same before, during and after, and no frame of the display lags.
Long tests: none (one run)."""
from __future__ import annotations
from pathlib import Path
import json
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
MODELS = {"text.yaml": TEXT}
if (CONFIG / "charmap.yaml").exists():
    MODELS["charmap.yaml"] = yaml.safe_load((CONFIG / "charmap.yaml").read_text())
CHARMAP = charmap_of(MODELS)
BOSS = yaml.safe_load((CONFIG / "bosses.yaml").read_text())["bosses"][0]
DYNAMITE = next(a for a in yaml.safe_load((CONFIG / "abilities.yaml").read_text())["abilities"] if a["name"] == "Dynamite")
BS_CARD = 2                                 # boss.h: the title card is on screen
FROZEN = 7                                  # PH_ST_FROZEN (physics.h)
ABILITY_FRAMES = 180                        # MSG_SCREEN_FRAMES (message.h)
DURING_AT, AFTER_WAIT = 12, 4               # frozen frame of the "during" snapshot (all rows are drawn by frame 7); frames after the display of the "after" snapshot
CARD_LATE, ABILITY_LATE = 20, 170
HUD_ROWS = list(range(0x80)) + list(range(0x400, 0x480))      # Tile rows 0 to 3 of both pages
def lines_of(key):
    return [text_to_tiles(line, f"strings.{key}", "text.yaml", CHARMAP) for line in TEXT["strings"][key].split("\n")]
CARD = lines_of(BOSS["title_card"])
ABILITY = lines_of(DYNAMITE["message"])
def expected_rows(lines):
    """{Tile row: the 32 Tiles of the screen's columns 0 to 31} of a block of `lines`, by the layout rule."""
    r0 = (15 - len(lines)) & 0xFE
    out = {}
    for k, tiles in enumerate(lines):
        c0 = 2 + (28 - len(tiles)) // 2
        row = [0] * 32
        row[c0:c0 + len(tiles)] = tiles
        out[r0 + 2 * k] = row
        out[r0 + 2 * k + 1] = [0] * 32
    return out
def screen_row(nt, cam, row):
    """The Tiles of the screen's 32 columns in nametable row `row`, from the Camera values (stream_cam_x, stream_cam_nt) of the snapshot."""
    off = (cam[0] & 0xE0) >> 3
    out = []
    for c in range(32):
        t = off + c
        page = (cam[1] ^ (t >> 5)) & 1
        out.append(nt[page * 0x400 + row * 32 + (t & 31)])
    return out
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("message_screen")
    assert build_project(PROJECT, root / "build", message=True) == 0
    out = root / "build" / "message_demo-message"
    prelude = f"local FROZEN, DURING_AT, LATE_AT_CARD, LATE_AT_ABILITY, AFTER_WAIT, ABILITY_ID = {FROZEN}, {DURING_AT}, {CARD_LATE}, {ABILITY_LATE}, {AFTER_WAIT}, {DYNAMITE['id']}\n"
    result = run_rom(out / "message_demo-message.nes", load_symbols(out / "message_demo-message.lbl"), prelude + (HARNESS_DIR / "lua" / "message_screen.lua").read_text(), timeout_s=280, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
def frames(run):
    out = []
    for item in run.info["s"].split(";"):
        st, x, y, lag, timer, seen, mask, gates = item.split(":")
        out.append({"st": int(st), "x": x, "y": y, "lag": int(lag), "timer": int(timer), "seen": int(seen), "mask": int(mask), "gates": int(gates)})
    return out
def windows(run):
    """The runs of consecutive frozen frames: (first index, index after the last)."""
    out, start = [], None
    for i, f in enumerate(frames(run) + [{"st": 0}]):
        if f["st"] == FROZEN and start is None:
            start = i
        elif f["st"] != FROZEN and start is not None:
            out.append((start, i))
            start = None
    return out
def snap(run, d, when):
    return bytes.fromhex(run.info[f"nt_{d}_{when}"]), [int(v) for v in run.info[f"cam_{d}_{when}"].split(",")]
def test_the_model_itself():
    assert [len(l) for l in CARD] == [len("THE WARDEN"), len("GUARD OF THE ANNEX")] and [len(l) for l in ABILITY] == [18, 19, 24]
    assert (15 - 2) & 0xFE == 12 and (15 - 3) & 0xFE == 12 and (15 - 1) & 0xFE == 14
    assert set(expected_rows(ABILITY)) == {12, 13, 14, 15, 16, 17} and all(3 <= r <= 26 for r in expected_rows(ABILITY))
    assert BOSS["title_card_frames"] == 30 and DYNAMITE["id"] == 3
@emulator
def test_two_displays_happen_the_card_first_then_the_ability_message(run):
    assert len(windows(run)) == 2, windows(run)
@emulator
@pytest.mark.parametrize("d, lines", [(1, CARD), (2, ABILITY)])
def test_the_drawn_tiles_equal_the_text_at_the_centred_place(run, d, lines):
    for when in ("during", "late"):
        nt, cam = snap(run, d, when)
        for row, tiles in expected_rows(lines).items():
            assert screen_row(nt, cam, row) == tiles, (d, when, row)
@emulator
@pytest.mark.parametrize("d, display", [(1, None), (2, ABILITY_FRAMES)])
def test_the_player_is_frozen_for_the_whole_display_and_moves_again_after(run, d, display):
    fr, (a, b) = frames(run), windows(run)[d - 1]
    shown = fr[a:b]
    assert all((f["x"], f["y"]) == (shown[0]["x"], shown[0]["y"]) for f in shown)           # position (three bytes of each axis); every frame of the window is PH_ST_FROZEN
    assert fr[a - 1]["st"] != FROZEN and fr[b]["st"] != FROZEN
    if display is None:                                         # the card: boss_frame runs each frame until boss_timer is out and clears BS_CARD (the sample after each frame has the timer one lower)
        assert shown[0]["timer"] == BOSS["title_card_frames"] - 1 and shown[0]["seen"] & BS_CARD
        display = next(i for i, f in enumerate(shown) if not f["seen"] & BS_CARD) + 1
        assert display == BOSS["title_card_frames"], display
    assert display <= len(shown) <= display + 21, (len(shown), display)                      # then the redraw of at most 18 columns and the palette, still frozen
    assert (fr[b + 10]["x"], fr[b + 10]["y"]) != (shown[0]["x"], shown[0]["y"])            # RIGHT is held: the Player walks (or falls) again after the display
ROOM_ROWS = list(range(0x80, 0x400)) + list(range(0x480, 0x800))
BOSS_BAR = ({2 * 32 + c for c in range(12, 22)} | {3 * 32 + c for c in (*range(6, 10), *range(12, 22))})     # the HUD cells that the game itself fills in once the card is over (task 13A.12 layout, hud.yaml): the Health bar (row 2, columns 12 to 21), the label BOSS (row 3, columns 6 to 9) and the Boss bar (row 3, columns 12 to 21)
ICON_CELL = {3 * 32 + 7}                                                # the Dynamite's icon (row 3, column 7: hud.yaml), drawn by the grant
@emulator
@pytest.mark.parametrize("d, hud_after", [(1, BOSS_BAR), (2, ICON_CELL)])
def test_the_room_is_as_before_after_the_display_and_the_hud_band_never_changes(run, d, hud_after):
    before, _ = snap(run, d, "before")
    after, _ = snap(run, d, "after")
    for when in ("during", "late"):
        shown, _ = snap(run, d, when)
        assert all(shown[i] == before[i] for i in HUD_ROWS), (d, when)          # the HUD band does not change while the message shows
        assert any(shown[i] != before[i] for i in ROOM_ROWS)                    # the display did change the Room's rows
    assert {i for i in HUD_ROWS if after[i] != before[i]} <= hud_after           # after it, the HUD changes only where the game's own updates (frozen meanwhile) draw
    if d == 2:
        assert all(after[i] == before[i] for i in ROOM_ROWS)                    # the Room is as it was
    else:                                                                       # the card is the first thing the ROM shows: the Room is still being drawn at its "before" frame (blank cells), and settled when the second display starts
        later, _ = snap(run, 2, "before")
        assert all(after[i] == later[i] for i in ROOM_ROWS)
        assert all(after[i] == before[i] or before[i] == 0 for i in ROOM_ROWS)
@emulator
def test_no_frame_of_a_display_lags(run):
    fr = frames(run)
    for a, b in windows(run):
        assert not any(f["lag"] for f in fr[a:b]), (a, b)
@emulator
def test_the_pickup_is_the_real_ability_path(run):
    fr = frames(run)
    a, b = windows(run)[1]
    assert not fr[a - 1]["mask"] & (1 << DYNAMITE["id"])
    assert fr[b]["mask"] & (1 << DYNAMITE["id"])                # item_apply granted the Dynamite (ability_grant)
# ---- the Message_Screen in a scrolled Room (task 13.5 part F follow-up) ----------------------------------------------------------------------------------------------------------------------
# `cellar` of games/message_demo is a Horizontal_Scrolling Room of 32 Metatile columns. The Player walks there through the Door of yard (message_door's route) and on to the right until the Camera is at 50 pixels or more, a value that
# is not a multiple of 32 (the text rows start at the Camera x rounded down to 32: here 32, so 18 pixels left of the Camera). The Lasso message is then shown through the loop's test action 10 (message_ability).
SCROLL_MIN, SCROLL_FROM, SCROLL_TO = 50, 40, 64
LASSO = next(a for a in yaml.safe_load((CONFIG / "abilities.yaml").read_text())["abilities"] if a["name"] == "Lasso")
LASSO_LINES = lines_of(LASSO["message"])
YARD_DOOR = next(o for l in json.loads((PROJECT / "maps" / "yard.json").read_text())["layers"] if l["type"] == "objectgroup" for o in l["objects"] if o["name"] == "gate")
SCROLL_DURING_AT, SCROLL_LATE_AT, SCROLL_AFTER = 12, 170, 4
@pytest.fixture(scope="module")
def scroll_run(tmp_path_factory):
    root = tmp_path_factory.mktemp("message_scroll")
    assert build_project(PROJECT, root / "build", message=True) == 0
    out = root / "build" / "message_demo-message"
    prelude = f"local FROZEN, DURING_AT, LATE_AT, AFTER_WAIT, LASSO_ID, DOOR_X, SCROLL_MIN = {FROZEN}, {SCROLL_DURING_AT}, {SCROLL_LATE_AT}, {SCROLL_AFTER}, {LASSO['id']}, {YARD_DOOR['x'] + 6}, {SCROLL_MIN}\n"
    result = run_rom(out / "message_demo-message.nes", load_symbols(out / "message_demo-message.lbl"), prelude + (HARNESS_DIR / "lua" / "message_scroll.lua").read_text(), timeout_s=280, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
def scroll_frames(run):
    out = []
    for item in run.info["s"].split(";"):
        st, x, y, lag = item.split(":")
        out.append({"st": int(st), "x": x, "y": y, "lag": int(lag)})
    return out
def scroll_snap(run, when):
    return bytes.fromhex(run.info[f"nt_{when}"]), [int(v) for v in run.info[f"cam_{when}"].split(",")]
def test_the_scroll_model():
    assert [len(l) for l in LASSO_LINES] == [5]
    assert SCROLL_FROM <= SCROLL_MIN < SCROLL_TO and SCROLL_MIN % 32 != 0
@emulator
def test_in_a_scrolled_room_the_text_is_drawn_at_the_centred_place(scroll_run):
    for when in ("during", "late"):
        nt, cam = scroll_snap(scroll_run, when)
        assert SCROLL_FROM <= cam[2] < SCROLL_TO and cam[2] % 32 != 0 and cam[3] == 32 and cam[0] == cam[2] % 256 & 0xE0, cam      # the Camera is moved to the rounded x for the display; rl_cam keeps the real one
        for row, tiles in expected_rows(LASSO_LINES).items():
            assert screen_row(nt, cam, row) == tiles, (when, row)
@emulator
def test_in_a_scrolled_room_the_room_is_as_before_and_the_hud_band_never_changes(scroll_run):
    before, _ = scroll_snap(scroll_run, "before")
    cam0 = [int(v) for v in scroll_run.info["cam_start"].split(",")]                                                   # the Camera as the Player's walk left it, before the action
    assert SCROLL_FROM <= cam0[2] < SCROLL_TO and cam0[2] % 32 != 0 and cam0[0] == cam0[2] % 256, cam0
    for when in ("during", "late"):
        shown, _ = scroll_snap(scroll_run, when)
        assert all(shown[i] == before[i] for i in HUD_ROWS), when
        assert any(shown[i] != before[i] for i in ROOM_ROWS)
    after, camA = scroll_snap(scroll_run, "after")
    assert all(after[i] == before[i] for i in range(0x800)), [i for i in range(0x800) if after[i] != before[i]][:20]       # both nametables, the visible columns and the loaded off-screen ones, and the HUD band
    assert camA[2] - cam0[2] < 4 and camA[1] == cam0[1]
@emulator
def test_in_a_scrolled_room_the_player_is_frozen_and_moves_after_and_no_frame_lags(scroll_run):
    fr = scroll_frames(scroll_run)
    a = next(i for i, f in enumerate(fr) if f["st"] == FROZEN)
    b = next(i for i in range(a, len(fr)) if fr[i]["st"] != FROZEN)
    shown = fr[a:b]
    assert all((f["x"], f["y"]) == (shown[0]["x"], shown[0]["y"]) for f in shown)
    assert ABILITY_FRAMES <= len(shown) <= ABILITY_FRAMES + 21, len(shown)
    assert any((f["x"], f["y"]) != (shown[0]["x"], shown[0]["y"]) for f in fr[b:b + 3])
    assert not any(f["lag"] for f in shown)
