"""Task 2.5: a Vertical_Scrolling spike Room with the HUD rows excluded from the ring (R10.11, R10.14 to R10.19, R45.17,
R45.20; design 4.1, 4.3, 4.4), in headless Mesen.

The ROM scrolls a Room of 16 x 45 Metatiles. A scripted Player moves; the Camera follows (centred on the Player in the 192
Playfield lines, clamped, at most 16 pixels per frame); when the Camera crosses a 16-pixel boundary one Metatile row is
queued and the NMI writes it into the ring of 27 slots (page A rows 6 to 29, page B rows 0 to 29). When the window of 192
lines reaches the end of page B, a second scroll write points the PPU at page A row 6.

Every check reads the real state of Mesen:
  * the nametable and Attribute_Table are decoded back to Metatile indices and compared with the map (round trip, P4);
  * the rendered screen, line by line, equals the expected rows of the map (so a seam, a repeated line, or a HUD row in
    the Playfield shows up as a different pixel);
  * the PPU scroll check (test_harness/lua/scroll_check.lua): the HUD is unscrolled, the Playfield scroll equals the Camera
    after the first write and the second write lands on the right scanline, between dot 257 and dot 321;
  * the Camera, the Player and the queue entries equal an independent model of the rules (harness/ring.py and the Lua).
"""
from pathlib import Path

import pytest

pytestmark = pytest.mark.emulator
from harness import load_symbols, ring, run_rom
from harness.roomdata import load_vroom, lua_tables
from nesbuild.spike import build_spike
from nesbuild.tools import REPO_ROOT

VROOM = load_vroom()
HEIGHT = VROOM.height
VBLANK_CYCLES = 2273
FRAME_CYCLES = 29780
SCROLL_CHECK = (Path(__file__).resolve().parents[1] / "lua" / "scroll_check.lua").read_text()


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = build_spike(tmp_path_factory.mktemp("vroom"))
    return out.rom, load_symbols(out.label_file)


CHECK = r"""
@ROOM@
@SCROLL@
local H = @H@
local PLAN, SPEED, FAULT, FAULT_AT = "@PLAN@", @SPEED@, "@FAULT@", @FAULT_AT@
local SEQS, FRAMES, FULL_EVERY, PIX_EVERY, SEED, START = @SEQS@, @FRAMES@, @FULL_EVERY@, @PIX_EVERY@, @SEED@, @START@
local ORIGIN_ARG, ALLOW_LAG = @ORIGIN@, @ALLOW_LAG@
local SWEEP, KMIN, KMAX = "@SWEEP@", @KMIN@, @KMAX@   -- sweep of a split delay constant, judged by the rendered picture
local PROBE, PDOT = {}, nil
local SHOT = @SHOT@
local TOP, BOTTOM, STEP = 96, 96, 16           -- the Camera keeps the Player on line 96 of the 192 Playfield lines (R2.14, task 13A.1), Camera speed limit (design 5.19)
local MAXCAM, PMAX = H * 16 - 192, H * 16 - 1
local PPUMEM = emu.memType.nesPpuMemory
local function pr(a) return emu.read(a, PPUMEM) end
local ORIGIN = 0

local INV = {}                                 -- decode table: Tiles and palette -> Metatile index
for i = 1, #TL do INV[(((TL[i] * 256 + TR[i]) * 256 + BL[i]) * 256 + BR[i]) * 4 + PAL[i]] = i - 1 end

-- expected colours of the rendered screen: Mesen 2.1.1 palette for the NES colours of the spike (measured, task 2.5)
local ROOM_PAL = { 0x0F,0x16,0x2A,0x30, 0x0F,0x12,0x28,0x20, 0x0F,0x19,0x27,0x10, 0x0F,0x06,0x11,0x30 }
local RGB = { [0x16] = 0xB53120, [0x2A] = 0x5CE430, [0x30] = 0xFFFEFF, [0x12] = 0x4240FF, [0x28] = 0xBCBE00, [0x20] = 0xFFFEFF,
              [0x19] = 0x388700, [0x27] = 0xEA9E22, [0x10] = 0xADADAD, [0x06] = 0x6C0600 }
local TILE_COLOUR = { [1] = 2, [2] = 1, [3] = 3, [0x81] = 3, [0x82] = 1 }     -- chr.s: colour index of every spike tile
local HUD_A, HUD_B = RGB[0x06], RGB[0x30]       -- HUD tiles $01 and $02 in palette 3
local EXPPX = {}                                -- [(metatile * 4 + tile row * 2 + side) + 1] = colour of that Tile
for i = 1, #TL do
  local tiles = { { TL[i], TR[i] }, { BL[i], BR[i] } }
  for ty = 0, 1 do for side = 0, 1 do
    EXPPX[(i - 1) * 4 + ty * 2 + side + 1] = RGB[ROOM_PAL[PAL[i] * 4 + TILE_COLOUR[tiles[ty + 1][side + 1]] + 1]]
  end end
end

local errs, nerrs = {}, 0
local function bad(name, detail)
  nerrs = nerrs + 1
  if not errs[name] then errs[name] = { n = 0, first = detail } end
  errs[name].n = errs[name].n + 1
end
local function clamp(v, lo, hi) if v < lo then return lo elseif v > hi then return hi end return v end

-- Independent model of the Player and Camera rules.
local function model_move(player, cam, dy)
  dy = clamp(dy, -16, 16)
  player = clamp(player + dy, 0, PMAX)
  local want = cam
  if player < cam + TOP then want = math.max(player - TOP, 0)
  elseif player > cam + BOTTOM then want = player - BOTTOM end
  want = math.min(want, MAXCAM)
  return player, cam + clamp(want - cam, -STEP, STEP)
end
local function expect_row(old, new)             -- the row that must be queued when the Camera moves old -> new
  local a, b = old >> 4, new >> 4
  if b > a then if b + 12 < H then return b + 12 end return nil end
  if b < a then return b end
  return nil
end
-- The ring (design 4.3), written out again from the physical layout.
local function slot_of(r) return (r + ORIGIN) % 27 end
local function ring_c(cam) return (cam + 16 * ORIGIN) % 432 end
local function scroll_for(c) if c < 192 then return 48 + c, 0 end return c - 192, 2 end      -- PPU Y, nametable select
local function dist(c) local d = 432 - c; if d < 192 then return d end return 0 end
local function slot_geometry(s)                 -- first tile address, attribute row address, upper(0)/lower(1) half
  local base, row
  if s < 12 then base = 0x2000; row = 6 + 2 * s else base = 0x2800; row = 2 * (s - 12) end
  local abase = (s < 12) and 0x23C0 or 0x2BC0
  return base + row * 32, abase + 8 * (row // 4), (row // 2) % 2
end

local lcg = 1
local function rnd(n) lcg = (lcg * 1103515245 + 12345) % 2147483648; return (lcg >> 8) % n end

local T = { build = 0, flush = 0, nmi = 0, logic = 0, sp_min = 255, max_dq = 0, entries = 0, frames = 0, full = 0, pix = 0,
            cam_min = 99999, cam_max = 0, player_min = 99999, player_max = 0, moves = 0, flush_n = 0,
            irq_plain = 0, irq_armed = 0, irq_d1 = 0, irq_second = 0 }
local dseen, ndseen, origins_seen = {}, 0, {}
local hash = 0
local function mix(v) hash = (hash * 31 + v) % 4294967296 end

local SC = scroll_check{ irq_line = 46, last_hud_line = 47, hud_r0 = 0, area_r0 = 4, area_r1 = 6 }

local S = nil
local seq, seq_base = 1, 0
local function new_state()
  return { armed = false, ready = false, done = false, nmi_n = 0, phase = 1, run_left = 0, expect = nil, prev_q = 0,
           snap = 0, start = 0, logic_n = 0, last_exp = nil, snap_full = false, snap_new = nil }
end
S = new_state()

local function check_row(r)
  local s = slot_of(r)
  local base, abase, half = slot_geometry(s)
  for m = 0, 15 do
    local a = base + 2 * m
    local ab = pr(abase + (m >> 1))
    local pal = (ab >> (half * 4 + (m & 1) * 2)) & 3
    local got = INV[(((pr(a) * 256 + pr(a + 1)) * 256 + pr(a + 32)) * 256 + pr(a + 33)) * 4 + pal]
    local want = MAP[r * W + m + 1]
    if got ~= want then return false, m, got, want end
  end
  return true
end
local function check_picture(cam, tag)
  local first = cam >> 4
  for r = first, math.min(first + 12, H - 1) do     -- the 13 rows that are at least partly visible
    local ok, m, got, want = check_row(r)
    if not ok then
      bad("nametable equals the decoded map", string.format("%s: camera %d row %d column %d got %s want %s",
          tag, cam, r, m, tostring(got), tostring(want)))
      return
    end
  end
  T.full = T.full + 1
end

-- The rendered screen against the expected rows of the map (R45.17: no seam, no HUD row in the Playfield).
local function check_screen_real(cam, tag)
  local sb = emu.getScreenBuffer()
  for r = 0, 47 do
    local base = r * 256 + 1
    for x8 = 0, 31 do
      local want = ((x8 & 1) == 0) and HUD_A or HUD_B
      if (sb[base + x8 * 8 + 3] & 0xFFFFFF) ~= want then
        bad("HUD rows 0-47 are unscrolled", string.format("%s: line %d tile column %d", tag, r, x8)); return
      end
    end
  end
  for i = 0, 191 do
    local y = cam + i
    local rowbase = (y >> 4) * W + 1
    local ty = (y >> 3) & 1
    local base = (48 + i) * 256 + 1
    for m = 0, 15 do
      local k = MAP[rowbase + m] * 4 + ty * 2 + 1
      local p0, p1 = sb[base + m * 16 + 3] & 0xFFFFFF, sb[base + m * 16 + 11] & 0xFFFFFF
      if p0 == HUD_A or p1 == HUD_A then
        bad("no HUD row appears in the Playfield", string.format("%s: camera %d Playfield line %d", tag, cam, i)); return
      end
      if p0 ~= EXPPX[k] or p1 ~= EXPPX[k + 1] then
        bad("screen equals the expected rows", string.format("%s: camera %d Playfield line %d metatile column %d got %06X/%06X want %06X/%06X",
            tag, cam, i, m, p0, p1, EXPPX[k], EXPPX[k + 1])); return
      end
    end
  end
  T.pix = T.pix + 1
end

local function check_screen(cam, tag)
  local before = nerrs
  check_screen_real(cam, tag)
  if SWEEP ~= "" and S.k then          -- a sweep judges every delay value by the picture and never stops on a bad one
    local p = PROBE[S.k] or { ok = 0, bad = 0, dmin = 9999, dmax = 0 }
    if nerrs == before then p.ok = p.ok + 1 else p.bad = p.bad + 1 end
    if PDOT then p.dmin = math.min(p.dmin, PDOT); p.dmax = math.max(p.dmax, PDOT) end
    PROBE[S.k] = p
    nerrs = before; errs = {}
  end
end

local function plan_dy()
  if S.done then return 0 end
  if PLAN == "sweep" then
    if S.phase == 1 then return SPEED elseif S.phase == 2 then return -SPEED end
    return 0
  elseif PLAN == "random" then
    if S.run_left <= 0 then
      S.run_left = 10 + rnd(100)
      S.run_dy = (rnd(6) == 0) and 0 or (rnd(33) - 16)
    end
    S.run_left = S.run_left - 1
    return S.run_dy
  elseif PLAN == "overspeed" then
    return (S.logic_n < 200) and 100 or -100
  elseif PLAN == "stored" then
    return INPUTS[S.logic_n] or 0          -- stored input sequence (task 2.7), INPUTS is set before this script
  end
  return 0
end

-- cycle counters
-- The builder runs in the main loop, so the IRQ of the split can land inside it. Its cycles (handler + 7 for the
-- interrupt sequence + 6 for rti) are taken out, so that the figure is the builder's own.
local building, build_irq = false, 0
on_exec("stream_build_row", function()
  S.b0 = cycles(); building = true; build_irq = 0
  local sp = emu.getState()["cpu.sp"]; if sp < T.sp_min then T.sp_min = sp end
end)
on_exec("stream_build_row_done", function()
  building = false
  if S.b0 then local d = cycles() - S.b0 - build_irq; if d > T.build then T.build = d end end
end)
on_exec("stream_flush", function()
  if not S.armed or rd8("stream_pending") ~= 1 then S.f0 = nil; return end
  S.f0 = cycles()
  local sp = emu.getState()["cpu.sp"]; if sp < T.sp_min then T.sp_min = sp end
  S.flush_n = (S.flush_n or 0) + 1
  if FAULT ~= "" and S.flush_n == FAULT_AT then
    local buf = sym("stream_buf")
    if FAULT == "tile" then wr8(buf + 10, rd8(buf + 10) ~ 1)
    elseif FAULT == "attr" then wr8(buf + 70, rd8(buf + 70) ~ 0xFF)
    elseif FAULT == "drop" then wr8("stream_pending", 0)
    elseif FAULT == "addr" then wr8(buf + 1, (rd8(buf + 1) + 0x40) & 255) end
  end
end)
on_exec("stream_flush_done", function()
  if S.f0 then local d = cycles() - S.f0; if d > T.flush then T.flush = d end; T.flush_n = T.flush_n + 1 end
end)
local nmi_t0 = 0
on_exec("nmi", function() nmi_t0 = cycles() end)
on_exec("irq2_window_start", function() PDOT = emu.getState()["ppu.cycle"] end)
on_exec("irqd1_window_start", function() PDOT = emu.getState()["ppu.cycle"] end)
local irq_t0, irq_kind = 0, nil
on_exec("irq", function()
  irq_t0 = cycles()
  if rd8("irq_phase") == 1 then irq_kind = "second"
  else
    local d = rd8("spl_d")
    irq_kind = (d == 0) and "plain" or ((d == 1) and "d1" or "armed")
  end
end)
on_exec("irq_exit", function()
  local d = cycles() - irq_t0
  local k = "irq_" .. irq_kind
  if d > T[k] then T[k] = d end
  if building then build_irq = build_irq + d + 13 end
end)

-- Main loop, first instruction after the NMI released it: choose this frame's Player input.
local fb_t0 = nil
on_exec("frame_begin", function()
  fb_t0 = cycles()
  local rf = frame_number() - seq_base
  if rf <= 10 then return end         -- after emu.reset() the old program may still run for a moment
  if not S.ready then
    if rd8("room_ready") ~= 1 then return end
    S.ready = true
    S.player, S.cam = rd16("vplayer_y"), rd16("vcam_y")
    local want = clamp(S.start - 96, 0, MAXCAM)
    if S.cam ~= want then bad("Camera starts centred on the Player, clamped", "camera " .. S.cam .. " want " .. want) end
    if S.player ~= S.start then bad("Player starts where the test put it", "player " .. S.player) end
    if rd8("vring_origin") ~= ORIGIN then bad("ring origin is the one the test set", "origin " .. rd8("vring_origin")) end
    S.prev_q = rd8("stream_queued")
    S.deferred0, S.lag0, S.irq2_0 = rd8("ppu_deferred"), rd8("lag_count"), rd8("irq2_count")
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
    local jump = ({ [20] = 650, [80] = 100, [140] = 400, [200] = 0 })[S.logic_n]
    if jump then wr16("vplayer_y", jump); S.player = jump end
  end
  local dy = plan_dy()
  wr8("t_player_dx", dy & 255)
  if FAULT == "cam_jump" and S.logic_n == FAULT_AT then wr16("vcam_y", rd16("vcam_y") + 32) end
  S.old = S.cam
  S.player, S.cam = model_move(S.player, S.cam, dy)
  S.expect = expect_row(S.old, S.cam)
  if PLAN == "sweep" then
    if S.phase == 1 and S.player >= PMAX then S.phase = 2
    elseif S.phase == 2 and S.player <= 0 then S.phase = 3; S.done = true; S.done_at = S.logic_n end
  end
end)
on_exec("frame_end", function()
  if fb_t0 then local d = cycles() - fb_t0; if d > T.logic then T.logic = d end end
end)

-- NMI finished: the row and the Camera for this frame are in place. The main loop waits, so its state is stable.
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
  local player, cam = rd16("vplayer_y"), rd16("vcam_y")
  if player ~= S.player then bad("Player position equals the model", "rom " .. player .. " model " .. S.player) end
  if cam ~= S.cam then bad("Camera equals the model (centred, clamp, 16 pixel limit)", "rom " .. cam .. " model " .. S.cam) end
  if S.old and cam ~= S.old then T.moves = T.moves + 1 end
  if S.old and math.abs(cam - S.old) > STEP then bad("Camera moves at most 16 pixels per frame", "moved " .. (cam - S.old)) end
  local sy = player - cam                  -- R10.14, R10.15, R10.16: the Player stays in the central third unless clamped
  if PLAN ~= "teleport" and PLAN ~= "overspeed" then
    if not ((sy >= TOP and sy <= BOTTOM) or (cam == 0 and sy < TOP) or (cam == MAXCAM and sy > BOTTOM)) then
      bad("Player stays on the centre unless the Camera is clamped", "player " .. player .. " camera " .. cam)
    end
  end
  if cam < 0 or cam > MAXCAM then bad("Camera stays inside the Room", "camera " .. cam) end
  T.cam_min, T.cam_max = math.min(T.cam_min, cam), math.max(T.cam_max, cam)
  T.player_min, T.player_max = math.min(T.player_min, player), math.max(T.player_max, player)
  -- ring position and Camera registers
  local c = ring_c(cam)
  local wy, wnt = scroll_for(c)
  if rd16("vring_c") ~= c then bad("ring position equals the model", "rom " .. rd16("vring_c") .. " model " .. c) end
  if rd8("camera_x") ~= 0 or rd8("camera_nt") ~= wnt or rd8("camera_y") ~= wy then
    bad("Camera registers hold the Camera", string.format("x %d nt %d y %d want nt %d y %d (camera %d)",
        rd8("camera_x"), rd8("camera_nt"), rd8("camera_y"), wnt, wy, cam))
  end
  local d2 = dist(c)
  if rd8("spl_d") ~= d2 then bad("the NMI works out the distance to the wrap point", "rom " .. rd8("spl_d") .. " model " .. d2) end
  if d2 > 0 and not dseen[d2] then dseen[d2] = true; ndseen = ndseen + 1 end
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
  if S.expect then
    local hi, lo = rd8(sym("stream_buf")), rd8(sym("stream_buf") + 1)
    local a = slot_geometry(slot_of(S.expect))
    if hi ~= (a >> 8) or lo ~= (a & 255) or rd8("stream_kind") ~= 1 then
      bad("the entry targets the ring slot of the new row", string.format("addr %02X%02X want %04X", hi, lo, a))
    end
  end
  if rd8("ppu_deferred") ~= S.deferred0 then bad("Streaming never defers the generic buffer", "deferred") end
  if ALLOW_LAG == 0 and rd8("lag_count") ~= S.lag0 then bad("no lag frames", "lag count " .. rd8("lag_count")) end
  S.snap = cam
  S.snap_new = S.expect
  S.snap_full = (FULL_EVERY <= 1) or (S.nmi_n % FULL_EVERY == 0) or S.done
  S.snap_pix = (PIX_EVERY <= 1) or (S.nmi_n % PIX_EVERY == 0) or (d2 > 0 and S.nmi_n % math.max(PIX_EVERY // 4, 1) == 0)
  -- the PPU scroll check of this frame's splits
  S.last_exp = { x = 0, y = wy, nt = wnt, second = d2 }
  SC.expect(S.last_exp)
  -- nametable against the map (the NMI has written the row)
  if S.snap_full then check_picture(cam, "frame " .. S.nmi_n)
  elseif S.snap_new then
    local ok, m, got, want = check_row(S.snap_new)
    if not ok then bad("nametable equals the decoded map", string.format("row %d column %d got %s want %s", S.snap_new, m, tostring(got), tostring(want))) end
  end
  if SWEEP ~= "" then
    local k = KMIN + (S.nmi_n % (KMAX - KMIN + 1))
    if SWEEP == "delay2" then wr8("split_delay2", k) else wr8("split_delay_d1", k) end
    S.k = (SWEEP == "delay2" and d2 >= 2 or SWEEP == "delay_d1" and d2 == 1) and k or nil
    PDOT = nil
    SC.nerr = 0; SC.errors = {}
  end
  -- faults that act on the split
  if FAULT == "second_early" and S.nmi_n >= FAULT_AT and d2 >= 2 then wr8("spl_n", rd8("spl_n") - 1) end
  if FAULT == "second_late" and S.nmi_n >= FAULT_AT and d2 >= 2 then wr8("spl_n", rd8("spl_n") + 1) end
  if FAULT == "no_second" and S.nmi_n >= FAULT_AT then wr8("spl_en", 0); wr8("spl_d1", 0) end
  if FAULT == "d1_early" and S.nmi_n >= FAULT_AT then wr8("split_delay_d1", rd8("split_delay_d1") - 3) end
  if FAULT == "d1_late" and S.nmi_n >= FAULT_AT then wr8("split_delay_d1", rd8("split_delay_d1") + 3) end
  if FAULT == "second_delay_early" and S.nmi_n >= FAULT_AT then wr8("split_delay2", rd8("split_delay2") - 3) end
  if FAULT == "second_delay_late" and S.nmi_n >= FAULT_AT then wr8("split_delay2", rd8("split_delay2") + 3) end
  mix(player); mix(cam); mix(q); mix(rd8("camera_y")); mix(rd8("camera_nt")); mix(d2)
  local buf = sym("stream_buf")
  local acc = 0
  for i = 0, 73 do acc = (acc * 7 + rd8(buf + i)) % 65521 end
  mix(acc)
end)

local function start_seq()
  lcg = SEED * 7919 + seq
  rnd(2)                                    -- 2026-12 (task 30.7): the first draw after consecutive seeds is nearly linear; mod 27 it hit only 10 origins (mod 28 it hit 27). One draw discarded: all 27
  ORIGIN = (ORIGIN_ARG >= 0) and ORIGIN_ARG or rnd(27)
  origins_seen[ORIGIN] = true
  S.start = (PLAN == "random") and rnd(PMAX + 1) or START
  wr16("t_room_start", S.start)
  wr8("t_ring_origin", ORIGIN)
  wr8("t_room_mode", 2)
  wr8("t_frame_mode", 1)
end

local function end_run()
  for k = KMIN, KMAX do
    local p = PROBE[k]
    if p then info("probe_" .. k, string.format("%d/%d/%d/%d", p.ok, p.bad, p.dmin, p.dmax)) end
  end
  SC.report(expect_true)
  for name, e in pairs(errs) do expect_true(name, false, e.n .. " frames, first: " .. e.first) end
  expect_true("no unexplained check failures", nerrs + SC.nerr == 0, (nerrs + SC.nerr) .. " failures")
  expect_true("checked at least one frame", T.frames > 0, "no frames checked")
  local no = 0; for _ in pairs(origins_seen) do no = no + 1 end
  info("frames_checked", T.frames); info("full_checks", T.full); info("pixel_checks", T.pix); info("entries", T.entries)
  info("max_entries_per_frame", T.max_dq); info("camera_moves", T.moves)
  info("distances_covered", ndseen); info("origins_covered", no)
  info("split_irq_frames", SC.stats.second_irq); info("split_d1_frames", SC.stats.second_d1); info("split_none_frames", SC.stats.no_second)
  info("first_dot_min", SC.stats.first_dot_min); info("first_dot_max", SC.stats.first_dot_max)
  info("second_dot_min", SC.stats.second_dot_min); info("second_dot_max", SC.stats.second_dot_max)
  info("second_end_dot_max", SC.stats.second_end_max)
  info("build_row_cycles_max", T.build); info("flush_cycles_max", T.flush); info("nmi_cycles_max", T.nmi)
  info("logic_cycles_max", T.logic); info("sp_min", T.sp_min)
  info("irq_plain_cycles", T.irq_plain); info("irq_armed_cycles", T.irq_armed); info("irq_d1_cycles", T.irq_d1)
  info("irq_second_cycles", T.irq_second)
  info("cam_min", T.cam_min); info("cam_max", T.cam_max)
  info("player_min", T.player_min); info("player_max", T.player_max)
  info("lag_count", rd8("lag_count")); info("irq_count", rd8("irq_count")); info("irq2_count", rd8("irq2_count"))
  info("state_hash", hash)
  expect_true("NMI with a row fits vblank (2273 cycles)", T.nmi < 2273, "cycles " .. T.nmi)
  finish()
end

on_frame(function(f)
  local rf = f - seq_base
  if rf == 10 then start_seq() end
  if SHOT == 1 and S.armed and S.nmi_n == 30 and not S.shot then
    S.shot = true
    local png = emu.takeScreenshot()
    info("png", (png:gsub(".", function(c) return string.format("%02x", c:byte()) end)))
  end
  if rf > 10 and S.armed and S.nmi_n > 0 and (SWEEP ~= "" or nerrs + SC.nerr == 0) and S.snap_pix and S.last_exp then
    check_screen(S.snap, "frame " .. S.nmi_n)
  end
  if rf > 10 and S.armed then
    if nerrs + SC.nerr > 0 and SWEEP == "" then S.err_wait = (S.err_wait or 0) + 1 end   -- let the next NMI close the frame's books
    local finished = (PLAN == "sweep" and S.done and S.logic_n >= S.done_at + 3)
        or (PLAN ~= "sweep" and S.logic_n >= FRAMES) or (S.err_wait or 0) >= 3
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


def body(*, plan="sweep", speed=1, fault="", fault_at=0, seqs=1, frames=3600, full_every=1, pix_every=1, seed=1, start=0,
         origin=0, allow_lag=0, sweep="", kmin=0, kmax=0, shot=0):
    return (CHECK.replace("@ROOM@", lua_tables(VROOM)).replace("@SCROLL@", SCROLL_CHECK).replace("@H@", str(HEIGHT))
            .replace("@PLAN@", plan).replace("@SPEED@", str(speed)).replace("@FAULT_AT@", str(fault_at))
            .replace("@FAULT@", fault).replace("@SEQS@", str(seqs)).replace("@FRAMES@", str(frames))
            .replace("@FULL_EVERY@", str(full_every)).replace("@PIX_EVERY@", str(pix_every)).replace("@SEED@", str(seed))
            .replace("@START@", str(start)).replace("@ORIGIN@", str(origin)).replace("@ALLOW_LAG@", str(allow_lag))
            .replace("@SHOT@", str(shot)).replace("@SWEEP@", sweep).replace("@KMIN@", str(kmin)).replace("@KMAX@", str(kmax)))


def run(built, timeout=900, **kw):
    rom, sym = built
    return run_rom(rom, sym, body(**kw), timeout_s=timeout, allow_lag=bool(kw.get("allow_lag")))   # allow_lag: the test causes lag on purpose


def ok(result):
    assert result.ok, (result.failed, result.output[-1500:])
    return result.info


# ---- the Verify line: every distance to the wrap point, the screen against the expected rows ----

def test_every_distance_to_the_wrap_point_1_to_191_matches_the_expected_rows(built):
    first = run(built, plan="sweep", speed=1, origin=0)
    info = ok(first)
    second = run(built, plan="sweep", speed=1, origin=0)
    assert ok(second)["state_hash"] == info["state_hash"]
    assert int(info["distances_covered"]) == 191                      # 1 to 191, each at least once
    assert int(info["pixel_checks"]) >= 2 * VROOM.max_camera_y        # the screen was compared at every Camera step, both ways
    assert int(info["cam_min"]) == 0 and int(info["cam_max"]) == VROOM.max_camera_y
    assert int(info["player_min"]) == 0 and int(info["player_max"]) == HEIGHT * 16 - 1
    assert int(info["split_d1_frames"]) >= 2 and int(info["split_irq_frames"]) >= 2 * 190
    print("sweep figures:", {k: v for k, v in info.items() if k != "state_hash"})


@pytest.mark.parametrize("origin", [1, 5, 12, 13, 26])
def test_every_ring_origin_gives_the_right_rows_and_attribute_pairing(built, origin):
    """Other slots for Room row 0: row pairs that straddle the Room's first and last row, and the page A / page B seam."""
    info = ok(run(built, plan="sweep", speed=2, origin=origin))
    assert int(info["distances_covered"]) == 191
    assert int(info["origins_covered"]) == 1


# ---- the second split in numbers: scanline, dot, jitter ----

def test_second_split_timing_is_inside_the_window_on_every_frame(built):
    info = ok(run(built, plan="sweep", speed=1, origin=0))
    first_lo, first_hi = int(info["first_dot_min"]), int(info["first_dot_max"])
    second_lo, second_hi = int(info["second_dot_min"]), int(info["second_dot_max"])
    assert 257 - 9 <= second_lo and second_hi + 12 < 321, (second_lo, second_hi)
    assert int(info["second_end_dot_max"]) < 321
    print("first write dots", first_lo, first_hi, "second write dots", second_lo, second_hi,
          "second window end max", info["second_end_dot_max"])


# ---- finding the constants empirically: sweep each delay and judge it by the rendered picture ----

def _sweep(built, which, lo, hi, start):
    info = run(built, plan="hold", frames=40 * (hi - lo + 1), sweep=which, kmin=lo, kmax=hi, start=start,
               full_every=1, pix_every=1).info
    probes = {}
    for k in range(lo, hi + 1):
        if f"probe_{k}" in info:
            ok_, bad_, dmin, dmax = (int(v) for v in info[f"probe_{k}"].split("/"))
            probes[k] = (ok_, bad_, dmin, dmax)
    return probes


def _const(built, name):
    rom, sym = built
    body = f'at_frame(5, function() info("c", emu.read(sym("{name}"), emu.memType.nesMemory)); finish() end)'
    return int(run_rom(rom, sym, body, timeout_s=30).info["c"])


def _check_sweep(probes, const, lo_edge=244, hi_edge=303):
    """The delay values whose every frame is picture-perfect form one run that contains the constant, a step either
    side of the constant is inside it, and its window starts lie inside the legal band (about 244 to 303)."""
    perfect = sorted(k for k, (ok_, bad_, _, _) in probes.items() if bad_ == 0 and ok_ > 0)
    assert perfect == list(range(perfect[0], perfect[-1] + 1)), perfect
    assert perfect[0] < const < perfect[-1], (const, perfect)       # a step of margin on both sides
    assert const - 3 in probes and probes[const - 3][1] > 0, "three steps early must be wrong"
    assert const + 3 in probes and probes[const + 3][1] > 0, "three steps late must be wrong"
    dmin, dmax = probes[const][2], probes[const][3]
    assert lo_edge <= dmin and dmax <= hi_edge, (dmin, dmax)
    centre = (lo_edge + hi_edge) / 2
    assert abs((dmin + dmax) / 2 - centre) <= 15, ((dmin + dmax) / 2, centre)


def test_second_irq_delay_constant_comes_from_the_sweep(built):
    const = _const(built, "split_const_delay2")
    probes = _sweep(built, "delay2", const - 4, const + 4, start=396)        # Camera 300: distance 132
    print("second IRQ sweep (ok, bad, first dot, last dot):", probes)
    _check_sweep(probes, const)


def test_distance_one_delay_constant_comes_from_the_sweep(built):
    const = _const(built, "split_const_delay_d1")
    probes = _sweep(built, "delay_d1", const - 4, const + 4, start=527)      # Camera 431: distance 1
    print("distance-1 sweep (ok, bad, first dot, last dot):", probes)
    _check_sweep(probes, const)


# ---- the wrap point in a picture ----

SCREENSHOT = REPO_ROOT / "docs" / "task-guides" / "task-02" / "images" / "2.5-wrap-point.png"


def test_wrap_point_screenshot(built):
    """Camera at ring pixel 300: page B ends after 132 Playfield lines (scanline 180). The picture shows Room rows
    without a seam; a HUD row there would be a red and white strip like the one at the top."""
    info = ok(run(built, plan="hold", frames=60, start=396, shot=1))
    png = bytes.fromhex(info["png"])
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    if not SCREENSHOT.exists():
        SCREENSHOT.parent.mkdir(parents=True, exist_ok=True)
        SCREENSHOT.write_bytes(png)
    assert SCREENSHOT.read_bytes() == png, "the stored wrap-point screenshot differs from the emulator's picture"


# ---- one queue entry per frame at Camera speed 8 and 16 ----

@pytest.mark.parametrize("speed", [8, 16])
def test_camera_speed_queues_one_entry_per_frame(built, speed):
    info = ok(run(built, plan="sweep", speed=speed, pix_every=1))
    assert int(info["max_entries_per_frame"]) == 1
    moves, entries = int(info["camera_moves"]), int(info["entries"])
    assert moves >= 2 * VROOM.max_camera_y // speed - 2
    assert abs(entries * 16 // speed - moves) <= 6, (entries, moves)


def test_camera_speed_above_16_is_limited_to_one_entry_per_frame(built):
    info = ok(run(built, plan="overspeed", frames=420))
    assert int(info["max_entries_per_frame"]) == 1


def test_camera_chases_a_far_jump_at_16_pixels_per_frame(built):
    info = ok(run(built, plan="teleport", frames=260))
    assert int(info["max_entries_per_frame"]) == 1


# ---- property: seeded random input and ring origin, 50 sequences of 3600 frames ----

def test_50_random_sequences_of_3600_frames_keep_screen_nametable_and_scroll_correct(built):
    result = run(built, plan="random", seqs=50, frames=3600, full_every=8, pix_every=16, seed=11, origin=-1, timeout=3000)
    info = ok(result)
    assert int(info["frames_checked"]) >= 50 * 3590
    assert int(info["max_entries_per_frame"]) == 1
    assert int(info["origins_covered"]) >= 15
    assert int(info["split_irq_frames"]) > 1000 and int(info["split_d1_frames"]) > 5
    print("random figures:", {k: v for k, v in info.items() if k != "state_hash"})


def test_random_replay_is_deterministic(built):
    first = run(built, plan="random", seqs=2, frames=3600, full_every=8, pix_every=16, seed=5, origin=-1)
    second = run(built, plan="random", seqs=2, frames=3600, full_every=8, pix_every=16, seed=5, origin=-1)
    assert ok(first)["state_hash"] == ok(second)["state_hash"]


def test_lag_frames_do_not_tear_the_picture(built):
    result = run(built, plan="random", frames=400, allow_lag=1, seed=3, pix_every=2)
    info = ok(result)
    assert int(info["lag_count"]) > 0, "the test must really cause lag frames"


# ---- negative cases: the checks must notice a broken ring, a missing second split, a split one scanline off ----

@pytest.mark.parametrize("fault,message", [
    ("tile", "nametable equals the decoded map"),
    ("attr", "nametable equals the decoded map"),
    ("drop", "every queued entry was flushed"),
    ("addr", "the entry targets the ring slot of the new row"),
    ("cam_jump", "Camera equals the model"),
])
def test_broken_streaming_is_detected(built, fault, message):
    result = run(built, plan="sweep", speed=8, fault=fault, fault_at=30)
    assert not result.ok
    assert any(message in f for f in result.failed), result.failed


def test_a_hud_row_leaking_into_the_playfield_is_detected(built):
    """The second split is switched off, so the PPU runs on into page A rows 0 to 5, the HUD, at the wrap point."""
    result = run(built, plan="sweep", speed=2, start=300, fault="no_second", fault_at=5)
    assert not result.ok
    assert any("no HUD row appears in the Playfield" in f for f in result.failed), result.failed
    assert any("the second split runs once when the window reaches the wrap point" in f for f in result.failed), result.failed


def test_second_split_one_scanline_early_is_detected(built):
    result = run(built, plan="sweep", speed=1, start=300, fault="second_early", fault_at=5)
    assert not result.ok
    assert any("second IRQ fires on scanline 46 + distance" in f for f in result.failed), result.failed


def test_second_split_one_scanline_late_is_detected(built):
    result = run(built, plan="sweep", speed=1, start=300, fault="second_late", fault_at=5)
    assert not result.ok
    assert any("second IRQ fires on scanline 46 + distance" in f for f in result.failed), result.failed


@pytest.mark.parametrize("fault", ["second_delay_early", "second_delay_late"])
def test_second_write_outside_the_horizontal_blank_is_detected(built, fault):
    result = run(built, plan="sweep", speed=1, start=300, fault=fault, fault_at=5)
    assert not result.ok
    assert any("second write" in f or "screen equals the expected rows" in f for f in result.failed), result.failed


@pytest.mark.parametrize("fault", ["d1_early", "d1_late"])
def test_distance_one_write_outside_the_horizontal_blank_is_detected(built, fault):
    result = run(built, plan="sweep", speed=1, start=300, fault=fault, fault_at=5)
    assert not result.ok
    assert any("second write" in f or "screen equals the expected rows" in f for f in result.failed), result.failed


# ---- Room set-up: horizontal mirroring, the HUD rows stay out of the ring, the ring table ----

SETUP = r"""
at_frame(10, function() wr16("t_room_start", 0); wr8("t_ring_origin", 0); wr8("t_room_mode", 2); wr8("t_frame_mode", 1) end)
at_frame(60, function()
  local function pr(a) return emu.read(a, emu.memType.nesPpuMemory) end
  local same, diff = 0, 0
  for i = 0, 0x3BF do
    if pr(0x2000 + i) == pr(0x2400 + i) and pr(0x2800 + i) == pr(0x2C00 + i) then same = same + 1 end
    if pr(0x2000 + i) ~= pr(0x2800 + i) then diff = diff + 1 end
  end
  expect_eq("horizontal mirroring: $2000 = $2400 and $2800 = $2C00 (R10.18)", same, 0x3C0)
  expect_true("the two pages differ, so they are two separate screens", diff > 100, "diff " .. diff)
  local hud_ok = true
  for i = 0, 191 do if pr(0x2000 + i) ~= (1 + (i & 1)) then hud_ok = false end end
  expect_true("HUD rows 0-5 of page A hold the HUD tiles", hud_ok, "HUD rows changed")
  local attr_ok = true
  for i = 0, 7 do if pr(0x23C0 + i) ~= 0xFF then attr_ok = false end end
  expect_true("the HUD attribute row is palette 3 everywhere", attr_ok, "HUD attributes changed")
  local table_ok = true
  local want = { @TABLE@ }
  for i = 0, 26 do if emu.read(sym("ring_partner") + i, emu.memType.nesMemory) ~= want[i + 1] then table_ok = false end end
  expect_true("the ROM partner table equals the generated table", table_ok, "table differs")
  finish()
end)
"""


def test_horizontal_mirroring_hud_rows_and_partner_table(built):
    rom, sym = built
    script = SETUP.replace("@TABLE@", ", ".join(str(v) for v in ring.partner_table()))
    result = run_rom(rom, sym, script, timeout_s=60)
    assert result.ok, (result.failed, result.output[-1500:])


# ---- the screen of the horizontal Room: its bottom 16 lines show Playfield rows, not wrapped rows ----

HSCREEN = r"""
@ROOM@
local ROOM_PAL = { 0x0F,0x16,0x2A,0x30, 0x0F,0x12,0x28,0x20, 0x0F,0x19,0x27,0x10, 0x0F,0x06,0x11,0x30 }
local RGB = { [0x16] = 0xB53120, [0x2A] = 0x5CE430, [0x30] = 0xFFFEFF, [0x12] = 0x4240FF, [0x28] = 0xBCBE00, [0x20] = 0xFFFEFF,
              [0x19] = 0x388700, [0x27] = 0xEA9E22, [0x10] = 0xADADAD, [0x06] = 0x6C0600 }
local TILE_COLOUR = { [1] = 2, [2] = 1, [3] = 3, [0x81] = 3, [0x82] = 1 }
local function px(i, ty, side)       -- colour of one Tile of Metatile i - 1
  local t = (ty == 0) and ((side == 0) and TL[i] or TR[i]) or ((side == 0) and BL[i] or BR[i])
  return RGB[ROOM_PAL[PAL[i] * 4 + TILE_COLOUR[t] + 1]]
end
local errs = 0
local function check(cam)
  local sb = emu.getScreenBuffer()
  for line = 48, 239 do
    local y = line - 48
    local r, ty = y >> 4, (y >> 3) & 1
    for x = 0, 255, 8 do
      local col = (cam + x + 3) >> 4
      local side = ((cam + x + 3) >> 3) & 1
      local want = px(MAP[r * W + col + 1] + 1, ty, side)
      if (sb[line * 256 + x + 4] & 0xFFFFFF) ~= want then errs = errs + 1; return line, x end
    end
  end
end
at_frame(10, function() wr16("t_room_start", 400); wr8("t_room_mode", 1); wr8("t_frame_mode", 1) end)
at_frame(60, function()
  local line, x = check(rd16("cam_x"))
  expect_true("horizontal Room: all 192 Playfield lines show Room rows, including the bottom 16", errs == 0,
              "line " .. tostring(line) .. " x " .. tostring(x))
  finish()
end)
"""


def test_horizontal_room_bottom_lines_show_room_rows_not_wrapped_rows(built):
    from harness.roomdata import load_room
    rom, sym = built
    script = HSCREEN.replace("@ROOM@", lua_tables(load_room()))
    result = run_rom(rom, sym, script, timeout_s=60)
    assert result.ok, (result.failed, result.output[-1500:])


# ---- budgets: Streaming a row with the generic PPU buffer saturated in the same frames ----
BUDGET = r"""
local nmi_t0, nmi_max, flush_t0, flush_max = 0, 0, 0, 0
at_frame(10, function() wr16("t_room_start", 0); wr8("t_ring_origin", 0); wr8("t_room_mode", 2); wr8("t_frame_mode", 1) end)
local frames_with_both, last_flushed, second_frames = 0, 0, 0
on_exec("nmi", function() nmi_t0 = cycles() end)
on_exec("stream_flush", function() flush_t0 = cycles() end)
on_exec("stream_flush_done", function() flush_max = math.max(flush_max, cycles() - flush_t0) end)
on_exec("split_nmi_done", function()
  if frame_number() < 30 then return end
  nmi_max = math.max(nmi_max, cycles() - nmi_t0)
  local f = rd8("stream_flushed")
  if f ~= last_flushed and rd8("ppu_last_bytes") > 0 then frames_with_both = frames_with_both + 1 end
  last_flushed = f
  if rd8("spl_d") > 0 then second_frames = second_frames + 1 end
end)
on_exec("frame_begin", function()
  if frame_number() >= 30 then
    -- the Camera moves 16 pixels every frame, up and down the Room in legs of 45 frames: a row on every frame
    wr8("t_player_dx", (((frame_number() - 30) // 45) % 2 == 0) and 16 or 240)
    wr8("t_q_len", 16); wr8("t_q_req", 3)        -- and a generic entry that wants the whole budget
  end
end)
at_frame(400, function()
  expect_eq("no lag frames", rd8("lag_count"), 0)
  expect_true("the generic buffer also got through while Streaming ran", frames_with_both > 30, "frames " .. frames_with_both)
  expect_true("frames with a second split were in the run", second_frames > 20, "frames " .. second_frames)
  expect_true("worst NMI (row + generic entries) fits vblank", nmi_max < @VBLANK@, "cycles " .. nmi_max)
  info("nmi_worst", nmi_max); info("flush_worst", flush_max)
  finish()
end)
"""


def test_nmi_with_a_row_and_generic_entries_fits_vblank(built):
    rom, sym = built
    result = run_rom(rom, sym, BUDGET.replace("@VBLANK@", str(VBLANK_CYCLES)), timeout_s=120)
    assert result.ok, (result.failed, result.output[-1500:])
    print("worst NMI with a row:", result.info["nmi_worst"], "stream flush:", result.info["flush_worst"])


def test_budgets_are_reported_and_within_limits(built):
    info = ok(run(built, plan="sweep", speed=16))
    assert int(info["build_row_cycles_max"]) <= 1500            # design 3.4: Streaming build
    assert int(info["logic_cycles_max"]) < FRAME_CYCLES
    assert int(info["nmi_cycles_max"]) < VBLANK_CYCLES
    assert 255 - int(info["sp_min"]) <= 64                      # design 3.2: 64 bytes of hardware stack
    print("budget figures:", {k: info[k] for k in ("build_row_cycles_max", "flush_cycles_max", "nmi_cycles_max",
                                                    "logic_cycles_max", "sp_min", "irq_plain_cycles", "irq_armed_cycles",
                                                    "irq_second_cycles", "irq_d1_cycles")})
