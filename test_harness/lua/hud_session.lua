-- Task 13.1 part G: replays test_harness/recordings/hud.txt (fed by run_rom's `recording`) on the --hud ROM and writes, for every frame, the state that the HUD shows and the nametable of the HUD_Band.
-- Used by test_hud_session.py. Prepended before this script: lib.lua (by the runner), the globals RUN_FRAMES, AREA_R0, AREA_R1, then scroll_check.lua. It reads the ROM's state by symbol and writes nothing to it.
-- HARNESS INFO keys: session_fields and sf<frame> (the format of harness/statehash.py: the per-frame state, all numbers), ht<frame> (the 128 Tiles of tile rows 0 to 3 of the nametable at $2000 as 256 hex
-- digits, written only when they differ from the frame before), cyc_max and the frame cycles in sf (the main loop and the NMI), sc_frames (frames the scroll check ran on).
local FIELDS = { "pad", "room", "area", "state", "x", "y", "cam", "camx", "camy", "tf", "fdphase", "health", "maxhp", "sel", "ttype", "tval", "ammo0", "ammo1", "ammo2", "ammo3", "ammo4", "ammo5", "mask0", "mask1",
                 "mon", "msid", "mst", "mtm", "dirty", "fl", "act", "ring", "units", "nmibytes", "pal1", "pal2", "pal3", "lag", "cycles", "nmicycles" }
local function s16(a) local v = rd16(a) if v >= 32768 then v = v - 65536 end return v end
local function pos(name) return s16(sym(name) + 1) end
local SC = scroll_check{ irq_line = 30, last_hud_line = 31, hud_r0 = 0, area_r0 = rom_area_r0, area_r1 = rom_area_r1 }
-- The Camera is read at the end of every NMI. The Area_Intro (fd_phase 2) shows the HUD bank in the Playfield on purpose, so the Playfield part of the check is off then (SC.reset); the HUD part
-- (scroll (0, 0), the HUD bank in R0 at the NMI) is checked on every frame from the 30th (R45.14).
on_exec("split_nmi_done", function()
  if frame_number() < 30 then SC.reset(); return end
  if rd8('fd_phase') == 2 then SC.reset(); return end
  SC.expect{ x = rd8("camera_x"), y = rd8("camera_y"), nt = rd8("camera_nt"), second = rd8("spl_d") }
end)
-- cycles of the frame (frame_begin to frame_end, as tour_session.lua) and of the NMI before it
local nmi_t, nmi_d, cb, d_loop = 0, 0, 0, 0
on_exec('nmi', function() nmi_t = cycles() end)
on_exec('nmi_end', function() nmi_d = cycles() - nmi_t end)
on_exec('frame_begin', function() cb = cycles() end)
on_exec('frame_end', function() if cb ~= 0 then d_loop = cycles() - cb; cb = 0 end end)
local function tiles_hex()
  local t = {}
  for i = 0, 127 do t[#t + 1] = string.format('%02x', ppu_read(0x2000 + i)) end
  return table.concat(t)
end
local function fields()
  local f = { rd8('playtest_pad'), rd8('rl_index'), rd8('rl_area'), rd8('ph_state'), pos('ph_x'), pos('ph_y'), rd16('rl_cam'), rd8('camera_x'), rd8('camera_y'), rd8('tf_mode'), rd8('fd_phase'),
              rd8('ph_health'), rd8('ph_max_health'), rd8('wpn_sel'), rd8('wpn_tmp_type'), rd16('wpn_tmp_val') }
  for i = 0, 5 do f[#f + 1] = rd8(sym('wpn_ammo') + i) end
  f[#f + 1] = rd8('ability_mask'); f[#f + 1] = rd8(sym('ability_mask') + 1)
  for _, k in ipairs({ 'hud_mon', 'hud_msid', 'hud_mst' }) do f[#f + 1] = rd8(k) end
  f[#f + 1] = rd16('hud_mtm'); f[#f + 1] = rd8('hud_dirty'); f[#f + 1] = rd8('hud_fl'); f[#f + 1] = rd8('hud_act')
  f[#f + 1] = (rd8('ppu_tail') - rd8('ppu_head')) & 0x7F
  f[#f + 1] = rd8('hud_units'); f[#f + 1] = rd8('ppu_last_bytes')
  f[#f + 1] = ppu_read(0x3F0D); f[#f + 1] = ppu_read(0x3F0E); f[#f + 1] = ppu_read(0x3F0F)
  f[#f + 1] = rd8('lag_count'); f[#f + 1] = d_loop; f[#f + 1] = nmi_d
  return f
end
info('session_fields', table.concat(FIELDS, ','))
local last_tiles = nil
on_frame(function(f)
  info('sf' .. f, table.concat(fields(), ','))
  local t = tiles_hex()
  if t ~= last_tiles then info('ht' .. f, t); last_tiles = t end
  if f == RUN_FRAMES then
    SC.report(expect_true)
    info('sc_frames', SC.stats.frames)
    finish()
    return true
  end
end)
