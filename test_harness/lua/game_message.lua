-- Task 14.1 part C: the Message_Screen in the game ROM (`nesbuild build <copy of games/template with an Ability, its text and an Item> --game`, test_game_rom.py). The copy starts in a Room (starting_state.yaml) with a placed Item
-- `boots_item` that grants the Ability Boots (its message is a 3 line text). The route: the title, START, wait until the Player stands (PH_ST_GROUNDED) for SETTLE frames, then RIGHT until the Item is picked up and
-- the Player is frozen (the message of item.c ability_message). RIGHT is released on the first frozen frame. Prepended by the test: FROZEN, DURING_AT, LATE_AT, AFTER_WAIT, SETTLE.
-- Records (info): cam_<when> = "stream_cam_y,stream_cam_nt,rl_ring,rl_cam,rl_orig,rl_h,rl_type,rl_area,area_r0" and nt_<when> = the 4,096 bytes of nametable $2000 to $2FFF (hex) for when = before (the frame before the first frozen frame),
-- during (frozen frame DURING_AT), late (frozen frame LATE_AT) and after (AFTER_WAIT frames after the last frozen frame); s = per frame from the first frozen frame on "ph_state:ph_x(3 bytes):ph_y(3 bytes):lag_flag";
-- oam_during = the Y bytes of the 64 OAM entries on frozen frame DURING_AT.
local RIGHT, START = 0x01, 0x10
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function nametables()
  local t = {}
  for i = 0, 4095 do t[#t + 1] = string.format('%02x', ppu_read(0x2000 + i)) end
  return table.concat(t)
end
local function cam() return table.concat({ rd8('stream_cam_y'), rd8('stream_cam_nt'), rd16('rl_ring'), rd16('rl_cam'), rd8('rl_orig'), rd8('rl_h'), rd8('rl_type'), rd8('rl_area'), rd8('area_r0') }, ',') end
local function bytes(name, n) local t = {}; for i = 0, n - 1 do t[#t + 1] = rd8(sym(name) + i) end; return table.concat(t, ',') end
local function oam_y() local t = {}; for i = 0, 63 do t[#t + 1] = emu.read(0x200 + 4 * i, emu.memType.nesMemory) end; return table.concat(t, ',') end
local st, t = 'title', 0
local grounded, series, prev, prev_cam, fz, since = 0, {}, nil, nil, 0, 0
on_frame(function(f)
  t = t + 1
  if f > 3000 then expect_true('route finished in time', false, st); info('s', table.concat(series, ';')); finish(); return true end
  local frozen = rd8('ph_state') == FROZEN
  if st == 'title' then
    if rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 60 then pad_now = START; st = 'starting'; t = 0 end
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if rd8('fl_phase') == 0 and rd8('fd_phase') == 0 and rd8('tf_mode') == 0 and t > 5 then st = 'settle'; t = 0 end
  elseif st == 'settle' then
    grounded = (rd8('ph_state') == 0) and grounded + 1 or 0
    if grounded >= SETTLE then pad_now = RIGHT; st = 'walk'; t = 0 end
    prev, prev_cam = nametables(), cam()
  elseif st == 'walk' then
    if frozen then
      pad_now = 0; st = 'frozen'; fz = 0
      info('nt_before', prev); info('cam_before', prev_cam)
    else
      prev, prev_cam = nametables(), cam()
      if t > 600 then expect_true('the Item was picked up', false, 'x=' .. rd16(sym('ph_x') + 1)); info('s', ''); finish(); return true end
    end
  end
  if st == 'frozen' then
    if frozen then
      fz = fz + 1
      series[#series + 1] = table.concat({ rd8('ph_state'), bytes('ph_x', 3), bytes('ph_y', 3), rd8('lag_flag') }, ':')
      if fz == DURING_AT then info('nt_during', nametables()); info('cam_during', cam()); info('oam_during', oam_y()) end
      if fz == LATE_AT then info('nt_late', nametables()); info('cam_late', cam()) end
    else
      since = since + 1
      series[#series + 1] = table.concat({ rd8('ph_state'), bytes('ph_x', 3), bytes('ph_y', 3), rd8('lag_flag') }, ':')
      if since == AFTER_WAIT then info('nt_after', nametables()); info('cam_after', cam()); info('s', table.concat(series, ';')); finish(); return true end
    end
  end
end)
