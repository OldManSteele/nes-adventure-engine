"""Task 9.1: the Camera and the Doorway and Door triggers (engine/src/world.s; R10.1 to R10.8, R10.12 to R10.17, R10.19, R11.4, R11.5, R11.10, R11.11, R11.23 to R11.25;
design 4.1, 4.4, 5.19).

The ROM is the task 9 test ROM of games/template (`nesbuild build games/template --world-probe`): the view-only ROM plus world.s in code bank 2 and the probe of
engine/src/world_probe.c. The Lua script of this file plays *steps*: for each step it writes values into the ROM's RAM (the Player state, the Camera state, the
buttons), asks the probe for one operation (camera_update, triggers_test, room_load, camera_start) and records values and the cycles of the routine after it. The
Python side checks the records against models that do not read the ROM:
  - the Camera: a follow model (centred on the Player, clamps, at most 16 pixels a frame) and the Streaming entry that a 16 pixel boundary calls for;
  - on the real Rooms of the template and of a second Game_Project with bigger Rooms, the nametables that the PPU holds after the Camera has walked through a Room
    and back, against the Metatile_Map drawn through the Metatile_Table (the reference of test_viewer_tour.py).
The Doorway and Door tests are at the end of this file."""
import random
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

import pytest
import yaml

from harness import load_symbols, ring, run_rom
from nesbuild.build import build_project
from nesbuild.rooms import decode_room_blob

HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
TEMPLATE = REPO / "games" / "template"
sys.path.insert(0, str(REPO / "build_tool" / "scripts"))
sys.path.insert(0, str(HARNESS_DIR / "tests"))
emulator = pytest.mark.emulator

NON, HORIZONTAL, VERTICAL = 0, 1, 2
EDGES = {HORIZONTAL: (128, 128, 128), VERTICAL: (96, 96, 96)}    # the Camera keeps the Player on the centre: screen x 128 (R2.13) and line 96 of the 192 line Playfield (R2.14), task 13A.1; no dead zone
MAP_BASE = 0xC000           # the Room map of a synthetic Room: any bytes of the fixed bank (Streaming reads them, nothing checks the picture)
MAX_STEP = 16
SEED = 91


def hero_hitbox():
    """(offset_x, offset_y, width, height) of the Player's Sprite_Definition in the template (R3.9)."""
    sprites = yaml.safe_load((TEMPLATE / "config" / "sprites.yaml").read_text())["sprites"]
    hb = next(s for s in sprites if s["name"] == "hero")["hitbox"]
    return hb["offset_x"], hb["offset_y"], hb["width"], hb["height"]


# ------------------------------------------------------------------------------------------------ the step player (Lua)
LUA = r"""
local CPU_MEM = CPU
local intr, t0, cyc = false, 0, 0
local k, snaps = 0, 0
local HOOKS = { [1] = {"_camera_update", "camera_update_rts"}, [5] = {"_camera_update", "camera_update_rts"},
                [4] = {"_camera_start", "camera_start_rts"}, [2] = {"_triggers_test", "triggers_test_rts"} }
on_exec("nmi", function() intr = true end)
on_exec("irq", function() intr = true end)
local seen = {}
for _, h in pairs(HOOKS) do
  if SYM[h[1]] ~= nil and not seen[h[1]] then
    seen[h[1]] = true
    on_exec(h[1], function() intr = false; t0 = cycles() end)
    on_exec(h[2], function() cyc = intr and 0 or (cycles() - t0 + 6) end)
  end
end
-- Task 9.2: transition_begin and transition_step are C code with no rts label, so they are timed from their first instruction to wp_after (the return half of the
-- banked call and the store of wp_result included: an upper bound). Only the two operations are timed this way.
-- They run long enough for the split IRQ to land inside, so the IRQ's cycles (entry 7, the handler, rti 6) are taken out instead of dropping the call; a call with an NMI
-- inside is still dropped (cycles 0).
local tx_armed, tx_nmi, tx_irq, irq_t0 = false, false, 0, 0
-- Task 9.4: transition_frame and transition_respawn call these routines, so a call that is already timed is not timed again from the inner entry.
for _, name in ipairs({"_transition_begin", "_transition_step", "_fade_begin", "_fade_step", "_fade_begin_respawn", "_transition_frame", "_transition_respawn"}) do
  if SYM[name] ~= nil then on_exec(name, function() if not tx_armed then tx_nmi = false; tx_irq = 0; t0 = cycles(); tx_armed = true end end) end
end
if SYM["_transition_step"] ~= nil then
  on_exec("nmi", function() tx_nmi = true end)
  on_exec("irq", function() irq_t0 = cycles() end)
  on_exec("irq_exit", function() tx_irq = tx_irq + (cycles() - irq_t0) + 13 end)
  on_exec("wp_after", function() if tx_armed then cyc = tx_nmi and 0 or (cycles() - t0 - tx_irq); tx_armed = false end end)
end
local function put(s)
  local a = sym(s[1]) + s[2]
  local v, n = s[3], s[4]
  v = v % (1 << (8 * n))
  for i = 0, n - 1 do emu.write(a + i, v % 256, CPU_MEM); v = v // 256 end
end
local function nametables()
  local t = {}
  for a = 0x2000, 0x2FFF do t[#t + 1] = string.format("%02x", ppu_read(a)) end
  return table.concat(t)
end
local out = {}
-- Task 9.3: the writes to $6000 to $7FFF (the PRG-RAM holds only the Save_Slot; only save_write and save_erase of the --flow ROM write it, task 13A.4): a Fade_Transition writes nothing there (R13.8)
local sram_writes = 0
emu.addMemoryCallback(function() sram_writes = sram_writes + 1 end, emu.callbackType.write, 0x6000, 0x7FFF)
at_frame(2, function() wr8("viewer_probe", 3) end)
on_exec("wp_before", function()
  if k >= #STEPS then return end
  local s = STEPS[k + 1]
  for _, w in ipairs(s.w) do put(w) end
  wr8("wp_pad", s.pad or 0)
  wr8("wp_room", s.room or 0)
  wr8("wp_op", s.op)
  cyc = 0
end)
on_exec("wp_after", function()
  if k >= #STEPS then return end
  local s = STEPS[k + 1]
  local rec = {}
  for _, r in ipairs(READS) do
    if r[1] == "@ppu" then                                          -- task 9.3: PPU memory (the palettes), the address in r[2]
      for i = 0, r[3] - 1 do rec[#rec + 1] = string.format("%02x", ppu_read(r[2] + i)) end
    else
      local a = sym(r[1]) + r[2]
      for i = 0, r[3] - 1 do rec[#rec + 1] = string.format("%02x", emu.read(a + i, CPU_MEM)) end
    end
  end
  rec[#rec + 1] = string.format("%04x", cyc)
  out[#out + 1] = table.concat(rec)
  if s.rec then
    local a, t = rd16("tr_rec"), {}
    for i = 0, 18 do t[#t + 1] = string.format("%02x", emu.read(a + i, CPU_MEM)) end
    info("rec" .. k, table.concat(t))
  end
  if s.snap then
    snaps = snaps + 1
    info("snap" .. snaps, rd16("rl_cam") .. ":" .. nametables())
    info("mir" .. snaps, emu.getState()["mapper.regA000"])          -- the MMC3 mirroring register as the hardware has it (task 9.2)
    if s.oam then
      local o, a = {}, sym("oam_buf")
      for i = 0, 255 do o[#o + 1] = string.format("%02x", emu.read(a + i, CPU_MEM)) end
      info("oam" .. snaps, table.concat(o))
    end
  end
  k = k + 1
  if k == #STEPS then
    info("records", table.concat(out, ","))
    info("sram_writes", sram_writes)
    info("steps", k)
    expect_eq("steps played", k, #STEPS)
    finish()
  end
end)
"""


@dataclass
class Step:
    op: int
    w: list = field(default_factory=list)       # writes: (symbol, offset, value, bytes)
    pad: int = 0
    room: int = 0
    snap: bool = False
    rec: bool = False           # dump the 19 bytes at tr_rec after the step (info key rec<k>, k = the step's index from 0)
    oam: bool = False           # with snap: also dump the 256 bytes of the OAM_Shadow_Buffer (info key oam<n>, n = the snapshot's number from 1; task 9.2)


def lua_steps(steps, reads):
    def lw(w):
        return "{" + ",".join((f'"{x}"' if isinstance(x, str) else str(x)) for x in w) + "}"
    items = [f'{{op={s.op}, pad={s.pad}, room={s.room}, snap={"true" if s.snap else "false"}, rec={"true" if s.rec else "false"}, oam={"true" if s.oam else "false"}, w={{' + ",".join(lw(w) for w in s.w) + "}}" for s in steps]
    rs = "{" + ",".join(f'{{"{n}",{o},{c}}}' for n, o, c in reads) + "}"
    return "STEPS = {\n" + ",\n".join(items) + "\n}\nREADS = " + rs + "\n" + LUA


def parse_records(text, reads):
    """One dict per step: the values read (little endian ints, by (name, offset) key) and the cycles of the routine (0 when an interrupt was inside)."""
    size = sum(c for _, _, c in reads)
    out = []
    for rec in text.split(","):
        data = bytes.fromhex(rec[:2 * size])
        row, at = {}, 0
        for name, off, count in reads:
            row[(name, off) if off else name] = int.from_bytes(data[at:at + count], "little")
            at += count
        row["cycles"] = int(rec[2 * size:], 16)
        out.append(row)
    return out


class Built:
    """The task 9 test ROM of a Game_Project and the tables the build wrote."""

    def __init__(self, project: Path, root: Path):
        assert build_project(project, root / "build", world=True) == 0
        self.out = root / "build" / (project.name + "-world")
        self.project = project
        self.rom = self.out / "template-world.nes"
        self.sym = load_symbols(self.out / "template-world.lbl")
        self.area = yaml.safe_load((project / "config" / "areas.yaml").read_text())["areas"][0]
        self.rooms = [decode_room_blob((self.out / "data" / f"room_{name}.bin").read_bytes()) for name in self.area["rooms"]]
        table = (self.out / "data" / "metatile_table.bin").read_bytes()
        self.tl, self.tr, self.bl, self.br = (table[i * 256:(i + 1) * 256] for i in range(4))
        self.props = table[1024:]

    def palette(self, metatile: int) -> int:
        return (self.props[metatile] >> 3) & 3


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return Built(TEMPLATE, tmp_path_factory.mktemp("world"))


@pytest.fixture(scope="module")
def second(tmp_path_factory):
    import make_template
    root = tmp_path_factory.mktemp("world_second")
    game = root / "second_game"
    shutil.copytree(TEMPLATE, game)
    make_template.write_maps(game, 100, 120)      # the generator still writes 13-row Rooms: trim them as the project was (task 30.7), then put back the config the trim moved
    import trim_room_row
    assert trim_room_row.trim_project(game) == []
    shutil.copy(TEMPLATE / "config" / "starting_state.yaml", game / "config" / "starting_state.yaml")
    return Built(game, root)


def play(b, steps, reads, timeout_s=250, save_ram=None):
    result = run_rom(b.rom, b.sym, lua_steps(steps, reads), timeout_s=timeout_s, allow_lag=True, save_ram=save_ram)
    assert result.ok, (result.failed, result.output[-800:])
    assert int(result.info["steps"]) == len(steps)
    return parse_records(result.info["records"], reads), result


# ------------------------------------------------------------------------------------------------ the Camera model
def follow(cam, center, kind, cam_max):
    """R2.13 to R2.16 and design 5.19 (task 13A.1): the Camera that keeps the center on the screen centre, clamped, moving at most 16 pixels."""
    left, right, _ = EDGES[kind]
    if center < cam + left:
        want = max(center - left, 0)
    elif center > cam + right:
        want = center - right
    else:
        want = cam
    want = min(want, cam_max)
    return cam + max(-MAX_STEP, min(MAX_STEP, want - cam))


def start_camera(center, kind, cam_max):
    """The Camera of a Direct_Load: the center on half a screen, clamped."""
    return min(max(center - EDGES[kind][2], 0), cam_max)


def entry_for(kind, old, new, cam_max):
    """The Streaming entry that moving the Camera from old to new calls for (R10.19, design 4.4): ('col', c) or ('row', r), or None."""
    ou, nu = old >> 4, new >> 4
    if nu > ou:
        if nu < cam_max >> 4:
            return ("col", nu + 16) if kind == HORIZONTAL else ("row", nu + 12)
    elif nu < ou:
        return ("col", nu) if kind == HORIZONTAL else ("row", nu)
    return None


def entry_address(entry):
    what, n = entry
    if what == "col":
        return 0x20 | ((n & 0x10) >> 2), 0xC0 | ((n & 15) << 1)
    a = ring.slot_address(n % ring.RING_SLOTS)
    return a >> 8, a & 255


def staged(kind, cam):
    if kind == VERTICAL:
        r = cam % ring.RING_PIXELS
        y, nt = ring.scroll_for(r)
        return 0, nt, y
    return cam & 255, (cam >> 8) & 1, 48


def row_inputs(r, cam_max):
    """The row builder inputs (srow_ptr, srow_ptr2 or None, srow_bottom) that Streaming needs for Room row r (R45.20)."""
    s = r % ring.RING_SLOTS
    p = ring.partner_slot(s)
    height = (cam_max >> 4) + 12
    if p == ring.NO_PARTNER:
        return MAP_BASE + 16 * r, None, 1 if s == 0 else 0      # slot 0 is the lower half of its attribute byte (task 30: the upper half is the HUD_Band)
    bottom = 1 if p < s else 0
    r2 = r - 1 if bottom else r + 1
    return MAP_BASE + 16 * r, (MAP_BASE + 16 * r2 if 0 <= r2 < height else None), bottom


CAMERA_READS = [("rl_cam", 0, 2), ("rl_ring", 0, 2), ("stream_cam_x", 0, 1), ("stream_cam_nt", 0, 1), ("stream_cam_y", 0, 1), ("stream_queued", 0, 1),
                ("stream_kind", 0, 1), ("stream_buf", 0, 1), ("stream_buf", 1, 1), ("srow_ptr", 0, 2), ("srow_ptr2", 0, 2), ("srow_has2", 0, 1), ("srow_bottom", 0, 1)]


def room_setup(kind, cam_max, cam):
    """Writes that make a synthetic Room: the Room_Type, the extent, the Camera and its ring position, the map pointer and the width (the Camera code reads these)."""
    ox, oy, hw, hh = hero_hitbox()
    width = (cam_max >> 4) + 16 if kind == HORIZONTAL else 16
    return [("ph_hbx", 0, ox, 1), ("ph_hby", 0, oy, 1), ("ph_hbw", 0, hw, 1), ("ph_hbh", 0, hh, 1),
            ("rl_type", 0, kind, 1), ("rl_cam_max", 0, cam_max, 2), ("rl_cam", 0, cam, 2), ("rl_ring", 0, cam % ring.RING_PIXELS if kind == VERTICAL else 0, 2),
            ("stream_map", 0, MAP_BASE, 2), ("stream_w", 0, width, 2), ("stream_queued", 0, 0, 1)]


def center_writes(kind, center):
    ox, oy, hw, hh = hero_hitbox()
    if kind == VERTICAL:
        return [("ph_y", 1, center - (oy + hh // 2), 2)]
    return [("ph_x", 1, center - (ox + hw // 2), 2)]


def bounds(kind, cam_max):
    """The lowest and highest Player center of a walk: a horizontal path stays inside the Room, a vertical one leaves it above and below."""
    return (0, cam_max + 256 - 1) if kind == HORIZONTAL else (-30, cam_max + 192 + 30)


def walk(rng, kind, cam_max, targets, start, jitter=0.15, cap=4000):
    """A Player path (the centers, one per frame) from `start` through the targets in order ('lo', 'hi' or a number). The Player moves 0 to 16 pixels a frame toward
    the target, sometimes by a random amount of up to 16 pixels either way (R17.6: at most 16 pixels a frame)."""
    lo, hi = bounds(kind, cam_max)
    c, out = start, []
    for t in targets:
        t = lo if t == "lo" else hi if t == "hi" else min(max(t, lo), hi)
        while c != t and len(out) < cap:
            if rng.random() < jitter:
                d = rng.randint(-16, 16)
            else:
                speed = rng.choice([0, 1, 2, 4, 8, 15, 16, 16])
                d = max(-speed, min(speed, t - c))
            c = min(max(c + d, lo), hi)
            out.append(c)
    return out


def camera_run(b, scenarios, timeout_s=250):
    """Play every scenario (kind, cam_max, start Camera, centers). Returns the records of each scenario, one per center."""
    steps, marks = [], []
    for kind, cam_max, cam, centers in scenarios:
        first = centers[0]
        steps.append(Step(0, room_setup(kind, cam_max, cam) + center_writes(kind, first)))
        marks.append(len(steps))
        for c in centers:
            steps.append(Step(1, center_writes(kind, c)))
    recs, _ = play(b, steps, CAMERA_READS, timeout_s)
    out, at = [], 0
    for (_, _, _, centers) in scenarios:
        at += 1
        out.append(recs[at:at + len(centers)])
        at += len(centers)
    return out


def check_camera(kind, cam_max, cam, centers, recs):
    """The follow model and the Streaming model, step by step, plus the rules that hold whatever the model says."""
    queued = 0
    for i, (c, r) in enumerate(zip(centers, recs)):
        want = follow(cam, c, kind, cam_max)
        assert r["rl_cam"] == want, (i, "center", c, "cam", cam, "got", r["rl_cam"], "want", want)
        assert 0 <= r["rl_cam"] <= cam_max
        assert abs(r["rl_cam"] - cam) <= MAX_STEP
        assert (r["stream_cam_x"], r["stream_cam_nt"], r["stream_cam_y"]) == staged(kind, want), (i, r)
        if kind == VERTICAL:
            assert r["rl_ring"] == want % ring.RING_PIXELS, (i, r["rl_ring"], want)
        entry = entry_for(kind, cam, want, cam_max)
        assert r["stream_queued"] == (queued + (1 if entry else 0)) % 256, (i, "queued", r["stream_queued"], entry, cam, want)
        if entry:
            hi, lo = entry_address(entry)
            assert (r["stream_buf"], r[("stream_buf", 1)]) == (hi, lo), (i, entry, r["stream_buf"], r[("stream_buf", 1)])
            assert r["stream_kind"] == (1 if kind == VERTICAL else 0)
            if kind == VERTICAL:
                ptr, ptr2, bottom = row_inputs(entry[1], cam_max)
                assert r["srow_ptr"] == ptr and r["srow_bottom"] == bottom, (i, entry, r["srow_ptr"], ptr, r["srow_bottom"], bottom)
                assert r["srow_has2"] == (1 if ptr2 is not None else 0), (i, entry)
                if ptr2 is not None:
                    assert r["srow_ptr2"] == ptr2, (i, entry, r["srow_ptr2"], ptr2)
        queued = r["stream_queued"]
        cam = want


SCENARIOS = [(HORIZONTAL, 16 * 16), (HORIZONTAL, 31 * 16), (HORIZONTAL, 240 * 16), (VERTICAL, 13 * 16), (VERTICAL, 27 * 16), (VERTICAL, 227 * 16)]


@emulator
def test_the_camera_follows_the_centred_player_clamps_at_both_bounds_and_streams_each_boundary(built):
    """R2.13 to R2.16, R10.19: for Rooms of the smallest and the largest sizes of both Scroll_Axes, random Player paths (speeds up to 16 pixels a frame, standing
    still, to both ends, above and below a Vertical_Scrolling Room) give the Camera of the follow model on every frame, never move it more than 16 pixels, keep it in 0
    to extent minus one screen, stage it as the NMI needs it and queue exactly the column or row of each 16 pixel boundary (address, row builder inputs)."""
    rng = random.Random(SEED)
    scenarios = []
    for kind, cam_max in SCENARIOS:
        for start in (0, cam_max, (cam_max // 32) * 16):
            first = rng.randint(bounds(kind, cam_max)[0], bounds(kind, cam_max)[1])
            scenarios.append((kind, cam_max, start, walk(rng, kind, cam_max, ["hi", "lo", rng.randint(0, cam_max), "hi", "lo"], first)))
    recs = camera_run(built, scenarios)
    for (kind, cam_max, cam, centers), r in zip(scenarios, recs):
        check_camera(kind, cam_max, cam, centers, r)


@emulator
def test_the_player_stays_on_the_centre_unless_the_camera_is_clamped(built):
    """R2.13, R2.14, R2.17 (task 13A.1): whenever the Camera is not at 0 or at its maximum, the Player's center is exactly on the screen centre (x 128, or line 96 of the 192 line
    Playfield) on every frame; where it is clamped the center goes on to the Room edge (R10.17) and the Camera does not move."""
    rng = random.Random(SEED + 1)
    scenarios = []
    for kind, cam_max in ((HORIZONTAL, 31 * 16), (HORIZONTAL, 240 * 16), (VERTICAL, 27 * 16), (VERTICAL, 227 * 16)):
        left, right, half = EDGES[kind]
        start = (cam_max // 32) * 16
        scenarios.append((kind, cam_max, start, [start + half] + walk(rng, kind, cam_max, ["hi", "lo", "hi"], start + half)))
    recs = camera_run(built, scenarios)
    for (kind, cam_max, start, centers), r in zip(scenarios, recs):
        left, right, half = EDGES[kind]
        lo, hi = bounds(kind, cam_max)
        cams = [rec["rl_cam"] for rec in r]
        for c, cam in zip(centers, cams):
            if 0 < cam < cam_max:
                assert c == cam + half, (kind, c, cam)
        assert max(cams) == cam_max and 0 in cams            # the path reaches both clamps
        far = [c for c, cam in zip(centers, cams) if cam == cam_max]
        assert max(far) > cam_max + half and cam_max + half <= min(far) <= cam_max + half + 16      # the Player went on past the clamp toward the Room edge (R2.17); it first met the clamp at the centre or, after a step of up to 16 pixels, just past it
        assert max(far) >= hi - 16


@emulator
def test_a_non_scrolling_room_has_a_fixed_camera_and_queues_nothing(built):
    """R10.12: the Camera of a Non_Scrolling Room does not move whatever the Player does; no column or row is queued and the staged Camera is not touched."""
    centers = [0, 50, 128, 200, 255, 100, -20, 300]
    steps = [Step(0, room_setup(NON, 0, 0) + center_writes(HORIZONTAL, 0) + [("stream_cam_x", 0, 0, 1), ("stream_cam_nt", 0, 0, 1), ("stream_cam_y", 0, 48, 1)])]
    steps += [Step(1, center_writes(HORIZONTAL, c)) for c in centers]
    recs, _ = play(built, steps, CAMERA_READS)
    for r in recs[1:]:
        assert (r["rl_cam"], r["rl_ring"], r["stream_queued"]) == (0, 0, 0)
        assert (r["stream_cam_x"], r["stream_cam_nt"], r["stream_cam_y"]) == (0, 0, 48)


@emulator
def test_a_direct_load_centres_the_player_and_clamps(built):
    """R14.20, R10.15, R10.16: camera_start puts the Player's center on half a screen, clamped to 0 and to the maximum, and sets the ring position and the staged Camera."""
    cases = []
    for kind, cam_max in ((HORIZONTAL, 16 * 16), (HORIZONTAL, 240 * 16), (VERTICAL, 13 * 16), (VERTICAL, 227 * 16)):
        for center in (-30, 0, 60, 127, 128, 129, 500, cam_max // 2 + 128, cam_max + 128, cam_max + 129, cam_max + 300):
            if kind == HORIZONTAL and center < 0:
                continue
            cases.append((kind, cam_max, center))
    steps = []
    for kind, cam_max, center in cases:
        steps.append(Step(4, room_setup(kind, cam_max, 77) + center_writes(kind, center)))
    recs, _ = play(built, steps, CAMERA_READS)
    for (kind, cam_max, center), r in zip(cases, recs):
        want = start_camera(center, kind, cam_max)
        assert r["rl_cam"] == want, (kind, cam_max, center, r["rl_cam"], want)
        assert r["rl_ring"] == (want % ring.RING_PIXELS if kind == VERTICAL else 0)
        assert (r["stream_cam_x"], r["stream_cam_nt"], r["stream_cam_y"]) == staged(kind, want)
    steps = [Step(4, room_setup(NON, 0, 77) + center_writes(HORIZONTAL, 200))]
    recs, _ = play(built, steps, CAMERA_READS)
    assert (recs[0]["rl_cam"], recs[0]["rl_ring"]) == (0, 0)


# ------------------------------------------------------------------------------------------------ the Camera on the real Rooms
def horizontal_errors(b, room, nt, cam):
    from test_viewer_tour import _horizontal_errors
    return _horizontal_errors(b, room, nt, cam)


def vertical_errors(b, room, nt, cam):
    from test_viewer_tour import _vertical_errors
    return _vertical_errors(b, room, nt, cam)


def real_room_run(b, index, centers, load_center, snap_every=29):
    """room_load the Room with the Player's center at load_center, then op 5 (camera_update and a frame) for each center, with a nametable snapshot every
    snap_every frames and after the load. Returns the snapshots as (camera, nametables) and the records."""
    room = b.rooms[index]
    kind = room["header"]["type"]
    axis_x = kind != VERTICAL
    steps = [Step(0, room_setup(kind, 0, 0)[:4])]
    steps.append(Step(3, center_writes(HORIZONTAL if axis_x else VERTICAL, load_center), room=index, snap=True))
    for i, c in enumerate(centers):
        steps.append(Step(5, center_writes(HORIZONTAL if axis_x else VERTICAL, c), snap=(i % snap_every == snap_every - 1 or i == len(centers) - 1)))
    reads = CAMERA_READS + [("camera_x", 0, 1), ("camera_nt", 0, 1), ("camera_y", 0, 1), ("rl_type", 0, 1), ("lag_count", 0, 1)]
    recs, result = play(b, steps, reads, timeout_s=280)
    snaps = []
    for n in range(1, int(result.info["steps"]) + 1):
        key = f"snap{n}"
        if key in result.info:
            cam, nt = result.info[key].split(":")
            snaps.append((int(cam), bytes.fromhex(nt)))
    return room, recs, snaps


def check_real(b, index, centers, load_center):
    room, recs, snaps = real_room_run(b, index, centers, load_center)
    kind = room["header"]["type"]
    head = room["header"]
    cam_max = (head["width"] * 16 - 256) if kind == HORIZONTAL else (head["height"] * 16 - 192)
    errors_of = horizontal_errors if kind == HORIZONTAL else vertical_errors
    assert snaps[0][0] == start_camera(load_center, kind, cam_max), (snaps[0][0], load_center)
    for cam, nt in snaps:
        errors = errors_of(b, room, nt, cam)
        assert errors == [], (index, cam, len(errors), errors[:5])
    cam = snaps[0][0]
    for c, r in zip(centers, recs[2:]):
        want = follow(cam, c, kind, cam_max)
        assert r["rl_cam"] == want, (c, cam, r["rl_cam"], want)
        # the NMI put the staged Camera into the PPU registers
        x, nt_sel, y = staged(kind, want)
        assert (r["camera_x"], r["camera_nt"], r["camera_y"]) == (x, nt_sel, y), (c, want)
        cam = want
    assert cam == recs[-1]["rl_cam"]
    return recs


def sweep(kind, cam_max, extent, step=3):
    """A Player path from the start of the Room to its far end and back, at `step` pixels a frame."""
    out, c = [], 128 if kind == HORIZONTAL else 96
    far = extent - 4
    while c < far:
        c += step
        out.append(min(c, far))
    while c > 2:
        c -= step
        out.append(max(c, 2))
    return out


@emulator
def test_the_camera_streams_the_real_horizontal_room_both_ways_and_the_nametables_match_the_map(built):
    room = built.rooms[0]
    assert room["header"]["type"] == HORIZONTAL
    extent = room["header"]["width"] * 16
    recs = check_real(built, 0, sweep(HORIZONTAL, extent - 256, extent), 128)
    assert max(r["rl_cam"] for r in recs[2:]) == extent - 256 and recs[-1]["rl_cam"] == 0
    assert all(r["lag_count"] == 0 for r in recs)


@emulator
def test_the_camera_streams_the_real_vertical_room_both_ways_and_the_nametables_match_the_map(built):
    room = built.rooms[1]
    assert room["header"]["type"] == VERTICAL
    extent = room["header"]["height"] * 16
    recs = check_real(built, 1, sweep(VERTICAL, extent - 192, extent), 96)
    assert max(r["rl_cam"] for r in recs[2:]) == extent - 192 and recs[-1]["rl_cam"] == 0


@emulator
def test_a_direct_load_in_the_middle_of_a_room_draws_the_screen_around_the_player(built):
    """R14.20: loading a scrolling Room with the Player far from the start draws the columns or rows around the Camera, and the Camera then follows from there."""
    h = built.rooms[0]["header"]
    check_real(built, 0, [h["width"] * 8 + d for d in (0, 1, 2, 3, 4, 5, 6, -6, -5, -4, -3, -2, -1, 0)] * 3, h["width"] * 8 + 40)
    check_real(built, 0, [h["width"] * 16 - 20] * 6, h["width"] * 16 - 10)
    v = built.rooms[1]["header"]
    check_real(built, 1, [v["height"] * 8 + d for d in (0, 1, 2, 3, 4, 5, 6, -6, -5, -4, -3, -2, -1, 0)] * 3, v["height"] * 8 + 30)
    check_real(built, 1, [v["height"] * 16 - 20] * 6, v["height"] * 16 - 10)


@emulator
def test_a_bigger_game_project_streams_a_wide_room_and_a_tall_room_whose_ring_wraps(second):
    heads = [r["header"] for r in second.rooms]
    assert [(h["type"], h["width"], h["height"]) for h in heads] == [(1, 100, 12), (2, 16, 120), (0, 16, 12)]
    extent = heads[0]["width"] * 16
    check_real(second, 0, sweep(HORIZONTAL, extent - 256, extent, 7), 128, )
    extent = heads[1]["height"] * 16
    check_real(second, 1, sweep(VERTICAL, extent - 192, extent, 7), 96)


# ------------------------------------------------------------------------------------------------ the Doorway and Door triggers
TR_NONE, TR_DOORWAY, TR_DOOR, TR_LOCKED = 0, 1, 2, 3
GROUNDED, AIRBORNE, RESERVED_2, CLIMBING, RESERVED_4, KNOCKED_BACK, DEAD, FROZEN, IN_TRANSITION = range(9)       # 2 and 4 are reserved (crawl and water removed)
PAD_RIGHT, PAD_LEFT, PAD_DOWN, PAD_UP, PAD_START, PAD_SELECT, PAD_B, PAD_A = 0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80
LEFT, RIGHT, UP, DOWN = range(4)
NO_GATE = 0xFF
HEADER_SIZE, DOORWAY_SIZE, DOOR_SIZE = 38, 19, 17
TRIGGER_READS = [("wp_result", 0, 1), ("tr_kind", 0, 1), ("tr_index", 0, 1), ("tr_rec", 0, 2), ("tr_prev", 0, 1), ("ph_state", 0, 1)]


@dataclass
class Region:
    x: int
    y: int
    w: int
    h: int
    direction: int = 0          # Doorways only
    gate: int = NO_GATE
    dest: int = 0


def synthetic_blob(doorways, doors):
    """A Room blob in the layout of rooms.py (emit_room_blob): the header with the counts and the section offsets, the Doors, then the Doorways."""
    u16 = lambda *v: b"".join(int(x).to_bytes(2, "little") for x in v)      # noqa: E731
    door_bytes = b"".join(bytes([i]) + u16(d.x, d.y, d.w, d.h) + bytes([d.dest, i]) + u16(5, 6) + bytes([0, d.gate]) for i, d in enumerate(doors))
    doorway_bytes = b"".join(bytes([i]) + u16(d.x, d.y, d.w, d.h) + bytes([d.direction, d.dest, i]) + u16(7, 8) + bytes([0, 0, d.gate])
                             for i, d in enumerate(doorways))
    doors_at = HEADER_SIZE
    doorways_at = doors_at + len(door_bytes)
    rest = doorways_at + len(doorway_bytes)
    header = bytes([0, 0]) + u16(16, 13, 0, 0) + bytes([255, 255, len(doorways), len(doors)]) + u16(0) + bytes(6) + u16(doors_at, doorways_at, *([rest] * 6))
    assert len(header) == HEADER_SIZE
    return header + door_bytes + doorway_bytes


@dataclass
class Case:
    x: int
    y: int
    vx: int = 0
    vy: int = 0
    pad: int = 0
    prev: int = 0
    state: int = GROUNDED
    paused: int = 0
    sealed: int = 0
    gates: int = 0
    hb: tuple = None

    def __post_init__(self):
        self.hb = self.hb or hero_hitbox()


def model(case, doorways, doors):
    """R11.4, R11.5, R11.10, R11.11, R11.23 to R11.25: (TR_*, index)."""
    if case.paused or case.sealed or case.state in (DEAD, FROZEN, IN_TRANSITION):
        return TR_NONE, None
    ox, oy, w, h = case.hb
    left, top = case.x + ox, case.y + oy
    right, bottom = left + w, top + h

    def locked(g):
        return g < 8 and bool(case.gates & (1 << g))

    def vertical(r):
        return top < r.y + r.h and r.y < bottom
    for i, d in enumerate(doorways):
        if not (left < d.x + d.w and d.x < right and vertical(d)):
            continue
        moving = {LEFT: case.vx < 0 or bool(case.pad & PAD_LEFT), RIGHT: case.vx > 0 or bool(case.pad & PAD_RIGHT),
                  UP: case.vy < 0, DOWN: case.vy > 0}[d.direction]
        if moving and not locked(d.gate):
            return TR_DOORWAY, i
    if case.pad & PAD_UP and not case.prev & PAD_UP and case.state == GROUNDED:
        cx = left + w // 2
        for i, d in enumerate(doors):
            if d.x <= cx < d.x + d.w and vertical(d):
                return (TR_LOCKED if locked(d.gate) else TR_DOOR), i
    return TR_NONE, None


def case_writes(b, case):
    blob_at = b.sym["pp_map"]
    ox, oy, w, h = case.hb
    return [("ph_hbx", 0, ox, 1), ("ph_hby", 0, oy, 1), ("ph_hbw", 0, w, 1), ("ph_hbh", 0, h, 1), ("ph_x", 1, case.x, 2), ("ph_y", 1, case.y, 2),
            ("ph_vx", 0, case.vx, 2), ("ph_vy", 0, case.vy, 2), ("ph_state", 0, case.state, 1), ("ph_paused", 0, case.paused, 1),
            ("tr_sealed", 0, case.sealed, 1), ("tr_gates", 0, case.gates, 1), ("tr_prev", 0, case.prev, 1), ("rl_blob", 0, blob_at, 2)]


def blob_writes(blob):
    assert len(blob) <= 256                      # pp_map, the physics probe's buffer (TESTBSS), holds the synthetic blob
    return [("pp_map", i, v, 1) for i, v in enumerate(blob)]


def trigger_run(b, rooms_and_cases):
    """rooms_and_cases: [(doorways, doors, [Case])]. One triggers_test call per case. Returns [(case, record)] with the model's answer."""
    steps, plan = [], []
    for doorways, doors, cases in rooms_and_cases:
        steps.append(Step(0, blob_writes(synthetic_blob(doorways, doors))))
        plan.append(None)
        for c in cases:
            steps.append(Step(2, case_writes(b, c), pad=c.pad))
            plan.append((doorways, doors, c))
    recs, _ = play(b, steps, TRIGGER_READS)
    return [(p, r) for p, r in zip(plan, recs) if p is not None]


def record_address(b, doorways, doors, kind, index):
    base = b.sym["pp_map"] + HEADER_SIZE
    if kind == TR_DOORWAY:
        return base + DOOR_SIZE * len(doors) + DOORWAY_SIZE * index
    return base + DOOR_SIZE * index


def check_triggers(b, results):
    hits = {TR_NONE: 0, TR_DOORWAY: 0, TR_DOOR: 0, TR_LOCKED: 0}
    for (doorways, doors, c), r in results:
        kind, index = model(c, doorways, doors)
        hits[kind] += 1
        assert (r["wp_result"], r["tr_kind"]) == (kind, kind), (c, kind, index, r)
        assert r["tr_prev"] == c.pad                                   # the buttons of this call are the "previous" ones of the next
        if kind in (TR_DOORWAY, TR_DOOR, TR_LOCKED):
            assert r["tr_index"] == index and r["tr_rec"] == record_address(b, doorways, doors, kind, index), (c, r)
        # A Doorway or a Door begins the Room_Transition on this frame: the state is IN_TRANSITION, whose button mask is 0, so no attack (B) fires (R11.23)
        assert r["ph_state"] == (IN_TRANSITION if kind in (TR_DOORWAY, TR_DOOR) else c.state), (c, kind, r)
    return hits


@pytest.fixture(scope="module")
def in_transition_mask(built):
    """The button mask of IN_TRANSITION in the ROM (physics.s ph_mask): 0, so B is never let through in the state a trigger asks for."""
    mask = built.sym["ph_mask"]
    rom = built.rom.read_bytes()
    return rom[16 + (mask - 0x8000) + IN_TRANSITION]       # bank 0 is the first PRG bank


@emulator
def test_a_doorway_fires_only_when_the_hitbox_overlaps_it_and_the_player_moves_in_its_direction(built, in_transition_mask):
    """R11.4: each direction with and without movement in the direction (velocity of each sign and 0, the d-pad toward a left or right Doorway), the hitbox
    just inside and just outside each edge of the region; the hit names the Doorway and its record and begins the transition (IN_TRANSITION, mask 0)."""
    assert in_transition_mask == 0
    ox, oy, w, h = hero_hitbox()
    rooms = []
    regions = {LEFT: Region(0, 160, 16, 32, LEFT), RIGHT: Region(240, 160, 16, 32, RIGHT), UP: Region(112, 0, 16, 16, UP), DOWN: Region(112, 192, 16, 16, DOWN)}
    for direction, r in regions.items():
        cases = []
        # positions that put each edge of the hitbox one pixel inside and one pixel outside the region
        xs = [r.x - ox - w, r.x - ox - w + 1, r.x + r.w - ox - 1, r.x + r.w - ox, r.x + r.w // 2 - ox - w // 2]
        ys = [r.y - oy - h, r.y - oy - h + 1, r.y + r.h - oy - 1, r.y + r.h - oy, r.y + r.h // 2 - oy - h // 2]
        for x in xs:
            for y in ys:
                for vx, vy, pad in ((0, 0, 0), (0x180, 0, 0), (-0x180, 0, 0), (0, 0x200, 0), (0, -0x200, 0), (0, 0, PAD_LEFT), (0, 0, PAD_RIGHT),
                                    (0, 0, PAD_UP), (0, 0, PAD_DOWN), (1, 1, 0), (-1, -1, 0)):
                    cases.append(Case(max(x, 0), y, vx, vy, pad))
        rooms.append(([r], [], cases))
    results = trigger_run(built, rooms)
    hits = check_triggers(built, results)
    assert hits[TR_DOORWAY] >= 40 and hits[TR_NONE] >= 300, hits


@emulator
def test_a_doorway_is_ignored_during_a_transition_while_sealed_while_its_gate_is_locked_and_while_the_player_is_held(built):
    """R11.5, R11.10, R11.11: the same moving overlap fires in GROUNDED, AIRBORNE, CLIMBING and KNOCKED_BACK, and never in DEAD, FROZEN or
    IN_TRANSITION, while paused, while the seal is on, or while the gate that guards it is locked (another gate's lock does not matter)."""
    ox, oy, w, h = hero_hitbox()
    r = Region(240, 160, 16, 32, RIGHT, gate=2)
    x, y = 240 - ox, 170 - oy
    cases = [Case(x, y, 0x180, 0, state=s) for s in (GROUNDED, AIRBORNE, CLIMBING, KNOCKED_BACK, DEAD, FROZEN, IN_TRANSITION)]
    cases += [Case(x, y, 0x180, 0, paused=1), Case(x, y, 0x180, 0, sealed=1), Case(x, y, 0x180, 0, gates=0x04), Case(x, y, 0x180, 0, gates=0xFB),
              Case(x, y, 0x180, 0, gates=0xFF), Case(x, y, 0, 0, pad=PAD_RIGHT, gates=0x04)]
    results = trigger_run(built, [([r], [], cases)])
    check_triggers(built, results)
    kinds = [rec["tr_kind"] for _, rec in results]
    assert kinds == [1, 1, 1, 1, 0, 0, 0] + [0, 0, 0, 1, 0, 0]


@emulator
def test_random_rooms_and_players_give_the_answer_of_the_model(built):
    """Many Doorways and Doors per Room (up to 4 each, gates on some), random positions near them, random velocities, buttons, states and inputs: the ROM's
    answer is the model's (kind, index, record, state), including the order (the first Doorway in the Room's order wins, then the first Door)."""
    rng = random.Random(SEED + 9)
    rooms = []
    for _ in range(12):
        doorways = [Region(rng.randrange(0, 240, 16), rng.randrange(0, 192, 16), 16, rng.choice([16, 32, 48]), rng.randrange(4),
                           rng.choice([NO_GATE, NO_GATE, 0, 1, 3, 9]), rng.randrange(8)) for _ in range(rng.randint(0, 4))]
        doors = [Region(rng.randrange(0, 240, 16), rng.randrange(0, 192, 16), rng.choice([16, 32, 48, 64]), rng.choice([16, 32, 48, 64]), 0,
                        rng.choice([NO_GATE, NO_GATE, 0, 2, 7]), rng.randrange(8)) for _ in range(rng.randint(0, 4))]
        cases = []
        for _ in range(150):                                 # 120 before crawl and water were removed: the two reserved states left the state choice, so more cases keep the coverage
            near = rng.choice(doorways + doors) if (doorways or doors) and rng.random() < 0.85 else Region(128, 100, 16, 16)
            x = min(max(near.x + rng.randint(-20, near.w + 6), 0), 4000)
            y = near.y + rng.randint(-30, near.h + 6)
            cases.append(Case(x, y, rng.choice([0, 0, 0x180, -0x180, 1, -1, 0x1000, -0x1000]), rng.choice([0, 0, 0x300, -0x300, 1, -1]),
                              rng.choice([0, PAD_UP, PAD_UP, PAD_UP | PAD_B, PAD_LEFT, PAD_RIGHT, PAD_UP | PAD_RIGHT, PAD_A | PAD_UP]),
                              rng.choice([0, 0, PAD_UP, PAD_B]), rng.choice([GROUNDED] * 5 + [0, 1, 3, 5, 6, 7, 8]),
                              int(rng.random() < 0.05), int(rng.random() < 0.05), rng.choice([0, 0, 1, 2, 4, 8, 0x80, 0xFF])))
        rooms.append((doorways, doors, cases))
    results = trigger_run(built, rooms)
    hits = check_triggers(built, results)
    assert all(v >= 10 for v in hits.values()), hits


@emulator
def test_a_door_opens_with_a_new_up_press_while_grounded_with_the_center_inside_and_a_vertical_overlap(built):
    """R11.23, R11.24, R11.25: up pressed (not held from the previous frame), the GROUNDED state only (not AIRBORNE, CLIMBING, KNOCKED_BACK,
    DEAD, FROZEN, IN_TRANSITION), the hitbox center one pixel inside or outside each side, the hitbox touching the region from above and below or missing it,
    the Door locked or open; a locked Door answers TR_LOCKED and leaves the state alone; an open one begins the transition on this frame (IN_TRANSITION)."""
    ox, oy, w, h = hero_hitbox()
    door = Region(96, 144, 16, 32)
    locked = Region(160, 144, 16, 32, gate=1)
    cases = []
    for d in (door, locked):
        cx_in, cx_out = [d.x, d.x + d.w - 1], [d.x - 1, d.x + d.w]
        stand_y = d.y + d.h - oy - h                       # standing on the floor under the Door
        for cx in cx_in + cx_out:
            x = cx - ox - w // 2
            for y in (stand_y, d.y - oy - h, d.y - oy - h + 1, d.y + d.h - oy - 1, d.y + d.h - oy):
                for pad, prev in ((PAD_UP, 0), (PAD_UP, PAD_UP), (0, 0), (PAD_UP | PAD_B, PAD_B), (PAD_UP | PAD_A, 0)):
                    for state in (0, 1, 3, 5, 6, 7, 8):
                        cases.append(Case(x, y, pad=pad, prev=prev, state=state, gates=0x02))
    results = trigger_run(built, [([], [door, locked], cases)])
    hits = check_triggers(built, results)
    assert hits[TR_DOOR] == hits[TR_LOCKED] == 2 * 3 * 3, hits         # 2 center columns inside, 3 heights that overlap, 3 new-press pads, GROUNDED only
    sealed = trigger_run(built, [([], [door], [Case(door.x - ox, door.y + door.h - oy - h, pad=PAD_UP, sealed=1),
                                             Case(door.x - ox, door.y + door.h - oy - h, pad=PAD_UP)])])
    assert [r["tr_kind"] for _, r in sealed] == [TR_NONE, TR_DOOR]


@emulator
def test_up_held_into_a_door_opens_it_only_on_the_frame_of_the_press(built):
    """R11.23: the press is detected by triggers_test itself from frame to frame (tr_prev): holding up while walking in front of the Door does not open it; releasing
    and pressing again does."""
    ox, oy, w, h = hero_hitbox()
    door = Region(96, 144, 16, 32)
    y = door.y + door.h - oy - h
    xs = list(range(60, 100, 4))
    steps = [Step(0, blob_writes(synthetic_blob([], [door])))]
    first = True
    for x in xs:
        c = Case(x - ox - w // 2, y, pad=PAD_UP)
        writes = case_writes(built, c)
        if not first:
            writes = [wr for wr in writes if wr[0] != "tr_prev"]          # the ROM keeps its own previous buttons
        first = False
        steps.append(Step(2, writes, pad=PAD_UP))
    c = Case(100 - ox - w // 2, y)
    steps.append(Step(2, [wr for wr in case_writes(built, c) if wr[0] != "tr_prev"], pad=0))
    steps.append(Step(2, [wr for wr in case_writes(built, c) if wr[0] != "tr_prev"], pad=PAD_UP))
    recs, _ = play(built, steps, TRIGGER_READS)
    kinds = [r["tr_kind"] for r in recs[1:]]
    assert kinds == [TR_NONE] * len(xs) + [TR_NONE, TR_DOOR], kinds


def with_doors(root):
    """A copy of the template with a Door in the hub (column 11) and one in start (column 40), connected both ways in the `doors` section (R11.22, R11.27)."""
    import json
    game = root / "doors_game"
    shutil.copytree(TEMPLATE, game)
    for name, x, entry in (("hub", 176, (640, 136)), ("start", 640, (176, 136))):
        path = game / "maps" / f"{name}.json"
        doc = json.loads(path.read_text())
        layer = next(l for l in doc["layers"] if l["type"] == "objectgroup")
        layer["objects"].append({"id": 900, "name": "house", "type": "Door", "x": x, "y": 128, "width": 16, "height": 32, "rotation": 0, "visible": True,
                                 "properties": [{"name": "entry_x", "type": "int", "value": entry[0]}, {"name": "entry_y", "type": "int", "value": entry[1]}]})
        path.write_text(json.dumps(doc, indent=1) + "\n")
    conn = game / "config" / "connections.yaml"
    conn.write_text(conn.read_text() + "doors:\n  - {room: hub, door: house, to_room: start, to_door: house}\n"
                    "  - {room: start, door: house, to_room: hub, to_door: house}\n")
    return game


@pytest.fixture(scope="module")
def doors_built(tmp_path_factory):
    root = tmp_path_factory.mktemp("world_doors")
    return Built(with_doors(root), root)


@emulator
def test_the_doorways_and_doors_of_the_built_rooms_fire_and_name_the_records_the_build_tool_wrote(doors_built):
    """R10.1, R11.3, R11.4, R11.23: on the Rooms that the Build_Tool emitted (room_load puts the blob in the data window), walking into each Doorway in its
    direction and pressing up at each Door gives the Doorway or Door of that Room, and the record at tr_rec is the one of the Room blob: destination Room,
    destination index, Entry_Position and mode."""
    b = doors_built
    ox, oy, w, h = hero_hitbox()
    steps, expect = [Step(0, [("ph_hbx", 0, ox, 1), ("ph_hby", 0, oy, 1), ("ph_hbw", 0, w, 1), ("ph_hbh", 0, h, 1)])], []
    vel = {"left": (-0x180, 0), "right": (0x180, 0), "up": (0, -0x300), "down": (0, 0x300)}
    for index, room in enumerate(b.rooms):
        steps.append(Step(3, [("ph_x", 1, 16, 2), ("ph_y", 1, 100, 2)], room=index))
        for i, d in enumerate(room["doorways"]):
            rx, ry, rw, rh = d["region"]
            vx, vy = vel[d["direction"]]
            c = Case(rx + rw // 2 - ox - w // 2, ry + rh // 2 - oy - h // 2, vx, vy)
            writes = [wr for wr in case_writes(b, c) if wr[0] != "rl_blob"]
            steps.append(Step(2, writes, rec=True))
            expect.append((len(steps) - 1, TR_DOORWAY, i, d, "doorway"))
        for i, d in enumerate(room["doors"]):
            rx, ry, rw, rh = d["region"]
            c = Case(rx + rw // 2 - ox - w // 2, ry + rh - oy - h, pad=PAD_UP)
            writes = [wr for wr in case_writes(b, c) if wr[0] != "rl_blob"]
            steps.append(Step(2, writes, pad=PAD_UP, rec=True))
            expect.append((len(steps) - 1, TR_DOOR, i, d, "door"))
    recs, result = play(b, steps, TRIGGER_READS)
    assert {k for _, k, _, _, _ in expect} == {TR_DOORWAY, TR_DOOR}
    assert sum(1 for e in expect if e[1] == TR_DOOR) == 2 and sum(1 for e in expect if e[1] == TR_DOORWAY) == 4
    for at, kind, i, d, what in expect:
        r = recs[at]
        assert (r["tr_kind"], r["tr_index"], r["ph_state"]) == (kind, i, IN_TRANSITION), (what, i, r)
        rec = bytes.fromhex(result.info[f"rec{at}"])
        u16 = lambda o: rec[o] | rec[o + 1] << 8      # noqa: E731
        assert rec[0] == i and tuple(u16(1 + 2 * k) for k in range(4)) == d["region"]
        if what == "doorway":
            assert (rec[9], rec[10], rec[11], (u16(12), u16(14)), rec[16], rec[18]) == (
                ["left", "right", "up", "down"].index(d["direction"]), d["dest_room"], d["dest_doorway"], d["entry"], ("scroll", "fade").index(d["mode"]), d["gate"])
        else:
            assert (rec[9], rec[10], (u16(11), u16(13)), rec[16]) == (d["dest_room"], d["dest_door"], d["entry"], d["gate"])


# ------------------------------------------------------------------------------------------------ cycles
# Limits of engine/docs/cpu-budget.md, section "Camera and Room triggers (task 9.1)". The figures are from the first instruction to the end of the rts, the banked
# call (about 156 cycles, DR5) and the interrupts left out (a call with an NMI or IRQ inside is not counted).
CAMERA_PLAIN_LIMIT = 600        # camera_update without a Streaming entry
CAMERA_ENTRY_LIMIT = 2400       # camera_update with a column or row built (the builder alone is up to 1,392, design 3.4 Streaming build 1,500)
CAMERA_START_LIMIT = 900        # camera_start (once per Direct_Load, with rendering off)
TRIGGER_LIMIT = 300 + 340 * 8   # triggers_test: a fixed part and at most 340 per Doorway or Door, for 4 of each
REQUEST_STATE_BANKED = 160     # task 9.4: the world code is in bank 2 and request_state in bank 0, so a hit pays one banked call (156 cycles) that it did not pay in bank 0


@emulator
def test_the_camera_and_trigger_cycles_stay_inside_the_budget(built):
    rng = random.Random(SEED + 5)
    scenarios = []
    for kind, cam_max in SCENARIOS:
        for start in (0, cam_max, (cam_max // 32) * 16):
            first = rng.randint(*bounds(kind, cam_max))
            scenarios.append((kind, cam_max, start, walk(rng, kind, cam_max, ["hi", "lo", "hi"], first)))
    recs = camera_run(built, scenarios)
    worst = {}
    for (kind, _, _, _), r in zip(scenarios, recs):
        queued = 0
        for rec in r:
            entry = rec["stream_queued"] != queued
            queued = rec["stream_queued"]
            if rec["cycles"]:
                key = (kind, entry)
                worst[key] = max(worst.get(key, 0), rec["cycles"])
    assert set(worst) == {(HORIZONTAL, False), (HORIZONTAL, True), (VERTICAL, False), (VERTICAL, True)}
    print("camera_update worst cycles", worst)
    assert max(v for (k, e), v in worst.items() if not e) <= CAMERA_PLAIN_LIMIT, worst
    assert max(v for (k, e), v in worst.items() if e) <= CAMERA_ENTRY_LIMIT, worst
    steps = [Step(4, room_setup(kind, cam_max, 0) + center_writes(kind, c)) for kind, cam_max in SCENARIOS for c in (0, 2000, 5000)]
    start, _ = play(built, steps, CAMERA_READS)
    print("camera_start worst cycles", max(r["cycles"] for r in start))
    assert 0 < max(r["cycles"] for r in start) <= CAMERA_START_LIMIT
    rooms = []
    for n in (0, 1, 2, 4):
        doorways = [Region(rng.randrange(0, 240, 16), rng.randrange(0, 192, 16), 16, 32, rng.randrange(4)) for _ in range(n)]
        doors = [Region(rng.randrange(0, 240, 16), rng.randrange(0, 192, 16), 16, 32) for _ in range(n)]
        cases = []
        for _ in range(300):
            near = rng.choice(doorways + doors) if n else Region(100, 100, 16, 16)
            cases.append(Case(near.x + rng.randint(-20, 20), near.y + rng.randint(-30, 20), rng.choice([0, 0x180, -0x180]), rng.choice([0, 0x300, -0x300]),
                              rng.choice([0, PAD_UP, PAD_UP, PAD_RIGHT, PAD_LEFT])))
        rooms.append((doorways, doors, cases))
    results = trigger_run(built, rooms)
    check_triggers(built, results)
    tw = {}
    for (doorways, _, _), r in results:
        if r["cycles"]:
            tw[len(doorways)] = max(tw.get(len(doorways), 0), r["cycles"])
    print("triggers_test worst cycles by Doorways and Doors per Room", tw)
    for n, v in tw.items():
        assert v <= 300 + 340 * 2 * n + (REQUEST_STATE_BANKED if n else 0), (n, v)      # a hit (only in a Room with a region) asks for IN_TRANSITION through the banked call
    assert max(tw.values()) <= TRIGGER_LIMIT + REQUEST_STATE_BANKED
# ------------------------------------------------------------------------------------------------ the NMI and the MMC3 select register (task 9.1, decision 1)
NMI_SELECT_LUA = r"""
-- The Sound_Engine is off in this ROM (audio_init is never called). split_nmi leaves $8000 selecting CHR R1. Every NMI must end with $8000 equal to the copy
-- _mmc3_select that the interrupted code keeps, or an NMI between the two writes of mmc3_set_r6 / mmc3_set_r7 sends the bank number to CHR R1 (a banked call
-- then runs code from the wrong bank). Mesen's mapper state holds the select register that the hardware has.
local checks, bad, inside, first_bad = 0, 0, 0, ""
local lo, hi = sym("_mmc3_set_r6"), sym("_mmc3_set_r7") + 15      -- both routines (15 bytes each) are laid out one after the other
on_exec("nmi", function()
  local st = emu.getState()
  local sp = st["cpu.sp"]
  local pc = emu.read(0x100 + ((sp + 2) % 256), CPU) + 256 * emu.read(0x100 + ((sp + 3) % 256), CPU)
  if pc >= lo and pc < hi then inside = inside + 1 end
end)
on_exec("nmi_end", function()
  expect_eq("Sound_Engine off", rd8("_audio_enabled"), 0)
  local want = rd8("_mmc3_select")
  local got = emu.getState()["mapper.reg8000"]
  checks = checks + 1
  if got ~= want then
    bad = bad + 1
    if first_bad == "" then first_bad = string.format("frame %d: $8000 holds %02x, _mmc3_select %02x", checks, got, want) end
  end
  info("nmi_checks", checks); info("nmi_bad", bad); info("nmi_first_bad", first_bad); info("nmi_in_trampoline", inside)
end)
"""
@emulator
def test_every_nmi_leaves_the_mmc3_select_register_as_the_interrupted_code_had_it_with_the_sound_engine_off(built):
    """Task 9.1 decision 1: the NMI restores $8000 from _mmc3_select when the Sound_Engine is off as well (audio_nmi), in every build. Without it, $8000 stays on CHR R1
    after split_nmi, so every NMI of this ROM fails the check below, and an NMI inside the trampoline of a banked call (the Camera steps make thousands) sends the
    bank number to the wrong register. 1,500 frames, each with a banked call (camera_update) and a wait_frame."""
    steps = [Step(5, center_writes(HORIZONTAL, 200 + (i % 7))) for i in range(1500)]
    reads = [("wp_op", 0, 1)]
    result = run_rom(built.rom, built.sym, NMI_SELECT_LUA + lua_steps(steps, reads), timeout_s=250, allow_lag=True)
    assert result.ok, (result.failed, result.output[-800:])
    print("NMIs checked", result.info["nmi_checks"], "that landed inside mmc3_set_r6 or mmc3_set_r7", result.info["nmi_in_trampoline"])
    assert int(result.info["nmi_checks"]) >= 1000
    assert int(result.info["nmi_bad"]) == 0, result.info["nmi_first_bad"]
