-- Task 14.1 part E: the template game ROM (`nesbuild build games/template --game`, test_game_rom.py) played for 600 gameplay frames: a New Game from the title, then the Player walks right and jumps (A held for the first 40 frames
-- of every 70). Prelude: PLAYER_N = Sprites of the Player's frame. Records (info `play`), joined by ':':
--   frames, x at the first gameplay frame, the highest x, frames airborne (ph_state 1), landings (airborne to grounded), frames with an active Enemy on screen, of those the frames in which OAM holds a Sprite of it at its place
--   (an entry from PLAYER_N on whose x and y are the Enemy's position less the Camera, plus 47 on y as for the Player (task 30: the Playfield starts at line 48); mirrored, 8 pixels further left), the frames with the Player dead, the frame number of the first gameplay frame.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function oam(i, k) return emu.read(0x200 + 4 * i + k, emu.memType.nesMemory) end
local function px() return rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) end
local ENEMY_COUNT = 5
-- the Enemy's drawn Sprite: does an entry from PLAYER_N on sit at (x, y) of the Enemy less the Camera?
local function enemy_drawn(x, y)
  for i = PLAYER_N, 63 do
    local ax = oam(i, 3)
    if oam(i, 0) == (y + 47) % 256 and (ax == x % 256 or (oam(i, 2) & 0x40 ~= 0 and ax == (x - 8) % 256)) then return true end     -- facing left: the Sprite is mirrored about its origin, so it is drawn 8 pixels (its width) to the left
  end
  return false
end
local st, t, first = 'title', 0, 0
local n, x0, xmax, air, land, on_screen, drawn, dead, was_air = 0, -1, 0, 0, 0, 0, 0, 0, false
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
    local cam = rd16('rl_cam')
    for e = 0, ENEMY_COUNT - 1 do
      if rd8(sym('enemy_state') + e) ~= 0 then
        local hi = rd8(sym('enemy_xyhi') + e)
        local ex = rd8(sym('enemy_xl') + e) + 256 * (hi & 0x0F) - cam
        local ey = rd8(sym('enemy_yl') + e) + 256 * (hi >> 4)
        if ex >= 0 and ex <= 248 then
          on_screen = on_screen + 1
          if enemy_drawn(ex, ey) then drawn = drawn + 1 end
        end
      end
    end
    if n == 600 then
      info('play', table.concat({ n, x0, xmax, air, land, on_screen, drawn, dead, first }, ':'))
      finish(); return true
    end
  end
end)
