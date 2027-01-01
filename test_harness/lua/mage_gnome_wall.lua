-- Task 31.7: the gnome (walker) of Room start in games/mage walks into the cracked wall (column 41, x 656) and back (test_mage_gnome_wall.py). The mage stays at the entry (x 24), far from it.
-- Per frame from the first Room frame: the gnome's x, y, flags and lifecycle state packed in one number (x << 28 | y << 16 | flags << 8 | state); at frame SHOT_AT a screenshot (hex PNG, key `shot`).
local START = 0x10
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = false, b = false, select = false, start = m & 0x10 ~= 0, up = false, down = false, left = false, right = false }, 0)
end, emu.eventType.inputPolled)
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
local WALKER = 3
local function gnome() for e = 0, 3 do if rd8(sym('enemy_state') + e) ~= 0 and rd8(sym('enemy_def') + e) == WALKER then return e end end return nil end
local function shot()
  local png = emu.takeScreenshot(); local h = {}
  for i = 1, #png do h[i] = string.format('%02x', png:byte(i)) end
  return table.concat(h)
end
local FRAMES = 1400
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  pad_now = START; wait(3); pad_now = 0
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  local g = gnome()
  info('gnome_found', g and 1 or 0)
  if not g then finish(); return end
  local best, shot_done = 0, false
  local prev = nil
  for f = 1, FRAMES do
    tick()
    local x = rd8(sym('enemy_xl') + g) + 256 * (rd8(sym('enemy_xyhi') + g) & 15)
    local y = rd8(sym('enemy_yl') + g) + 256 * (rd8(sym('enemy_xyhi') + g) >> 4)
    local fl, st = rd8(sym('enemy_flags') + g), rd8(sym('enemy_state') + g)
    info(string.format('g%04d', f), x * 268435456 + y * 65536 + fl * 256 + st)
    if not shot_done and prev and (y ~= prev) then info('shot', shot()); shot_done = true end
    prev = y
  end
  finish()
end
local co = coroutine.create(run)
on_frame(function(f)
  if coroutine.status(co) ~= 'dead' then
    local ok, err = coroutine.resume(co)
    if not ok then expect_true('script error', false, tostring(err)); finish(); return true end
  end
  return coroutine.status(co) == 'dead'
end)
