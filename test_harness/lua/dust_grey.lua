-- Task 15 part B6: the palette of games/dust_and_iron around every Item pickup (test_dust_grey_game.py). Each project copy starts in the Room under test (starting_state.yaml).
-- Prelude from the test: SETTLE (standing frames before the poke), TX, TY (the Player's position next to the Item), MASK1 (the value or'd into ability_mask byte 1 before the poke: the Canteen is bit 2, the Lantern bit 3),
-- FRAMES (frames recorded after the poke), SHOTS (1: take screenshots at fixed frames).
-- Records: pal = per recorded frame the 32 palette bytes ($3F00 to $3F1F, PPU memory) as hex followed by ':' and the PPUMASK shadow (_ppu_mask) and ':' the ph_state; pal0 = the palette on the settled frame before the poke;
-- mask = ability_mask byte 1 after the run; lag.
local st, t, grounded, n = 'title', 0, 0, 0
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local START = 0x10
local recs, shots = {}, {}
local function pal()
  local t = {}
  for a = 0x3F00, 0x3F1F do t[#t + 1] = string.format('%02x', ppu_read(a)) end
  return table.concat(t) .. ':' .. string.format('%02x', rd8('ppu_mask')) .. ':' .. rd8('ph_state') .. ':' .. rd8('env_pal')
end
local function shot(tag)
  local png = emu.takeScreenshot()
  local hex = {}
  for i = 1, #png do hex[i] = string.format('%02x', png:byte(i)) end
  info('shot_' .. tag, table.concat(hex))
end
local pal0
on_frame(function(f)
  t = t + 1
  if f > 6000 then expect_true('route finished in time', false, st); finish(); return true end
  if st == 'title' then
    if rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90 then pad_now = START; st = 'starting'; t = 0 end
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 and t > 5 then st = 'settle'; t = 0 end
  elseif st == 'settle' then
    grounded = (rd8('ph_state') == 0) and grounded + 1 or 0
    if grounded >= SETTLE then
      st = 'act'; n = 0
      pal0 = pal()
      if SHOTS == 1 then shot('before') end
      wr8(sym('ability_mask') + 1, rd8(sym('ability_mask') + 1) | MASK1)
      wr8(sym('ph_x'), 0); wr16(sym('ph_x') + 1, TX); wr8(sym('ph_y'), 0); wr16(sym('ph_y') + 1, TY)
    end
  elseif st == 'act' then
    n = n + 1
    recs[#recs + 1] = pal()
    if SHOTS == 1 and (n == 10 or n == 100 or n == 200 or n == FRAMES) then shot('f' .. n) end
    if n >= FRAMES then
      info('pal0', pal0); info('pal', table.concat(recs, ',')); info('mask', rd8(sym('ability_mask') + 1)); info('lag', 0)
      finish(); return true
    end
  end
end)
