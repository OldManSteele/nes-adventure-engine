-- Task 14.2 part B2: an Ability_Gate in the game ROM (test_dust_gate_game.py). The project starts in `desert` next to its Dynamite gate (Room column 30, rows 9 and 10). The route: title, START, 90 gameplay
-- frames to settle, a copy of the two nametables ($2000 to $27FF; $2800 to $2FFF mirror them) (the gate is drawn locked), then, when GRANT is 1, the Dynamite bit of ability_mask is written (item.c gate_update opens the gate on the next frame and
-- stream.s gate_redraw queues its cells), 30 frames later a second copy. Records (info): changed (bytes of the nametables that differ), in_gate (of those, bytes inside the gate's 2 x 2 Tile cells),
-- lag_after (frames with lag_flag set from the write to 30 frames later), tr_gates before and after, ov_state (entry 0 byte 6) before and after.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function nt() local t = {} for a = 0x2000, 0x27FF do t[a] = ppu_read(a) end return t end
local st, t, a, tg0, os0, lag = 'title', 0, nil, 0, 0, 0
on_frame(function(f)
  t = t + 1
  if f > 3000 then expect_true('route finished in time', false, st); finish(); return true end
  if st == 'title' then
    if rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90 then pad_now = 0x10; st = 'starting'; t = 0 end
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 and t > 5 then st = 'settle'; t = 0 end
  elseif st == 'settle' then
    if t == 90 then
      a = nt(); tg0 = rd8('tr_gates'); os0 = rd8(sym('ov_list') + 6)
      if GRANT == 1 then wr8('ability_mask', 0x08) end
      st = 'after'; t = 0
    end
  elseif st == 'after' then
    if rd8('lag_flag') ~= 0 then lag = lag + 1 end
    if t == 30 then
      local b = nt()
      local orig = rd8('rl_orig')
      local k = (30 + orig) & 31
      local base = (k & 16) ~= 0 and 0x400 or 0
      local lo = 0x2000 + base + 0x80 + 64 * 9 + 2 * (k & 15)
      local changed, ingate = 0, 0
      for ad = 0x2000, 0x27FF do
        if a[ad] ~= b[ad] then
          changed = changed + 1
          for row = 0, 3 do if ad >= lo + 32 * row and ad <= lo + 32 * row + 1 then ingate = ingate + 1 end end
        end
      end
      info('lag_after', lag); info('changed', changed); info('in_gate', ingate)
      info('tr_gates', tg0 .. ':' .. rd8('tr_gates')); info('ov_state', os0 .. ':' .. rd8(sym('ov_list') + 6))
      finish(); return true
    end
  end
end)
