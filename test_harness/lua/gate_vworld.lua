-- Task 15 part B1: the picture of an Ability_Gate in a Vertical_Scrolling Room of the game ROM (test_gate_vworld.py; games/gate_vworld, Room `climb`, gate v_gate at Room columns 12 and 13, rows 26 and 27).
-- Route: the title, START, SETTLE standing frames, then (when GRANT is 1) the Canteen bit of the ability_mask is written before the gate is on screen (the row builders draw it open; GRANT 2: written while the Player climbs
-- past GRANT_Y, so gate_update draws the gate open through the PPU queue with the gate on screen), then the Player is moved
-- up to the top of the Room and back down to the floor (ph_x 100, ph_y written every frame). The nametables ($2000 to $2FFF) are copied every SNAP_EVERY frames of the climb and at the key points.
-- Records (info): s<i> = "name,rl_orig,ph_y,ability_mask byte 1,lag_flag count so far,rl_cam,<4096 bytes of nametable in hex>" in order; n = the number of snapshots; lag = frames with lag_flag set from the first snapshot on.
local START = 0x10
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function px() return rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) end
local function py() return rd8(sym('ph_y') + 1) + 256 * rd8(sym('ph_y') + 2) end
local function nametables()
  local t = {}
  for i = 0, 4095 do t[#t + 1] = string.format('%02x', ppu_read(0x2000 + i)) end
  return table.concat(t)
end
local ns, lag, st, t, grounded, since, cy = 0, 0, 'title', 0, 0, 0, 0
local function setpos(y) wr8(sym('ph_x'), 0); wr16(sym('ph_x') + 1, 100); wr8(sym('ph_y'), 0); wr16(sym('ph_y') + 1, y) end
local function snap(name)
  ns = ns + 1
  info('s' .. ns, table.concat({ name, rd8('rl_orig'), py(), rd8(sym('ability_mask') + 1), lag, rd8(sym('rl_cam')) + 256 * rd8(sym('rl_cam') + 1), nametables() }, ','))
end
on_frame(function(f)
  t = t + 1
  if DEBUG and f % 20 == 0 then print(f, st, px(), py(), rd8('ph_state')) end
  if st ~= 'title' and st ~= 'starting' and st ~= 'settle' and rd8('lag_flag') ~= 0 then lag = lag + 1 end
  if f > 6000 then expect_true('route finished in time', false, st); info('n', ns); info('lag', lag); finish(); return true end
  if st == 'title' then
    if rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90 then pad_now = START; st = 'starting'; t = 0 end
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 and t > 5 then st = 'settle'; t = 0 end
  elseif st == 'settle' then
    grounded = (rd8('ph_state') == 0) and grounded + 1 or 0
    if grounded >= SETTLE then
      snap('start')
      if GRANT == 1 then wr8(sym('ability_mask') + 1, 0x04); st = 'granted'; t = 0 else st = 'walk'; t = 0 end
    end
  elseif st == 'granted' then
    if t == 10 then snap('granted'); st = 'walk'; t = 0 end
  elseif st == 'walk' then                                 -- the game has no ladder climbing yet (task 17 to 19): the Player is moved up and down the Room by writing ph_y, 2 pixels a frame
    cy = py(); st = 'climb'; t = 0; since = 0
  elseif st == 'climb' then
    cy = cy - 2; setpos(cy)
    since = since + 1
    if GRANT == 2 and rd8(sym('ability_mask') + 1) == 0 and cy <= GRANT_Y then wr8(sym('ability_mask') + 1, 0x04); snap('grant') end
    if since % SNAP_EVERY == 0 then snap('up') end
    if cy <= TOP_Y then snap('top'); st = 'descend'; t = 0; since = 0 end
  elseif st == 'descend' then
    cy = cy + 2; setpos(cy)
    since = since + 1
    if since % SNAP_EVERY == 0 then snap('down') end
    if cy >= BOTTOM_Y then st = 'rest'; t = 0 end
  elseif st == 'rest' then
    if t == 30 then snap('bottom'); info('n', ns); info('lag', lag); finish(); return true end
  end
end)
