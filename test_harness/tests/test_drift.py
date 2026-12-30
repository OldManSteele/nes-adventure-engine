"""Task 13B.6 (R54.2 to R54.6): drifting Metatiles in a playable ROM, games/drift_demo (`nesbuild build games/drift_demo --arena`: a copy of games/arena whose Room yard has belts and a stream).
The Lua script logs every frame the Player (state, position, the drift of the step, the Room) and the four Enemy_Pool entries (state, definition, x with its fraction, y). Where a test needs the Player
elsewhere in the Room it writes the Player_Position once while the Player stands (TELEPORT, the way test_slide_demo does); the fraction of x is set to 0 with it.
Room yard (16 x 13 Metatiles, floor row 11 = y 176): belt_right (0.5 pixel a frame) on columns 2 to 5 and 12 to 15, belt_left (1.0) on columns 8 to 11 with a brick wall at column 7 (rows 9 and 10),
a belt_plank (a drifting platform, 0.75 right) at row 7, columns 8 to 10, a stream (solid, 1/256 left, the smallest speed) at row 5, columns 1 to 3 with water Metatiles above it. Enemies: `zapper`
(a Shooter that stands still) on the left belt_right, `drifter` (a grounded Patrol without contact damage) on belt_left, `floater` (a flying Shooter that stands still) above the right end of the left belt_right, level with
the zapper (a grounded Enemy on that floor has the same y). The east Doorway is at the right edge (x 248), the west one at x 0.
The model of a drift (R54.6): from a standing start with x fraction 0, the pixel x after k frames is floor((x0 * 256 + k * v) / 256) with v the signed speed in 1/256 pixel.
The slide on a belt (R54.4) is tested in games/drift_slide_demo (`--sprites`, a copy of games/slide_demo with two belts on the floor of its Room start): the arena has no room left in code bank 0 for the
slide and the drift together.
Long tests: `test_random_play_on_the_belts_stays_inside_the_physics_row_and_never_lags` (50 sequences of 3,600 frames, about 9 minutes); the others take seconds."""
from __future__ import annotations
import math
from dataclasses import dataclass
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
REPO = Path(__file__).resolve().parents[2]
DEMO = REPO / "games" / "drift_demo"
emulator = pytest.mark.emulator
RIGHT, LEFT, DOWN, UP, START, SELECT, B, A = 0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80
G, AIR, TRANSITION = 0, 1, 8
HB_X, HB_W = 3, 10                      # the Player_Hitbox of the arena hero: x offset 3, width 10
BOOT = 60                               # frames before the first input: the Room is loaded, the Enemies have spawned
NAMES = sorted(e["name"] for e in yaml.safe_load((DEMO / "config" / "enemies.yaml").read_text())["enemies"])
ZAPPER, DRIFTER, FLOATER = (NAMES.index(n) for n in ("zapper", "drifter", "floater"))
BELT_RIGHT, BELT_LEFT, BELT_PLANK, STREAM = 128, -256, 192, -1             # the speeds of config/metatiles.yaml in 1/256 pixel (0.5, 1.0, 0.75 and 1/256)
LAG_FROM = 40                           # the frames before this one are the Room load
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("drift_demo")
    assert build_project(DEMO, root / "build", arena=True) == 0
    out = root / "build" / "drift_demo-arena"
    return out / "drift_demo-arena.nes", load_symbols(out / "drift_demo-arena.lbl")
LUA = r"""
local log = {}
local lag = {}
emu.addMemoryCallback(function() lag[#lag + 1] = (emu.read(sym("lag_flag"), CPU) ~= 0) and "1" or "0" end, emu.callbackType.exec, sym("frame_end"))
on_frame(function(f)
  local w = TELEPORT[f]
  if w then
    wr8(sym("ph_x"), 0)
    wr16(sym("ph_x") + 1, w[1])
    if w[2] then wr8(sym("ph_y"), 0); wr16(sym("ph_y") + 1, w[2]) end
  end
  local row = string.format("%02x%04x%04x%02x%02x", rd8("ph_state"), rd16(sym("ph_x") + 1), rd16(sym("ph_y") + 1), rd8("ph_drift"), rd8("rl_index"))
  for i = 0, 3 do
    row = row .. string.format("%02x%02x%02x%02x%02x%02x", rd8(sym("enemy_state") + i), rd8(sym("enemy_def") + i), rd8(sym("enemy_xl") + i), rd8(sym("enemy_xyhi") + i), rd8(sym("enemy_xf") + i), rd8(sym("enemy_yl") + i))
  end
  log[#log + 1] = row
  if f == RUN_FRAMES then
    info("log", table.concat(log, ","))
    info("lag", table.concat(lag))
    finish()
    return true
  end
end)
"""
@dataclass
class Enemy:
    state: int
    definition: int
    x: int
    xf: int
    y: int
    @property
    def active(self) -> bool:
        return self.state >> 5 == 2
@dataclass
class Frame:
    state: int
    x: int
    y: int
    drift: int
    room: int
    enemies: list
def play(built, pads, teleport=None):
    rom, sym = built
    n = len(pads)
    tp = "TELEPORT = {" + ", ".join(f"[{f}] = {{{x}{', ' + str(y) if y is not None else ''}}}" for f, (x, y) in (teleport or {}).items()) + "}\n"
    result = run_rom(rom, sym, f"RUN_FRAMES = {n}\n" + tp + LUA, recording=pads, timeout_s=250, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-800:])
    frames = []
    for item in result.info["log"].split(","):
        b = bytes.fromhex(item)
        enemies = []
        for i in range(4):
            e = b[7 + 6 * i:13 + 6 * i]
            enemies.append(Enemy(e[0], e[1], e[2] | (e[3] & 0x0F) << 8, e[4], e[5]))
        frames.append(Frame(b[0], b[1] << 8 | b[2], b[3] << 8 | b[4], b[5], b[6], enemies))
    return frames, result.info["lag"]
def enemy(frame, definition):
    return next(e for e in frame.enemies if e.state and e.definition == definition)
def model(x0, v, k):
    """R54.6: the pixel x after k frames of drift v (1/256 pixel a frame) from a standing start at x0 with fraction 0."""
    return math.floor((x0 * 256 + k * v) / 256)
def stand(built, x, y, frames, pads=None, boot_pads=None):
    """Teleport the Player to (x, y) at frame BOOT and run `frames` frames with `pads` (default: no input)."""
    pads = pads if pads is not None else [0] * frames
    return play(built, [0] * BOOT + pads, {BOOT: (x, y)})
# ------------------------------------------------------------------------------------------------ the Player
@emulator
def test_the_player_is_carried_at_the_speed_of_each_belt_and_the_displacement_follows_the_model(built):
    """R54.2, R54.6: standing still on belt_right the Player moves 0.5 pixel a frame to the right, on belt_left 1.0 to the left; x after k frames is the model's (no input, from fraction 0)."""
    frames, lag = stand(built, 40, 136, 60)                                         # belt_right, columns 2 to 5 (x 32 to 95)
    assert frames[BOOT - 1].state == G
    f0 = frames[BOOT]
    for k in range(1, 40):
        f = frames[BOOT + k]
        assert f.state == G and f.x == model(40, BELT_RIGHT, k + 1) and f.drift == 1, (k, f)           # the teleport frame is a standing frame: it counts as the first drift step
    frames, lag = stand(built, 170, 136, 25)                                        # belt_left, columns 8 to 11, a wall at column 7: the box is 10 wide at x + 3
    for k in range(1, 20):
        f = frames[BOOT + k]
        assert f.state == G and f.x == model(170, BELT_LEFT, k + 1) and f.drift == 2, (k, f)
    assert "1" not in lag[LAG_FROM:], lag.index("1", LAG_FROM)
@emulator
def test_the_smallest_speed_moves_the_player_one_pixel_in_256_frames(built):
    """R54.1, R54.6: the stream (1/256 pixel a frame left) carries the Player down by one pixel at the first step and by one more after 256 steps."""
    frames, lag = stand(built, 24, 24, 300)                                          # falls onto the stream at row 4 (y 64); the water Metatiles above it are empty
    land = next(i for i in range(BOOT, len(frames)) if frames[i].state == G)
    x_air = frames[land - 1].x
    for k in (1, 2, 100, 255, 256, 257, 258):
        assert frames[land + k - 1].x == x_air + math.floor(-k / 256), (k, frames[land + k - 1].x, x_air)
    assert frames[land].drift == 2
@emulator
def test_a_belt_stops_flush_at_a_wall_and_does_not_push_the_player_into_it(built):
    """R54.2: belt_left carries the Player to the brick wall at column 7 (x 128): the hitbox stops flush (x + 3 = 128), the state stays GROUNDED, and nothing moves it into the wall for 60 frames."""
    frames, lag = stand(built, 170, 136, 90)
    end = frames[BOOT + 89]
    assert end.state == G and end.x + HB_X == 128, end
    assert all(f.x == end.x and f.state == G for f in frames[BOOT + 55:]), [f.x for f in frames[BOOT + 55:]]
    assert all(f.x + HB_X >= 128 for f in frames[BOOT:])
@emulator
def test_the_player_keeps_control_and_walks_against_or_with_a_belt(built):
    """R54.4: on belt_left (1.0 left, below the walking speed 1.5 by R54.1) holding Right the Player still gets ahead 0.5 pixel a frame, holding Left moves it 2.5 a frame (own move plus drift)."""
    frames, lag = stand(built, 170, 136, 12, [RIGHT] * 12)
    for k in range(1, 12):
        assert frames[BOOT + k].x == model(170, 128, k + 1), (k, frames[BOOT + k].x)
    frames, lag = stand(built, 170, 136, 8, [LEFT] * 8)
    for k in range(1, 8):
        assert frames[BOOT + k].x == model(170, -640, k + 1), (k, frames[BOOT + k].x)
@emulator
def test_a_jump_from_a_belt_keeps_the_belt_speed_in_the_air_until_the_landing(built):
    """R54.3 as decided after 13B.6 (the user asked for it): a jump from belt_left with no input keeps the belt's 1.0 pixel a frame to the left in the air (the target velocity is the Player's own plus the belt's),
    from the frame after the jump until it lands; the landing frame is carried again. A walk-off with no jump, a Player that stands on plain ground and a Player that lands on plain ground carry nothing."""
    pads = [0, 0, 0, A] + [0] * 40
    frames, lag = stand(built, 170, 136, len(pads), pads)
    jump = next(i for i in range(BOOT, len(frames)) if frames[i].state == AIR)
    land = next(i for i in range(jump, len(frames)) if frames[i].state == G)
    assert land - jump > 10, (jump, land)
    n = land - jump                                                                   # the jump frame itself leaves the ground (no drift step); every later frame, the landing included, moves 1.0 to the left
    d = frames[land].x - frames[jump].x
    assert -1.0 * (n + 1) - 1 <= d <= -1.0 * n + 1, (n, frames[jump].x, frames[land].x)               # n or n + 1 steps of 1.0 (the first air frame may still carry)
    assert all(frames[i].x < frames[i - 1].x for i in range(jump + 1, land + 1)), [f.x for f in frames[jump:land + 1]]
    pads = [0, 0, 0, A, 0, 0] + [RIGHT] * 30                                                        # jump from belt_left and walk right (1.5): the air speed is 0.5 forward, not 0
    frames, lag = stand(built, 170, 136, len(pads), pads)
    jump = next(i for i in range(BOOT, len(frames)) if frames[i].state == AIR)
    assert 3 <= frames[jump + 12].x - frames[jump + 4].x <= 5, [f.x for f in frames[jump:jump + 14]]
@emulator
def test_a_jump_from_plain_ground_carries_nothing_and_a_player_who_walks_off_a_belt_does_not_keep_its_speed(built):
    frames, lag = stand(built, 8, 136, 43, [0, 0, 0, A] + [0] * 39)                              # plain ground, columns 0 and 1
    assert all(f.x == 8 and f.drift == 0 for f in frames[BOOT:]), [(f.x, f.drift, f.state) for f in frames[BOOT:] if f.x != 8 or f.drift]
    frames, lag = stand(built, 60, 136, 60, [RIGHT] * 4 + [0] * 56)                       # on belt_right (0.5), walk right off its end at x 96 then stop: nothing keeps moving
    assert frames[-1].x == frames[-10].x and frames[-1].drift == 0, [f.x for f in frames[-12:]]
@emulator
def test_a_drifting_platform_carries_the_player_who_stands_on_it(built):
    """R54.1 (platform), R54.2: the Player lands on belt_plank (row 6, y 96, columns 8 to 10) and is carried 0.75 pixel a frame to the right; in the air before that x is unchanged."""
    frames, lag = stand(built, 132, 44, 40)
    land = next(i for i in range(BOOT, len(frames)) if frames[i].state == G)
    x_air = frames[land - 1].x
    assert frames[land].y + 24 == 96, frames[land]                                  # the feet are on the top of the platform
    assert x_air == 132
    for k in range(1, 25):
        assert frames[land + k - 1].x == model(132, BELT_PLANK, k), (k, frames[land + k - 1].x)
@emulator
def test_a_belt_at_the_room_edge_pushes_the_player_into_the_east_doorway(built):
    """R54.4: belt_right on columns 12 to 15 carries a standing Player (no input) to the east Doorway (x 248; the Player starts at x 200): the Room_Transition starts and the Room changes, as when walking into it."""
    frames, lag = stand(built, 200, 136, 200)
    start = frames[BOOT].room
    go = next(i for i, f in enumerate(frames) if f.state == TRANSITION)
    assert frames[go].drift == 1 and frames[go].x + HB_X + HB_W > 248, frames[go]
    assert frames[-1].room != start
# ------------------------------------------------------------------------------------------------ the Enemies
@emulator
def test_a_grounded_enemy_is_carried_a_flying_one_is_not(built):
    """R54.2, R54.3: the zapper (a Shooter that stands still) on the left belt_right moves 0.5 pixel a frame; the drifter (a Patrol) on belt_left is carried left; the floater (a flying Shooter level with the zapper, over
    the left belt_right) does not move at all."""
    frames, lag = play(built, [0] * (BOOT + 60))
    z0 = next(i for i in range(len(frames)) if any(e.active and e.definition == ZAPPER for e in frames[i].enemies))
    z0 += 1                                                                                            # the frame the zapper appears in is a standing frame (no drift step yet, task 30): count from the next one
    zs = [enemy(frames[i], ZAPPER) for i in range(z0, z0 + 40)]
    assert all(b.x - a.x in (0, 1) for a, b in zip(zs, zs[1:])), [e.x for e in zs]
    assert (zs[-1].x * 256 + zs[-1].xf) - (zs[0].x * 256 + zs[0].xf) == 39 * BELT_RIGHT, (zs[0], zs[-1])           # R54.6 for an Enemy: exactly 39 steps of 0.5 pixel
    assert zs[0].y == enemy(frames[z0 + 39], ZAPPER).y                                                  # it stays on the floor
    d0 = z0
    ds = [enemy(frames[i], DRIFTER) for i in range(d0, d0 + 16)]
    assert ds[-1].x < ds[0].x - 10, [e.x for e in ds]                                                  # belt_left: 1.0 a frame, against the Patrol's own 0.05
    fs = [enemy(frames[i], FLOATER) for i in range(z0, z0 + 40)]
    assert all((e.x, e.xf, e.y) == (fs[0].x, fs[0].xf, fs[0].y) for e in fs), [e.x for e in fs]
    assert fs[0].y == zs[0].y                                                                           # level with the zapper: its box lies on the floor row, so only the missing gravity keeps it out
@emulator
def test_a_carried_enemy_stops_at_a_wall_and_no_frame_lags(built):
    """R54.2: the drifter is carried left by belt_left and never enters the wall at column 7 (the left edge of its box stays at x 128 or more); no frame lags after the Room load."""
    frames, lag = play(built, [0] * (BOOT + 120))
    d0 = next(i for i in range(len(frames)) if any(e.active and e.definition == DRIFTER for e in frames[i].enemies))
    xs = [enemy(frames[i], DRIFTER).x for i in range(d0, len(frames))]
    assert min(xs) >= 128 - 8, xs                                                                      # the origin of the figure is the middle of its box: the box starts 4 pixels left of it
    assert xs[-1] <= xs[0] - 10, xs
    assert "1" not in lag[LAG_FROM:], lag.index("1", LAG_FROM)

# ------------------------------------------------------------------------------------------------ the slide on a belt (R54.4) and the invariant (R54.6)
SLIDE_DEMO = REPO / "games" / "drift_slide_demo"
SL = 10                                 # ST_SLIDING
SLIDE_SPEED = 640                       # 2.5 pixels a frame in 1/256 (the Ability of the demo)
@pytest.fixture(scope="module")
def slide_built(tmp_path_factory):
    root = tmp_path_factory.mktemp("drift_slide_demo")
    assert build_project(SLIDE_DEMO, root / "build", sprites=True) == 0
    out = root / "build" / "drift_slide_demo-sprites"
    return out / "drift_slide_demo-sprites.nes", load_symbols(out / "drift_slide_demo-sprites.lbl")
SLIDE_LUA = r"""
local log = {}
on_frame(function(f)
  local w = TELEPORT[f]
  if w then wr8(sym("ph_x"), 0); wr16(sym("ph_x") + 1, w) end
  log[#log + 1] = string.format("%02x%04x%04x%02x", rd8("ph_state"), rd16(sym("ph_x") + 1), rd16(sym("ph_y") + 1), rd8("ph_drift"))
  if f == RUN_FRAMES then
    info("log", table.concat(log, ","))
    finish()
    return true
  end
end)
"""
def slide_run(slide_built, x, pads):
    rom, sym = slide_built
    result = run_rom(rom, sym, f"RUN_FRAMES = {len(pads)}\nTELEPORT = {{[{BOOT_SLIDE}] = {x}}}\n" + SLIDE_LUA, recording=pads, timeout_s=200, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-800:])
    return [bytes.fromhex(i) for i in result.info["log"].split(",")]
BOOT_SLIDE = 40
@emulator
def test_a_slide_on_a_belt_is_carried_by_the_belt_as_well(built, slide_built):
    """R54.4: the Player slides right (Down + Right + B, 2.5 pixels a frame) from x 448 on plain ground and from x 512 on belt_right (0.5 right) and from x 608 on belt_left (1.5 left): on the belt the
    slide moves 3.0 and 1.0 pixels a frame, from the first slide frame to the end of the timed slide (the model of a drift added to the slide speed), and the state is SLIDING all the while."""
    pads = [0] * (BOOT_SLIDE + 3) + [DOWN | RIGHT | B] + [0] * 60
    for x, v in ((448, 0), (512, BELT_RIGHT), (608, BELT_LEFT)):
        frames = slide_run(slide_built, x, pads)
        s0 = next(i for i, f in enumerate(frames) if f[0] == SL)
        assert s0 == BOOT_SLIDE + 3
        stand = s0 - BOOT_SLIDE                                          # standing frames with the drift before the first slide frame (the teleport frame is one of them)
        for k in range(0, 15):
            f = frames[s0 + k]
            assert f[0] == SL and (f[1] << 8 | f[2]) == math.floor((x * 256 + v * stand + (SLIDE_SPEED + v) * (k + 1)) / 256), (x, k, f.hex())
            assert f[5] == (0 if v == 0 else 1 if v > 0 else 2)
@emulator
def test_the_drift_over_n_frames_is_n_times_the_speed_or_less_at_a_wall_for_many_starts(built):
    """R54.6 (the invariant, 60 seeded random segments of one run): a Player standing still on belt_right (columns 2 to 5 or 12 to 15) or on belt_left (columns 8 to 11, a wall at column 7) moves exactly
    the model's distance in N frames, or stops flush at the wall (x + 3 = 128) when the model would pass it. The run is replayed twice and the per-frame logs must be equal (determinism); no frame lags."""
    import random
    rng = random.Random(54)
    plan = []
    for i in range(60):
        kind = rng.choice(("left_right", "right_right", "left_left"))
        if kind == "left_right":
            plan.append((rng.randrange(24, 45), BELT_RIGHT, rng.randrange(2, 31)))             # the floater (range 1 Metatile) stands at x 90: out of its reach
        elif kind == "right_right":
            plan.append((rng.randrange(200, 215), BELT_RIGHT, rng.randrange(2, 31)))           # short of the Doorway at its end: 214 + 15 + 13 < 248
        else:
            plan.append((rng.randrange(150, 177), BELT_LEFT, rng.randrange(2, 31)))
    starts, at = [], BOOT
    for _x, _v, n in plan:                                               # a segment lasts n frames and the next teleport follows at once: the Player never reaches the Doorway or leaves the belt
        starts.append(at)
        at += n
    teleport = {starts[i]: (x, 136) for i, (x, _v, _n) in enumerate(plan)}
    pads = [0] * (at + 1)
    runs = [play(built, pads, teleport) for _ in range(2)]
    assert [(f.state, f.x, f.y, f.drift, f.room) for f in runs[0][0]] == [(f.state, f.x, f.y, f.drift, f.room) for f in runs[1][0]]
    frames, lag = runs[0]
    for i, (x, v, n) in enumerate(plan):
        f = frames[starts[i] + n - 2]                                    # the log of the teleport frame (index starts[i] - 1) is taken before its drift step: index starts[i] - 1 + m has m steps
        want = model(x, v, n - 1)
        if v < 0:
            want = max(want, 128 - HB_X)
        assert f.state == G and f.x == want, (i, x, v, n, f.x, want)
    assert "1" not in lag[LAG_FROM:], lag.index("1", LAG_FROM)
# ------------------------------------------------------------------------------------------------ random play: determinism, budget and no lag (DoD 4 to 6)
SEQUENCES, SEQUENCE_FRAMES, RESET_EVERY = 50, 3600, 90
PLAY_LUA = r"""
local intr, t0 = false, 0
local worst, total, count, worst_drift, lagged = 0, 0, 0, 0, 0
local lag = {}
on_exec("nmi", function() intr = true end)
on_exec("irq", function() intr = true end)
local l0 = 0
on_exec("_physics_step", function() intr = false; t0 = cycles(); l0 = rd8("rl_loads") end)
on_exec("ph_step_rts", function()
  if intr or rd8("rl_loads") ~= l0 then return end      -- 2026-12: a step that holds a Room load (the NMI is off for it, so no interrupt marks it) is a load, not a Physics_Step
  local c = cycles() - t0 + 6
  total = total + c; count = count + 1
  if c > worst then worst = c end
  if rd8("ph_drift") ~= 0 and c > worst_drift then worst_drift = c end
end)
emu.addMemoryCallback(function() if rd8("lag_flag") ~= 0 and emu.getState().ppu.frameCount > 60 then lagged = lagged + 1 end end, emu.callbackType.exec, sym("frame_end"))
local d0, dworst, dtotal, dcount = 0, 0, 0, 0
on_exec("ph_drift_step", function() d0 = cycles() end)
on_exec("ph_drift_rts", function()
  if intr then return end
  local c = cycles() - d0 + 6 + 6
  if rd8("ph_drift") ~= 0 then
    dcount = dcount + 1; dtotal = dtotal + c
    if c > dworst then dworst = c end
  end
end)
local h = 0
on_frame(function(f)
  local w = TELEPORT[f]
  if w then wr8(sym("ph_x"), 0); wr16(sym("ph_x") + 1, w[1]); wr8(sym("ph_y"), 0); wr16(sym("ph_y") + 1, 136) end
  h = (h * 31 + rd8("ph_state") + 3 * rd16(sym("ph_x") + 1) + 7 * rd16(sym("ph_y") + 1) + 11 * rd8("rl_index")) % 4294967291
  if f == RUN_FRAMES then
    info("worst", worst); info("worst_drift", worst_drift); info("mean", total // count); info("count", count); info("lagged", lagged); info("hash", h)
    info("drift_step_worst", dworst); info("drift_step_mean", dtotal // math.max(dcount, 1)); info("drift_steps", dcount)
    finish()
    return true
  end
end)
"""
def play_budget(built, seed, sequences=SEQUENCES):
    import random
    rng = random.Random(seed)
    pads, teleport = [0] * BOOT, {}
    for s in range(sequences):
        held = 0
        for i in range(SEQUENCE_FRAMES):
            if i % RESET_EVERY == 0:
                teleport[len(pads) + 1] = (rng.choice([rng.randrange(24, 90), rng.randrange(130, 185), rng.randrange(195, 225), rng.randrange(130, 170), rng.randrange(10, 60)]),)
            if i % rng.randrange(4, 20) == 0:
                held = rng.choice([0, RIGHT, LEFT, RIGHT | A, LEFT | A, A, DOWN, DOWN | A, 0])
            pads.append(held)
    tp = "TELEPORT = {" + ", ".join(f"[{f}] = {{{x[0]}}}" for f, x in teleport.items()) + "}\n"
    rom, sym = built
    result = run_rom(rom, sym, f"RUN_FRAMES = {len(pads)}\n" + tp + PLAY_LUA, recording=pads, timeout_s=1700, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-800:])
    return {k: int(v) for k, v in result.info.items() if k in ("worst", "worst_drift", "mean", "count", "lagged", "hash", "drift_step_worst", "drift_step_mean", "drift_steps")}
BUDGET_STEP_CYCLES = 3240 - 156                                          # design 3.4 less the banked call (test_physics_step.py)
DRIFT_STEP_CYCLES = BUDGET_STEP_CYCLES + 250                             # a ROM with a drifting Metatile: the landing on a belt is one step plus the drift (engine/docs/cpu-budget.md, "Drifting Metatiles"); no frame lags
@emulator
def test_random_play_on_the_belts_is_deterministic(built):
    """DoD 5: 4 seeded random sequences of 3,600 frames in the drift demo (jumps, walking, Down on the platform; the Player is put back at a random place of the Room every 90 frames) are run twice: the hash
    of the state of every frame (state, position, Room) and the cycles of every Physics_Step are equal."""
    assert play_budget(built, 5401, sequences=4) == play_budget(built, 5401, sequences=4)
@emulator
def test_random_play_on_the_belts_stays_inside_the_physics_row_and_never_lags(built):
    """DoD 4 and 6 (a long test: 50 sequences of 3,600 frames, about 9 minutes of emulation): 50 seeded random sequences as above; the worst Physics_Step (steps on a drifting Metatile included) is at most 3,334 cycles
    (the physics row of 3,084, design 3.4 less the banked call, plus the 250 of a ROM with a drift) and no frame lags after the Room load. The figures print with -s."""
    result = play_budget(built, 5400)
    print("drift random play (50 sequences):", result)
    assert result["count"] > 80000 and result["lagged"] == 0, result
    assert 0 < result["worst"] <= DRIFT_STEP_CYCLES, result
    assert 0 < result["worst_drift"] <= DRIFT_STEP_CYCLES, result

STEP_LUA = r"""
local intr, t0, worst, slide_worst, lagged = false, 0, 0, 0, 0
local lag = {}
on_exec("nmi", function() intr = true end)
on_exec("irq", function() intr = true end)
on_exec("_physics_step", function() intr = false; t0 = cycles() end)
on_exec("ph_step_rts", function()
  if intr then return end
  local c = cycles() - t0 + 6
  if c > worst then worst = c end
  if rd8("ph_state") == 10 and c > slide_worst then slide_worst = c end
end)
emu.addMemoryCallback(function() if rd8("lag_flag") ~= 0 and emu.getState().ppu.frameCount > 40 then lagged = lagged + 1 end end, emu.callbackType.exec, sym("frame_end"))
local xs = {}
on_frame(function(f)
  local w = TELEPORT[f]
  if w then wr8(sym("ph_x"), 0); wr16(sym("ph_x") + 1, w) end
  xs[#xs + 1] = string.format("%02x%04x", rd8("ph_state"), rd16(sym("ph_x") + 1))
  if f == RUN_FRAMES then
    info("worst", worst); info("slide_worst", slide_worst); info("lagged", lagged); info("xs", table.concat(xs, ","))
    finish()
    return true
  end
end)
"""
@emulator
def test_a_slide_under_a_low_ceiling_on_a_belt_stays_inside_the_physics_row_and_does_not_lag(slide_built):
    """R54 (budget, R54.4): the slide step is the most expensive Physics_Step (the stand-up test under a ceiling every step); on belt_right under the low passage at columns 14 and 15 of Room start it also
    carries the Player. The worst step of the run (slide steps included) is inside the physics row (3,084 cycles: design 3.4 less the banked call) and no frame lags. The Player slides 3.0 pixels a
    frame through the passage (x 224 to 256) and stands again after it."""
    rom, sym = slide_built
    pads = [0] * (BOOT_SLIDE + 3) + [DOWN | RIGHT | B] + [0] * 60
    result = run_rom(rom, sym, f"RUN_FRAMES = {len(pads)}\nTELEPORT = {{[{BOOT_SLIDE}] = 196}}\n" + STEP_LUA, recording=pads, timeout_s=200, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-800:])
    print("slide on a belt under a ceiling: worst step", result.info["worst"], "worst slide step", result.info["slide_worst"])
    xs = [(int(i[:2], 16), int(i[2:], 16)) for i in result.info["xs"].split(",")]
    assert any(s == SL and 224 <= x + HB_X for s, x in xs) and xs[-1][0] == G and xs[-1][1] >= 256, xs[-5:]
    assert 0 < int(result.info["worst"]) <= BUDGET_STEP_CYCLES, result.info["worst"]
    assert int(result.info["lagged"]) == 0
