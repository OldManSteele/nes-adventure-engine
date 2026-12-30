"""Task 8.2: the Physics_Step (engine/src/physics.s; R17.1 to R17.17; design 5.1, 5.2, 5.4; property P9).

The ROM is the view-only ROM of games/template (and, for the fast-physics tests, of a copy whose physics file has the largest speeds the Build_Tool
accepts). The probe (engine/src/physics_probe.s) runs `physics_step` in a loop. The Lua script plays *runs*: for each run it writes a Room map into the probe's RAM
buffer, sets the Player state, feeds one controller byte per step, and records the Player state and the cycles after every step. The Python side
checks the records:
  - scenario tests: a hand-made Room and a short input list with the exact positions that R17 demands (flush landing on a corner, platform from above
    and from below, ceiling bump, wall slide, Drop_Through, the clamps);
  - P9, 50 random input sequences of 3600 steps in random Rooms, checked against a reference of the Room map made in Python: the downward velocity never
    exceeds the terminal fall velocity (R16.19), the displacement on each axis is at most 16 pixels (R17.17), the Player_Hitbox overlaps no solid
    Metatile after any step (R17.16), and the standing flag agrees with the map.
The Physics_Step keeps the Player inside the Room sideways; above and below the Room a pixel is empty (collide.s)."""
import random
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
from nesbuild.physics import PhysicsParams, physics_report, simulate_jump

HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
emulator = pytest.mark.emulator

PAD_RIGHT, PAD_LEFT, PAD_DOWN, PAD_UP, PAD_START, PAD_SELECT, PAD_B, PAD_A = 0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80
STANDING, FACING_LEFT = 0x01, 0x02
PROPS_AT = 1024                         # the props array inside metatile_table (tile_tl, tile_tr, tile_bl, tile_br, props)
COL_EMPTY, COL_SOLID, COL_PLATFORM, COL_LADDER = 0, 1, 2, 4
PP_MAP_BYTES = 256

# The cycles of one Physics_Step (first instruction to the end of the rts, the banked call and the interrupts left out). Design 3.4 gives Player physics,
# state and collision 3,240 cycles in a frame; the banked call adds about 156 (DR5, measured in the spike). The measured figures are in cpu-budget.md.
BUDGET_STEP_CYCLES = 3240 - 156
P9_SEQUENCES = 50
P9_STEPS = 3600
SEED = 82


def hero_hitbox():
    """(offset_x, offset_y, width, height) of the Player's Sprite_Definition in the template (R3.9)."""
    sprites = yaml.safe_load((REPO / "games" / "template" / "config" / "sprites.yaml").read_text())["sprites"]
    hb = next(s for s in sprites if s["name"] == "hero")["hitbox"]
    return hb["offset_x"], hb["offset_y"], hb["width"], hb["height"]


@dataclass
class Room:
    """A Room for the probe: width and rows in Metatiles and the Collision_Type of each cell (the Metatile index is chosen from the table when written)."""
    width: int
    rows: int
    types: list           # row-major, one Collision_Type per cell

    @classmethod
    def from_ascii(cls, rows):
        code = {".": COL_EMPTY, "#": COL_SOLID, "=": COL_PLATFORM, "H": COL_LADDER}
        assert len({len(r) for r in rows}) == 1
        return cls(len(rows[0]), len(rows), [code[c] for r in rows for c in r])

    def type_at(self, x, y):
        """The Collision_Type at pixel (x, y); empty outside the Room (collide.s)."""
        if not (0 <= x < self.width * 16 and 0 <= y < self.rows * 16):
            return COL_EMPTY
        return self.types[(y // 16) * self.width + x // 16]

    def overlaps_solid(self, x, y, hb):
        ox, oy, w, h = hb
        left, top = x + ox, y + oy
        return any(self.type_at(px, py) == COL_SOLID
                   for py in range(top // 16 * 16, top + h, 16) for px in range(left // 16 * 16, left + w, 16))


@dataclass
class Step:
    x: int
    xf: int
    y: int
    yf: int
    vx: int
    vy: int
    flags: int
    drop: int
    cycles: int
    coyote: int = 0
    buffer: int = 0
    land: int = 0
    ev: int = 0

    @property
    def standing(self):
        return bool(self.flags & STANDING)


def s16(lo, hi):
    v = lo | hi << 8
    return v - 65536 if v >= 32768 else v


def parse_steps(text):
    data = bytes.fromhex(text)
    out = []
    for i in range(0, len(data), 18):
        r = data[i:i + 18]
        out.append(Step(x=s16(r[1], r[2]), xf=r[0], y=s16(r[4], r[5]), yf=r[3], vx=s16(r[6], r[7]), vy=s16(r[8], r[9]), flags=r[10], drop=r[11],
                        cycles=r[12] << 8 | r[13], coyote=r[14], buffer=r[15], land=r[16], ev=r[17]))
    return out


@dataclass
class Run:
    room: Room
    x: int
    y: int
    pads: list
    hb: tuple = None
    flags: int = 0
    drop: int = 0
    prev: int = 0
    coyote: int = 0
    buffer: int = 0
    land: int = 0
    xf: int = 0
    yf: int = 0
    vx: int = 0
    vy: int = 0
    steps: list = None            # filled by play()

    def __post_init__(self):
        self.hb = self.hb or hero_hitbox()


LUA = r"""
local S = {}
for _, n in ipairs({"ph_x", "ph_y", "ph_vx", "ph_vy", "ph_flags", "ph_drop", "ph_prev", "ph_hbx", "ph_hby", "ph_hbw", "ph_hbh",
                    "ph_coyote", "ph_buffer", "ph_land", "ph_ev", "pp_pad", "pp_setup", "pp_width", "pp_rows", "pp_map"}) do S[n] = sym(n) end
local function b(a) return emu.read(a, CPU) end
local function w(a, v) emu.write(a, v % 256, CPU) end
local function w16(a, v) v = v % 65536; w(a, v % 256); w(a + 1, math.floor(v / 256)) end
local run, step, phase = 1, 0, 0
local intr, t0, cyc = false, 0, 0
local rec = {}
on_exec("nmi", function() intr = true end)
on_exec("irq", function() intr = true end)
on_exec("_physics_step", function() intr = false; t0 = cycles() end)
on_exec("ph_step_rts", function() cyc = intr and 0 or (cycles() - t0 + 6) end)
at_frame(2, function() wr8("viewer_probe", 2) end)

on_exec("_pp_before", function()
  if run > #RUNS then return end
  local r = RUNS[run]
  if phase == 0 then
    for i = 1, #r.map // 2 do w(S.pp_map + i - 1, tonumber(r.map:sub(2 * i - 1, 2 * i), 16)) end
    w16(S.pp_width, r.w); w(S.pp_rows, r.rows); w(S.pp_setup, 1)
    phase = 1
    return
  end
  if phase == 1 then
    w(S.ph_x, r.xf); w16(S.ph_x + 1, r.x); w(S.ph_y, r.yf); w16(S.ph_y + 1, r.y)
    w16(S.ph_vx, r.vx); w16(S.ph_vy, r.vy); w(S.ph_flags, r.flags); w(S.ph_drop, r.drop); w(S.ph_prev, r.prev); w(S.ph_coyote, r.coyote); w(S.ph_buffer, r.buffer); w(S.ph_land, r.land)
    w(S.ph_hbx, r.hb[1]); w(S.ph_hby, r.hb[2]); w(S.ph_hbw, r.hb[3]); w(S.ph_hbh, r.hb[4])
    phase = 2; step = 0; rec = {}
  end
  w(S.pp_pad, tonumber(r.pads:sub(2 * step + 1, 2 * step + 2), 16))
end)

on_exec("_pp_after", function()
  if run > #RUNS or phase ~= 2 then return end
  rec[#rec + 1] = string.format("%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%04x%02x%02x%02x%02x",
    b(S.ph_x), b(S.ph_x + 1), b(S.ph_x + 2), b(S.ph_y), b(S.ph_y + 1), b(S.ph_y + 2), b(S.ph_vx), b(S.ph_vx + 1), b(S.ph_vy), b(S.ph_vy + 1),
    b(S.ph_flags), b(S.ph_drop), cyc, b(S.ph_coyote), b(S.ph_buffer), b(S.ph_land), b(S.ph_ev))
  step = step + 1
  if step == RUNS[run].n then
    info("run" .. (run - 1), table.concat(rec))
    run = run + 1; phase = 0
    if run > #RUNS then expect_eq("runs played", run - 1, #RUNS); finish() end
  end
end)
"""


def index_of(table, collision_type):
    return next(i for i in range(256) if table[PROPS_AT + i] & 7 == collision_type)


def lua_runs(runs, table):
    """The RUNS table of the Lua script: the map as hex, the state, the hitbox and the controller bytes as hex."""
    idx = {t: index_of(table, t) for t in (COL_EMPTY, COL_SOLID, COL_PLATFORM, COL_LADDER)}
    items = []
    for r in runs:
        assert len(r.room.types) <= PP_MAP_BYTES
        cells = "".join(f"{idx[t]:02x}" for t in r.room.types)
        pads = "".join(f"{p:02x}" for p in r.pads)
        ox, oy, hw, hh = r.hb
        items.append(f'{{map="{cells}", w={r.room.width}, rows={r.room.rows}, x={r.x}, xf={r.xf}, y={r.y}, yf={r.yf}, vx={r.vx}, vy={r.vy}, '
                     f'flags={r.flags}, drop={r.drop}, prev={r.prev}, coyote={r.coyote}, buffer={r.buffer}, land={r.land}, hb={{{ox},{oy},{hw},{hh}}}, pads="{pads}", n={len(r.pads)}}}')
    return "RUNS = {\n" + ",\n".join(items) + "\n}\n" + LUA


@dataclass
class Built:
    rom: Path
    symbols: dict
    table: bytes
    out: Path


def build(root, project):
    assert build_project(project, root / "build") == 0
    out = root / "build" / project.name
    return Built(out / "template.nes", load_symbols(out / "template.lbl"), (out / "data" / "metatile_table.bin").read_bytes(), out)


@pytest.fixture(scope="module")
def normal(tmp_path_factory):
    return build(tmp_path_factory.mktemp("physics"), REPO / "games" / "template")


@pytest.fixture(scope="module")
def fast(tmp_path_factory):
    """A copy of the template with the largest speeds that the Build_Tool accepts: 8 pixels a frame sideways, a fall of 16 pixels a frame."""
    root = tmp_path_factory.mktemp("physics_fast")
    project = root / "template"
    shutil.copytree(REPO / "games" / "template", project)
    (project / "config" / "physics.yaml").write_text(
        "walking_speed: 8.0\nterminal_fall_velocity: 16.0\nlanding_frames: 4\ngravity: 1.0\ninitial_jump_velocity: 8.0\n")
    return build(root, project)


@pytest.fixture(scope="module")
def slow(tmp_path_factory):
    """A copy of the template with slow accelerations (task 8.3): ground acceleration 0.5, ground deceleration 0.25, air acceleration 0.125, walking speed 1.5."""
    root = tmp_path_factory.mktemp("physics_slow")
    project = root / "template"
    shutil.copytree(REPO / "games" / "template", project)
    (project / "config" / "physics.yaml").write_text(
        "walking_speed: 1.5\nterminal_fall_velocity: 4.0\nlanding_frames: 4\ngravity: 0.25\ninitial_jump_velocity: 4.5\n"
        "ground_acceleration: 0.5\nground_deceleration: 0.25\nair_acceleration: 0.125\n")
    return build(root, project)


@pytest.fixture(scope="module")
def variant(tmp_path_factory):
    """A function that builds (once per argument set) a copy of the template with the given Coyote_Time, Jump_Buffer and landing frames (task 8.3)."""
    cache = {}

    def get(coyote, buffer, landing=4):
        key = (coyote, buffer, landing)
        if key not in cache:
            root = tmp_path_factory.mktemp(f"physics_c{coyote}_b{buffer}_l{landing}")
            project = root / "template"
            shutil.copytree(REPO / "games" / "template", project)
            (project / "config" / "physics.yaml").write_text(
                f"walking_speed: 1.5\nterminal_fall_velocity: 4.0\nlanding_frames: {landing}\ngravity: 0.25\ninitial_jump_velocity: 4.5\n"
                f"coyote_frames: {coyote}\njump_buffer_frames: {buffer}\n")
            cache[key] = build(root, project)
        return cache[key]
    return get


def play(built, runs, timeout_s=250):
    result = run_rom(built.rom, built.symbols, lua_runs(runs, built.table), timeout_s=timeout_s, allow_lag=True)
    assert result.ok, (result.failed, result.output[-800:])
    for i, r in enumerate(runs):
        r.steps = parse_steps(result.info[f"run{i}"])
        assert len(r.steps) == len(r.pads)
    return runs


def constants(built):
    """The physics constants of the ROM, from config_generated.h (raw Fixed_Point_8_8)."""
    text = (built.out / "generated" / "config_generated.h").read_text()
    out = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[0] == "#define" and parts[1].startswith("PHYS_"):
            out[parts[1]] = int(parts[2])
    return out


def rows13(*lines, floor=True):
    """A 16 x 13 Room from the rows given (counted from the top); the rest is empty and the last row is solid when `floor`."""
    lines = [l.ljust(16, ".") for l in lines]
    lines += ["." * 16] * (13 - len(lines))
    if floor:
        lines[12] = "#" * 16
    return Room.from_ascii(lines)


def put(room, col, row, ch):
    code = {".": COL_EMPTY, "#": COL_SOLID, "=": COL_PLATFORM, "H": COL_LADDER}[ch]
    room.types[row * room.width + col] = code


def stand_y(row, hb):
    """The y of a Player whose hitbox bottom edge rests on the top of Metatile row `row`."""
    return row * 16 - hb[1] - hb[3]


# ------------------------------------------------------------------------------------------------ scenarios

@emulator
def test_flush_landing_on_a_corner_and_just_missing_it(normal):
    """R17.9: one pixel of overlap with a Metatile is enough to land on it, flush; one pixel less falls past it. 16 wide Room and a 19 wide one (the other lookup path)."""
    hb = hero_hitbox()
    ox, _, hw, _ = hb
    runs = []
    for width in (16, 19):
        room = Room.from_ascii([("." * width)] * 11 + ["#" * width])      # 12 rows: a Room that is not 16 wide has 12 since task 30 (the lookup clamps it)
        put(room, 5, 10, "#")                                   # one block: x 80 to 95, y 160 to 175
        # hit its left corner (the last hitbox pixel is x 80), hit its right corner (the first is x 95), miss on either side
        for x in (80 - ox - hw + 1, 95 - ox, 80 - ox - hw, 96 - ox):
            runs.append(Run(room, x=x, y=100, pads=[0] * 60, vy=0))
    play(normal, runs)
    for r, want_row in zip(runs, [10, 10, 11, 11] * 2):
        last = r.steps[-1]
        assert last.standing and last.vy == 0 and last.yf == 0, (r.x, last)
        assert last.y == stand_y(want_row, hb), (r.x, last.y, want_row)
        assert last.x == r.x and last.xf == 0


@emulator
def test_a_platform_is_solid_from_above_and_passed_from_below_and_from_the_side(normal):
    hb = hero_hitbox()
    # above: falls onto the platform
    room = rows13("", "", "", "", "", "", "", "", "", "", "..========")
    above = Run(room, x=64, y=60, pads=[0] * 80)
    # below: stands on the floor under the platform, jumps (A held), rises through it and lands on top of it
    below = Run(room, x=64, y=stand_y(12, hb), flags=STANDING, pads=[PAD_A] * 90)
    # the side: walks along the floor through a platform cell that the hitbox crosses (row 11, the Metatile above the floor)
    side_room = rows13()
    put(side_room, 8, 11, "=")
    side = Run(side_room, x=100, y=stand_y(12, hb), flags=STANDING, pads=[PAD_RIGHT] * 40)
    play(normal, [above, below, side])
    assert above.steps[-1].standing and above.steps[-1].y == stand_y(10, hb)
    assert all(s.y <= stand_y(10, hb) for s in above.steps)
    assert min(s.y for s in below.steps) < stand_y(10, hb) - 4, "the jump did not rise through the platform"
    assert below.steps[-1].standing and below.steps[-1].y == stand_y(10, hb)
    rising = [s for s in below.steps if s.y > stand_y(10, hb) - 1 and not s.standing and s.vy < 0]
    assert rising, "never moved up through the platform row"
    assert side.steps[-1].x == 100 + 60 and side.steps[-1].xf == 0 and side.steps[-1].standing        # 40 steps of 1.5 pixels, not blocked


@emulator
def test_a_ceiling_stops_the_jump_flush_and_zeroes_the_velocity(normal):
    hb = hero_hitbox()
    room = rows13("", "", "", "", "", "", "", "", "...######")           # row 8: y 128 to 143, its bottom edge is y 144
    run = Run(room, x=80, y=stand_y(12, hb), flags=STANDING, pads=[PAD_A] * 80)
    play(normal, [run])
    bumped = [s for s in run.steps if s.y == 144 - hb[1] and not s.standing]
    assert bumped, "the top of the hitbox never reached the ceiling"
    first = bumped[0]
    assert first.vy == 0 and first.yf == 0
    i = run.steps.index(first)
    assert run.steps[i - 1].vy < 0 and run.steps[i - 1].y > first.y        # still rising on the step before
    assert all(s.y >= 144 - hb[1] for s in run.steps)                      # never inside the ceiling
    assert run.steps[i + 1].vy > 0                                         # falls afterwards (gravity of the next step)
    assert run.steps[-1].standing and run.steps[-1].y == stand_y(12, hb)


@emulator
def test_a_wall_stops_the_horizontal_move_flush_and_the_fall_goes_on(normal):
    hb = hero_hitbox()
    ox, _, hw, _ = hb
    right = rows13()
    left = rows13()
    for row in range(12):
        put(right, 8, row, "#")                                 # x 128 to 143
        put(left, 4, row, "#")                                  # x 64 to 79
    r = Run(right, x=100, y=40, pads=[PAD_RIGHT] * 70)
    l = Run(left, x=110, y=40, pads=[PAD_LEFT] * 70)
    play(normal, [r, l])
    for run, want_x in ((r, 128 - ox - hw), (l, 80 - ox)):
        hits = [i for i, s in enumerate(run.steps) if s.x == want_x and s.xf == 0 and s.vx == 0]
        assert hits, f"never flush against the wall (want x {want_x}): {[s.x for s in run.steps[:40]]}"
        first = hits[0]
        assert all(s.x == want_x and s.vx == 0 for s in run.steps[first:])          # held against the wall, velocity zero
        slide = [s.y for s in run.steps[first:]]
        assert slide == sorted(slide) and slide[0] < slide[-1], "the fall did not go on along the wall"       # y keeps increasing (a wall slide)
        assert run.steps[-1].standing and run.steps[-1].y == stand_y(12, hb)


@emulator
def test_drop_through_starts_only_on_a_platform_without_solid_below(normal):
    hb = hero_hitbox()
    # a platform at row 9 and the floor at row 12
    room = rows13("", "", "", "", "", "", "", "", "", "...=======")
    drop = Run(room, x=64, y=stand_y(9, hb), flags=STANDING, pads=[PAD_DOWN | PAD_A] + [PAD_DOWN] * 60)
    stay = Run(room, x=64, y=stand_y(9, hb), flags=STANDING, pads=[PAD_DOWN] * 30)
    # the hitbox spans a platform cell and a solid cell next to it: down plus jump is a jump (R16.16)
    mixed = rows13("", "", "", "", "", "", "", "", "", "....=#")
    jump = Run(mixed, x=70, y=stand_y(9, hb), flags=STANDING, pads=[PAD_DOWN | PAD_A] + [PAD_DOWN | PAD_A] * 10)
    # Drop_Through is not a jump: no upward velocity ever
    play(normal, [drop, stay, jump])
    cfg = constants(normal)
    first = drop.steps[0]
    assert not first.standing and first.vy > 0 and first.drop == cfg["PHYS_DROP_THROUGH_FRAMES"] - 1
    assert all(s.vy >= 0 for s in drop.steps)
    assert all(not (s.standing and s.y == stand_y(9, hb)) for s in drop.steps), "stood on the platform again"
    assert drop.steps[-1].standing and drop.steps[-1].y == stand_y(12, hb)
    assert [s.drop for s in drop.steps[:cfg["PHYS_DROP_THROUGH_FRAMES"] + 1]] == list(range(cfg["PHYS_DROP_THROUGH_FRAMES"] - 1, -1, -1)) + [0]
    assert all(s.standing and s.y == stand_y(9, hb) for s in stay.steps)
    assert jump.steps[0].vy < 0 and jump.steps[0].drop == 0 and not jump.steps[0].standing


@emulator
def test_the_clamps_terminal_velocity_room_edges_and_both_directions(normal):
    hb = hero_hitbox()
    cfg = constants(normal)
    ox, _, hw, _ = hb
    room = rows13()
    fall = Run(room, x=64, y=0, pads=[0] * 60)
    to_left = Run(room, x=20, y=stand_y(12, hb), flags=STANDING, pads=[PAD_LEFT] * 30)
    to_right = Run(room, x=200, y=stand_y(12, hb), flags=STANDING, pads=[PAD_RIGHT] * 80)
    both = Run(room, x=100, y=stand_y(12, hb), flags=STANDING, pads=[PAD_LEFT | PAD_RIGHT] * 10)
    walk = Run(room, x=20, y=stand_y(12, hb), flags=STANDING, pads=[PAD_RIGHT] * 4)
    play(normal, [fall, to_left, to_right, both, walk])
    assert max(s.vy for s in fall.steps) == cfg["PHYS_TERMINAL_FALL_VELOCITY"]
    assert fall.steps[-1].standing
    assert (to_left.steps[-1].x, to_left.steps[-1].xf) == (-ox, 0) and to_left.steps[-1].vx == 0
    assert (to_right.steps[-1].x, to_right.steps[-1].xf) == (256 - ox - hw, 0) and to_right.steps[-1].vx == 0
    assert all(s.x == 100 and s.vx == 0 for s in both.steps)
    assert [(s.x, s.xf) for s in walk.steps] == [(21, 128), (23, 0), (24, 128), (26, 0)]       # 1.5 pixels a step, truncated toward negative infinity


@emulator
def test_a_jump_start_needs_a_new_press_and_the_release_gravity_cuts_a_tap(normal):
    hb = hero_hitbox()
    cfg = constants(normal)
    room = rows13()
    full = Run(room, x=64, y=stand_y(12, hb), flags=STANDING, pads=[PAD_A] * 80)
    tap = Run(room, x=64, y=stand_y(12, hb), flags=STANDING, pads=[PAD_A] + [0] * 79)
    held_before = Run(room, x=64, y=stand_y(12, hb), flags=STANDING, prev=PAD_A, pads=[PAD_A] * 5)         # A was already down: no press
    play(normal, [full, tap, held_before])
    assert full.steps[0].vy == -cfg["PHYS_INITIAL_JUMP_VELOCITY"] + cfg["PHYS_GRAVITY"]                    # R17.2: jump start, then Gravity; R16.21: A counts as held
    assert tap.steps[0].vy == full.steps[0].vy
    assert tap.steps[1].vy == full.steps[0].vy + cfg["PHYS_RELEASE_GRAVITY"]                                # released: the released-jump Gravity from the next step
    rise = lambda r: stand_y(12, hb) - min(s.y for s in r.steps)        # noqa: E731
    assert rise(tap) < rise(full)
    assert all(s.standing and s.vy == 0 for s in held_before.steps)


@emulator
def test_tap_and_full_jump_heights_match_the_physics_report(normal):
    """R15.13, R16.20 (P7): the Engine's Full_Jump and Tap_Jump from a standing start rise exactly as far as the Build_Tool's Physics_Step model,
    which is what the Physics_Report prints. Exact in 1/256 pixel (R15.13 asks for 1 pixel)."""
    hb = hero_hitbox()
    room = rows13()
    ground = stand_y(12, hb)
    full = Run(room, x=64, y=ground, flags=STANDING, pads=[PAD_A] * 60 + [0] * 5)
    tap = Run(room, x=64, y=ground, flags=STANDING, pads=[PAD_A] + [0] * 64)
    play(normal, [full, tap])
    report = physics_report(yaml.safe_load((REPO / "games" / "template" / "config" / "physics.yaml").read_text()))
    params = PhysicsParams.from_values(yaml.safe_load((REPO / "games" / "template" / "config" / "physics.yaml").read_text()))
    rise = lambda r: ground * 256 - min(s.y * 256 + s.yf for s in r.steps)        # noqa: E731
    assert rise(full) == simulate_jump(params).apex and abs(rise(full) / 256 - report.full_jump_px) < 1
    assert rise(tap) == simulate_jump(params, held_frames=1).apex and abs(rise(tap) / 256 - report.tap_jump_px) < 1
    assert rise(tap) <= rise(full)
    print(f"Full_Jump {rise(full) / 256} px, Tap_Jump {rise(tap) / 256} px (Physics_Report {report.full_jump_px}, {report.tap_jump_px})")


@emulator
def test_the_largest_speeds_still_land_and_stop_flush(fast):
    """A fall of 16 pixels a frame onto a floor one Metatile thick, and 8 pixels a frame into a wall one Metatile thick: nothing is skipped (R17.6, R17.7)."""
    hb = hero_hitbox()
    ox, _, hw, _ = hb
    room = Room.from_ascii(["." * 16] * 15 + ["#" * 16])               # 16 rows: the floor is row 15 (y 240 to 255)
    wall = Room.from_ascii([".......#........"] * 15 + ["#" * 16])
    fall = Run(room, x=64, y=0, pads=[0] * 40)
    run = Run(wall, x=0, y=stand_y(15, hb), flags=STANDING, pads=[PAD_RIGHT] * 40)
    play(fast, [fall, run])
    cfg = constants(fast)
    assert cfg["PHYS_TERMINAL_FALL_VELOCITY"] == 16 * 256
    assert max(s.vy for s in fall.steps) == 16 * 256
    assert fall.steps[-1].standing and fall.steps[-1].y == stand_y(15, hb)
    assert (run.steps[-1].x, run.steps[-1].xf) == (112 - ox - hw, 0) and run.steps[-1].vx == 0
    for r in (fall, run):
        prev = None
        for s in r.steps:
            if prev is not None:
                assert abs(s.x - prev.x) <= 16 and abs(s.y - prev.y) <= 16
            prev = s


# ------------------------------------------------------------------------------------------------ task 8.3: horizontal movement

@emulator
def test_horizontal_velocity_approaches_the_target_by_the_ground_and_air_steps(slow):
    """R16.2 to R16.5, design 5.15: ground acceleration 0.5, ground deceleration 0.25, air acceleration 0.125, walking speed 1.5 (raw 128, 64, 32, 384).
    The velocity never passes the target, never passes zero when it slows, and a reversal goes through zero at the acceleration."""
    hb = hero_hitbox()
    room = rows13()
    ground = stand_y(12, hb)
    start = Run(room, x=60, y=ground, flags=STANDING, pads=[PAD_RIGHT] * 6 + [0] * 8)                           # speed up, hold, slow down
    reverse = Run(room, x=120, y=ground, flags=STANDING, vx=384, pads=[PAD_LEFT] * 5)                           # 384 toward -384 by 128
    both = Run(room, x=120, y=ground, flags=STANDING, vx=384, pads=[PAD_LEFT | PAD_RIGHT] * 8)                  # no direction: the deceleration
    air = Run(room, x=120, y=10, pads=[PAD_RIGHT] * 14 + [0] * 3)                                               # in the air: 32 a step
    air_back = Run(room, x=120, y=10, vx=-96, pads=[PAD_RIGHT] * 4)                                             # toward the target from the other side
    play(slow, [start, reverse, both, air, air_back])
    assert [s.vx for s in start.steps] == [128, 256, 384, 384, 384, 384, 320, 256, 192, 128, 64, 0, 0, 0]
    assert [s.vx for s in reverse.steps] == [256, 128, 0, -128, -256]
    assert [s.vx for s in both.steps] == [320, 256, 192, 128, 64, 0, 0, 0]
    assert [s.vx for s in air.steps[:14]] == [32 * i for i in range(1, 13)] + [384, 384] and not any(s.standing for s in air.steps[:14])
    assert [s.vx for s in air.steps[14:]] == [352, 320, 288]                                                    # toward zero by the same step
    assert [s.vx for s in air_back.steps] == [-64, -32, 0, 32]
    assert all(s.x >= 0 for s in start.steps)
    assert start.steps[0].flags & FACING_LEFT == 0 and reverse.steps[0].flags & FACING_LEFT


# ------------------------------------------------------------------------------------------------ task 8.3: Coyote_Time, Jump_Buffer, landing

EV_JUMP, EV_LOST, EV_PRESS, EV_LANDED = 1, 2, 4, 8


def jump_steps(run):
    """The indices of the steps in which a jump started (the Engine's own event flag)."""
    return [i for i, s in enumerate(run.steps) if s.ev & EV_JUMP]


def first_jump_vy(built):
    cfg = constants(built)
    return -cfg["PHYS_INITIAL_JUMP_VELOCITY"] + cfg["PHYS_GRAVITY"]


@emulator
def test_coyote_time_0_4_and_15(variant):
    """R16.10 to R16.13, R16.17: support is lost on step 0 (the Player is marked standing with nothing under it, y = 100). A new press on step k starts a
    ground jump for k = 1 to N and never for k = 0 or k > N; the counter reads N after the loss and counts down; the jump zeroes it; a mash of presses
    gives one jump at most."""
    hb = hero_hitbox()
    for n in (0, 4, 15):
        built = variant(n, 0, 2)
        room = rows13()
        runs = [Run(room, x=64, y=100, flags=STANDING, pads=[0] * k + [PAD_A] * 8) for k in range(0, n + 3)]
        mash = Run(room, x=64, y=100, flags=STANDING, pads=[PAD_A, 0] * 8)
        late = Run(room, x=64, y=100, flags=STANDING, pads=[0] * 3 + [PAD_A, 0] * 6)            # first press at step 3, then every other step
        play(built, runs + [mash, late])
        for k, r in enumerate(runs):
            want = [k] if 1 <= k <= n else []
            assert jump_steps(r) == want, (n, k, jump_steps(r))
            assert r.steps[0].ev & EV_LOST and not r.steps[0].standing
            for j, s in enumerate(r.steps[:k + 1]):
                if j < k or not want:
                    assert s.coyote == max(n - j, 0), (n, k, j, s.coyote)
            if want:
                s = r.steps[k]
                assert s.vy == first_jump_vy(built) and s.coyote == 0 and s.buffer == 0 and not s.standing
        assert len(jump_steps(mash)) == 0 if n < 2 else jump_steps(mash) == [2]          # presses on steps 0, 2, 4, ...: the one on step 2 jumps if N >= 2
        late_want = [3] if 1 <= 3 <= n else []
        assert jump_steps(late) == late_want, (n, jump_steps(late))                      # a second press, two steps later, finds the counter at zero


@emulator
def test_walking_off_a_ledge_starts_coyote_time_and_a_jump_starts_none(variant):
    """R16.10, R16.11: walking off a block loses support without a jump (Coyote_Time starts); a jump, and Drop_Through, do not start it."""
    hb = hero_hitbox()
    built = variant(4, 0, 2)
    room = rows13()
    for col in range(0, 6):
        put(room, col, 11, "#")                              # a block 6 Metatiles wide, one above the floor (y 176 to 191)
    ground = stand_y(11, hb)
    off = Run(room, x=60, y=ground, flags=STANDING, pads=[PAD_RIGHT] * 40)
    jump = Run(room, x=60, y=ground, flags=STANDING, pads=[PAD_A] + [0] * 10)
    drop_room = rows13("", "", "", "", "", "", "", "", "", "...=======")
    drop = Run(drop_room, x=64, y=stand_y(9, hb), flags=STANDING, pads=[PAD_DOWN | PAD_A] + [PAD_DOWN] * 10)
    play(built, [off, jump, drop])
    lost = [i for i, s in enumerate(off.steps) if s.ev & EV_LOST]
    assert len(lost) == 1 and off.steps[lost[0]].coyote == 4 and not off.steps[lost[0]].standing
    assert off.steps[lost[0] - 1].standing and off.steps[lost[0] - 1].coyote == 0
    assert all(s.coyote == 0 for s in jump.steps) and all(s.coyote == 0 for s in drop.steps)
    assert not any(s.ev & EV_LOST for s in jump.steps[:3]) and jump.steps[0].ev & EV_JUMP
    assert drop.steps[0].drop and not any(s.ev & EV_LOST for s in drop.steps)


def landing_step(run):
    return next(i for i, s in enumerate(run.steps) if s.ev & EV_LANDED)


@emulator
def test_jump_buffer_0_4_and_15(variant):
    """R16.14, R16.15, R16.18: a press made m steps before the landing step T (m = 0: the landing step itself) is remembered for J steps and starts a jump
    on step T + 1 when m < J; a press on T + 1 always jumps; later presses of the same run do not exist, so there is at most one jump."""
    hb = hero_hitbox()
    for j in (0, 4, 15):
        built = variant(0, j, 3)
        room = rows13()
        dry = Run(room, x=64, y=60, pads=[0] * 40)
        play(built, [dry])
        t = landing_step(dry)
        assert t > j + 2
        runs = []
        ms = list(range(-1, j + 3))
        for m in ms:
            p = t - m
            runs.append(Run(room, x=64, y=60, pads=[0] * p + [PAD_A] * (120 - p)))
        play(built, runs)
        for m, r in zip(ms, runs):
            p = t - m
            want = [t + 1] if (m == -1 or m < j) else []
            assert jump_steps(r) == want, (j, m, jump_steps(r), want)
            if m >= 0 and j:
                for q in range(0, min(j, t + 1 - p)):
                    assert r.steps[p + q].buffer == j - q, (j, m, q)             # loaded with J after the press, one less each step
            if want:
                assert r.steps[t + 1].buffer == 0 and r.steps[t + 1].vy == first_jump_vy(built)
            else:
                assert all(s.buffer == 0 for s in r.steps[:p]) and (j == 0 or m < 0 or r.steps[p].buffer == j)


@emulator
def test_a_buffered_press_does_not_survive_a_jump_or_a_drop(variant):
    """R16.15: the remembered press is cleared when it starts a jump, and when Drop_Through uses it; a press used by a jump leaves no second jump."""
    hb = hero_hitbox()
    built = variant(4, 15, 2)
    room = rows13()
    # a press 5 steps before landing, then released and no new press: exactly one jump, at the landing step + 1
    dry = Run(room, x=64, y=60, pads=[0] * 40)
    play(built, [dry])
    t = landing_step(dry)
    one = Run(room, x=64, y=60, pads=[0] * (t - 5) + [PAD_A] + [0] * 100)
    # down held when a buffered press lands on a platform with nothing solid below: Drop_Through, no jump, and nothing is left in the buffer
    plat = rows13("", "", "", "", "", "", "", "", "", "...=======")
    dry2 = Run(plat, x=64, y=60, pads=[0] * 40)
    play(built, [dry2])
    t2 = landing_step(dry2)
    dropped = Run(plat, x=64, y=60, pads=[0] * (t2 - 3) + [PAD_A | PAD_DOWN] * 4 + [PAD_DOWN] * 60)
    play(built, [one, dropped])
    assert jump_steps(one) == [t + 1]
    assert jump_steps(dropped) == [] and dropped.steps[t2 + 1].drop == constants(built)["PHYS_DROP_THROUGH_FRAMES"] - 1
    assert dropped.steps[t2 + 1].buffer == 0 and dropped.steps[-1].standing and dropped.steps[-1].y == stand_y(12, hb)


@emulator
def test_the_landing_frame_runs_for_the_configured_frames(variant):
    """R16.9: the landing animation counter is loaded on the landing step with the configured frames, counts down once a step, and is cleared by a jump
    or by losing support. It is never loaded when nothing landed."""
    hb = hero_hitbox()
    for frames in (2, 4, 9):
        built = variant(4, 4, frames)
        room = rows13()
        dry = Run(room, x=64, y=60, pads=[0] * 60)
        play(built, [dry])
        t = landing_step(dry)
        stand = Run(room, x=64, y=stand_y(12, hb), flags=STANDING, pads=[0] * 20)
        jump = Run(room, x=64, y=60, pads=[0] * (t + 3) + [PAD_A] + [0] * 5)
        off = Run(room, x=64, y=60, land=5, flags=STANDING, pads=[0] * 3)
        play(built, [stand, jump, off])
        assert [s.land for s in dry.steps[:t]] == [0] * t
        assert [s.land for s in dry.steps[t:t + frames + 3]] == [frames - q for q in range(frames)] + [0] * 3
        assert all(s.land == 0 for s in stand.steps)
        jt = jump_steps(jump)[0]
        assert jt == t + 3 and [s.land for s in jump.steps[t:jt + 1]] == [frames, max(frames - 1, 0), max(frames - 2, 0), 0]
        assert off.steps[0].ev & EV_LOST and all(s.land == 0 for s in off.steps)


# ------------------------------------------------------------------------------------------------ P9

def random_room(rng, pits):
    width, rows = rng.choice([(16, 13), (16, 16), (19, 12)])      # a width other than 16 has 12 rows since task 30 (the lookup clamps it)
    solid, plat, ladder = rng.uniform(0.03, 0.35), rng.uniform(0.0, 0.2), rng.uniform(0.0, 0.05)
    types = []
    for _ in range(width * rows):
        k = rng.random()
        types.append(COL_SOLID if k < solid else COL_PLATFORM if k < solid + plat else COL_LADDER if k < solid + plat + ladder else COL_EMPTY)
    for col in range(width):                                        # the bottom row: solid, with gaps when pits are allowed
        types[(rows - 1) * width + col] = COL_EMPTY if (pits and rng.random() < 0.15) else COL_SOLID
    if rng.random() < 0.5:                                          # sometimes a ceiling as well
        for col in range(width):
            types[col] = COL_SOLID
    return Room(width, rows, types)


def random_pads(rng, steps, start=False):
    """Random controller bytes held for random lengths. Start pauses since task 8.4 (R22.13), so the movement properties leave it out (`start` False: the
    Start choice becomes no button, and the random stream is the one of 8.2 and 8.3); the state machine test of 8.4 asks for it."""
    pads = []
    while len(pads) < steps:
        pad = 0
        pad |= rng.choice([0, PAD_LEFT, PAD_RIGHT, PAD_LEFT, PAD_RIGHT, PAD_LEFT | PAD_RIGHT])
        if rng.random() < 0.3:
            pad |= PAD_DOWN
        if rng.random() < 0.55:
            pad |= PAD_A
        extra = rng.choice([0, 0, 0, PAD_UP, PAD_B, PAD_START, PAD_SELECT])
        pad |= extra if start or extra != PAD_START else 0
        pads += [pad] * rng.choice([1, 1, 2, 3, 5, 8, 13, 21])
    return pads[:steps]


def random_start(rng, room, hb):
    ox, oy, hw, hh = hb
    while True:
        x = rng.randrange(-ox, room.width * 16 - ox - hw + 1)
        y = rng.randrange(-oy, room.rows * 16 - oy - hh + 1)
        if not room.overlaps_solid(x, y, hb):
            return x, y


def check_p9(run, terminal, label):
    """R16.19, R17.16, R17.17 and the standing flag, over every step of a run."""
    room, hb = run.room, run.hb
    ox, oy, hw, hh = hb
    px, py = run.x, run.y
    worst = {"vy": 0, "dx": 0, "dy": 0}
    for i, s in enumerate(run.steps):
        where = f"{label} step {i} {s}"
        assert s.vy <= terminal, where
        assert abs(s.x - px) <= 16 and abs(s.y - py) <= 16, where
        assert not room.overlaps_solid(s.x, s.y, hb), where
        assert 0 <= s.x + ox and s.x + ox + hw <= room.width * 16, where                      # inside the Room sideways
        if s.standing:
            below = s.y + oy + hh
            cells = {room.type_at(px_, below) for px_ in range(s.x + ox, s.x + ox + hw)}
            assert COL_SOLID in cells or (COL_PLATFORM in cells and below % 16 == 0), where
        worst["vy"] = max(worst["vy"], s.vy)
        worst["dx"] = max(worst["dx"], abs(s.x - px))
        worst["dy"] = max(worst["dy"], abs(s.y - py))
        px, py = s.x, s.y
    return worst


def p9_runs(built, count, steps, seed):
    rng = random.Random(seed)
    hb = hero_hitbox()
    fast_rom = constants(built)["PHYS_TERMINAL_FALL_VELOCITY"] > 16 * 100
    runs = []
    for _ in range(count):
        room = random_room(rng, pits=not fast_rom)
        x, y = random_start(rng, room, hb)
        runs.append(Run(room, x=x, y=y, xf=rng.randrange(256), yf=rng.randrange(256), pads=random_pads(rng, steps), prev=rng.choice([0, PAD_A])))
    return runs


def report_cycles(runs, label):
    cycles = [s.cycles for r in runs for s in r.steps if s.cycles]
    print(f"cycles {label}: physics_step max {max(cycles)}, mean {sum(cycles) / len(cycles):.0f}, min {min(cycles)} over {len(cycles)} steps "
          f"(budget {BUDGET_STEP_CYCLES}, {sum(1 for r in runs for s in r.steps) - len(cycles)} steps left out: an interrupt ran inside)")
    return max(cycles)


@emulator
def test_p9_50_random_sequences_of_3600_steps(normal):
    runs = p9_runs(normal, P9_SEQUENCES, P9_STEPS, SEED)
    play(normal, runs, timeout_s=1500)
    terminal = constants(normal)["PHYS_TERMINAL_FALL_VELOCITY"]
    worst = [check_p9(r, terminal, f"sequence {i}") for i, r in enumerate(runs)]
    standing = sum(s.standing for r in runs for s in r.steps)
    total = sum(len(r.steps) for r in runs)
    print(f"P9: {len(runs)} sequences of {P9_STEPS} steps; standing on {standing} of {total} steps; "
          f"largest downward velocity {max(w['vy'] for w in worst)}, largest displacement x {max(w['dx'] for w in worst)}, y {max(w['dy'] for w in worst)}")
    assert 0.05 < standing / total < 0.95, "the random inputs hardly exercise landing and leaving the ground"
    assert max(w["dy"] for w in worst) >= 3 and max(w["dx"] for w in worst) >= 1
    assert report_cycles(runs, "normal") <= BUDGET_STEP_CYCLES


@emulator
def test_p9_with_the_largest_speeds(fast):
    """The same invariants at 8 pixels a frame sideways and 16 downward, where a skipped Metatile is possible if the resolve is wrong."""
    runs = p9_runs(fast, 12, P9_STEPS, SEED + 1)
    play(fast, runs, timeout_s=900)
    terminal = constants(fast)["PHYS_TERMINAL_FALL_VELOCITY"]
    worst = [check_p9(r, terminal, f"fast sequence {i}") for i, r in enumerate(runs)]
    print(f"P9 fast: largest downward velocity {max(w['vy'] for w in worst)}, largest displacement x {max(w['dx'] for w in worst)}, y {max(w['dy'] for w in worst)}")
    assert max(w["dx"] for w in worst) >= 8 and max(w["dy"] for w in worst) >= 8
    assert report_cycles(runs, "fast") <= BUDGET_STEP_CYCLES


# ------------------------------------------------------------------------------------------------ P8

def check_p8(run, coyote_n, buffer_j, landing, drop_frames, label):
    """R16.9 to R16.18 over one run, from the Engine's own event flags and counters.
    Invariants: a jump that starts in the air (a ground jump through Coyote_Time) comes 1 to N steps after the step that lost support, with no landing in
    between, and at most one for each loss (R16.17); a jump needs a press on its own step or at most J steps before, and every press is used at most
    once (R16.18); a press that nothing used is flagged, and the flag is exact. The counters of Coyote_Time, Jump_Buffer and the landing animation are
    compared on every step with a model of the rules. Returns (jumps, air jumps, buffered jumps, landings)."""
    prev_standing = bool(run.flags & STANDING)
    prev_a = bool(run.prev & PAD_A)
    drop_prev = run.drop
    unused, last_loss, air_since = [], None, 0
    c = b = l = 0
    jumps = air_jumps = buffered = landings = 0
    for i, s in enumerate(run.steps):
        where = f"{label} step {i} {s}"
        pad_a = bool(run.pads[i] & PAD_A)
        press = pad_a and not prev_a
        if press:
            unused.append(i)
        jump = bool(s.ev & EV_JUMP)
        drop_start = drop_prev == 0 and s.drop == drop_frames - 1
        assert bool(s.ev & EV_PRESS) == (press and not jump and not drop_start), where
        if jump:
            jumps += 1
            if not prev_standing:
                air_jumps += 1
                assert last_loss is not None and 1 <= i - last_loss <= coyote_n and air_since == 0, where     # R16.17
                air_since += 1
            usable = [p for p in unused if p == i or i - p <= buffer_j]
            assert usable, where                                                                              # R16.18
            buffered += max(usable) < i
            unused.clear()
        if drop_start:
            unused.clear()
        if s.ev & EV_LOST:
            last_loss, air_since = i, 0
        if s.ev & EV_LANDED:
            last_loss, air_since = None, 0
            landings += 1
        if jump:
            c = b = 0
        if drop_start:
            b = 0
        c, b, l = max(c - 1, 0), max(b - 1, 0), max(l - 1, 0)
        if s.ev & EV_LOST:
            c = coyote_n
        if s.ev & EV_PRESS:
            b = buffer_j
        if s.ev & (EV_JUMP | EV_LOST):
            l = 0
        if s.ev & EV_LANDED:
            c, l = 0, landing
        assert (s.coyote, s.buffer, s.land) == (c, b, l), where
        prev_standing, prev_a, drop_prev = s.standing, pad_a, s.drop
    return jumps, air_jumps, buffered, landings


def p8_check_all(built, runs, coyote_n, buffer_j, landing, label):
    cfg = constants(built)
    terminal = cfg["PHYS_TERMINAL_FALL_VELOCITY"]
    totals = [0, 0, 0, 0]
    for i, r in enumerate(runs):
        check_p9(r, terminal, f"{label} sequence {i}")
        got = check_p8(r, coyote_n, buffer_j, landing, cfg["PHYS_DROP_THROUGH_FRAMES"], f"{label} sequence {i}")
        totals = [a + g for a, g in zip(totals, got)]
    print(f"P8 {label}: jumps {totals[0]}, ground jumps through Coyote_Time {totals[1]}, jumps from a remembered press {totals[2]}, landings {totals[3]}")
    return totals


@emulator
def test_p8_50_random_sequences_of_3600_steps(normal):
    """P8 with the template values (Coyote_Time 4, Jump_Buffer 4, landing 4): 50 random sequences of 3,600 steps."""
    runs = p9_runs(normal, P9_SEQUENCES, P9_STEPS, SEED + 2)
    play(normal, runs, timeout_s=1500)
    jumps, air, buffered, landings = p8_check_all(normal, runs, 4, 4, 4, "template")
    assert air > 50 and buffered > 50 and landings > 500, "the random inputs hardly exercise Coyote_Time and the Jump_Buffer"


@emulator
def test_p8_with_the_extreme_timings(variant):
    """The same at Coyote_Time and Jump_Buffer 0 (no ground jump in the air, no remembered press) and at 15 (the largest), 12 sequences each."""
    off = variant(0, 0, 2)
    runs = p9_runs(off, 12, P9_STEPS, SEED + 3)
    play(off, runs, timeout_s=900)
    jumps, air, buffered, _ = p8_check_all(off, runs, 0, 0, 2, "Coyote 0, Buffer 0")
    assert air == 0 and buffered == 0 and jumps > 50
    big = variant(15, 15, 9)
    runs = p9_runs(big, 12, P9_STEPS, SEED + 4)
    play(big, runs, timeout_s=900)
    jumps, air, buffered, _ = p8_check_all(big, runs, 15, 15, 9, "Coyote 15, Buffer 15")
    assert air > 10 and buffered > 10


@emulator
def test_p8_and_p9_with_slow_accelerations(slow):
    """P8 and P9 with the approach rule doing real work (ground acceleration 0.5, ground deceleration 0.25, air acceleration 0.125): 12 sequences, and the
    step cycles of the slowest path through `approach`."""
    runs = p9_runs(slow, 12, P9_STEPS, SEED + 5)
    play(slow, runs, timeout_s=900)
    p8_check_all(slow, runs, 4, 4, 4, "slow accelerations")
    assert any(0 < abs(s.vx) < 384 for r in runs for s in r.steps), "the velocity never took a value between zero and the walking speed"
    assert report_cycles(runs, "slow accelerations") <= BUDGET_STEP_CYCLES
