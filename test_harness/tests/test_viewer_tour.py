"""Task 7.9, part C: the Room loader and the automatic tour of the view-only ROM (R1.3, R2.2, R2.3 to R2.6, R5.4, R5.5, R9.1, R14.20).

The template ROM is built, run in headless Mesen for a whole tour and the nametables are dumped for the first screen and the last screen of every
Room (lua/viewer_tour.lua). They are compared with the Metatile_Map as a Python reference draws it through the Metatile_Table (tiles and attribute
bytes), using the models of the spike's Room tests (harness/ring.py for the Vertical_Scrolling ring). The reference reads the Room blobs and the
Metatile_Table from the Build_Tool's data files, not from the ROM, so a bug in the Engine's reader cannot hide behind a wrong copy.
Also checked: the palettes against areas.yaml, the HUD Room index text, the order of the tour (0, 1, 2, 0), the 300 frame hold, START and SELECT,
no lag frame, the PPU scroll check (HUD unscrolled, Playfield scroll = Camera) on every frame, and the same for a second Game_Project whose Rooms
are bigger (a Vertical_Scrolling Room of 120 Metatile rows makes the ring wrap, so the second split runs).
Needs cc65 and Mesen like the other harness tests."""
import shutil
import sys
from pathlib import Path

import pytest
import yaml
from harness import load_symbols, ring, run_rom
from nesbuild.build import build_project
from nesbuild.codegen import HUD_DEFAULT_PALETTE
from nesbuild.rooms import decode_room_blob

HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
TEMPLATE = REPO / "games" / "template"
sys.path.insert(0, str(REPO / "build_tool" / "scripts"))
LIB_CHECK = (HARNESS_DIR / "lua" / "scroll_check.lua").read_text()
TOUR = (HARNESS_DIR / "lua" / "viewer_tour.lua").read_text()
emulator = pytest.mark.emulator

HUD_STRIPE = 0x7E
PAD_START, PAD_SELECT = 0x10, 0x20
AREA_R0, AREA_R1 = 8, 10


class Built:
    """A built game: its ROM, symbols, project directory and the tables the build wrote."""

    def __init__(self, project: Path, root: Path):
        assert build_project(project, root / "build") == 0
        self.out = root / "build" / project.name
        self.project = project
        self.rom = self.out / "template.nes"
        self.sym = load_symbols(self.out / "template.lbl")
        areas = yaml.safe_load((project / "config" / "areas.yaml").read_text())["areas"]
        self.area = areas[0]
        self.rooms = [decode_room_blob((self.out / "data" / f"room_{name}.bin").read_bytes()) for name in self.area["rooms"]]
        table = (self.out / "data" / "metatile_table.bin").read_bytes()
        self.tl, self.tr, self.bl, self.br = (table[i * 256:(i + 1) * 256] for i in range(4))
        self.props = table[1024:]

    def palette(self, metatile: int) -> int:
        return (self.props[metatile] >> 3) & 3


@pytest.fixture(scope="module")
def template(tmp_path_factory):
    return Built(TEMPLATE, tmp_path_factory.mktemp("template"))


@pytest.fixture(scope="module")
def second(tmp_path_factory):
    import make_template
    root = tmp_path_factory.mktemp("second")
    game = root / "second_game"
    shutil.copytree(TEMPLATE, game)
    make_template.write_maps(game, 100, 120)      # the generator still writes 13-row Rooms: trim them as the project was (task 30.7), then put back the config the trim moved
    import trim_room_row
    assert trim_room_row.trim_project(game) == []
    shutil.copy(TEMPLATE / "config" / "starting_state.yaml", game / "config" / "starting_state.yaml")
    return Built(game, root)


# ---------------------------------------------------------------------------------------------- the Python reference

def _hud_errors(built: Built, nt: bytes, index: int) -> list[str]:
    errors = []
    text = {2 + i: ord(c) - 32 for i, c in enumerate(f"ROOM {index}")}
    for row in range(4):
        for col in range(32):
            want = 0 if row == 2 else HUD_STRIPE + (col & 1)
            if row == 2:
                want = text.get(col, 0)
            if nt[row * 32 + col] != want:
                errors.append(f"HUD tile row {row} column {col}: {nt[row * 32 + col]}, want {want}")
    if nt[0x3C0:0x3C8] != b"\xff" * 8:
        errors.append(f"HUD attribute row {nt[0x3C0:0x3C8].hex()}")
    return errors


def _horizontal_errors(built: Built, room: dict, nt: bytes, cam: int) -> list[str]:
    """Metatile columns first .. first + 16 (the visible ones and the one ahead) of a Horizontal_Scrolling or Non_Scrolling Room."""
    w, h, m = room["header"]["width"], room["header"]["height"], room["map"]
    errors = []
    first = cam // 16
    for c in range(first, min(first + 17, w)):
        q = c & 31
        base = (q >> 4) * 0x400
        for r in range(12):
            idx = m[r * w + c]
            for sy, sx, arr in ((0, 0, built.tl), (0, 1, built.tr), (1, 0, built.bl), (1, 1, built.br)):
                at = base + (6 + 2 * r + sy) * 32 + (q & 15) * 2 + sx
                if nt[at] != arr[idx]:
                    errors.append(f"tile of column {c} row {r}: {nt[at]}, want {arr[idx]}")
        cp = c & ~1
        for k in range(1, 8):
            r0 = 2 * k - 3                  # task 30: attribute row k covers tile rows 4k to 4k + 3; Metatile row r is tile rows 6 + 2r and 7 + 2r; row 0 is the lower half of k = 1
            want = 0x0F if k == 1 else 0    # the upper half of k = 1 is the HUD_Band's last two tile rows: palette 3
            for dy in (0, 1):
                for dx in (0, 1):
                    r, cc = r0 + dy, cp + dx
                    if 0 <= r < 12 and cc < w:
                        want |= built.palette(m[r * w + cc]) << (2 * (dx + 2 * dy))
            at = base + 0x3C0 + k * 8 + (q & 15) // 2
            if nt[at] != want:
                errors.append(f"attribute byte of columns {cp},{cp + 1} attribute row {k}: {nt[at]:02x}, want {want:02x}")
    return errors


def _vertical_errors(built: Built, room: dict, nt: bytes, cam: int) -> list[str]:
    w, h, m = 16, room["header"]["height"], room["map"]
    errors = []
    for r in range(cam // 16, min(cam // 16 + 13, h)):
        s = r % ring.RING_SLOTS
        a0 = ring.slot_address(s) - 0x2000
        for i in range(16):
            idx = m[r * w + i]
            for sy, sx, arr in ((0, 0, built.tl), (0, 1, built.tr), (1, 0, built.bl), (1, 1, built.br)):
                if nt[a0 + sy * 32 + 2 * i + sx] != arr[idx]:
                    errors.append(f"tile of row {r} metatile {i}: {nt[a0 + sy * 32 + 2 * i + sx]}, want {arr[idx]}")
        _, _, half = ring.attribute_row(s)
        p = ring.partner_slot(s)
        other = None if p == ring.NO_PARTNER else (r + 1 if p > s else r - 1)
        if other is not None and not 0 <= other < h:
            other = None
        top, bottom = (r, other) if half == 0 else (other, r)
        for j in range(8):
            want = 0
            for dy, row in ((0, top), (1, bottom)):
                if row is None:
                    continue
                for dx in (0, 1):
                    want |= built.palette(m[row * w + 2 * j + dx]) << (2 * (dx + 2 * dy))
            if s == 0:
                want |= 0x0F                # slot 0 is the lower half of attribute row 1: the upper half is the HUD_Band (palette 3)
            at = ring.attribute_address(s) - 0x2000 + j
            if nt[at] != want:
                errors.append(f"attribute byte {j} of row {r} (slot {s}): {nt[at]:02x}, want {want:02x}")
    return errors


def _palette_errors(built: Built, pal: bytes) -> list[str]:
    a = built.area
    bg = [b for p in a["background_palettes"] for b in (a["backdrop"], *p)]
    sprite = [b for p in a["sprite_palettes"] for b in (a["backdrop"], *p)]
    hud = [a["backdrop"], *(yaml.safe_load((built.project / "config" / "hud.yaml").read_text()).get("palette") or HUD_DEFAULT_PALETTE)]   # R45.28
    want = bytes(bg + hud + sprite)
    return [] if pal == want else [f"palettes {pal.hex()}, want {want.hex()}"]


def _parse_snapshot(value: str):
    cam, nt, pal = value.split(":")
    return int(cam), bytes.fromhex(nt), bytes.fromhex(pal)


def run_tour(built: Built, frames: int, **kwargs):
    body = f"TOUR_FRAMES = {frames}\n" + LIB_CHECK + "\n" + TOUR
    # allow_lag: a Direct_Load runs with the NMI off for several frames, so the main loop's frame is longer than one NMI interval by design; the
    # script checks lag_count itself, and the runner's own over-interval count is compared with the number of loads below.
    return run_rom(built.rom, built.sym, body, timeout_s=280, allow_lag=True)


def check_tour(built: Built, result, order: list[int]):
    assert result.ok, (result.failed, result.output[-1500:])
    loads = {int(k[4:]): v.split("|") for k, v in result.info.items() if k.startswith("load") and k[4:].isdigit()}
    assert [int(loads[n][2]) for n in sorted(loads)] == order
    expect_types = {n: built.rooms[int(loads[n][2])]["header"]["type"] for n in loads}
    for n, v in loads.items():
        assert int(v[3]) == expect_types[n]
        assert int(v[6]) == 0                                  # no lag frame before any load
    assert int(result.info["measure_over_frames"]) == len(loads)       # only the Direct_Loads take longer than one frame
    for n in sorted(loads):
        index = int(loads[n][2])
        room = built.rooms[index]
        kinds = ["first"] + (["last"] if room["header"]["type"] != 0 and (n < max(loads) or f"last{n}" in result.info) else [])
        for kind in kinds:
            cam, nt, pal = _parse_snapshot(result.info[f"{kind}{n}"])
            head = room["header"]
            if kind == "first":
                assert cam == 0
            elif head["type"] == 1:
                assert cam == head["width"] * 16 - 256
            else:
                assert cam == head["height"] * 16 - 192
            errors = _hud_errors(built, nt, index) + _palette_errors(built, pal)
            errors += (_vertical_errors if head["type"] == 2 else _horizontal_errors)(built, room, nt, cam)
            assert errors == [], (f"load {n} Room {index} {kind} screen", len(errors), errors[:6])
    return loads


@emulator
def test_the_template_tour_draws_every_room_and_visits_0_1_2_and_returns_to_0(template):
    result = run_tour(template, 1650)
    loads = check_tour(template, result, [0, 1, 2, 0])
    assert [t["header"]["type"] for t in template.rooms] == [1, 2, 0]          # Horizontal, Vertical, Non_Scrolling


@emulator
def test_a_non_scrolling_room_stays_300_frames_and_the_scrolling_ones_scroll_to_their_end(template):
    result = run_tour(template, 1650)
    loads = {int(k[4:]): v.split("|") for k, v in result.info.items() if k.startswith("load") and k[4:].isdigit()}
    frames = {n: int(v[1]) for n, v in loads.items()}
    assert frames[4] - frames[3] == 300                       # Room 2 (Non_Scrolling)
    assert frames[2] - frames[1] == 60 + 512 + 60 + 0 or abs(frames[2] - frames[1] - 632) <= 1      # Room 0: 60 hold, 512 px at 1 px a frame, 60 hold
    assert abs(frames[3] - frames[2] - (60 + 448 + 60)) <= 1  # Room 1


@emulator
def test_the_second_game_project_with_bigger_rooms_is_drawn_too_and_the_ring_wraps(second):
    heads = [r["header"] for r in second.rooms]
    assert [(h["type"], h["width"], h["height"]) for h in heads] == [(1, 100, 12), (2, 16, 120), (0, 16, 12)]
    result = run_tour(second, 3750)
    check_tour(second, result, [0, 1, 2, 0])


def _recording(frames: int, presses: dict[int, int]) -> list[int]:
    rec = [0] * frames
    for start, button in presses.items():
        for f in range(start, start + 3):
            rec[f] = button
    return rec


@emulator
def test_start_pauses_and_unpauses_and_select_skips_to_the_next_room_and_wraps(template):
    frames = 700
    # frame 100 START (pause), 200 START (unpause), 300 SELECT (-> Room 1), 330 SELECT (-> 2), 360 SELECT (-> 0), 400 START (pause), 420 SELECT (skip while paused)
    rec = _recording(frames, {100: PAD_START, 200: PAD_START, 300: PAD_SELECT, 330: PAD_SELECT, 360: PAD_SELECT, 400: PAD_START, 420: PAD_SELECT})
    body = LIB_CHECK + "\n" + """
local seen = {}
local function at(n, fn) at_frame(n, function() fn(); end) end
at(95, function() seen.cam95 = rd16("rl_cam"); seen.frames95 = rd16("viewer_frames") end)
at(120, function() seen.paused120 = rd8("viewer_paused"); seen.cam120 = rd16("rl_cam"); seen.frames120 = rd16("viewer_frames") end)
at(195, function() seen.cam195 = rd16("rl_cam"); seen.frames195 = rd16("viewer_frames") end)
at(205, function() seen.paused205 = rd8("viewer_paused") end)
at(260, function() seen.cam260 = rd16("rl_cam") end)
at(310, function() seen.room310 = rd8("rl_index"); seen.cam310 = rd16("rl_cam"); seen.phase310 = rd8("viewer_phase"); seen.loads310 = rd8("rl_loads") end)
at(340, function() seen.room340 = rd8("rl_index") end)
at(370, function() seen.room370 = rd8("rl_index") end)
at(410, function() seen.paused410 = rd8("viewer_paused"); seen.cam410 = rd16("rl_cam") end)
at(430, function() seen.room430 = rd8("rl_index"); seen.paused430 = rd8("viewer_paused"); seen.cam430 = rd16("rl_cam") end)
at(450, function() seen.cam450 = rd16("rl_cam") end)
at(""" + str(frames) + """, function()
  for k, v in pairs(seen) do info("seen_" .. k, v) end
  expect_eq("no lag frame", rd8("lag_count"), 0)
  finish()
end)
"""
    r = run_rom(template.rom, template.sym, body, recording=rec, timeout_s=120, allow_lag=True)
    assert r.ok, (r.failed, r.output[-800:])
    s = {k[5:]: int(v) for k, v in r.info.items() if k.startswith("seen_")}
    assert s["cam95"] > 0 and s["paused120"] == 1                   # the tour was scrolling; START paused it
    assert s["cam120"] <= s["cam95"] + 10 and s["cam195"] == s["cam120"]      # no movement in the 75 frames of the pause
    assert s["frames195"] > s["frames120"]                           # the main loop kept running
    assert s["paused205"] == 0 and s["cam260"] > s["cam195"]         # START again: scrolling resumes
    assert (s["room310"], s["cam310"], s["phase310"]) == (1, 0, 0)   # SELECT: Direct_Load of Room 1 at once
    assert s["room340"] == 2 and s["room370"] == 0                   # 1 -> 2 -> back to Room 0
    assert s["paused410"] == 1 and s["room430"] == 1 and s["paused430"] == 1       # SELECT works while paused
    assert s["cam450"] == s["cam430"] == 0                           # and the new Room stays put until START
