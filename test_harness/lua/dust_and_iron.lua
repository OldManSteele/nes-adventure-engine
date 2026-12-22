-- Task 14.2 part B1: the Dust and Iron game ROM (`nesbuild build games/dust_and_iron --game`, test_dust_and_iron_rom.py) played for 300 gameplay frames: a New Game from the title, then the Player
-- walks right and jumps (A held for the first 40 frames of every 70), as game_play.lua does for the template. Records (info `play`), joined by ':':
--   frames, x at the first gameplay frame, the highest x, frames airborne (ph_state 1), landings (airborne to grounded), frames with the Player dead, the frame number of the first gameplay frame.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function oam(i, k) return emu.read(0x200 + 4 * i + k, emu.memType.nesMemory) end
local function px() return rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) end
local st, t, first = 'title', 0, 0
local n, x0, xmax, air, land, dead, was_air = 0, -1, 0, 0, 0, 0, false
on_frame(function(f)
  t = t + 1
  if f > 4000 then expect_true('route finished in time', false, st); finish(); return true end
  local ph = rd8('fl_phase')
  if st == 'title' then
    if rd8('fl_mode') == 3 and ph == 2 and t > 90 then pad_now = 0x10; st = 'starting'; t = 0 end
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if ph == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 and t > 5 then st = 'play'; t = 0; first = f end
    if t > 1500 then info('stuck', 'phase ' .. ph); finish(); return true end
  elseif st == 'play' then
    n = n + 1
    local m = 0x01
    if (n - 1) % 70 < 40 then m = m | 0x80 end
    pad_now = m
    local x, state = px(), rd8('ph_state')
    if x0 < 0 then x0 = x end
    if x > xmax then xmax = x end
    if state == 1 then air = air + 1; was_air = true end
    if state == 0 and was_air then land = land + 1; was_air = false end
    if state == 6 then dead = dead + 1 end
    if n == 300 then
      info('play', table.concat({ n, x0, xmax, air, land, dead, first }, ':'))
      finish(); return true
    end
  end
end)
