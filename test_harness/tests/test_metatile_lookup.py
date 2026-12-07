"""Task 8.1: the assembly Metatile lookup (engine/src/collide.s) against a reference Python lookup (R9.12, R9.14, R9.23; design 5.2).

The ROM is the view-only ROM of games/template, which has one Room of each Room_Type (start 48 x 13 Horizontal_Scrolling, climb 16 x 40
Vertical_Scrolling, hub 16 x 13 Non_Scrolling). The probe (engine/src/lookup_probe.c) runs `tile_at` and `props_at` in a loop; the Lua script posts
one pixel at a time through exec hooks, loads the Room it needs by writing `lp_room`, reads both results, and measures the cycles of each routine
from its first instruction to its `rts`. Eight synthetic Rooms cover the sizes that the template does not have (width 256, 255, 81, 33, 32; height
240, 26): the probe takes the map from bytes of the fixed `$E000` bank (code, so the bytes vary), the width and the number of rows from the script.
The Python side reads the same bytes from the ROM file and computes the Metatile and its props byte from the definition (R9.14: pixel / 16, row-major).

A sample during which the NMI or the split IRQ ran is left out of the timing (the interrupt adds its own cycles to the routine's); the lookup result
of that sample is still checked. The timing figures are printed, and checked against the budget below."""
import random
import sys
from pathlib import Path

import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
from nesbuild.rooms import decode_room_blob

HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
emulator = pytest.mark.emulator

SAMPLES_PER_GROUP = 1000
SEED = 81
FIXED_BASE = 0xE000                    # synthetic maps are read from here: the fixed bank that holds the start-up code, the NMI and the Sound_Engine
PROPS_AT = 1024                        # the props array inside metatile_table (tile_tl, tile_tr, tile_bl, tile_br, props)

# The budget (design 3.4 gives Player physics, state and collision 3,240 cycles a frame; the Physics_Step makes at most 5 lookups per axis, design 5.2,
# so 10 for the Player). Ten lookups at 110 cycles are 1,100, 34 percent of that allowance: 110 is the budget of the register interface `col_find`.
# The C entries add the copy of two arguments, the pop of the software stack and the return value (65 and 75 cycles): 175 and 185. All figures are
# cycles from the first instruction of the routine to the end of its rts (the caller adds the jsr and its argument pushes). engine/docs/cpu-budget.md.
BUDGET_COL_FIND = 110
BUDGET_TILE_AT = 175
BUDGET_PROPS_AT = 185

# (name, kind, a, b): "real" Rooms by index (a = the Room index, b unused), "synth" Rooms by (width, rows)
GROUPS = [("start", "real", 0, 0), ("climb", "real", 1, 0), ("hub", "real", 2, 0),
          ("w256x13", "synth", 256, 13), ("w255x13", "synth", 255, 13), ("w81x13", "synth", 81, 13), ("w33x13", "synth", 33, 13),
          ("w32x13", "synth", 32, 13), ("w16x240", "synth", 16, 240), ("w16x26", "synth", 16, 26), ("w16x1", "synth", 16, 1)]
SYNTH_MAP_STEP = 0x40                  # the synthetic map of group n starts n * 0x40 bytes into the $E000 bank (any address will do; the bank holds about 7,000 bytes)


class Room:
    """One Room of the test: the width and rows in Metatiles, the Metatile_Map, and the address of the map for a synthetic Room."""
    def __init__(self, name, width, rows, cells, props, synth_addr=None):
        self.name, self.width, self.rows, self.cells, self.props, self.synth_addr = name, width, rows, cells, props, synth_addr

    def tile(self, x, y):
        """The definition of the lookup (R9.14): 0 outside the Room, else the map byte of (y / 16, x / 16)."""
        if not (0 <= x < self.width * 16 and 0 <= y < self.rows * 16):
            return 0
        return self.cells[(y // 16) * self.width + x // 16]

    def prop(self, x, y):
        inside = 0 <= x < self.width * 16 and 0 <= y < self.rows * 16
        return self.props[self.tile(x, y)] if inside else 0

    @property
    def wide16(self):
        return self.width == 16


def build_rooms(rom_bytes, data_dir):
    table = (data_dir / "metatile_table.bin").read_bytes()
    props = list(table[PROPS_AT:PROPS_AT + 256])
    rooms = []
    prg_banks = rom_bytes[4] * 2
    fixed_e = 16 + (prg_banks - 1) * 0x2000                                 # file offset of the last bank, $E000
    for name, kind, a, b in GROUPS:
        if kind == "real":
            blob = decode_room_blob((data_dir / f"room_{name}.bin").read_bytes())
            head = blob["header"]
            rooms.append(Room(name, head["width"], head["height"], blob["map"], props))
        else:
            offset = SYNTH_MAP_STEP * len(rooms)
            start = fixed_e + offset
            rooms.append(Room(name, a, b, rom_bytes[start:start + a * b], props, FIXED_BASE + offset))
    return rooms


def make_positions(room, rng, count):
    """Mixed positions: uniform inside the Room, near its edges and the limits of the arithmetic, and anywhere in 0 to 65535 (negatives included)."""
    w, h = room.width * 16, room.rows * 16
    xs_edge = [0, 1, 15, 16, 17, w - 17, w - 16, w - 1, w, w + 1, w + 15, w + 16, 255, 256, 257, 4095, 4096, 4097, 32768, 65535]
    ys_edge = [0, 1, 15, 16, 17, h - 17, h - 16, h - 1, h, h + 1, h + 15, h + 16, 255, 256, 3839, 3840, 4095, 4096, 4097, 32768, 65535]
    out = []
    for i in range(count):
        k = rng.random()
        if k < 0.45:
            x, y = rng.randrange(w), rng.randrange(h)
        elif k < 0.70:
            x = rng.choice(xs_edge) if rng.random() < 0.6 else rng.randrange(w)
            y = rng.choice(ys_edge) if rng.random() < 0.6 else rng.randrange(h)
        else:
            x, y = rng.randrange(65536), rng.randrange(65536)
        out.append((x & 0xFFFF, y & 0xFFFF))
    return out


LUA = r"""
local GROUP_KIND, GROUP_A, GROUP_B, GROUP_ADDR = GK, GA, GB, GADDR
local N = #PX
local i, cur, configured = 1, 0, 0
local R, ROOMS_SEEN = {}, {}
local intr, t0, p0, f0, tc, pc, fc = false, 0, 0, 0, -1, -1, -1

on_exec("nmi", function() intr = true end)
on_exec("irq", function() intr = true end)
on_exec("_tile_at", function() intr = false; t0 = cycles() end)
on_exec("col_find", function() f0 = cycles() end)
on_exec("tile_at_after", function() fc = intr and -1 or (cycles() - f0) end)
on_exec("tile_at_rts", function() tc = intr and -1 or (cycles() - t0 + 6) end)
on_exec("_props_at", function() intr = false; p0 = cycles() end)
on_exec("props_at_rts", function() pc = intr and -1 or (cycles() - p0 + 6) end)

at_frame(2, function() wr8("viewer_probe", 1) end)

on_exec("_lp_before", function()
  if i > N then return end
  local g = PG[i]
  if g ~= cur then
    if configured ~= g then
      if GROUP_KIND[g] == 0 then
        wr8("lp_room", GROUP_A[g])
      else
        wr16("lp_smap", GROUP_ADDR[g]); wr16("lp_swidth", GROUP_A[g]); wr8("lp_srows", GROUP_B[g]); wr8("lp_synth", 1)
      end
      configured = g
      return
    end
    cur = g
    if GROUP_KIND[g] == 0 then
      info("room" .. g, rd8("rl_index") .. "," .. rd8("rl_type") .. "," .. rd16("rl_w") .. "," .. rd16("rl_h"))
    end
  end
  wr16("lp_x", PX[i]); wr16("lp_y", PY[i])
end)

on_exec("_lp_after", function()
  if i > N or cur == 0 then return end
  R[i] = rd8("lp_tile") .. "," .. rd8("lp_props") .. "," .. tc .. "," .. pc .. "," .. fc
  i = i + 1
  if i > N then
    local chunk, k = {}, 0
    for j = 1, N do
      chunk[#chunk + 1] = R[j]
      if #chunk == 500 or j == N then info("lk" .. k, table.concat(chunk, ";")); chunk = {}; k = k + 1 end
    end
    expect_eq("positions looked up", i - 1, N)
    finish()
  end
end)
"""


def lua_body(rooms, samples):
    px = [x for _, pos in samples for x, _ in pos]
    py = [y for _, pos in samples for _, y in pos]
    pg = [g for g, pos in samples for _ in pos]
    lists = lambda xs: "{" + ",".join(str(v) for v in xs) + "}"      # noqa: E731
    kinds = [0 if k == "real" else 1 for _, k, _, _ in GROUPS]
    return (f"GK = {lists(kinds)}\nGA = {lists(a for _, _, a, _ in GROUPS)}\nGB = {lists(b for _, _, _, b in GROUPS)}\n"
            f"GADDR = {lists(r.synth_addr or 0 for r in rooms)}\nPX = {lists(px)}\nPY = {lists(py)}\nPG = {lists(pg)}\n" + LUA)


@pytest.fixture(scope="module")
def probe_run(tmp_path_factory):
    root = tmp_path_factory.mktemp("lookup")
    template = REPO / "games" / "template"
    assert build_project(template, root / "build") == 0
    out = root / "build" / "template"
    rom = out / "template.nes"
    rooms = build_rooms(rom.read_bytes(), out / "data")
    rng = random.Random(SEED)
    samples = [(g + 1, make_positions(room, rng, SAMPLES_PER_GROUP)) for g, room in enumerate(rooms)]
    result = run_rom(rom, load_symbols(out / "template.lbl"), lua_body(rooms, samples), timeout_s=280, allow_lag=True)
    return rooms, samples, result


def records(result):
    chunks = sorted((int(k[2:]), v) for k, v in result.info.items() if k.startswith("lk"))
    return [tuple(int(n) for n in rec.split(",")) for _, text in chunks for rec in text.split(";")]


@emulator
def test_the_lookup_equals_the_reference_for_10000_positions_in_several_rooms(probe_run):
    rooms, samples, result = probe_run
    assert result.ok, (result.failed, result.output[-800:])
    got = records(result)
    want_count = sum(len(pos) for _, pos in samples)
    assert want_count >= 10000 and len(got) == want_count
    bad = []
    n = 0
    for g, pos in samples:
        room = rooms[g - 1]
        for x, y in pos:
            tile, props = got[n][:2]
            n += 1
            if (tile, props) != (room.tile(x, y), room.prop(x, y)):
                bad.append(f"{room.name} ({x},{y}): tile_at {tile} props_at {props}, want {room.tile(x, y)} and {room.prop(x, y)}")
    assert not bad, f"{len(bad)} of {n} differ; first: {bad[:5]}"
    # The three template Rooms must be the ones the test believes (type, width, rows), or the Python side checks the wrong map.
    types = {"start": 1, "climb": 2, "hub": 0}
    for g, room in enumerate(rooms[:3], start=1):
        assert result.info[f"room{g}"] == f"{g - 1},{types[room.name]},{room.width},{room.rows}"


@emulator
def test_the_lookup_cycles_are_recorded_and_within_the_budget(probe_run):
    rooms, samples, result = probe_run
    got = records(result)
    worst = {}
    n = 0
    for g, pos in samples:
        room = rooms[g - 1]
        for x, y in pos:
            _, _, tc, pc, fc = got[n]
            n += 1
            inside = 0 <= x < room.width * 16 and 0 <= y < room.rows * 16
            kind = ("wide16" if room.wide16 else "table") + ("-inside" if inside else "-outside")
            for name, c in (("tile_at", tc), ("props_at", pc), ("col_find", fc)):
                if c >= 0:
                    worst[(name, kind)] = max(worst.get((name, kind), 0), c)
    for key in sorted(worst):
        print(f"cycles {key[0]} {key[1]}: {worst[key]}")
    assert {k[1] for k in worst} == {"wide16-inside", "wide16-outside", "table-inside", "table-outside"}
    tile_max, props_max, find_max = (max(c for (name, _), c in worst.items() if name == n) for n in ("tile_at", "props_at", "col_find"))
    print(f"cycles worst col_find {find_max} (budget {BUDGET_COL_FIND}), tile_at {tile_max} (budget {BUDGET_TILE_AT}), "
          f"props_at {props_max} (budget {BUDGET_PROPS_AT})")
    assert find_max <= BUDGET_COL_FIND and tile_max <= BUDGET_TILE_AT and props_max <= BUDGET_PROPS_AT
