"""Task 15A.1: the Message_Popup probe (`nesbuild build games/popup_world --popup`; engine/src/popup.c, popup_a.s, the IRQ chain of split.s; docs/engineering-notes/task-15a/15A.1-popup-probe.md).
SELECT opens a popup of 1, 2 or 3 lines over the visible Room, SELECT closes it. Runs (test_harness/lua/popup_probe.lua, headless):
  * a Horizontal_Scrolling Room (Room start) at 12 Camera positions, and a Vertical_Scrolling Room (Room climb, three entry points, 8 positions each, standing and in the air),
  * per popup the Lua script takes the picture (emu.takeScreenshot), the nametables and the palettes at: before (the frame SELECT is seen), open (mid-draw), shown, closing (mid-restore), off (the chain is off,
    the Room restored, the Player still frozen).
The pictures are compared pixel for pixel with test_harness/harness/popup_model.py (nametables + CHR + palettes + Camera, Sprites masked). Long tests: none (every run takes a few seconds)."""
from __future__ import annotations
import io
import shutil
from pathlib import Path
import pytest
import yaml
from PIL import Image
from harness import load_symbols, run_rom
from harness.popup_model import render, rom_chr, sprite_mask
from nesbuild.build import build_project
from nesbuild.charmap import charmap_of, text_to_tiles

HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
PROJECT = REPO / "games" / "popup_world"
emulator = pytest.mark.emulator
T_TL, T_TR, T_BL, T_BR, T_SIDE, T_RULE = 120, 121, 122, 123, 124, 125      # the border Tiles (task 15A.2): the corners, the side Tile (screen columns 2 and 29) and the rule Tile
TEXT_FIRST, TEXT_WIDTH = 3, 26                                               # the text sits in screen columns 3 to 28
H_STOPS = [0, 40, 60, 33, 80, 47, 29, 71, 53, 100, 37, 22]            # frames of RIGHT between two popups of the Horizontal run
V_STOPS = [{"stand": True}, {"jump": 0}, {"jump": 3}, {"jump": 6}, {"jump": 9}, {"jump": 12}, {"jump": 16}, {"jump": 20}]
V_ENTRIES = [(48, 584), (48, 380), (48, 150)]
SETTLE = 20
VARS = ("cam_x cam_y cam_nt state top h off lines text u p_off run r0 r1 rl_cam rl_ring vert ph_state rl_type camera_y camera_nt camera_x pr1 pcx pcy pcnt").split()


def lua(name):
    return (HARNESS_DIR / "lua" / name).read_text()


def stops_lua(route):
    if route == "h":
        return "{" + ",".join(f"{{walk={w}}}" for w in H_STOPS) + "}"
    return "{" + ",".join("{" + ("stand=true" if s.get("stand") else f"jump={s['jump']}") + "}" for s in V_STOPS) + "}"


class Run:
    def __init__(self, result, rom, vertical):
        self.info, self.vertical, self.result = result.info, vertical, result
        self.chr = rom_chr(rom)
        n = 1
        self.sessions = []
        while f"p{n}_shown_vars" in self.info:
            self.sessions.append(n)
            n += 1

    def vars(self, n, tag):
        return dict(zip(VARS, (int(v) for v in self.info[f"p{n}_{tag}_vars"].split(","))))

    def png(self, n, tag):
        im = Image.open(io.BytesIO(bytes.fromhex(self.info[f"p{n}_{tag}_png"]))).convert("RGB")
        return [[im.getpixel((x, y)) for x in range(256)] for y in range(240)]

    def nt(self, n, tag):
        return bytes.fromhex(self.info[f"p{n}_{tag}_nt"])

    def pal(self, n, tag):
        return bytes.fromhex(self.info[f"p{n}_{tag}_pal"])

    def oam(self, n, tag):
        return bytes.fromhex(self.info[f"p{n}_{tag}_oam"])

    def band(self, n):
        """(first scanline, scanline after the last) of the box of popup n, from the shown frame."""
        v = self.vars(n, "shown")
        top = 48 + v["p_off"] + 8 * v["u"]
        return top, top + 8 * v["h"]


def run_project(project, build_root, route):
    assert build_project(project, build_root, popup=True) == 0
    out = build_root / f"{project.name}-popup"
    rom = out / "popup_world-popup.nes"
    prelude = f"ROUTE = '{route}'\nSTOPS = {stops_lua(route)}\nSETTLE = {SETTLE}\n"
    result = run_rom(rom, load_symbols(out / "popup_world-popup.lbl"), prelude + lua("popup_probe.lua"), save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return Run(result, rom, route == "v")


def v_project(root, entry):
    dst = root / "popup_world"
    shutil.copytree(PROJECT, dst)
    (dst / "config" / "starting_state.yaml").write_text(f"room: climb\nentry_x: {entry[0]}\nentry_y: {entry[1]}\nmax_health: 20\nmain_weapon: short_blade\n")
    return dst


@pytest.fixture(scope="module")
def h_run(tmp_path_factory):
    return run_project(PROJECT, tmp_path_factory.mktemp("popup_h") / "build", "h")


@pytest.fixture(scope="module")
def v_runs(tmp_path_factory):
    runs = []
    for entry in V_ENTRIES:
        root = tmp_path_factory.mktemp(f"popup_v{entry[1]}")
        runs.append(run_project(v_project(root, entry), root / "build", "v"))
    return runs


@pytest.fixture(scope="module")
def all_runs(h_run, v_runs):
    return [h_run, *v_runs]


@pytest.fixture(scope="module")
def colours():
    return {}                                         # NES colour -> RGB, filled by the pixel checks and checked for consistency


def texts():
    text = yaml.safe_load((PROJECT / "config" / "text.yaml").read_text())
    cmap = charmap_of({"text.yaml": text})
    out = []
    for key, value in text["strings"].items():
        out.append([text_to_tiles(line, f"strings.{key}", "text.yaml", cmap) for line in str(value).split("\n")])
    return out


ROW_OF_LINE = {1: (1,), 2: (2, 4), 3: (1, 3, 5)}


def expected_cells(v):
    """{offset in the nametable dump: Tile or Attribute_Table byte} of the box of the popup with variables `v` (popup.c)."""
    lines, h, top, off, vert = texts()[v["text"]], v["h"], v["top"], v["off"], v["vert"]
    ncell = 32 if vert else 33
    ntbit = v["cam_nt"] & 1
    cells = {}

    def row_base(t):
        return ((ntbit << 10) + (6 + t) * 32) if t < 24 else (0x800 + (t - 24) * 32)

    for r in range(h):
        row = [0] * ncell                                                    # the cells outside the border (screen columns 0, 1, 30 on) hold Tile 0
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
            col = (off + k) & 31
            cells[(row_base(top + r) ^ (page_flip << 10)) + col] = row[k]
    groups = 8 if vert else 9
    for a in range(h // 4):
        t = top + 4 * a
        base = ((ntbit << 10) + 0x3C0 + (((6 + t) >> 2) << 3)) if t < 24 else (0x800 + 0x3C0 + (((t - 24) >> 2) << 3))
        for g in range(groups):
            gi = (off >> 2) + g
            cells[(base ^ (((gi >> 3) & 1) << 10)) + (gi & 7)] = 0xFF
    return cells


def compare(run, n, tag, nt, hidden, colours, band, vars_tag=None):
    """The picture of snapshot `tag` of popup n against the model; returns the number of unmasked pixels compared."""
    v = run.vars(n, vars_tag or tag)
    cam = (v["pcx"], v["pcy"], v["pcnt"])
    model = render(nt, run.pal(n, tag), cam, run.vertical, run.chr, v["r0"], v["pr1"], band=band, hidden=hidden)
    shot = run.png(n, tag)
    masked = sprite_mask(run.oam(n, tag))
    bad, seen = [], 0
    for y in range(240):
        for x in range(256):
            if (x, y) in masked:
                continue
            seen += 1
            nes, rgb = model[y][x], shot[y][x]
            if colours.setdefault(nes, rgb) != rgb:
                bad.append((x, y, nes, rgb, colours[nes]))
    assert not bad, (n, tag, len(bad), bad[:6])
    return seen


@emulator
def test_the_box_cells_and_attribute_bytes_are_the_expected_tiles_in_every_popup(all_runs):
    """1 to 3 lines of the font, the two frame Tiles, the fill Tile 0 and palette 3 in the nametable cells that the Camera shows; every other cell is what it was before the popup."""
    lines_seen = set()
    for run in all_runs:
        assert len(run.sessions) >= 8
        for n in run.sessions:
            v = run.vars(n, "shown")
            lines_seen.add(v["lines"])
            shown, before = run.nt(n, "shown"), run.nt(n, "before")
            want = expected_cells(v)
            want.update({o + (0x400 if run.vertical else 0x800): t for o, t in list(want.items())})                 # the mirrors of the dump: $2400 = $2000 and $2C00 = $2800 in a Vertical Room, $2800 = $2000 and $2C00 = $2400 in a Horizontal one
            assert all(shown[o] == t for o, t in want.items()), (n, [(hex(o), shown[o], t) for o, t in want.items() if shown[o] != t][:6])
            assert [o for o in range(4096) if shown[o] != before[o] and o not in want] == [], n
    assert lines_seen == {1, 2, 3}


@emulator
def test_the_picture_matches_the_model_in_every_state_of_every_popup(all_runs, colours):
    """shown: the HUD bank in the scanlines of the box and the Area bank everywhere else; open and closing: the box scanlines show the backdrop only; off: the Room as it was."""
    compared = 0
    for run in all_runs:
        for n in run.sessions:
            band = run.band(n)
            shown_nt = run.nt(n, "shown")
            compared += compare(run, n, "shown", shown_nt, False, colours, band)
            compared += compare(run, n, "open", shown_nt, True, colours, band)
            compared += compare(run, n, "closing", shown_nt, True, colours, band)
            compared += compare(run, n, "off", run.nt(n, "off"), False, colours, None)
    assert compared > 8 * 4 * 3 * 40000
    rgb = list(colours.values())
    assert len(set(rgb)) == len(rgb), colours                              # no two NES colours of these palettes look alike: the colour check has teeth


@emulator
def test_the_box_edges_are_on_whole_tile_rows_of_the_camera(all_runs):
    """The first scanline of the box is the scanline of a Tile row start: 48 + (8 t - p) for the ring Tile row t of the band and the ring pixel p; the box is 4 or 8 Tile rows and whole Tile rows lie inside it."""
    vertical_offsets, wraps = set(), 0
    for run in all_runs:
        for n in run.sessions:
            v = run.vars(n, "shown")
            top, bottom = run.band(n)
            p = v["rl_ring"] if run.vertical else 0
            assert (48 + 8 * v["top"] - p) % 432 == top, (n, v)
            assert bottom - top == 8 * v["h"] and v["h"] == (4 if v["lines"] == 1 else 8) and 48 < top and bottom <= 240
            assert (top - 48 - v["p_off"]) % 8 == 0 and v["p_off"] == (-p) % 8
            if run.vertical:
                vertical_offsets.add(v["p_off"])
                wraps += v["cam_nt"] & 2 != 0 and v["cam_y"] >= 49
    assert len(vertical_offsets) >= 5 and 0 in vertical_offsets and wraps >= 6                            # Camera y that is not a multiple of 8, and the ring wrap inside the window


@emulator
def test_the_room_outside_the_box_and_the_hud_band_are_unchanged_by_the_popup(all_runs):
    """Outside the scanlines of the box every non-Sprite pixel of shown, open, closing and off is the pixel of the picture before the popup; the HUD band (scanlines 0 to 47) is equal in all of them."""
    compared = 0
    for run in all_runs:
        for n in run.sessions:
            top, bottom = run.band(n)
            ref = run.png(n, "off")
            for tag in ("shown", "open", "closing"):
                pic, masked = run.png(n, tag), sprite_mask(run.oam(n, tag)) | sprite_mask(run.oam(n, "off"))
                v, w = run.vars(n, tag), run.vars(n, "off")
                if v["pr1"] != w["pr1"]:
                    continue                                                    # the Tile_Animation moved on: the model check covers this picture
                for y in range(240):
                    if top <= y < bottom and tag != "off":
                        continue
                    for x in range(256):
                        if (x, y) not in masked:
                            assert pic[y][x] == ref[y][x], (n, tag, x, y)
                            compared += 1
            hud = run.png(n, "shown")[:48]
            assert hud == run.png(n, "off")[:48] == run.png(n, "closing")[:48]
    assert compared > 500000


@emulator
def test_popup_on_and_off_restores_the_room_cell_for_cell(all_runs):
    """The 4,096 bytes of nametable and the palettes after the popup are those of the frame the press was seen in, and in the Horizontal Room (the Player stands) the pictures are equal too."""
    for run in all_runs:
        for n in run.sessions:
            assert run.pal(n, "off") == run.pal(n, "before")
            before, off = run.nt(n, "before"), run.nt(n, "off")
            diff = [o for o in range(4096) if before[o] != off[o]]
            if run.vertical:
                assert diff == [], (n, [hex(o) for o in diff][:8])                    # queue_row writes the Room's own rows: every cell is as before
                continue
            cam_cell = run.vars(n, "off")["pcx"] >> 3
            for o in diff:
                # a Horizontal Room: queue_column also draws the Room columns just right of the 33 cells that the Camera shows (the same cells that the streaming draws when the Camera gets there)
                page, local = ((o >> 10) & 1, o & 0x3FF) if o < 0x800 else (((o - 0x800) >> 10) & 1, o & 0x3FF)
                if local < 0x3C0:
                    rel = (page * 32 + (local & 31) - cam_cell) % 64
                    assert 33 <= rel <= 38, (n, hex(o), rel)
                else:
                    rel = (page * 32 + (local & 7) * 4 - cam_cell) % 64
                    assert 28 <= rel <= 36, (n, hex(o), rel)
    h = all_runs[0]
    for n in h.sessions:
        # the Room's picture: the same Camera and the same Tile_Animation frame (it moves on during a popup: the torches), the nametables before and after the popup give the same 256 x 240 colours
        v = h.vars(n, "off")
        cam = (v["pcx"], v["pcy"], v["pcnt"])
        a = render(h.nt(n, "before"), h.pal(n, "before"), cam, False, h.chr, v["r0"], v["pr1"])
        b = render(h.nt(n, "off"), h.pal(n, "off"), cam, False, h.chr, v["r0"], v["pr1"])
        assert a == b, n


@emulator
def test_no_lag_frame_in_any_run_and_the_chain_ends_before_the_popup_is_idle(all_runs):
    for run in all_runs:
        assert run.info["measure_lag_frames"] == "0", (run.info["measure_lag_frames"], run.info.get("measure_lag_first_frame"))       # no lag frame (the boot load hands over with one wait_frame, 2026-12)
        assert run.info["measure_over_frames"] == "1" and run.info["measure_over_first_frame"] == "4"       # only the boot Room load (frame 4) is over one NMI interval
        frames = [f.split(":") for f in run.info["frames_log"].split(";")]
        assert len(frames) > 150 and all(f[5] == "0" for f in frames)                                             # lag_flag clear on every recorded frame
        for n in run.sessions:
            assert run.vars(n, "off")["run"] == 0 and run.vars(n, "after")["run"] == 0 and run.vars(n, "shown")["run"] == 1


@emulator
def test_the_irq_writes_end_before_dot_321_and_start_after_dot_256(all_runs):
    """The window writes (R0, PPUMASK, ring wrap inside the chain) in the horizontal blank: the start of the store 9 dots before the write, which is after dot 256, the instruction after it (the end of the store) before dot 321."""
    seen = set()
    for run in all_runs:
        for item in run.info["win"].split(";"):
            kind, rest = item.split("=")
            dmin, dmax, count, lines = rest.split(":")
            seen.add(kind)
            if kind.endswith("s"):
                assert int(dmin) + 9 >= 257, (kind, rest)                       # the store writes in its last cycle, 9 dots after its start
            else:
                assert int(dmax) <= 320, (kind, rest)
    assert {"R0s", "R0e", "MASKs", "MASKe", "WRAPs", "WRAPe", "HUDs", "HUDe"} <= seen


@emulator
def test_two_replays_have_equal_per_frame_hashes_and_pictures(h_run, v_runs, tmp_path):
    again = run_project(PROJECT, tmp_path / "build", "h")
    assert again.info["frames_log"] == h_run.info["frames_log"]
    for n in h_run.sessions:
        for tag in ("before", "open", "shown", "closing", "off", "after"):
            assert again.info[f"p{n}_{tag}_png"] == h_run.info[f"p{n}_{tag}_png"]
    root = tmp_path / "v"
    again_v = run_project(v_project(root, V_ENTRIES[1]), root / "build", "v")
    assert again_v.info["frames_log"] == v_runs[1].info["frames_log"]
    assert again_v.info["win"] == v_runs[1].info["win"]


@emulator
def test_the_cycles_of_a_popup_frame_and_of_its_irqs(all_runs):
    """popup_frame (entry to popup_end, interrupts left out) by state, and the IRQ cycles of a frame with the chain against one without (the figures of the engineering note)."""
    for run in all_runs:
        cost = {int(k): [int(x) for x in v.split(":")] for k, v in (item.split("=") for item in run.info["popcost"].split(";"))}
        draw = [v[0] for k, v in cost.items() if 100 <= k < 200]
        assert max(draw) <= 5000, draw                                           # a draw frame: one whole Tile row (5 to 8 runs of at most 12 cells; task 31.8, measured 4,445 at most; before: one run, 1,100)
        assert cost[0][0] <= 14000 and cost[200][0] <= 1300 and cost[300][0] <= 2500
        frames = [f.split(":") for f in run.info["frames_log"].split(";")]
        chain = [int(f[4]) for f in frames if f[2] == "1"]
        plain = [int(f[4]) for f in frames if f[2] == "0"]
        assert chain and plain
        assert max(chain) - min(plain) <= 700, (max(chain), min(plain))
# ---- Task 15A.2 part 1: the border (docs/spec-proposals/popup-border-15a.md, Option A) ----
def cell_offset(v, r, screen_col):
    """The offset in the nametable dump of the cell of band row r at screen column `screen_col` (the Camera's page and the next one for a Horizontal Room)."""
    t = v["top"] + r
    base = ((v["cam_nt"] & 1) << 10) + (6 + t) * 32 if t < 24 else 0x800 + (t - 24) * 32
    return (base ^ ((((v["off"] + screen_col) >> 5) & 1) << 10)) + ((v["off"] + screen_col) & 31)
@emulator
def test_the_side_tiles_are_in_screen_columns_2_and_29_and_the_cells_outside_the_border_hold_tile_0(all_runs):
    for run in all_runs:
        for n in run.sessions:
            v = run.vars(n, "shown")
            shown = run.nt(n, "shown")
            cols = 32 if run.vertical else 33
            for r in range(v["h"]):
                cell = lambda c: shown[cell_offset(v, r, c)]
                want = (T_TL, T_TR) if r == 0 else (T_BL, T_BR) if r == v["h"] - 1 else (T_SIDE, T_SIDE)
                assert (cell(2), cell(29)) == want, (n, r)
                assert [cell(c) for c in (0, 1, 30, 31, *([32] if cols == 33 else []))] == [0] * (4 + (cols == 33)), (n, r)
                if r in (0, v["h"] - 1):
                    assert [cell(c) for c in range(3, 29)] == [T_RULE] * 26, (n, r)
@emulator
def test_the_border_line_is_on_the_screen_in_columns_2_and_29_and_the_text_stays_inside_it(all_runs):
    """Pixels: in a blank or text row the side line is 2 pixels wide at x = 16 - fine X + 3 and 4 (and 232 - fine X + 3 and 4), white, with the black fill beside it; the text Tiles lie in screen columns 3 to 28."""
    checked = 0
    for run in all_runs:
        for n in run.sessions:
            v = run.vars(n, "shown")
            fx = 0 if run.vertical else v["pcx"] & 7
            shot = run.png(n, "shown")
            top, _bottom = run.band(n)
            for r in range(1, v["h"] - 1):
                y = top + 8 * r + 4
                for left in (16 - fx, 232 - fx):
                    line, beside = shot[y][left + 3], shot[y][left + 1]
                    assert shot[y][left + 4] == line and shot[y][left + 2] == beside and shot[y][left + 5] == beside and line != beside, (n, r, left)
                    checked += 1
    assert checked > 100
def test_the_probe_texts_fit_the_26_tiles_and_the_longest_line_is_exactly_26():
    widths = [len(row) for lines in texts() for row in lines]
    assert max(widths) == 26 and all(w <= 26 for w in widths)
def test_the_border_tiles_are_in_the_rom_and_the_stripes_are_still_the_stripes(tmp_path):
    from nesbuild.popup_frame import FRAME_TILES
    assert build_project(PROJECT, tmp_path, popup=True, out=io.StringIO(), err=io.StringIO()) == 0
    chr_ = rom_chr(tmp_path / "popup_world-popup" / "popup_world-popup.nes")
    for tile, data in FRAME_TILES.items():
        assert chr_[tile * 16:tile * 16 + 16] == data, tile
    assert chr_[126 * 16:127 * 16] == bytes(8) + b"\xff" * 8 and chr_[127 * 16:128 * 16] == b"\xff" * 16        # engine/src/chr.s: the HUD stripes of the game ROM stay (the HUD's row 3)
