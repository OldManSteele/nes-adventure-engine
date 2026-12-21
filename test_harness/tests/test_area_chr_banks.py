"""Task 13.8: each Area's own background CHR banks on a Room load and on a Fade_Transition into another Area (R10.2, R10.5, R13.3; engine/src/rload.c set_area_banks).
The ROM is the task 9 test ROM of a copy of games/template with two Areas (Meadow = start, hub; Canyon = climb, so that the scroll start to hub stays inside the Meadow) whose tilesets differ: Meadow keeps the
template's tiles.png, Canyon uses a synthetic PNG of 140 Tiles (over 128, so its Tiles 128 to 139 are only visible through R1 = R0 + 2; it is the last Area, so the 2 KB alignment of the packer is not moved by it, see
build_tool/tests/test_area_chr.py for that).
One run plays: Direct_Load of the start Room (Meadow), a Transition_Scroll inside the Meadow (start to hub), a Fade_Transition into the Canyon (with Area_Intro), a respawn into the Meadow,
a Direct_Load of the climb (Canyon) and a Fade_Transition (Door) back into the Meadow. A Lua hook at the end of the Playfield bank write of every frame (irq_window_end) logs every
change of the MMC3 registers R0 and R1 with the step, the fade phase, whether the palettes were black, and the 4,096 bytes of pattern data that the PPU reads at $0000 to $0FFF
(through the mapper). Expected: the banks of `tables.map` (a file of the build, read as text), the bytes of the Tiles encoded here from the PNG indices (not from the
Build_Tool's converter). The HUD bank is checked on every frame at split_nmi_done (R0 = bank 0). The palettes are read at each bank change: the black test is the 21 Playfield palette bytes (not the HUD's palette 3) all $0F."""
import re
import shutil
import pytest
from PIL import Image
from harness import run_rom
from test_fade import AREAS, BACK_ENTRY, FADE_READS, HUB_ENTRY, START_ENTRY, TR_DOOR, TR_DOORWAY, Built2, Chain, door_record, fade_doorway_record, plan_length
from test_transition import RIGHT, IN_TRANSITION, OAM_COUNT, OAM_FIRST, Room, record_bytes
from test_world import TEMPLATE, Step, lua_steps, parse_records
emulator = pytest.mark.emulator
CANYON_TILES = 140
HUD_R0 = 0
SCROLL_SPEED = 8
CHAIN_TIMEOUT_S = 200
READS = FADE_READS + [("area_r1", 0, 1)]

WATCH_LUA = r"""
local prev0, prev1, nchg, nframes, stepno, hudframes, hudbad = nil, nil, 0, 0, 0, 0, 0
on_exec("wp_after", function()
  stepno = stepno + 1
  if stepno == #STEPS then info("hud_frames", hudframes); info("hud_bad", hudbad) end
end)
local function black()
  for i = 0, 11 do if ppu_read(0x3F00 + i) ~= 0x0F then return 0 end end
  for _, i in ipairs({1, 2, 3, 5, 6, 7, 9, 10, 11}) do if ppu_read(0x3F10 + i) ~= 0x0F then return 0 end end
  return 1
end
on_exec("split_nmi_done", function()
  hudframes = hudframes + 1
  if emu.getState()["mapper.registers0"] ~= 0 then hudbad = hudbad + 1 end
end)
on_exec("irq_window_end", function()
  nframes = nframes + 1
  local st = emu.getState()
  local r0, r1 = st["mapper.registers0"], st["mapper.registers1"]
  if r0 ~= prev0 or r1 ~= prev1 then
    prev0, prev1 = r0, r1
    local t = {}
    for a = 0, 0x0FFF do t[#t + 1] = string.format("%02x", ppu_read(a)) end
    nchg = nchg + 1
    info("chg" .. nchg, stepno .. "," .. r0 .. "," .. r1 .. "," .. black() .. "," .. rd8("fd_phase") .. "," .. nframes .. "," .. table.concat(t))
    info("nchg", nchg)
  end
end)
"""


def encode(n, index_of):
    """The CHR bytes of n Tiles: per Tile 8 bytes of plane 0 then 8 of plane 1, the leftmost pixel in bit 7."""
    out = bytearray()
    for t in range(n):
        planes = ([], [])
        for y in range(8):
            for p in (0, 1):
                v = 0
                for x in range(8):
                    v = (v << 1) | ((index_of(t, x, y) >> p) & 1)
                planes[p].append(v)
        out += bytes(planes[0]) + bytes(planes[1])
    return bytes(out)


def canyon_index(t, x, y):
    return (t + x + y) % 4


def write_canyon_png(path):
    cols, rows = 16, -(-CANYON_TILES // 16)
    im = Image.new("P", (cols * 8, rows * 8))
    im.putdata([canyon_index(y // 8 * cols + x // 8, x % 8, y % 8) if y // 8 * cols + x // 8 < CANYON_TILES else 0 for y in range(rows * 8) for x in range(cols * 8)])
    im.putpalette([c for i in range(256) for c in ((i * 16) % 256,) * 3])
    im.save(path)


def template_expected(png):
    """The Meadow's bytes from the template PNG, encoded here (indexed PNG, the pixel value is the index)."""
    im = Image.open(png)
    assert im.mode == "P", im.mode
    cols, rows = im.width // 8, im.height // 8
    px = im.load()
    return encode(cols * rows, lambda t, x, y: px[(t % cols) * 8 + x, (t // cols) * 8 + y] & 3)


@pytest.fixture(scope="module")
def two(tmp_path_factory):
    root = tmp_path_factory.mktemp("area_chr")
    game = root / "two_areas"
    shutil.copytree(TEMPLATE, game)
    meadow, canyon = AREAS.split("  - name: Canyon")
    canyon = canyon.replace("graphics/tiles.png", "graphics/tiles_canyon.png").replace("rooms: [hub]", "rooms: [climb]")
    (game / "config" / "areas.yaml").write_text(meadow.replace("rooms: [start, climb]", "rooms: [start, hub]") + "  - name: Canyon" + canyon)
    write_canyon_png(game / "graphics" / "tiles_canyon.png")
    text = (game / "config" / "text.yaml").read_text()
    (game / "config" / "text.yaml").write_text(text.replace("  Meadow: MEADOW", "  Meadow: MEADOW\n  Canyon: CANYON"))
    return Built2(game, root)


def banks_of(b):
    """The 1 KB bank number of each Area's tileset, from the build's tables.map."""
    text = (b.out / "tables.map").read_text()
    out = {m.group(1): int(m.group(2), 16) // 1024 for m in re.finditer(r"^table (\S+) CHR\d+ \$([0-9A-F]+) \d+$", text, re.M)}
    return out["area0_chr"], out["area1_chr"]


@pytest.fixture(scope="module")
def run(two):
    rooms = [Room(two, i) for i in range(len(two.rooms))]
    ch = Chain(two)
    climb_entry = (112, rooms[2].h * 16 - 64)
    ch.load(0, (740, 168), (0, START_ENTRY))
    # Transition_Scroll inside the Meadow: start (0, Camera at its right bound) right to hub (1)
    rec = record_bytes(RIGHT, 1, HUB_ENTRY)
    ch.steps.append(Step(0, [("pp_map", i, v, 1) for i, v in enumerate(rec)] + [("tr_rec", 0, two.sym["pp_map"], 2), ("ph_state", 0, IN_TRANSITION, 1)]))
    ch.steps.append(Step(8))
    scroll_first = len(ch.steps)
    ch.steps.append(Step(6, [("wp_speed", 0, SCROLL_SPEED, 1), ("tx_oam_first", 0, OAM_FIRST, 1), ("tx_oam_count", 0, OAM_COUNT, 1)]))
    for _ in range(256 // SCROLL_SPEED):
        ch.steps.append(Step(7))
        ch.steps.append(Step(8))
    scroll_last = len(ch.steps)
    ch.settled = len(ch.steps) - 1
    spans = {"scroll": (scroll_first, scroll_last)}
    n = plan_length(rooms, 2, climb_entry, True, 0)                                       # 1. Fade_Transition Doorway into the Canyon (Area_Intro)
    spans["into_canyon"] = ch.fade(TR_DOORWAY, fade_doorway_record(2, climb_entry), n)
    n = plan_length(rooms, 0, START_ENTRY, False, 0)                                    # 2. respawn into the Meadow (Direct_Load of the Respawn_Location)
    spans["respawn_meadow"] = ch.fade("respawn", None, n, ready=0, rs=(0, *START_ENTRY))
    ch.load(2, climb_entry, (2, climb_entry))                                               # 3. Direct_Load of the climb (Canyon)
    ch.steps.append(Step(8))                                                            # one whole frame, so that the IRQ of the frame with the new banks runs before the next fade begins
    ch.settled = len(ch.steps) - 1
    spans["load_canyon"] = len(ch.steps) - 1
    n = plan_length(rooms, 0, BACK_ENTRY, True, 0)                                      # 4. Fade_Transition Door back into the Meadow (Area_Intro)
    spans["back_meadow"] = ch.fade(TR_DOOR, door_record(0, BACK_ENTRY), n)
    result = run_rom(two.rom, two.sym, WATCH_LUA + lua_steps(ch.steps, READS), timeout_s=CHAIN_TIMEOUT_S, allow_lag=True)
    assert result.ok, (result.failed, result.output[-800:])
    recs = parse_records(result.info["records"], READS)
    assert int(result.info["steps"]) == len(ch.steps)
    changes = []
    for i in range(1, int(result.info["nchg"]) + 1):
        step, r0, r1, black, phase, frame, hexdata = result.info[f"chg{i}"].split(",")
        changes.append(dict(step=int(step), r0=int(r0), r1=int(r1), black=int(black), phase=int(phase), frame=int(frame), pattern=bytes.fromhex(hexdata)))
    return dict(recs=recs, spans=spans, changes=changes, hud_frames=int(result.info["hud_frames"]), hud_bad=int(result.info["hud_bad"]), rooms=rooms)


def expected(two):
    a0, a1 = banks_of(two)
    meadow = template_expected(TEMPLATE / "graphics" / "tiles.png")
    canyon = encode(CANYON_TILES, canyon_index)
    for name, tiles in (("area0_chr", meadow), ("area1_chr", canyon)):             # the converter and the independent encoding agree (the PNG is padded to whole rows of 16 Tiles)
        data = (two.out / "data" / f"{name}.bin").read_bytes()
        assert data[:len(tiles)] == tiles and not any(data[len(tiles):]), name
    return a0, a1, meadow, canyon


def pairs(run):
    return [(c["r0"], c["r1"]) for c in run["changes"]]


def series(run, key):
    """The values of one register in the order they were set (the boot banks 4 and 6 of split_setup left out)."""
    out = []
    for c in run["changes"]:
        if c[key] != (out[-1] if out else None) and (c["r0"], c["r1"]) != (4, 6):
            out.append(c[key])
    return out


@emulator
def test_the_banks_of_the_two_areas_differ_and_every_r0_r1_pair_is_even_and_adjacent(two):
    a0, a1, _, _ = expected(two)
    table = (two.out / "data" / "area_chr_table.bin").read_bytes()        # task 13A.13: 4 bytes an Area (R0 bank, sprite window base, frame count, frame_time); neither Area is animated
    assert len(table) == 8 and (table[0], table[4]) == (a0, a1) and table[2:4] == table[6:8] == bytes([1, 0]) and a0 != a1 and a0 % 2 == 0 and a1 % 2 == 0 and a1 > a0 + 2


@emulator
def test_the_registers_r0_and_r1_and_the_shadow_bytes_follow_the_area_of_every_load(two, run):
    a0, a1, _, _ = expected(two)
    # Meadow load, [scroll: no change], Canyon fade (the HUD bank in R0 for the Area_Intro, then the Canyon's), respawn into the Meadow, Direct_Load Canyon, Door fade (intro) to the Meadow.
    # R0 is written by the IRQ of the frame in which the Engine sets area_r0, R1 by the NMI of the next frame: the two series are checked on their own.
    assert series(run, "r0") == [a0, HUD_R0, a1, a0, a1, HUD_R0, a0], series(run, "r0")
    assert series(run, "r1") == [a0 + 2, a1 + 2, a0 + 2, a1 + 2, a0 + 2], series(run, "r1")
    recs, spans = run["recs"], run["spans"]
    for name, bank in (("into_canyon", a1), ("respawn_meadow", a0), ("back_meadow", a0)):
        f = spans[name]
        end = recs[f["calls"][-1] + 1]
        assert (end["area_r0"], end["area_r1"]) == (bank, bank + 2), (name, end["area_r0"], end["area_r1"])
    assert (recs[spans["load_canyon"]]["area_r0"], recs[spans["load_canyon"]]["area_r1"]) == (a1, a1 + 2)
    last = run["changes"][-1]
    assert (last["r0"], last["r1"]) == (a0, a0 + 2)                                     # the run ends in the Meadow with its own pair


@emulator
def test_the_playfield_shows_the_tiles_of_the_new_area_through_the_ppu(two, run):
    a0, a1, meadow, canyon = expected(two)
    shown = [c for c in run["changes"] if (c["r0"], c["r1"]) in ((a0, a0 + 2), (a1, a1 + 2))]
    assert [(c["r0"], c["r1"]) for c in shown] == [(a0, a0 + 2), (a1, a1 + 2), (a0, a0 + 2), (a1, a1 + 2), (a0, a0 + 2)]
    assert canyon[:2048] != meadow[:2048] and len(canyon) > 2048
    for c, tiles in zip(shown, (meadow, canyon, meadow, canyon, meadow)):
        assert c["pattern"][:len(tiles)] == tiles, (c["step"], c["r0"])


@emulator
def test_a_transition_scroll_inside_one_area_keeps_the_banks(two, run):
    a0, _, _, _ = expected(two)
    first, last = run["spans"]["scroll"]
    assert [c for c in run["changes"] if first <= c["step"] <= last] == []
    recs = run["recs"]
    assert recs[first]["wp_result"] == 0 and recs[last - 1]["wp_result"] == 0           # the scroll began and ended
    assert recs[last - 1]["rl_index"] == 1 and recs[first - 1]["rl_index"] == 0         # it did reach the hub
    assert (recs[last - 1]["area_r0"], recs[last - 1]["area_r1"]) == (a0, a0 + 2) == (recs[first - 1]["area_r0"], recs[first - 1]["area_r1"])


@emulator
def test_the_hud_bank_is_bank_0_on_every_frame_of_the_whole_run(run):
    assert run["hud_frames"] > 500 and run["hud_bad"] == 0


@emulator
def test_the_banks_change_only_while_the_playfield_is_black_during_a_fade(two, run):
    fade_changes = [c for c in run["changes"] if c["phase"] != 0]
    assert len(fade_changes) >= 5, [(c["r0"], c["r1"], c["phase"]) for c in run["changes"]]
    assert all(c["black"] == 1 for c in fade_changes), [(c["r0"], c["r1"], c["phase"], c["black"]) for c in fade_changes]
