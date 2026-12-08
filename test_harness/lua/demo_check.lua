-- Task 4.5: check the demo ROM (the hardware test kit) the way a person with a console would see it, with NO RAM writes.
-- Docs: docs/engineering-notes/task-04/4.5-hardware-test-kit.md.
-- Prepended before this script, in this order: lib.lua (by the runner), scroll_check.lua, apu_log.lua, then the globals
--   DEMO_FRAMES   the frame at which the run ends (with a recording: its length)
--   DEMO_STEADY_FROM   first sound update compared with the one 240 updates earlier (the first loop of the song starts differently)
--   TILE_DIGIT, TILE_LETTER   the first HUD glyph tiles of '0' and 'A' (engine/src/demo_font.inc)
-- The script never writes ROM RAM or a PPU register: wr8, wr16 and emu.write stop the run with a failure from here on. The only input
-- is the controller recording (REC), which is the player's hands, not a RAM write. (The first lines below are the guard.)
local function forbidden(what)
  return function()
    print("HARNESS FAIL the demo test must not write RAM: " .. what .. " was called")
    emu.stop(1)
    error("the demo test must not write RAM: " .. what)
  end
end
wr8, wr16, emu.write = forbidden("wr8"), forbidden("wr16"), forbidden("emu.write")
local PPUMEM = emu.memType.nesPpuMemory
local FRAMES = DEMO_FRAMES
local MODE_NAMES = { [0] = "SPLIT", [1] = "HORIZ", [2] = "VERT" }
local NMODES = 3
local ROOM_W_PIXELS, ROOM_H_PIXELS = 81 * 16, 45 * 16          -- the spike Rooms
-- R10.23: the Player never stands in the outer margin of a Room. The outermost Metatile column (16 pixels) at each end and the bottom Metatile row
-- (16 pixels) are closed, so the 8x8 marker (the Player is its top left corner) keeps 16 pixels from the left and right Room ends and its bottom
-- stays 16 pixels above the bottom of the vertical Room. The top of the vertical Room is unchanged (below the HUD_Band).
local METATILE, MARKER_SIZE = 16, 8
local H_PLAYER_MIN, H_PLAYER_MAX = METATILE, ROOM_W_PIXELS - METATILE - MARKER_SIZE       -- 16 and 1272
local V_PLAYER_MIN, V_PLAYER_MAX = 0, ROOM_H_PIXELS - METATILE - MARKER_SIZE              -- 0 and 696
local H_CAMERA_MAX, V_CAMERA_MAX = ROOM_W_PIXELS - 256, ROOM_H_PIXELS - 208               -- 1040 and 512
local PLAYFIELD_LINES = 208
local NMI_INTERVAL = 29780
local SCREEN_W = 256
-- ---- what the ROM shows -------------------------------------------------------------------------------------------------------------
local function hud_row(r)       -- the text of HUD row r (nametable $2000, 32 Tiles) as a string; unknown Tiles are '?'
  local t = {}
  for c = 0, 31 do
    local tile = emu.read(0x2000 + r * 32 + c, PPUMEM)
    local ch = "?"
    if tile == 0 then ch = " "
    elseif tile >= TILE_DIGIT and tile < TILE_DIGIT + 10 then ch = string.char(48 + tile - TILE_DIGIT)
    elseif tile >= TILE_LETTER and tile < TILE_LETTER + 26 then ch = string.char(65 + tile - TILE_LETTER)
    elseif tile == 1 or tile == 2 then ch = "|" end              -- a stripe Tile
    t[#t + 1] = ch
  end
  return table.concat(t)
end
local function glyphs_present()   -- every glyph Tile has pixels in the HUD pattern table (an empty font would draw nothing)
  local tiles = {}
  for t = TILE_DIGIT, TILE_DIGIT + 9 do tiles[#tiles + 1] = t end
  for t = TILE_LETTER, TILE_LETTER + 25 do tiles[#tiles + 1] = t end
  for _, tile in ipairs(tiles) do
    local any = false
    for i = 0, 15 do if emu.read(tile * 16 + i, PPUMEM) ~= 0 then any = true end end
    if not any then return false, tile end
  end
  return true
end
local function screen_stats()     -- distinct colours of the whole screen, of the HUD_Band lines 0-31 and of the Playfield lines 32-239
  local sb = emu.getScreenBuffer()
  local all, hud, play = {}, {}, {}
  local n_all, n_hud, n_play = 0, 0, 0
  for y = 0, 239 do
    for x = 0, SCREEN_W - 1 do
      local p = sb[y * SCREEN_W + x + 1]
      if not all[p] then all[p] = true; n_all = n_all + 1 end
      local part = (y < 32) and hud or play
      if not part[p] then
        part[p] = true
        if y < 32 then n_hud = n_hud + 1 else n_play = n_play + 1 end
      end
    end
  end
  return n_all, n_hud, n_play, sb
end
-- ---- what the ROM does -------------------------------------------------------------------------------------------------------------------
local N_NMI, N_UPDATE, FIRST_N = 0, 0, nil
on_exec("nmi", function() N_NMI = N_NMI + 1 end)
local snaps, writes, tick_bad, tick_first = {}, {}, 0, nil
apu_tick_hook(function(k, snap, w)
  if FIRST_N == nil then FIRST_N = N_NMI end
  if k ~= N_NMI - FIRST_N and tick_bad == 0 then tick_first = string.format("sound update %d at NMI %d", k, N_NMI - FIRST_N) end
  if k ~= N_NMI - FIRST_N then tick_bad = tick_bad + 1 end
  snaps[k], writes[k] = snap, w
end)
-- logic cycles of every frame that is not part of a mode switch (the frames of a switch are allowed to be long: they run the Room load)
local began_at, began_loading = nil, nil
local logic_max, logic_max_frame, logic_over, logic_over_first = 0, 0, 0, nil
emu.addMemoryCallback(function() began_at = cycles() end, emu.callbackType.exec, sym("frame_begin"))
emu.addMemoryCallback(function()
  if began_at == nil then return end
  local d = cycles() - began_at
  began_at = nil
  if rd8("demo_loading") ~= 0 then return end
  if d > logic_max then logic_max, logic_max_frame = d, frame_number() + 1 end
  if d > NMI_INTERVAL then
    logic_over = logic_over + 1
    logic_over_first = logic_over_first or string.format("frame %d used %d cycles", frame_number() + 1, d)
  end
end, emu.callbackType.exec, sym("frame_end"))
-- the PPU work of every NMI that hands a frame over (OAM DMA, buffer flush, registers, split set-up) ends inside the 2273 cycles of vblank
local nmi_start, nmi_max, nmi_over, nmi_over_first = nil, 0, 0, nil
on_exec("nmi", function() nmi_start = cycles() end)
on_exec("nmi_ppu_done", function()
  if nmi_start == nil then return end
  local d = cycles() - nmi_start
  if d > nmi_max then nmi_max = d end
  if d > 2273 then
    nmi_over = nmi_over + 1
    nmi_over_first = nmi_over_first or string.format("frame %d: the PPU work of the NMI took %d cycles", frame_number() + 1, d)
  end
end)
local SC = scroll_check{ irq_line = 30, last_hud_line = 31, hud_r0 = 0, area_r0 = 4, area_r1 = 6, camera = "symbols",
                         active = function() return rd8("demo_loading") == 0 end }
local glyph_ok, glyph_bad_tile = nil, nil
on_exec("split_nmi_done", function()     -- the HUD bank is mapped at R0 here; at the end of a frame R0 holds the Area bank
  if glyph_ok == nil and rd8("demo_loading") == 0 and rd16("demo_mode_frames") > 5 then
    glyph_ok, glyph_bad_tile = glyphs_present()
  end
end)
local dseen, d_count = {}, 0                                    -- distances to the wrap point seen by the NMI in the vertical Room
on_exec("split_nmi_done", function()
  if rd8("demo_loading") == 0 and rd8("demo_mode") == 2 then
    local d = rd8("spl_d")
    if d ~= 0 and not dseen[d] then dseen[d] = true; d_count = d_count + 1 end
  end
end)
-- ---- per-frame bookkeeping -----------------------------------------------------------------------------------------------------------
local S = {
  seq = {}, seq_frames = {},                                    -- modes reached in order, frames spent in each stay
  render_bad = 0, render_first = nil,
  blank_bad = 0, blank_first = nil, blank_frames = 0,
  lag_bad = 0, lag_first = nil, lag_in_switch = 0, lag_run = 0, lag_run_max = 0, switches = 0, switch_frames_max = 0, switch_frames = 0,
  tick_frame_bad = 0, tick_frame_first = nil,
  nmi_frame_bad = 0, nmi_frame_first = nil,
  pad_bad = 0, pad_first = nil,
  move_bad = 0, move_first = nil,
  hud_bad = 0, hud_first = nil, hud_checked = 0,
  flat_bad = 0, flat_first = nil, flat_checked = 0, max_colours = 0,
  wrap_bad = 0, wrap_first = nil,
  pmin = 99999, pmax = 0, cmin = 99999, cmax = 0,
  room = { [1] = { pmin = 99999, pmax = 0, cmin = 99999, cmax = 0 }, [2] = { pmin = 99999, pmax = 0, cmin = 99999, cmax = 0 } },
  margin_bad = 0, margin_first = nil, margin_checked = 0,
  manual_frames = 0, paused_frames = 0, auto_after_manual = 0, speeds = {}, sfx_requests = 0,
  noise_music_req = 0, deferred = 0, ppu_deferred_first = nil,
  mode_checked = {}, switch_list = {},
}
-- ---- the player marker (one 8x8 Sprite 0 in the OAM_Shadow_Buffer, Rooms only) -------------------------------------------------------
-- Where the marker must be, from the Player and Camera variables of the same frame (engine/src/demo.c, marker_update):
--   horizontal Room: X = Player screen X (Player - Camera), line 128;  vertical Room: X = 124, line = 32 + Player screen Y.
-- The X and the line are clamped so that the 8x8 box stays fully on the screen (X <= 248, line <= 232) and out of the HUD_Band (line >= 32).
-- The OAM Y byte is the line minus one.
local OAMMEM = emu.memType.nesSpriteRam
local MARKER_HORIZ_LINE, MARKER_VERT_X, MARKER_MAX_X, MARKER_MAX_LINE, HUD_LINES = 128, 124, 248, 232, 32
local function buf_sprite(i)
  local a = sym("oam_buf") + 4 * i
  return { y = rd8(a), tile = rd8(a + 1), attr = rd8(a + 2), x = rd8(a + 3) }
end
local function ppu_sprite(i)
  return { y = emu.read(4 * i, OAMMEM), tile = emu.read(4 * i + 1, OAMMEM), attr = emu.read(4 * i + 2, OAMMEM), x = emu.read(4 * i + 3, OAMMEM) }
end
local function marker_want(mode)    -- the OAM entry the Player's screen position asks for, or nil in the split test
  local x, line
  if mode == 1 then x, line = rd16("player_x") - rd16("cam_x"), MARKER_HORIZ_LINE
  elseif mode == 2 then x, line = MARKER_VERT_X, HUD_LINES + rd16("vplayer_y") - rd16("vcam_y")
  else return nil end
  return { x = math.min(math.max(x, 0), MARKER_MAX_X), y = math.min(math.max(line, HUD_LINES), MARKER_MAX_LINE) - 1 }
end
local M = { h = 0, v = 0, bad = 0, first = nil, split_hidden = 0, switch_hidden = 0, hide_bad = 0, hide_first = nil,
            hud_bad = 0, hud_first = nil, other_bad = 0, other_first = nil, ppu_checked = 0, ppu_bad = 0, ppu_first = nil,
            press_checked = 0, press_bad = 0, press_first = nil, pause_checked = 0, pause_bad = 0, pause_first = nil }
local function same_sprite(a, b) return a.y == b.y and a.tile == b.tile and a.attr == b.attr and a.x == b.x end
local function sprite_text(s) return string.format("Y %d tile %d attr %d X %d", s.y, s.tile, s.attr, s.x) end
local prev = nil
local started = false           -- the demo's first mode load has begun (before that the ROM is in its start-up code)
local tick_base = nil
local prev_ticks, prev_nmi, prev_lag = nil, nil, nil
local state_since, cur_state = 0, ""
local red = nil                     -- the colour of the HUD stripes (palette 3, colour 1), read from the first HUD frame
local function signed8(v) if v >= 128 then return v - 256 end return v end
local function pad_step(pad, vertical)       -- the 4.3 mapping: walk 2, run (B) 16, one direction of the axis, else 0
  local step = (pad & 0x40 ~= 0) and 16 or 2
  if vertical then pad = pad >> 2 end
  pad = pad & 3
  if pad == 2 then return -step elseif pad == 1 then return step end
  return 0
end
local function note(key, detail, bad_key)
  S[key .. "_bad"] = S[key .. "_bad"] + 1
  if S[key .. "_first"] == nil then S[key .. "_first"] = detail end
end
on_frame(function(f)
  local mode, loading = rd8("demo_mode"), rd8("demo_loading")
  if loading == 1 then started = true end
  if not started then prev_ticks, prev_nmi = rd16("audio_ticks"), N_NMI; return end
  local manual, paused = rd8("demo_manual"), rd8("demo_paused")
  local pad = rd8("demo_pad")
  local frames_var = rd16("demo_frames")
  local mframes = rd16("demo_mode_frames")
  local ticks = rd16("audio_ticks")
  local lagc = rd8("lag_count")
  local st = emu.getState()
  local render_on = st["ppu.mask.backgroundEnabled"]
  local state_key = mode .. ":" .. manual .. ":" .. paused .. ":" .. loading
  if state_key ~= cur_state then cur_state = state_key; state_since = f end
  local entering = (prev ~= nil and prev.loading == 0 and loading == 1)
  local in_switch = (loading == 1) or (prev ~= nil and prev.loading == 1)
  -- mode order
  if S.seq[#S.seq] ~= mode then
    S.seq[#S.seq + 1] = mode
    S.seq_frames[#S.seq] = f
  end
  if entering then SC.reset(); S.switches = S.switches + 1; S.switch_frames = 0 end
  if loading == 1 then S.switch_frames = S.switch_frames + 1 end
  if prev ~= nil and prev.loading == 1 and loading == 0 then S.switch_frames_max = math.max(S.switch_frames_max, S.switch_frames); S.switch_list[#S.switch_list + 1] = mode .. ":" .. S.switch_frames end
  -- one sound update per frame, across mode switches too: the update count keeps pace with the frame count (within one: the frame
  -- event and the NMI of a frame can swap order around a switch), so a switch that loses frames of sound is a failure
  if ticks >= 1 then
    if tick_base == nil then tick_base = ticks - f end
    local off = ticks - f - tick_base
    if off < -1 or off > 1 then
      note("tick_frame", string.format("frame %d: %d sound updates, the offset to the frame count is %d", f, ticks, off))
    end
    local noff = N_NMI - f
    S.nmi_base = S.nmi_base or noff
    if noff - S.nmi_base < -1 or noff - S.nmi_base > 1 then
      note("nmi_frame", string.format("frame %d: %d NMIs, the offset to the frame count is %d", f, N_NMI, noff - S.nmi_base))
    end
  end
  prev_ticks, prev_nmi = ticks, N_NMI
  -- lag frames are allowed only while a mode switch loads a Room (4.2 opt-out, taken by the runner for the whole run and restricted here)
  if prev_lag ~= nil and lagc ~= prev_lag and lagc ~= 255 then
    if in_switch then
      S.lag_in_switch = S.lag_in_switch + (lagc - prev_lag) % 256
    else
      note("lag", string.format("frame %d: lag count went from %d to %d outside a mode switch (mode %d)", f, prev_lag, lagc, mode))
    end
  end
  prev_lag = lagc
  -- the screen is blank, not half drawn, while a Room loads: rendering is off from the blank frame until the NMI that ends the load
  if loading == 1 and prev ~= nil and prev.loading == 1 then
    S.blank_frames = S.blank_frames + 1
    local n_all = screen_stats()
    if n_all ~= 1 then note("blank", string.format("frame %d: %d colours on the screen during a mode switch", f, n_all)) end
  end
  -- the controller byte the ROM read this frame is the recording's (no recording: nothing is pressed)
  local want_pad = REC and (REC[f] or 0) or 0
  if loading == 0 and pad ~= want_pad then
    note("pad", string.format("frame %d: ROM read 0x%02X, recording has 0x%02X", f, pad, want_pad))
  end
  if loading == 0 and prev ~= nil and prev.loading == 0 and prev.mode == mode then
    -- rendering is on in every frame outside a switch
    if not render_on then note("render", string.format("frame %d (mode %d): background rendering is off", f, mode)) end
    S.mode_checked[mode] = (S.mode_checked[mode] or 0) + 1
    -- movement follows the controller (manual) or the sweep (auto); a pause freezes it
    local pos, cam, dp, dc
    if mode == 1 then pos, cam = rd16("player_x"), rd16("cam_x")
    elseif mode == 2 then pos, cam = rd16("vplayer_y"), rd16("vcam_y")
    else pos, cam = 0, rd8("camera_x") end
    dp, dc = pos - prev.pos, cam - prev.cam
    if mode == 0 then dc = (cam - prev.cam) & 255 end
    if manual == 1 then
      S.manual_frames = S.manual_frames + 1
      local step = pad_step(pad, mode == 2)
      local ok
      if mode == 0 then ok = (dc == step & 255)
      else
        local m = prev.pos + step
        local lo, max = H_PLAYER_MIN, H_PLAYER_MAX
        if mode == 2 then lo, max = V_PLAYER_MIN, V_PLAYER_MAX end
        if m < lo then m = lo elseif m > max then m = max end
        ok = (pos == m)
      end
      if not ok then note("move", string.format("frame %d (mode %d, manual): pad 0x%02X moved the Player %d and the Camera %d", f, mode, pad, dp, dc)) end
      if step ~= 0 and mode ~= 0 then S.speeds[math.abs(step)] = true end
      if step ~= 0 and mode == 0 then S.speeds[math.abs(step)] = true end
    elseif paused == 1 then
      S.paused_frames = S.paused_frames + 1
      if dp ~= 0 or dc ~= 0 then note("move", string.format("frame %d (mode %d, paused): Player moved %d, Camera %d", f, mode, dp, dc)) end
    elseif prev.manual == 0 and prev.paused == 0 then
      local allowed
      if mode == 0 then allowed = (dc == 1 or dc == 0)
      elseif mode == 1 then allowed = (dp >= 0 and dp <= 2) or (dp >= -16 and dp < 0)
      else allowed = (dp >= 0 and dp <= 1) or (dp >= -16 and dp < 0) end
      if not allowed then note("move", string.format("frame %d (mode %d, auto): Player moved %d, Camera %d", f, mode, dp, dc)) end
    end
    if manual == 0 and paused == 0 and prev.manual == 1 then S.auto_after_manual = S.auto_after_manual + 1 end
    -- the HUD_Band shows the mode (three frames after a switch, when the text has been flushed)
    if mframes >= 3 and f - state_since >= 4 and f % 3 == 0 then
      S.hud_checked = S.hud_checked + 1
      local r0, r1, r2, r3 = hud_row(0), hud_row(1), hud_row(2), hud_row(3)
      local state = (manual == 1) and "MANUAL" or ((paused == 1) and "PAUSED" or "AUTO")
      local inner = r2:sub(2, 30)      -- tile columns 1 to 30: the HUD_Safe_Area (R45.24); the text line is tile row 2
      local want = string.format("%d %s %s", mode + 1, MODE_NAMES[mode], state)     -- the name is padded to 5 columns, so any spaces match
      local want_pattern = string.format("^%d%%s+%s%%s+%s%%s", mode + 1, MODE_NAMES[mode], state)
      local outside = nil              -- a glyph Tile outside the HUD_Safe_Area (tile row 2 or 3, columns 1 to 30), anywhere in HUD tile rows 0 to 3
      for r = 0, 3 do
        for c = 0, 31 do
          local tile = emu.read(0x2000 + r * 32 + c, PPUMEM)
          if ((tile >= TILE_DIGIT and tile < TILE_DIGIT + 10) or (tile >= TILE_LETTER and tile < TILE_LETTER + 26))
             and not (r >= 2 and c >= 1 and c <= 30) then outside = outside or string.format("tile %d at row %d column %d", tile, r, c) end
        end
      end
      S.safe_checked = (S.safe_checked or 0) + 1
      if outside then
        S.safe_bad = (S.safe_bad or 0) + 1
        S.safe_first = S.safe_first or string.format("frame %d (mode %d): %s", f, mode, outside)
      end
      if r2:sub(1, 1) ~= " " or r2:sub(32, 32) ~= " " then
        note("hud", string.format("frame %d: HUD text in tile column 0 or 31: '%s'", f, r2))
      elseif r0:find("[%w]") or r1:find("[%w]") or r3:find("[%w]") then
        note("hud", string.format("frame %d: text outside tile row 2: '%s' '%s' '%s'", f, r0, r1, r3))
      elseif inner:find("?", 1, true) then
        note("hud", string.format("frame %d: HUD row 2 has an unknown Tile: '%s'", f, r2))
      elseif r3 ~= string.rep("|", 32) then
        note("hud", string.format("frame %d: tile row 3 is not the stripe row: '%s'", f, r3))
      elseif not inner:find(want_pattern) then
        note("hud", string.format("frame %d: HUD row 2 is '%s', want '%s' (mode %d)", f, r2, want, mode))
      else
        local n = r2:match("FRM(%d%d%d%d%d)")
        local cyc = r2:match("CYC(%d%d)")
        if n == nil or cyc == nil then
          note("hud", string.format("frame %d: HUD row 2 is '%s' (no cycle or frame counter)", f, r2))
        else
          local shown = tonumber(n)
          local diff = (frames_var - shown) % 65536
          if not (diff >= 0 and diff <= 2 and shown == (frames_var - diff) % 100000) then
            note("hud", string.format("frame %d: HUD shows frame %d, the ROM counted %d", f, shown, frames_var))
          elseif tonumber(cyc) ~= rd8("demo_cycles") then
            note("hud", string.format("frame %d: HUD shows cycle %s, the ROM counted %d", f, cyc, rd8("demo_cycles")))
          end
        end
      end
    end
    -- the screen is not one flat colour (once per 100 frames: the scan is slow)
    if mframes >= 20 and f % 100 == 0 then
      local n_all, n_hud, n_play, sb = screen_stats()
      S.flat_checked = S.flat_checked + 1
      S.max_colours = math.max(S.max_colours, n_all)
      if n_all < 4 or n_hud < 2 or n_play < 2 then
        note("flat", string.format("frame %d (mode %d): %d colours on the screen (HUD_Band %d, Playfield %d)", f, mode, n_all, n_hud, n_play))
      end
    end
    -- vertical Room: no HUD stripe colour in the 8 lines after the wrap point (the HUD rows must not show in the Playfield)
    if mode == 2 then
      local d = rd8("spl_d")
      if d >= 1 and d <= 200 then
        local sb = emu.getScreenBuffer()
        red = sb[1]                     -- the HUD stripe colour of this frame: pixel (0, 0) is a stripe Tile of palette 3
        for y = 32 + d, math.min(239, 32 + d + 7) do
          for x = 0, SCREEN_W - 1 do
            if sb[y * SCREEN_W + x + 1] == red then
              note("wrap", string.format("frame %d: a HUD stripe pixel at line %d, x %d (wrap point at line %d), colour %X", f, y, x, 32 + d, red))
              break
            end
          end
        end
      end
    end
    S.pmin, S.pmax = math.min(S.pmin, pos), math.max(S.pmax, pos)
    if mode == 1 or mode == 2 then
      local r = S.room[mode]
      r.pmin, r.pmax = math.min(r.pmin, pos), math.max(r.pmax, pos)
      r.cmin, r.cmax = math.min(r.cmin, cam), math.max(r.cmax, cam)
      -- R10.23 on the picture: where the Camera is at the matching Room end, the marker is not in the outer 16 pixels (sides) or the bottom 16 lines
      -- of the Playfield. The Player's own limit is checked on every frame, wherever the Camera is.
      local bad
      if mode == 1 then
        if pos < H_PLAYER_MIN or pos + MARKER_SIZE > ROOM_W_PIXELS - METATILE then bad = string.format("Player X %d", pos) end
        if cam == 0 and pos - cam < METATILE then bad = "marker left edge at screen X " .. (pos - cam) end
        if cam == H_CAMERA_MAX and pos - cam + MARKER_SIZE > SCREEN_W - METATILE then bad = "marker right edge at screen X " .. (pos - cam + MARKER_SIZE) end
      else
        if pos > V_PLAYER_MAX then bad = string.format("Player Y %d", pos) end
        if cam == V_CAMERA_MAX and pos - cam + MARKER_SIZE > PLAYFIELD_LINES - METATILE then bad = "marker bottom edge at Playfield line " .. (pos - cam + MARKER_SIZE) end
      end
      S.margin_checked = S.margin_checked + 1
      if bad then
        S.margin_bad = S.margin_bad + 1
        S.margin_first = S.margin_first or string.format("frame %d (mode %d): %s", f, mode, bad)
      end
    end
    S.cmin, S.cmax = math.min(S.cmin, cam), math.max(S.cmax, cam)
  end
  if loading == 0 and prev ~= nil and prev.loading == 1 then
    -- the first frame after a switch: rendering is back
    if not render_on then note("render", string.format("frame %d (mode %d): background rendering is off after the switch", f, mode)) end
  end
  if rd8("audio_music_req") ~= 0 then S.noise_music_req = S.noise_music_req + 1 end
  local pos, cam
  if mode == 1 then pos, cam = rd16("player_x"), rd16("cam_x")
  elseif mode == 2 then pos, cam = rd16("vplayer_y"), rd16("vcam_y")
  else pos, cam = 0, rd8("camera_x") end
  -- the marker: the OAM_Shadow_Buffer entry of Sprite 0 at the end of this frame, and no other Sprite
  local m0 = buf_sprite(0)
  for i = 1, 63 do
    if rd8(sym("oam_buf") + 4 * i) ~= 0xFF then
      M.other_bad = M.other_bad + 1
      M.other_first = M.other_first or string.format("frame %d: Sprite %d is not hidden", f, i)
      break
    end
  end
  if m0.y ~= 0xFF and m0.y < HUD_LINES - 1 then
    M.hud_bad = M.hud_bad + 1
    M.hud_first = M.hud_first or string.format("frame %d (mode %d): the marker is on line %d, inside the HUD_Band", f, mode, m0.y + 1)
  end
  -- A Room's marker is put in the buffer for the first picture, before the last frame of the load; the frames before that must show none.
  if M.shown_at ~= nil and loading == 1 then
    M.hide_bad = M.hide_bad + 1
    M.hide_first = M.hide_first or string.format("frame %d: the marker is shown during a mode switch: %s", M.shown_at, M.shown_text)
  end
  M.shown_at = nil
  if loading == 1 then
    if m0.y ~= 0xFF then M.shown_at, M.shown_text = f, sprite_text(m0)
    else M.switch_hidden = M.switch_hidden + 1 end
  else
    local want = marker_want(mode)
    if want == nil then
      if m0.y ~= 0xFF then
        M.hide_bad = M.hide_bad + 1
        M.hide_first = M.hide_first or string.format("frame %d: the marker is shown in the split test: %s", f, sprite_text(m0))
      else M.split_hidden = M.split_hidden + 1 end
    else
      if mode == 1 then M.h = M.h + 1 else M.v = M.v + 1 end
      if m0.x ~= want.x or m0.y ~= want.y or m0.tile ~= 4 or m0.attr ~= 0 then
        M.bad = M.bad + 1
        M.first = M.first or string.format("frame %d (mode %d): marker is %s, the Player's screen position asks for X %d Y %d", f, mode, sprite_text(m0), want.x, want.y)
      end
      if prev ~= nil and prev.loading == 0 and prev.mode == mode and prev.m0 ~= nil then
        -- PPU OAM after the DMA: what the PPU holds at the end of this frame is the buffer of the end of the last one
        M.ppu_checked = M.ppu_checked + 1
        local p0 = ppu_sprite(0)
        if not same_sprite(p0, prev.m0) then
          M.ppu_bad = M.ppu_bad + 1
          M.ppu_first = M.ppu_first or string.format("frame %d: PPU OAM has %s, the buffer of the last frame had %s", f, sprite_text(p0), sprite_text(prev.m0))
        end
        -- a pause freezes the marker; the first frame of a direction press from a pause moves it at once
        if manual == 0 and paused == 1 then
          M.pause_checked = M.pause_checked + 1
          if not same_sprite(m0, prev.m0) then
            M.pause_bad = M.pause_bad + 1
            M.pause_first = M.pause_first or string.format("frame %d: the marker moved while paused", f)
          end
        end
        if manual == 1 and prev.manual == 0 and prev.paused == 1 and (pad & 0x0F) ~= 0 and (prev.pad & 0x0F) == 0 then
          M.press_checked = M.press_checked + 1
          if same_sprite(m0, prev.m0) then
            M.press_bad = M.press_bad + 1
            M.press_first = M.press_first or string.format("frame %d (mode %d): pad 0x%02X pressed and the marker stayed at %s", f, mode, pad, sprite_text(m0))
          end
        end
      end
    end
  end
  prev = { loading = loading, mode = mode, manual = manual, paused = paused, pos = pos, cam = cam, m0 = m0, pad = pad }
  if f == FRAMES then
    -- ---- the end of the run: turn the counters into checks ----
    local seq = table.concat(S.seq, ",")
    SC.report(expect_true)
    local checked = 0
    for _, n in pairs(S.mode_checked) do checked = checked + n end
    -- 1. boot, modes in order, the shared scroll check in each
    expect_true("the ROM reaches every mode in order", seq == DEMO_WANT_MODES, string.format("mode order: reached %s, want %s", seq, DEMO_WANT_MODES))
    for m = 0, NMODES - 1 do
      if DEMO_WANT_MODES:find(tostring(m), 1, true) then
        expect_true("mode " .. m .. " ran with rendering on", (S.mode_checked[m] or 0) >= 30,
                    string.format("mode %d: %d frames checked", m, S.mode_checked[m] or 0))
      end
    end
    expect_true("the shared PPU scroll check passes in every mode", SC.nerr == 0 and SC.stats.frames >= checked * 0.8,
                string.format("%d failures, %d frames checked of %d", SC.nerr, SC.stats.frames, checked))
    expect_true("rendering is on outside a mode switch", S.render_bad == 0, (S.render_first or "") .. " (" .. S.render_bad .. " frames)")
    expect_true("the screen is blank, not half drawn, during a mode switch", S.blank_bad == 0, (S.blank_first or "") .. " (" .. S.blank_bad .. " frames)")
    expect_true("the screen is not one flat colour", S.flat_bad == 0 and S.flat_checked > 0,
                (S.flat_first or "no frame was checked") .. " (" .. S.flat_bad .. " frames)")
    expect_true("tile row 2 of the HUD_Band shows the mode, its state and the counters; tile row 3 is the stripe row", S.hud_bad == 0 and S.hud_checked >= 10,
                (S.hud_first or ("only " .. S.hud_checked .. " frames checked")) .. " (" .. S.hud_bad .. " frames)")
    expect_true("no text Tile outside the HUD_Safe_Area in any mode (R45.24)", (S.safe_bad or 0) == 0 and (S.safe_checked or 0) >= 10,
                (S.safe_first or ("only " .. tostring(S.safe_checked or 0) .. " frames checked")) .. " (" .. tostring(S.safe_bad or 0) .. " frames)")
    expect_true("the HUD glyph Tiles are in the pattern table", glyph_ok == true, glyph_ok == nil and "never checked" or ("an empty glyph Tile: " .. tostring(glyph_bad_tile)))
    expect_true("no HUD stripe in the Playfield after the wrap point", S.wrap_bad == 0, (S.wrap_first or "") .. " (" .. S.wrap_bad .. " lines)")
    -- 2. no lag outside a switch, logic fits one frame
    expect_true("no lag frame outside a mode switch", S.lag_bad == 0, (S.lag_first or "") .. " (" .. S.lag_bad .. " frames)")
    expect_true("logic of every frame outside a switch fits one NMI interval", logic_over == 0, (logic_over_first or "") .. " (" .. logic_over .. " frames)")
    expect_true("a mode switch takes at most " .. DEMO_SWITCH_MAX .. " frames", S.switch_frames_max <= DEMO_SWITCH_MAX,
                "longest switch " .. S.switch_frames_max .. " frames")
    expect_true("the PPU work of every NMI ends inside vblank (2273 cycles)", nmi_over == 0, (nmi_over_first or "") .. " (" .. nmi_over .. " NMIs)")
    -- 3. audio: one sound update per NMI and per frame, the APU written every frame, no restart of the music
    expect_true("one sound update per NMI", tick_bad == 0, (tick_first or "") .. " (" .. tick_bad .. " updates)")
    expect_true("the sound-update count advances by exactly one per frame, across mode switches", S.tick_frame_bad == 0,
                (S.tick_frame_first or "") .. " (" .. S.tick_frame_bad .. " frames)")
    expect_true("one NMI per frame", S.nmi_frame_bad == 0, (S.nmi_frame_first or "") .. " (" .. S.nmi_frame_bad .. " frames)")
    local no_write, n_ticks = 0, 0
    local first_nowrite = nil
    for k, w in pairs(writes) do
      n_ticks = n_ticks + 1
      if w == 0 then no_write = no_write + 1; first_nowrite = first_nowrite or k end
    end
    expect_true("the APU is written on every frame", n_ticks >= FRAMES - 10 and no_write == 0,
                string.format("%d sound updates in %d frames, %d without an APU write (first: update %s)", n_ticks, FRAMES, no_write, tostring(first_nowrite)))
    expect_true("the ROM never restarts the music", S.noise_music_req == 0, S.noise_music_req .. " frames with a music request")
    -- music pulse 1, triangle and noise repeat every 240 frames: a skipped, doubled or restarted tick would break it
    local sfx_ticks = {}
    for k = 0, #snaps do
      local s = snaps[k]
      if s and apu_channel(s, 1):sub(1, 2) == "BF" and not (snaps[k - 1] and apu_channel(snaps[k - 1], 1):sub(1, 2) == "BF") then
        sfx_ticks[#sfx_ticks + 1] = k
      end
    end
    local function near_sfx(k)
      for _, s in ipairs(sfx_ticks) do if k >= s - 1 and k <= s + 40 then return true end end
      return false
    end
    -- The engine lets an effect's idle (volume 0) buffer replace the registers of a music channel that is silent at that moment: no change
    -- in sound (the 3.1 test does the same). The triangle has no volume field and is compared exactly.
    local function same_sound(a, b, ch)
      if a == b then return true end
      return ch ~= 2 and (tonumber(a:sub(1, 2), 16) & 0x0F) == 0 and (tonumber(b:sub(1, 2), 16) & 0x0F) == 0
    end
    local steady_bad, steady_first, steady_n = 0, nil, 0
    for k = DEMO_STEADY_FROM, #snaps do
      local a, b = snaps[k], snaps[k - 240]
      if a and b then
        steady_n = steady_n + 1
        for _, ch in ipairs({ 0, 2, 3 }) do
          if not same_sound(apu_channel(a, ch), apu_channel(b, ch), ch) then
            steady_bad = steady_bad + 1
            steady_first = steady_first or string.format("update %d differs from update %d on channel %d: %s vs %s", k, k - 240, ch, apu_channel(a, ch), apu_channel(b, ch))
            break
          end
        end
        if not near_sfx(k) and not near_sfx(k - 240) and apu_channel(a, 1) ~= apu_channel(b, 1) then
          steady_bad = steady_bad + 1
          steady_first = steady_first or string.format("update %d differs from update %d on pulse 2 outside a sound effect", k, k - 240)
        end
      end
    end
    expect_true("the music repeats every 240 updates (steady tempo, no stutter, no restart)", steady_bad == 0 and steady_n > 100,
                (steady_first or ("only " .. steady_n .. " updates compared")) .. " (" .. steady_bad .. ")")
    expect_true("a sound effect plays on pulse 2 for each switch and each manual A or B press",
                #sfx_ticks == DEMO_WANT_SFX, string.format("%d sound effects started, want %d (ticks %s)", #sfx_ticks, DEMO_WANT_SFX, table.concat(sfx_ticks, ",")))
    -- 4. the sweeps (only in the full run)
    if DEMO_SWEEP then
      local rh, rv = S.room[1], S.room[2]
      expect_true("the horizontal Room is swept end to end: the Player reaches both of its limits and the Camera both Room ends",
                  rh.pmax == H_PLAYER_MAX and rh.pmin == H_PLAYER_MIN and rh.cmin == 0 and rh.cmax == H_CAMERA_MAX,
                  string.format("Player %d to %d (limits %d to %d), Camera %d to %d (Room ends 0 and %d)", rh.pmin, rh.pmax, H_PLAYER_MIN, H_PLAYER_MAX, rh.cmin, rh.cmax, H_CAMERA_MAX))
      expect_true("the vertical Room is swept end to end: the Player reaches both of its limits and the Camera both Room ends",
                  rv.pmax == V_PLAYER_MAX and rv.pmin == V_PLAYER_MIN and rv.cmin == 0 and rv.cmax == V_CAMERA_MAX,
                  string.format("Player %d to %d (limits %d to %d), Camera %d to %d (Room ends 0 and %d)", rv.pmin, rv.pmax, V_PLAYER_MIN, V_PLAYER_MAX, rv.cmin, rv.cmax, V_CAMERA_MAX))
      local missing = {}
      for d = 1, 207 do if not dseen[d] then missing[#missing + 1] = d end end
      expect_true("the vertical Room passes every distance to the wrap point, 1 to 207", #missing == 0,
                  #missing .. " distances never seen, first: " .. table.concat(missing, ",", 1, math.min(#missing, 8)))
    end
    -- 5. the player marker
    local want_h, want_v = DEMO_WANT_MODES:find("1", 1, true) ~= nil, DEMO_WANT_MODES:find("2", 1, true) ~= nil
    expect_true("the marker is at the Player's screen position on every frame of both Rooms",
                M.bad == 0 and (not want_h or M.h >= 30) and (not want_v or M.v >= 30),
                (M.first or string.format("only %d horizontal and %d vertical frames checked", M.h, M.v)) .. " (" .. M.bad .. " frames)")
    expect_true("the marker is hidden in the split test and during a mode switch", M.hide_bad == 0 and M.split_hidden > 0 and M.switch_hidden > 0,
                (M.hide_first or string.format("%d split test frames and %d switch frames checked", M.split_hidden, M.switch_hidden)) .. " (" .. M.hide_bad .. " frames)")
    expect_true("the Player keeps out of the outer margin of both Rooms (R10.23): 16 pixels at the sides, 16 lines at the bottom",
                S.margin_bad == 0 and S.margin_checked >= 30,
                (S.margin_first or string.format("only %d frames checked", S.margin_checked)) .. " (" .. S.margin_bad .. " frames)")
    expect_true("the marker never lies in the HUD_Band", M.hud_bad == 0, (M.hud_first or "") .. " (" .. M.hud_bad .. " frames)")
    expect_true("only the marker uses a Sprite", M.other_bad == 0, (M.other_first or "") .. " (" .. M.other_bad .. " frames)")
    expect_true("the PPU's OAM holds the marker of the buffer after the DMA", M.ppu_bad == 0 and M.ppu_checked > 0,
                (M.ppu_first or "no frame was checked") .. " (" .. M.ppu_bad .. " of " .. M.ppu_checked .. " frames)")
    if DEMO_PRESS then
      expect_true("a direction press moves the marker on the first frame, a pause holds it still",
                  M.press_bad == 0 and M.press_checked >= 2 and M.pause_bad == 0 and M.pause_checked >= 10,
                  (M.press_first or M.pause_first or string.format("%d presses and %d paused frames checked", M.press_checked, M.pause_checked)) .. " (" .. M.press_bad + M.pause_bad .. ")")
    end
    info("demo_marker_frames", M.h .. "," .. M.v)
    info("demo_marker_hidden_frames", M.split_hidden .. "," .. M.switch_hidden)
    info("demo_marker_ppu_checked", M.ppu_checked)
    info("demo_marker_presses", M.press_checked .. "," .. M.pause_checked)
    info("demo_modes", seq)
    info("demo_mode_first_frames", table.concat(S.seq_frames, ","))
    info("demo_switches", S.switches)
    info("demo_switch_frames_max", S.switch_frames_max)
    info("demo_switch_frames", table.concat(S.switch_list, ","))
    info("demo_lag_in_switch", S.lag_in_switch)
    info("demo_nmi_ppu_cycles_max", nmi_max)
    info("demo_logic_cycles_max", logic_max)
    info("demo_logic_cycles_max_frame", logic_max_frame)
    info("demo_sfx_ticks", table.concat(sfx_ticks, ","))
    info("demo_scroll_frames", SC.stats.frames)
    info("demo_max_colours", S.max_colours)
    info("demo_room_ranges", string.format("%d-%d/%d-%d,%d-%d/%d-%d", S.room[1].pmin, S.room[1].pmax, S.room[1].cmin, S.room[1].cmax,
                                           S.room[2].pmin, S.room[2].pmax, S.room[2].cmin, S.room[2].cmax))
    info("demo_player_range", S.pmin .. "-" .. S.pmax)
    info("demo_camera_range", S.cmin .. "-" .. S.cmax)
    info("demo_manual_frames", S.manual_frames)
    info("demo_paused_frames", S.paused_frames)
    info("demo_auto_after_manual", S.auto_after_manual)
    local sp = {}
    for v in pairs(S.speeds) do sp[#sp + 1] = v end
    table.sort(sp)
    info("demo_manual_speeds", table.concat(sp, ","))
    info("demo_distances_seen", d_count)
    info("demo_ppu_deferred", rd8("ppu_deferred"))
    info("demo_audio_ticks", ticks)
    expect_true("a demo ran at all", true)
    expect_true("movement follows the controller, the sweep and the pause", S.move_bad == 0, (S.move_first or "") .. " (" .. S.move_bad .. " frames)")
    expect_true("the ROM read the recorded controller state on every frame", S.pad_bad == 0, (S.pad_first or "") .. " (" .. S.pad_bad .. " frames)")
    finish()
    return true
  end
end)
