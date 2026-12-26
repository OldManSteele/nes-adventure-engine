-- Task 28.4 part B: the unlit Room of games/unlit_world (test_unlit_world.py). Route: the title, START, SETTLE standing frames in Room `lit` (Room 0), a screenshot, then right through the
-- Transition_Scroll into `unlit` (Room 1), SETTLE standing frames, then right to the end of the Room (a screenshot half way) and left to the Doorway and back into `lit`, and SETTLE frames there.
-- The nametables $2000 to $27FF (the horizontal ring: two nametables) are copied every SNAP_EVERY frames while the Player walks in a Room (not during the two Transition_Scrolls) and at the key points.
-- Records (info): s<i> = "name,rl_index,rl_orig,rl_cam,ph_x,ph_y,lag so far,1 when the PPU queue still holds entries (ppu_head ~= ppu_tail),the staged scroll stream_cam_x + 256 * stream_cam_nt,<2048 bytes of nametable in hex>" in order; n = the snapshots; lag = frames with lag_flag set from the first
-- snapshot on; lag_cross1, lag_cross2 = those frames during the two Transition_Scrolls; walk = "ph_x,ph_y" at every frame of the 200-frame walk on the dim ground, joined by ';';
-- hashes = a hash of the state (ph_x, ph_y, rl_index, rl_cam, rl_orig, ph_state) at every frame from the first snapshot on, joined by ','; shot_lit, shot_unlit = the PNG bytes in hex.
local START, RIGHT, LEFT = 0x10, 0x01, 0x02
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
  for i = 0, 2047 do t[#t + 1] = string.format('%02x', ppu_read(0x2000 + i)) end
  return table.concat(t)
end
local function shot(key)
  local png = emu.takeScreenshot()
  local t = {}
  for i = 1, #png do t[#t + 1] = string.format('%02x', png:byte(i)) end
  info(key, table.concat(t))
end
local ns, lag, lag1, lag2, st, t, grounded, since, lasthash = 0, 0, 0, 0, 'title', 0, 0, 0, 0
local walk, hashes, counting, lastx, still = {}, {}, false, -1, 0
local function snap(name)
  ns = ns + 1
  info('s' .. ns, table.concat({ name, rd8('rl_index'), rd8('rl_orig'), rd16('rl_cam'), px(), py(), lag, (rd8('ppu_head') ~= rd8('ppu_tail')) and 1 or 0, rd8('stream_cam_x') + 256 * (rd8('stream_cam_nt') & 1), nametables() }, ','))
end
local function finish_all()
  info('n', ns); info('lag', lag); info('lag_cross1', lag1); info('lag_cross2', lag2)
  info('walk', table.concat(walk, ';')); info('hashes', table.concat(hashes, ','))
  finish()
  return true
end
on_frame(function(f)
  t = t + 1
  if DEBUG and f % 20 == 0 then print(f, st, rd8('rl_index'), px(), py(), rd8('ph_state'), rd16('rl_cam')) end
  if counting then
    local h = (px() * 31 + py()) % 4294967296
    h = (h * 31 + rd8('rl_index')) % 4294967296
    h = (h * 31 + rd16('rl_cam')) % 4294967296
    h = (h * 31 + rd8('rl_orig')) % 4294967296
    h = (h * 31 + rd8('ph_state')) % 4294967296
    hashes[#hashes + 1] = string.format('%08x', h)
    if rd8('lag_flag') ~= 0 then
      lag = lag + 1
      if st == 'cross1' or st == 'arrive' then lag1 = lag1 + 1 elseif st == 'cross2' or st == 'back' then lag2 = lag2 + 1 end
    end
  end
  if f > 9000 then expect_true('route finished in time', false, st); return finish_all() end
  if st == 'title' then
    if rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90 then pad_now = START; st = 'starting'; t = 0 end
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 and t > 5 then st = 'settle_lit'; t = 0 end
  elseif st == 'settle_lit' then
    grounded = (rd8('ph_state') == 0) and grounded + 1 or 0
    if grounded >= SETTLE then
      snap('lit_start'); shot('shot_lit'); counting = true
      pad_now = RIGHT; st = 'walk_lit'; t = 0; since = 0
    end
  elseif st == 'walk_lit' then                              -- right across Room lit (the Camera scrolls 256 pixels), snapshots every SNAP_EVERY frames
    since = since + 1
    if since % SNAP_EVERY == 0 and rd8('ph_state') ~= 8 then snap('lit') end
    if rd8('ph_state') == 8 then st = 'cross1'; t = 0 end
  elseif st == 'cross1' then
    if rd8('rl_index') == 1 and rd8('ph_state') ~= 8 then st = 'arrive'; t = 0; pad_now = 0 end
  elseif st == 'arrive' then
    if t == 20 then snap('unlit_arrive'); st = 'settle_unlit'; t = 0; grounded = 0 end
  elseif st == 'settle_unlit' then
    grounded = (rd8('ph_state') == 0) and grounded + 1 or 0
    if grounded >= SETTLE then
      snap('unlit_start'); pad_now = RIGHT; st = 'walk_unlit'; t = 0; since = 0; lastx = -1; still = 0
    end
  elseif st == 'walk_unlit' then                            -- right to the end of Room unlit; the first WALK_FRAMES frames are the walk on the dim ground
    since = since + 1
    if since <= WALK_FRAMES then walk[#walk + 1] = px() .. ',' .. py() end
    if since % SNAP_EVERY == 0 then snap('unlit_right') end
    if since == 400 then shot('shot_unlit') end
    still = (px() == lastx) and still + 1 or 0
    lastx = px()
    if still >= 20 then snap('unlit_end'); pad_now = LEFT; st = 'back_unlit'; t = 0; since = 0 end
  elseif st == 'back_unlit' then
    since = since + 1
    if since % SNAP_EVERY == 0 and rd8('ph_state') ~= 8 then snap('unlit_left') end
    if rd8('ph_state') == 8 then st = 'cross2'; t = 0 end
  elseif st == 'cross2' then
    if rd8('rl_index') == 0 and rd8('ph_state') ~= 8 then st = 'back'; t = 0; pad_now = 0 end
  elseif st == 'back' then
    if t == 20 then snap('lit_back'); return finish_all() end
  end
end)
