-- Spell 4: what the player sees of the lightning strike in games/mage (test_mage_lightning_fx.py). One coroutine that waits frame by frame; every value goes out with info(key, value).
-- Title, START, settle, SELECT three times (the strike), the Player is moved to x 330 (open floor), then B. For the cast pass and the 15 after it: ppu_mask, game_blast.t, strike_fx, and the ring Sprites in the OAM
-- (Tile $5B: their count and the largest distance of a Sprite's center from the center of the Player_Hitbox, in screen pixels). Also the HUD's weapon icon Tile (the nametable Tile at row 2, column 1).
local START, B, SELECT = 0x10, 0x40, 0x20
local CPU = emu.memType.nesMemory
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = false, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0, up = false, down = false, left = false, right = false }, 0)
end, emu.eventType.inputPolled)
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local function press(mask, n) pad_now = mask; wait(n or 1); pad_now = 0 end
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
local function put_x(x) wr8(sym('ph_x') + 1, x & 255); wr8(sym('ph_x') + 2, x >> 8) end
local function settle(n)
  local g = 0
  while g < (n or 10) do tick(); if rd8('ph_state') == 0 then g = g + 1 else g = 0 end end
end
local function ring()
  local cx = rd8(sym('game_blast')) + 256 * rd8(sym('game_blast') + 1) - rd16('cam_x')
  local cy = rd8(sym('game_blast') + 2) + 256 * rd8(sym('game_blast') + 3) - rd16('vcam_y') + 47            -- the OAM y of Room pixel row 0: the 48-line HUD_Band minus 1 (task 30)
  local n, far = 0, 0
  for i = 0, 63 do
    local y = emu.read(0x200 + 4 * i, CPU)
    if emu.read(0x201 + 4 * i, CPU) == 0x5B and y < 0xEF then
      n = n + 1
      local dx, dy = emu.read(0x203 + 4 * i, CPU) + 4 - cx, y + 4 - cy
      local d = math.max(math.abs(dx), math.abs(dy))
      if d > far then far = d end
    end
  end
  return n, far
end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  press(START, 3)
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  settle()
  for _ = 1, 3 do press(SELECT, 2); wait(8) end
  info('sel', rd8('wpn_sel'))
  info('icon_tile', ppu_read(0x2000 + 3 * 32 + 27))                     -- the spell bar (task 30.8): the strike's icon is at column 27, row 3; selected, it shows an aura frame
  put_x(330)
  settle(30)
  wait(10)
  info('mask_before', rd8('ppu_mask'))
  pad_now = B
  local rec = {}
  for f = 0, 15 do
    tick()
    if f == 0 then pad_now = 0 end
    local n, far = ring()
    rec[#rec + 1] = rd8('ppu_mask') .. ':' .. rd8(sym('game_blast') + 4) .. ':' .. rd8('strike_fx') .. ':' .. n .. ':' .. far
  end
  info('rec', table.concat(rec, ','))
end
local co = coroutine.create(run)
local finished = false
local function finish_all() if finished then return true end finished = true; finish(); return true end
on_frame(function(f)
  if f > 2000 then expect_true('script finished in time', false, 'frame ' .. f); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('script error', false, tostring(err)); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
end)
