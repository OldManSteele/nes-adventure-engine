"""Task 2.4: a Horizontal_Scrolling spike Room with Streaming (R10.12 to R10.20, R9.15 to R9.18, design 4.1, 4.4, 5.19).

The ROM scrolls a Room of 81 x 12 Metatiles (the spike map has a 13th row that the Engine does not show, task 30). A scripted Player moves; the Camera follows (centred on the Player, clamped,
at most 16 pixels per frame); when the Camera crosses a 16-pixel boundary one Metatile column is queued and the NMI
writes it to the nametable ring. The checks read the real PPU memory in Mesen:
  * the nametable and Attribute_Table are decoded back to Metatile indices and compared with the map (round trip, P4);
  * one queue entry at most per frame, and exactly one when the Camera crosses a boundary;
  * the Camera equals an independent model of the rules;
  * the PPU scroll check (test_harness/lua/scroll_check.lua, task 2.6): the HUD is unscrolled and the Playfield scroll
    equals the Camera of the model on every frame.
"""
from pathlib import Path
import pytest
pytestmark = pytest.mark.emulator
from harness import load_symbols, run_rom
from harness.roomdata import load_room, lua_tables
from nesbuild.spike import build_spike

ROOM = load_room()
VBLANK_CYCLES = 2273
FRAME_CYCLES = 29780
SCROLL_CHECK = (Path(__file__).resolve().parents[1] / "lua" / "scroll_check.lua").read_text()


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = build_spike(tmp_path_factory.mktemp("hroom"))
    return out.rom, load_symbols(out.label_file)


CHECK = r"""
@ROOM@
@SCROLL@
local PLAN, SPEED, FAULT, FAULT_AT = "@PLAN@", @SPEED@, "@FAULT@", @FAULT_AT@
local SEQS, FRAMES, FULL_EVERY, SEED, START = @SEQS@, @FRAMES@, @FULL_EVERY@, @SEED@, @START@
local ALLOW_LAG = @ALLOW_LAG@
local LEFT, RIGHT, STEP = 128, 128, 16         -- the Camera keeps the Player on screen x 128 (R2.13, task 13A.1), Camera speed limit (design 5.19)
local MAXCAM, PMAX = W * 16 - 256, W * 16 - 1
local PPUMEM = emu.memType.nesPpuMemory
local function pr(a) return emu.read(a, PPUMEM) end

local INV = {}                                 -- decode table: Tiles and palette -> Metatile index
for i = 1, #TL do INV[(((TL[i] * 256 + TR[i]) * 256 + BL[i]) * 256 + BR[i]) * 4 + PAL[i]] = i - 1 end

local errs, nerrs = {}, 0
local function bad(name, detail)
  nerrs = nerrs + 1
  if not errs[name] then errs[name] = { n = 0, first = detail } end
  errs[name].n = errs[name].n + 1
end
local SC = scroll_check{ irq_line = 46, last_hud_line = 47, hud_r0 = 0, area_r0 = 4, area_r1 = 6 }
local function clamp(v, lo, hi) if v < lo then return lo elseif v > hi then return hi end return v end

-- Independent model of the Player and Camera rules.
local function model_move(player, cam, dx)
  dx = clamp(dx, -16, 16)
  player = clamp(player + dx, 0, PMAX)
  local want = cam
  if player < cam + LEFT then want = math.max(player - LEFT, 0)
  elseif player > cam + RIGHT then want = player - RIGHT end
  want = math.min(want, MAXCAM)
  return player, cam + clamp(want - cam, -STEP, STEP)
end
local function expect_col(old, new)             -- the column that must be queued when the Camera moves old -> new
  local a, b = old >> 4, new >> 4
  if b > a then if b + 16 < W then return b + 16 end return nil end
  if b < a then return b end
  return nil
end

local lcg = 1
local function rnd(n) lcg = (lcg * 1103515245 + 12345) % 2147483648; return (lcg >> 8) % n end

-- ---- statistics over all sequences ----
local T = { build = 0, flush = 0, nmi = 0, logic = 0, sp_min = 255, max_dq = 0, entries = 0, frames = 0, full = 0,
            cam_min = 99999, cam_max = 0, player_min = 99999, player_max = 0, lag = 0, flush_n = 0, moves = 0 }
local hash = 0
local function mix(v) hash = (hash * 31 + v) % 4294967296 end

local S = nil
local seq, seq_base = 1, 0
local function new_state()
  return { armed = false, ready = false, done = false, nmi_n = 0, phase = 1, run_left = 0, dx = 0, expect = nil,
           prev_q = 0, snap = 0, flushed_this = false, start = 0, logic_n = 0, pre_nerrs = nerrs }
end
S = new_state()

local function check_column(m)
  local s = m & 31
  local nt = (s >= 16) and 0x2400 or 0x2000
  local tc = (s & 15) * 2
  for r = 0, 11 do
    local base = nt + (6 + 2 * r) * 32 + tc
    local ab = pr(nt + 0x3C0 + ((6 + 2 * r) >> 2) * 8 + (tc >> 2))
    local pal = (ab >> (2 * (((r + 1) & 1) * 2 + ((tc >> 1) & 1)))) & 3
    local got = INV[(((pr(base) * 256 + pr(base + 1)) * 256 + pr(base + 32)) * 256 + pr(base + 33)) * 4 + pal]
    local want = MAP[r * W + m + 1]
    if got ~= want then return false, r, got, want end
  end
  return true
end
local function check_picture(cam, tag)
  local cl = cam >> 4
  local last = math.min(cl + 16, W - 1)        -- the 17 columns that can be on screen, one of them ahead of the edge
  for m = cl, last do
    local ok, r, got, want = check_column(m)
    if not ok then
      bad("nametable equals the decoded map", string.format("%s: camera %d column %d row %d got %s want %s",
          tag, cam, m, r, tostring(got), tostring(want)))
      return
    end
  end
  T.full = T.full + 1
end

local function plan_dx()
  if S.done then return 0 end
  if PLAN == "sweep" then
    if S.phase == 1 then return SPEED elseif S.phase == 2 then return -SPEED end
    return 0
  elseif PLAN == "random" then
    if S.run_left <= 0 then
      S.run_left = 10 + rnd(100)
      S.run_dx = (rnd(6) == 0) and 0 or (rnd(33) - 16)
    end
    S.run_left = S.run_left - 1
    return S.run_dx
  elseif PLAN == "overspeed" then
    return (S.logic_n < 200) and 100 or -100
  elseif PLAN == "teleport" then
    return 0
  elseif PLAN == "stored" then
    return INPUTS[S.logic_n] or 0          -- stored input sequence (task 2.7), INPUTS is set before this script
  end
  return 0
end

local stream_buf = nil
-- The builder runs in the main loop, so the IRQ of the split can land inside it (since task 3.1 the NMI is longer, the main loop
-- starts later and the IRQ lands in the builder on some frames). The cycles of the handler (its own count + 13 for the interrupt
-- sequence and the rti) are taken out, so that the figure is the builder's own, as in test_vertical_room.py.
local building, build_irq, irq_t0 = false, 0, 0
on_exec("stream_build", function()
  S.b0 = cycles(); building = true; build_irq = 0
  local sp = emu.getState()["cpu.sp"]; if sp < T.sp_min then T.sp_min = sp end
end)
on_exec("stream_build_done", function()
  building = false
  if S.b0 then local d = cycles() - S.b0 - build_irq; if d > T.build then T.build = d end end
end)
on_exec("irq", function() irq_t0 = cycles() end)
on_exec("irq_exit", function() if building then build_irq = build_irq + (cycles() - irq_t0) + 13 end end)
on_exec("stream_flush", function()
  if not S.armed or rd8("stream_pending") ~= 1 then S.f0 = nil; return end
  S.f0 = cycles()
  local sp = emu.getState()["cpu.sp"]; if sp < T.sp_min then T.sp_min = sp end
  S.flush_n = (S.flush_n or 0) + 1
  if FAULT ~= "" and S.flush_n == FAULT_AT then
    local buf = sym("stream_buf")
    if FAULT == "tile" then wr8(buf + 10, rd8(buf + 10) ~ 1)
    elseif FAULT == "attr" then wr8(buf + 53, rd8(buf + 53) ~ 0xFF)
    elseif FAULT == "drop" then wr8("stream_pending", 0)
    elseif FAULT == "addr" then wr8(buf + 1, rd8(buf + 1) + 2) end
  end
end)
on_exec("stream_flush_done", function()
  if S.f0 then local d = cycles() - S.f0; if d > T.flush then T.flush = d end; T.flush_n = T.flush_n + 1 end
end)
local nmi_t0 = 0
on_exec("nmi", function() nmi_t0 = cycles() end)

-- Main loop, first instruction after the NMI released it: choose this frame's Player input.
local fb_t0 = nil
on_exec("frame_begin", function()
  fb_t0 = cycles()
  local rf = frame_number() - seq_base
  if rf <= 10 then return end         -- after emu.reset() the old program may still run for a moment
  if not S.ready then
    if rd8("room_ready") ~= 1 then return end
    S.ready = true
    S.player, S.cam = rd16("player_x"), rd16("cam_x")
    local want = clamp(S.start - 128, 0, MAXCAM)
    if S.cam ~= want then bad("Camera starts centred on the Player, clamped", "camera " .. S.cam .. " want " .. want) end
    if S.player ~= S.start then bad("Player starts where the test put it", "player " .. S.player) end
    S.prev_q = rd8("stream_queued")
    S.deferred0, S.lag0 = rd8("ppu_deferred"), rd8("lag_count")
    S.armed = true
    return
  end
  if not S.armed then return end
  S.logic_n = S.logic_n + 1
  if S.done then
    wr8("t_player_dx", 0); S.old = S.cam; S.expect = nil
    return
  end
  if ALLOW_LAG == 1 and S.logic_n == 100 then wr16("t_delay", 3000) end
  if ALLOW_LAG == 1 and S.logic_n == 160 then wr16("t_delay", 0) end
  if PLAN == "teleport" then
    local jump = ({ [20] = 900, [80] = 100, [140] = 1295, [200] = 0 })[S.logic_n]
    if jump then wr16("player_x", jump); S.player = jump end
  end
  local dx = plan_dx()
  wr8("t_player_dx", dx & 255)
  if FAULT == "cam_jump" and S.logic_n == FAULT_AT then wr16("cam_x", rd16("cam_x") + 32) end
  S.old = S.cam
  S.player, S.cam = model_move(S.player, S.cam, dx)
  S.expect = expect_col(S.old, S.cam)
  if PLAN == "sweep" then
    if S.phase == 1 and S.player >= PMAX then S.phase = 2
    elseif S.phase == 2 and S.player <= 0 then S.phase = 3; S.done = true; S.done_at = S.logic_n end
  end
end)
on_exec("frame_end", function()
  if fb_t0 then local d = cycles() - fb_t0; if d > T.logic then T.logic = d end end
end)

-- NMI finished: the column and the Camera for this frame are in place. The main loop waits, so its state is stable.
on_exec("split_nmi_done", function()
  local d = cycles() - nmi_t0
  if S.armed and d > T.nmi then T.nmi = d end
  if not S.armed then return end
  if rd8("lag_flag") ~= 0 then
    if S.last_exp then SC.expect(S.last_exp) end        -- a lag frame repeats the Camera of the frame before
    return
  end
  S.nmi_n = S.nmi_n + 1
  T.frames = T.frames + 1
  local player, cam = rd16("player_x"), rd16("cam_x")
  if player ~= S.player then bad("Player position equals the model", "rom " .. player .. " model " .. S.player) end
  if cam ~= S.cam then bad("Camera equals the model (centred, clamp, 16 pixel limit)", "rom " .. cam .. " model " .. S.cam) end
  if S.old and cam ~= S.old then T.moves = T.moves + 1 end
  if S.old and math.abs(cam - S.old) > STEP then bad("Camera moves at most 16 pixels per frame", "moved " .. (cam - S.old)) end
  -- R2.13, R2.15, R2.16: the Player stays on the centre unless the Camera is clamped
  local sx = player - cam
  if PLAN ~= "teleport" and PLAN ~= "overspeed" then
    if not ((sx >= LEFT and sx <= RIGHT) or (cam == 0 and sx < LEFT) or (cam == MAXCAM and sx > RIGHT)) then
      bad("Player stays on the centre unless the Camera is clamped", "player " .. player .. " camera " .. cam)
    end
  end
  if cam < 0 or cam > MAXCAM then bad("Camera stays inside the Room", "camera " .. cam) end
  T.cam_min, T.cam_max = math.min(T.cam_min, cam), math.max(T.cam_max, cam)
  T.player_min, T.player_max = math.min(T.player_min, player), math.max(T.player_max, player)
  -- Camera registers
  if rd8("camera_x") ~= (cam & 255) or rd8("camera_nt") ~= ((cam >> 8) & 1) or rd8("camera_y") ~= 48 then
    bad("Camera registers hold the Camera", string.format("x %d nt %d y %d for camera %d", rd8("camera_x"), rd8("camera_nt"), rd8("camera_y"), cam))
  end
  -- queue entries
  local q, f = rd8("stream_queued"), rd8("stream_flushed")
  local dq = (q - S.prev_q) & 255
  S.prev_q = q
  if dq > T.max_dq then T.max_dq = dq end
  local want_dq = S.expect and 1 or 0
  if dq ~= want_dq then bad("one queue entry on a 16-pixel crossing, none otherwise", "entries " .. dq .. " want " .. want_dq .. " camera " .. S.old .. " -> " .. cam) end
  if dq > 1 then bad("at most one queue entry per frame", "entries " .. dq) end
  T.entries = T.entries + dq
  if f ~= q then bad("every queued entry was flushed in its vblank", "queued " .. q .. " flushed " .. f) end
  if rd8("stream_pending") ~= 0 then bad("no entry is left pending after the NMI", "pending") end
  local flushed_col = false
  if S.expect then
    local m = S.expect
    local hi, lo = rd8(sym("stream_buf")), rd8(sym("stream_buf") + 1)
    local want_hi, want_lo = 0x20 | ((m & 16) >> 2), 0xC0 + (m & 15) * 2
    if hi ~= want_hi or lo ~= want_lo then
      bad("the entry targets the ring slot of the new column", string.format("addr %02X%02X want %02X%02X", hi, lo, want_hi, want_lo))
    end
    flushed_col = true
  end
  if rd8("ppu_deferred") ~= S.deferred0 then bad("Streaming never defers the generic buffer", "deferred") end
  if ALLOW_LAG == 0 and rd8("lag_count") ~= S.lag0 then bad("no lag frames", "lag count " .. rd8("lag_count")) end
  S.snap = cam
  S.snap_new = S.expect
  S.snap_full = (FULL_EVERY <= 1) or (S.nmi_n % FULL_EVERY == 0) or S.done
  -- the PPU scroll check of this frame: the Camera of the model, a Playfield from line 48 of nametable 0 or 1
  S.last_exp = { x = cam & 255, y = 48, nt = (cam >> 8) & 1, second = 0 }
  SC.expect(S.last_exp)
  mix(player); mix(cam); mix(q); mix(rd8("camera_x"))
  local buf = sym("stream_buf")
  local acc = 0
  for i = 0, 60 do acc = (acc * 7 + rd8(buf + i)) % 65521 end
  mix(acc)
end)

on_exec("irq_window_end", function()
  if not S.armed or rd8("lag_flag") ~= 0 or S.nmi_n == 0 then return end
  local cam = S.snap
  if S.snap_full then check_picture(cam, "frame " .. S.nmi_n)
  elseif S.snap_new then
    local ok, r, got, want = check_column(S.snap_new)
    if not ok then bad("nametable equals the decoded map", string.format("column %d row %d got %s want %s", S.snap_new, r, tostring(got), tostring(want))) end
  end
end)

local function start_seq()
  lcg = SEED * 7919 + seq
  S.start = (PLAN == "random") and rnd(PMAX + 1) or START
  wr16("t_room_start", S.start)
  wr8("t_room_mode", 1)
  wr8("t_frame_mode", 1)
end

local function end_run()
  SC.report(expect_true)
  for name, e in pairs(errs) do expect_true(name, false, e.n .. " frames, first: " .. e.first) end
  expect_true("no unexplained check failures", nerrs + SC.nerr == 0, (nerrs + SC.nerr) .. " failures")
  expect_true("checked at least one frame", T.frames > 0, "no frames checked")
  info("frames_checked", T.frames); info("full_checks", T.full); info("entries", T.entries)
  info("max_entries_per_frame", T.max_dq); info("camera_moves", T.moves)
  info("build_cycles_max", T.build); info("flush_cycles_max", T.flush); info("nmi_cycles_max", T.nmi)
  info("logic_cycles_max", T.logic); info("sp_min", T.sp_min)
  info("cam_min", T.cam_min); info("cam_max", T.cam_max)
  info("player_min", T.player_min); info("player_max", T.player_max)
  info("lag_count", rd8("lag_count")); info("irq_count", rd8("irq_count"))
  info("state_hash", hash)
  expect_true("NMI with a column fits vblank (2273 cycles)", T.nmi < 2273, "cycles " .. T.nmi)
  finish()
end

on_frame(function(f)
  local rf = f - seq_base
  if rf == 10 then start_seq() end
  if rf > 10 and S.armed then
    if nerrs + SC.nerr > 0 then S.err_wait = (S.err_wait or 0) + 1 end   -- let the next NMI close the frame's books
    local finished = (PLAN == "sweep" and S.done and S.logic_n >= S.done_at + 3)
        or (PLAN ~= "sweep" and S.logic_n >= FRAMES) or nerrs > 0 or (S.err_wait or 0) >= 3
    if finished then
      if seq < SEQS and nerrs + SC.nerr == 0 then
        seq = seq + 1; seq_base = f; S = new_state(); SC.reset(); emu.reset()
      else
        end_run(); return true
      end
    end
  end
end)
"""


def body(*, plan="sweep", speed=1, fault="", fault_at=0, seqs=1, frames=3600, full_every=1, seed=1, start=0,
         allow_lag=0):
    return (CHECK.replace("@ROOM@", lua_tables(ROOM)).replace("@SCROLL@", SCROLL_CHECK).replace("@PLAN@", plan).replace("@SPEED@", str(speed))
            .replace("@FAULT_AT@", str(fault_at)).replace("@FAULT@", fault).replace("@SEQS@", str(seqs))
            .replace("@FRAMES@", str(frames)).replace("@FULL_EVERY@", str(full_every)).replace("@SEED@", str(seed))
            .replace("@START@", str(start)).replace("@ALLOW_LAG@", str(allow_lag)))


def run(built, timeout=900, **kw):
    rom, sym = built
    return run_rom(rom, sym, body(**kw), timeout_s=timeout, allow_lag=bool(kw.get("allow_lag")))   # allow_lag: the test causes lag on purpose


# ---- the Verify line: the whole Room scrolled left and right, nametable compared with the map at every step ----
def test_whole_room_scrolls_left_and_right_and_every_camera_step_matches_the_map(built):
    first = run(built, plan="sweep", speed=1)
    assert first.ok, (first.failed, first.output[-1500:])
    second = run(built, plan="sweep", speed=1)
    assert second.ok, (second.failed, second.output[-1500:])
    assert first.info["state_hash"] == second.info["state_hash"]
    info = first.info
    assert int(info["cam_min"]) == 0 and int(info["cam_max"]) == ROOM.max_camera         # R10.15, R10.16
    assert int(info["player_min"]) == 0 and int(info["player_max"]) == ROOM.width * 16 - 1   # R10.17
    assert int(info["full_checks"]) >= 2 * ROOM.max_camera                                # every step, both directions
    print("sweep figures:", {k: v for k, v in info.items() if k != "state_hash"})


# ---- one queue entry per frame at Camera speed 8 and 16 ----
@pytest.mark.parametrize("speed", [8, 16])
def test_camera_speed_queues_one_entry_per_frame(built, speed):
    result = run(built, plan="sweep", speed=speed)
    assert result.ok, (result.failed, result.output[-1500:])
    assert int(result.info["max_entries_per_frame"]) == 1
    moves, entries = int(result.info["camera_moves"]), int(result.info["entries"])
    assert moves >= 2 * ROOM.max_camera // speed - 2                 # the Camera crossed the whole Room both ways
    # a column every 16 pixels: every frame at speed 16, every second frame at speed 8
    # (a few crossings at the right end queue nothing: the column would be past the Room)
    assert abs(entries * 16 // speed - moves) <= 6, (entries, moves)


def test_camera_speed_above_16_is_limited_to_one_entry_per_frame(built):
    result = run(built, plan="overspeed", frames=420)
    assert result.ok, (result.failed, result.output[-1500:])
    assert int(result.info["max_entries_per_frame"]) == 1


def test_camera_chases_a_far_jump_at_16_pixels_per_frame(built):
    result = run(built, plan="teleport", frames=260)
    assert result.ok, (result.failed, result.output[-1500:])
    assert int(result.info["max_entries_per_frame"]) == 1


# ---- property: seeded random Player input, 50 sequences of 3600 frames, nametable checked throughout ----
def test_50_random_sequences_of_3600_frames_keep_the_nametable_equal_to_the_map(built):
    result = run(built, plan="random", seqs=50, frames=3600, full_every=8, seed=11, timeout=3000)
    assert result.ok, (result.failed, result.output[-1500:])
    assert int(result.info["frames_checked"]) >= 50 * 3590
    assert int(result.info["max_entries_per_frame"]) == 1
    print("random figures:", {k: v for k, v in result.info.items() if k != "state_hash"})


def test_random_replay_is_deterministic(built):
    first = run(built, plan="random", seqs=2, frames=3600, full_every=8, seed=5)
    second = run(built, plan="random", seqs=2, frames=3600, full_every=8, seed=5)
    assert first.ok and second.ok, (first.failed, second.failed)
    assert first.info["state_hash"] == second.info["state_hash"]


# ---- lag frames do not tear the picture: the Camera and the column change in the same NMI ----
def test_lag_frames_do_not_tear_the_picture(built):
    result = run(built, plan="random", frames=400, allow_lag=1, seed=3)
    assert result.ok, (result.failed, result.output[-1500:])
    assert int(result.info["lag_count"]) > 0, "the test must really cause lag frames"


# ---- negative cases: the checks must notice a broken Streaming ----
@pytest.mark.parametrize("fault,message", [
    ("tile", "nametable equals the decoded map"),               # a wrong Tile in the entry
    ("attr", "nametable equals the decoded map"),               # a wrong Attribute_Table byte
    ("drop", "every queued entry was flushed"),                 # an entry that is never written
    ("addr", "the entry targets the ring slot of the new column"),
    ("cam_jump", "Camera equals the model"),                    # a Camera step bigger than 16
])
def test_broken_streaming_is_detected(built, fault, message):
    result = run(built, plan="sweep", speed=8, fault=fault, fault_at=30)
    assert not result.ok
    assert any(message in f for f in result.failed), result.failed


# ---- Room set-up: mirroring and the HUD rows stay out of the ring ----
MIRROR = r"""
at_frame(10, function() wr16("t_room_start", 0); wr8("t_room_mode", 1); wr8("t_frame_mode", 1) end)
at_frame(60, function()
  local function pr(a) return emu.read(a, emu.memType.nesPpuMemory) end
  local same, diff = 0, 0
  for i = 0, 0x3BF do
    if pr(0x2000 + i) == pr(0x2800 + i) and pr(0x2400 + i) == pr(0x2C00 + i) then same = same + 1 end
    if pr(0x2000 + i) ~= pr(0x2400 + i) then diff = diff + 1 end
  end
  expect_eq("vertical mirroring: $2000 = $2800 and $2400 = $2C00 (R10.18)", same, 0x3C0)
  expect_true("the two nametables differ, so they are two separate screens", diff > 100, "diff " .. diff)
  local hud_ok = true
  for i = 0, 191 do if pr(0x2000 + i) ~= (1 + (i & 1)) then hud_ok = false end end
  expect_true("HUD rows 0-5 of nametable 0 hold the HUD tiles", hud_ok, "HUD rows changed")
  finish()
end)
"""


def test_vertical_mirroring_and_hud_rows(built):
    rom, sym = built
    result = run_rom(rom, sym, MIRROR, timeout_s=60)
    assert result.ok, (result.failed, result.output[-1500:])


# ---- budgets: Streaming with the generic PPU buffer saturated in the same frames ----
BUDGET = r"""
local nmi_t0, nmi_max, flush_t0, flush_max, build_t0, build_max = 0, 0, 0, 0, 0, 0
at_frame(10, function() wr16("t_room_start", 0); wr8("t_room_mode", 1); wr8("t_frame_mode", 1) end)
local frames_with_both, last_flushed = 0, 0
on_exec("nmi", function() nmi_t0 = cycles() end)
on_exec("stream_flush", function() flush_t0 = cycles() end)
on_exec("stream_flush_done", function() flush_max = math.max(flush_max, cycles() - flush_t0) end)
on_exec("split_nmi_done", function()
  if frame_number() < 30 then return end
  nmi_max = math.max(nmi_max, cycles() - nmi_t0)
  local f = rd8("stream_flushed")
  if f ~= last_flushed and rd8("ppu_last_bytes") > 0 then frames_with_both = frames_with_both + 1 end
  last_flushed = f
end)
on_exec("frame_begin", function()
  if frame_number() >= 30 then
    wr8("t_player_dx", 16)                       -- Camera moves 16 pixels every frame: a column on every frame
    wr8("t_q_len", 16); wr8("t_q_req", 3)        -- and a generic entry that wants the whole budget
  end
end)
at_frame(400, function()
  expect_eq("no lag frames", rd8("lag_count"), 0)
  expect_true("the generic buffer also got through while Streaming ran", frames_with_both > 30, "frames " .. frames_with_both)
  expect_true("worst NMI (column + generic entries) fits vblank", nmi_max < @VBLANK@, "cycles " .. nmi_max)
  info("nmi_worst", nmi_max); info("flush_worst", flush_max)
  finish()
end)
"""


def test_nmi_with_a_column_and_generic_entries_fits_vblank(built):
    rom, sym = built
    result = run_rom(rom, sym, BUDGET.replace("@VBLANK@", str(VBLANK_CYCLES)),
                     timeout_s=120)
    assert result.ok, (result.failed, result.output[-1500:])
    print("worst NMI with a column:", result.info["nmi_worst"], "stream flush:", result.info["flush_worst"])


def test_budgets_are_reported_and_within_limits(built):
    result = run(built, plan="sweep", speed=16)
    assert result.ok, (result.failed, result.output[-1500:])
    info = result.info
    assert int(info["build_cycles_max"]) <= 1500            # design 3.4: Streaming build
    assert int(info["logic_cycles_max"]) < FRAME_CYCLES
    assert int(info["nmi_cycles_max"]) < VBLANK_CYCLES
    assert 255 - int(info["sp_min"]) <= 64                  # design 3.2: 64 bytes of hardware stack
    print("budget figures:", {k: info[k] for k in ("build_cycles_max", "flush_cycles_max", "nmi_cycles_max",
                                                    "logic_cycles_max", "sp_min")})
