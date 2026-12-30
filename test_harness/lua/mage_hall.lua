-- The hall of games/mage (test_mage_hall.py, 2026-12): the Player walks behind the columns. The test copy starts in Room hall. Title, START (New Game), settle; then the Player is put at
-- each x of XS (the first column is the Metatile at x 112 to 127, the black strips on both sides) and after 4 frames the attribute byte of the first 6 OAM entries (the mage's 2 x 3 Sprites)
-- goes out as info('attr_<x>', 'aa,bb,...').
local XS = { 60, 88, 96, 100, 104, 112, 124, 128, 140, 236 }
local pad_now = 0
emu.addEventCallback(function()
  emu.setInput({ start = pad_now == 0x10 }, 0)
end, emu.eventType.inputPolled)
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
local function put_x(x) wr8(sym('ph_x') + 1, x & 255); wr8(sym('ph_x') + 2, x >> 8) end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  pad_now = 0x10; wait(3); pad_now = 0
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  wait(20)
  info('room', rd8('rl_index'))
  for _, x in ipairs(XS) do
    put_x(x); wait(4)
    local a = {}
    for i = 0, 5 do a[#a + 1] = string.format('%02x', rd8(sym('oam_buf') + 4 * i + 2)) end
    info('attr_' .. x, table.concat(a, ','))
  end
end
local co = coroutine.create(run)
local done = false
on_frame(function(f)
  if done then return true end
  if f > 2000 or coroutine.status(co) == 'dead' then done = true; finish(); return true end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('script error', false, tostring(err)); done = true; finish(); return true end
end)
