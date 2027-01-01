-- Task 31.5: the three bars of the Mage game (test_mage_bars.py). Prelude from the test: H_X, H_Y, H_TILE (Health), M_X, M_Y, M_TILE (Mana), L_X, L_Y, L_TILE (Levitate), W (cells), FRAMES (the charge, 120).
-- Title, START, settle in Room `start` (Camera 0), then:
--   label_3/_4/_5     the nametable Tiles of columns 2 to 4 in rows 3 to 5 (the labels HP, MP, LEV); col15_3/_4/_5 the Tile of column 15 in those rows
--   start_h/_m/_l     the pixels lit on the Health, Mana and Levitate bars (the sum of Tile - tile over the 10 cells; Tile tile + k has k pixels lit)
--   jump, hover       A held 12 frames, released 2, pressed again: the hover. hov_frames = frames with the hover flag, hov_c60 = charge and lit pixels 60 frames in ("c,p"),
--                     hov_end_c/_p = charge and pixels when the hover ended, y0 = ph_y at the hover start, y_fall = ph_y 12 frames after the end (greater = falling), landed = frames to land
--   refill_*          after landing: the frames until the charge is FRAMES (ref_frames), the pixels lit then (ref_p), the pixels lit at 30 frames ("c,p"), and the bar Tiles at the end
--   hp_<v>            Health forced to v (20 maximum): pixels lit and the Tiles of the bar, after 8 frames
--   mp_100            Mana forced to 100 (maximum 255): the Tiles of the bar and the pixels
local START, A = 0x10, 0x80
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function py() return rd8(sym('ph_y') + 1) + 256 * rd8(sym('ph_y') + 2) end
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local function cells(x, y, tile)
  local t, n = {}, 0
  for i = 0, W - 1 do local v = ppu_read(0x2000 + y * 32 + x + i); t[#t + 1] = v; n = n + (v - tile) end
  return n, table.concat(t, ',')
end
local function hp() return (cells(H_X, H_Y, H_TILE)) end
local function mp() return (cells(M_X, M_Y, M_TILE)) end
local function lp() return (cells(L_X, L_Y, L_TILE)) end
local function hovering() return (rd8('ph_flags') // 16) % 2 == 1 end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  pad_now = START; wait(3); pad_now = 0
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  local g = 0
  while g < 10 do tick(); if rd8('ph_state') == 0 then g = g + 1 else g = 0 end end
  wait(20)
  for r = 3, 5 do
    local t = {}
    for c = 2, 4 do t[#t + 1] = ppu_read(0x2000 + r * 32 + c) end
    info('label_' .. r, table.concat(t, ','))
    info('col15_' .. r, ppu_read(0x2000 + r * 32 + 15))
  end
  info('start_h', hp()); info('start_m', mp()); info('start_l', lp()); info('start_charge', rd8('ph_lev_charge'))
  pad_now = A; wait(12); pad_now = 0; wait(2); pad_now = A
  local frames, y0 = 0, nil
  for _ = 1, 300 do
    tick()
    if hovering() then
      frames = frames + 1
      if not y0 then y0 = py() end
      if frames == 60 then info('hov_c60', rd8('ph_lev_charge') .. ',' .. lp()) end
    elseif frames > 0 then break end
  end
  pad_now = 0                                                          -- A is released only after the hover ended on its own (the charge reached 0)
  info('hov_frames', frames); info('hov_end_c', rd8('ph_lev_charge')); wait(2); info('hov_end_p', lp()); info('y0', y0 or -1)
  wait(10); info('y_fall', py())
  local n = 0
  while rd8('ph_state') ~= 0 and n < 300 do tick(); n = n + 1 end
  info('landed', n); info('landed_charge', rd8('ph_lev_charge'))
  local r = 0
  while rd8('ph_lev_charge') < FRAMES and r < 400 do
    tick(); r = r + 1
    if r == 30 then info('ref_30', rd8('ph_lev_charge') .. ',' .. lp()) end
  end
  wait(3)
  local p, tiles = cells(L_X, L_Y, L_TILE)
  info('ref_frames', r); info('ref_p', p); info('ref_tiles', tiles)
  for _, v in ipairs({ 13, 19, 1 }) do
    wr8('ph_health', v); wait(8)
    local hpx, ht = cells(H_X, H_Y, H_TILE)
    info('hp_' .. v, hpx .. ';' .. ht)
  end
  wr8('ph_health', 20); wait(8); info('hp_20', hp())
  wr8('wpn_mana', 100); wait(6)
  local mpx, mt = cells(M_X, M_Y, M_TILE)
  info('mp_100', mpx .. ';' .. mt .. ';' .. rd8('wpn_mana'))
  finish()
end
local co = coroutine.create(run)
on_frame(function(f)
  if f > 6000 then expect_true('finished in time', false, 'timeout'); finish(); return true end
  if coroutine.status(co) ~= 'dead' then
    local ok, err = coroutine.resume(co)
    if not ok then expect_true('script error', false, tostring(err)); finish(); return true end
  end
  return coroutine.status(co) == 'dead'
end)
