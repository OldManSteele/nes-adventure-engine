-- Task 15 part A, a MEASUREMENT tool (not a check): forced worst cases in the slice game ROM, after measure_slice_probe.lua (prepended, with ROUTINES) and the prelude of measure_slice_forced.py (TMP_ROW).
-- The route is the title, START, then the Player stands in the start Room while the scenarios below run, 50 frames each (a few more for the seconds meter). Per scenario the keys `w_NAME` hold
-- "hud_update worst call, pad_read_stable worst call, worst main-loop frame (NMIs included)". Scenarios: HUD (Health inside a segment, whole Health bar, seconds meter, the search path of the seconds, weapon change,
-- weapon change with Health change in one frame) and the controller (one corrupted read, every pair of reads different = PAD_READS_MAX reads).
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local reads, flip_mode = 0, 0       -- flip_mode 0 none; reads are single $4016 reads (8 per controller read): 1 = bit 0 of the first $4016 read of the second controller read flipped (the 609 case of task 8.4), 3 = the same in the first controller read, 2 = the first bit of every odd controller read (no two consecutive controller reads equal: PAD_READS_MAX = 8 reads)
emu.addMemoryCallback(function() reads = 0 end, emu.callbackType.exec, sym('pad_read_stable'))
emu.addMemoryCallback(function(addr, value)
  reads = reads + 1
  if (flip_mode == 1 and reads == 9) or (flip_mode == 3 and reads == 1) or (flip_mode == 2 and (reads - 1) % 16 == 0) then return value ~ 1 end
end, emu.callbackType.read, 0x4016)
local SCEN = {
  { 'idle',              function() end },
  { 'health_in_segment', function() wr8('ph_health', 18) end },
  { 'health_whole_bar_up', function() wr8('player_health_max', 30); wr8('ph_health', 30) end },
  { 'health_whole_bar_down', function() wr8('player_health_max', 20); wr8('ph_health', 20) end },
  { 'meter_uses_on',     function() wr8('wpn_tmp_type', TMP_ROW); wr16(sym('wpn_tmp_val'), 20) end },
  { 'meter_seconds_on',  function() wr16(sym('wpn_tmp_val'), 600) end },
  { 'meter_seconds_run', function() end, 130 },
  { 'meter_seconds_jump', function() wr16(sym('wpn_tmp_val'), 3000) end },
  { 'meter_seconds_jump2', function() wr16(sym('wpn_tmp_val'), 130) end },
  { 'weapon_change_sel', function() wr8('wpn_sel', 1) end },
  { 'weapon_change_back', function() wr8('wpn_sel', 0) end },
  { 'weapon_and_health', function() wr8('wpn_sel', 1); wr8('player_health_max', 40); wr8('ph_health', 40) end },
  { 'restore',           function() wr8('wpn_sel', 0); wr8('player_health_max', 20); wr8('ph_health', 20); wr8('wpn_tmp_type', 255) end },
  { 'dynamite_throws',   function() wr8(sym('ability_mask'), rd8('ability_mask') | 0x18); wr8(sym('wpn_ammo'), 9); wr8('wpn_sel', 1) end, 240, function(k) pad_now = ((k % 70) < 3) and 0x40 or 0; wr8('ph_health', 20) end },
  { 'dynamite_off',      function() pad_now = 0; wr8('wpn_sel', 0) end },
  { 'pad_clean',         function() flip_mode = 0 end },
  { 'pad_one_corrupt',   function() flip_mode = 1 end },
  { 'pad_one_corrupt_first', function() flip_mode = 3 end },
  { 'pad_max_reads',     function() flip_mode = 2 end },
  { 'pad_clean2',        function() flip_mode = 0 end },
}
local st, t, si, wt = 'title', 0, 0, 0
local w_frame = 0
local function win_start(i)
  pcost['hud_update'].max = 0; pcost['pad_read_stable'].max = 0; pcost['combat_frame'].max = 0; w_frame = 0; wt = 0
  SCEN[i][2]()
end
emu.addMemoryCallback(function()
  if st ~= 'run' then return end
  local tot = cycles() - p_nmi_rel
  if tot > w_frame and tot < 60000 then w_frame = tot end
end, emu.callbackType.exec, sym('frame_end'))
on_frame(function(f)
  t = t + 1
  if f > 4000 then expect_true('route finished in time', false, st); PROBE_DUMP(); finish(); return true end
  local ph = rd8('fl_phase')
  if st == 'title' then
    if rd8('fl_mode') == 3 and ph == 2 and t > 90 then pad_now = 0x10; st = 'starting'; t = 0 end
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if ph == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 and t > 40 then st = 'run'; t = 0; si = 1; win_start(1) end
    if t > 1500 then info('stuck', 'phase ' .. ph); PROBE_DUMP(); finish(); return true end
  elseif st == 'run' then
    wt = wt + 1
    if SCEN[si][4] then SCEN[si][4](wt) end
    local len = SCEN[si][3] or 50
    if wt >= len then
      info('w_' .. SCEN[si][1], pcost['hud_update'].max .. ',' .. pcost['pad_read_stable'].max .. ',' .. w_frame .. ',' .. pcost['combat_frame'].max)
      si = si + 1
      if si > #SCEN then PROBE_DUMP(); finish(); return true end
      win_start(si)
    end
  end
end)
