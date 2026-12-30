-- Hit feedback in games/mage (test_mage_hit_feedback.py, 2026-12): the copy starts in Room start at x 560, the gnome (walker) walks toward the mage; the mage casts the arcane missile at it.
-- Then a second cast kills it (the death poof, no hit-stop). Per frame after the first cast: hit_stop, the gnome's lifecycle state, x and health, the book's x, wpn_since_shot, and the palette bits of the OAM entries whose x is within the gnome's 16 pixels.
local B = 0x40
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = false, b = m & 0x40 ~= 0, select = false, start = m & 0x10 ~= 0, up = false, down = false, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
local function ex(e) return rd8(sym('enemy_xl') + e) + 256 * (rd8(sym('enemy_xyhi') + e) & 15) end
local function gnome() for e = 0, 3 do if rd8(sym('enemy_state') + e) ~= 0 and ex(e) > 520 then return e end end return nil end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  pad_now = 0x10; wait(3); pad_now = 0
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  wait(30)
  pad_now = 0x01; wait(1); pad_now = 0; wait(5)
  local g = gnome()
  info('gnome_found', g and 1 or 0)
  if not g then finish(); return end
  pad_now = B; wait(2); pad_now = 0
  local cam = rd16('rl_cam')
  for f = 1, 40 do
    tick()
    local pals = 0
    local gx = ex(g) - 8 - cam                        -- the gnome's Sprites: origin x 8, 16 wide
    for i = 0, 63 do
      local y, x, a = emu.read(0x200 + 4 * i, emu.memType.nesSpriteRam or CPU), emu.read(0x203 + 4 * i, CPU), emu.read(0x202 + 4 * i, CPU)
      y = emu.read(0x200 + 4 * i, CPU)
      if y < 0xEF and x >= gx - 2 and x <= gx + 10 and y > 150 then pals = pals | (1 << (a & 3)) end
    end
    info(string.format('f%02d', f), rd8('hit_stop') * 1000000 + rd8(sym('enemy_state') + g) * 1000 + rd8(sym('enemy_health') + g))
    info(string.format('x%02d', f), ex(g) * 1000 + rd8('wpn_since_shot'))
    info(string.format('p%02d', f), pals)
  end
  -- the kill (2026-12): a second missile takes the gnome's last point; per frame: hit_stop, the lifecycle state and health, and the gnome's Sprites (count * 100000 + the sum of their
  -- Tile ids, then the palette bits) at the x where it died
  while rd8('wpn_since_shot') < 30 do tick() end
  pad_now = B; wait(2); pad_now = 0
  local kx = nil
  for f = 1, 50 do
    tick()
    if not kx and rd8(sym('enemy_health') + g) == 0 then kx = ex(g) end
    local gx = (kx or ex(g)) - 8 - cam
    local n, sum, pals = 0, 0, 0
    for i = 0, 63 do
      local y, x, tile, a = emu.read(0x200 + 4 * i, CPU), emu.read(0x203 + 4 * i, CPU), emu.read(0x201 + 4 * i, CPU), emu.read(0x202 + 4 * i, CPU)
      if y < 0xEF and x >= gx - 2 and x <= gx + 10 and y > 150 then n = n + 1; sum = sum + tile; pals = pals | (1 << (a & 3)) end
    end
    info(string.format('k%02d', f), rd8('hit_stop') * 1000000 + rd8(sym('enemy_state') + g) * 1000 + rd8(sym('enemy_health') + g))
    info(string.format('t%02d', f), n * 100000 + sum)
    info(string.format('q%02d', f), pals)
  end
  finish()
end
local co = coroutine.create(run)
on_frame(function(f)
  if f > 20000 then expect_true('finished in time', false, 'timeout'); finish(); return true end
  if coroutine.status(co) ~= 'dead' then
    local ok, err = coroutine.resume(co)
    if not ok then expect_true('script error', false, tostring(err)); finish(); return true end
  end
  return coroutine.status(co) == 'dead'
end)
