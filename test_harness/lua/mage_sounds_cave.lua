-- Task 29.2 sounds: the lava fireball of Room cave launches with its sound (test_mage_sounds.py). The mage starts in the cave, is put at x 300 and walks to x 380 next to the pit (the Fireball enters play as the Camera follows) and waits; every
-- call of famistudio_sfx_play is recorded as `sfx` = "index@frame;...".
local START, RIGHT = 0x10, 0x01
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = false, b = false, select = false, start = m & 0x10 ~= 0, up = false, down = false, left = false, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local calls = {}
local frame_no = 0
emu.addMemoryCallback(function() calls[#calls + 1] = emu.getState()['cpu.a'] .. '@' .. frame_no end, emu.callbackType.exec, sym('famistudio_sfx_play'))
emu.addEventCallback(function() frame_no = frame_no + 1 end, emu.eventType.endFrame)
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
local function px() return rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  pad_now = START; wait(3); pad_now = 0
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  wait(10)
  wr8(sym('ph_x') + 1, 300 & 255); wr8(sym('ph_x') + 2, 300 >> 8)                  -- 2026-12: put at x 300 and walked to x 380 (left of the lava pit, x 416 to 479), so the Camera moves at walking
  wait(30)                                                                         -- speed and the spawn scan sees the Fireball enter the Spawn_Margin (a jump of the Camera can pass the margin between two scans)
  pad_now = RIGHT
  local w = 0
  while (rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2)) < 380 and w < 200 do tick(); w = w + 1 end
  pad_now = 0
  wait(30)
  info('stand_x', px())
  local fb = 0
  for _ = 1, 400 do
    tick()
    for e = 0, 3 do if rd8(sym('enemy_state') + e) ~= 0 and rd8(sym('enemy_def') + e) == 1 then fb = 1 end end
  end
  info('fireball_in_play', fb)
  info('sfx', table.concat(calls, ';'))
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
