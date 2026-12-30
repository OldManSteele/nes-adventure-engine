-- Ladders in games/mage (test_mage_ladder.py; task 18.3, R20). The test copy starts in Room hub (ladder A: column 7, from the floor up through the ceiling to the up Doorway; ladder B:
-- column 13, from the floor up to a Ladder_Top in row 4 beside a plank). One coroutine that waits frame by frame; every value goes out with info(key, value).
local UP, DOWN, RIGHT, A, START = 0x08, 0x04, 0x01, 0x80, 0x10
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = false, select = false, start = m & 0x10 ~= 0, up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
local function px() return rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) end
local function py() return rd8(sym('ph_y') + 1) + 256 * rd8(sym('ph_y') + 2) end
local function center() return px() + rd8('ph_hbx') + (rd8('ph_hbw') >> 1) end
local function st() return rd8('ph_state') end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  pad_now = START; wait(3); pad_now = 0
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  wait(20)
  -- ladder B: walk under it (the center inside column 13, x 208 to 223), climb, step off at the top
  local bx = 216 - rd8('ph_hbx') - (rd8('ph_hbw') >> 1)        -- put the Player at the foot of ladder B (the hub's pit at column 9 lies on the walk there)
  wr8(sym('ph_x') + 1, bx); wr8(sym('ph_x') + 2, 0)
  wait(15)
  info('b_ground_y', py())
  pad_now = UP; tick()
  info('b_grab_state', st()); info('b_grab_center', center())
  local y0, off_center, climb_frames = py(), 0, 0
  for f = 1, 30 do tick(); if center() ~= 216 then off_center = off_center + 1 end; if st() == 3 then climb_frames = climb_frames + 1 end end
  info('b_climbed_30', y0 - py()); info('b_off_center', off_center); info('b_climb_frames', climb_frames)
  local faces = {}
  for f = 1, 16 do tick(); faces[(rd8('ph_flags') & 2) ~= 0 and 1 or 0] = true end
  info('b_facings', (faces[0] and 1 or 0) + (faces[1] and 1 or 0))
  pad_now = 0; local ys = py(); wait(20)
  info('b_still_moved', py() - ys); info('b_still_state', st())
  pad_now = UP
  for f = 1, 150 do tick(); if st() ~= 3 then break end end
  info('b_top_state', st()); info('b_top_y', py()); info('b_top_bottom', py() + rd8('ph_hby') + rd8('ph_hbh') - 1)
  wait(20)
  info('b_top_state_held', st()); info('b_top_y_held', py())
  pad_now = 0; wait(10)
  pad_now = DOWN; tick()
  info('b_down_state', st()); info('b_down_moved', py() - 40)
  wait(19)
  pad_now = A; tick(); pad_now = 0
  info('b_jump_state', st()); info('b_jump_vy', rd8(sym('ph_vy') + 1) * 256 + rd8('ph_vy'))
  wait(60)
  info('b_landed_state', st()); info('b_landed_y', py())
  pad_now = UP; wait(12); info('b_regrab_state', st()); info('b_regrab_y', py())     -- up again from the floor at the ladder's foot, then down onto the floor (R20.6)
  pad_now = DOWN; wait(30); pad_now = 0
  info('b_floor_state', st()); info('b_floor_y', py())
  -- ladder A: back to column 7 (x 112 to 127) and up into the up Doorway of the ceiling
  local x = 120 - rd8('ph_hbx') - (rd8('ph_hbw') >> 1)          -- put the Player's center on column 7 (a walk would carry him past it)
  wr8(sym('ph_x') + 1, x); wr8(sym('ph_x') + 2, 0)
  wait(15)
  info('a_center', center())
  pad_now = UP
  local room = rd8('rl_index')
  for f = 1, 300 do tick(); if rd8('rl_index') ~= room and ready() then break end end
  wait(10)
  info('a_room', rd8('rl_index')); info('a_state', st())
  pad_now = 0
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
