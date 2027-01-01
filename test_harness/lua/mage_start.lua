-- Mage game, play-testing start state (test_mage_start.py): every spell and Levitate from the first frame. One coroutine that waits frame by frame; every value goes out with info(key, value).
-- Title, START, settle in Room `start`, record the Ability_Mask and wpn_sel, SELECT three times (the frost bolt, the fireball, the lightning strike) and once more (back to the missile), then jump (A held 12 frames), release 2 frames, press A again and hold it:
-- the hover. Records the charge ph_lev_charge while the hover flag is set (the highest value, the frames it runs), and ph_y at the start and the end of the hover.
local START, A, SELECT = 0x10, 0x80, 0x20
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
local function press(mask, n) pad_now = mask; wait(n or 1); pad_now = 0 end
local function mask() return rd8('ability_mask') + 256 * rd8(sym('ability_mask') + 1) end
local function settle()
  local g = 0
  while g < 10 do tick(); if rd8('ph_state') == 0 then g = g + 1 else g = 0 end end
end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  press(START, 3)
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  settle()
  info('mask', mask())
  info('sel0', rd8('wpn_sel'))
  press(SELECT, 2); wait(10); info('sel1', rd8('wpn_sel'))
  press(SELECT, 2); wait(10); info('sel2', rd8('wpn_sel'))
  press(SELECT, 2); wait(10); info('sel3', rd8('wpn_sel'))
  press(SELECT, 2); wait(10); info('sel4', rd8('wpn_sel'))
  local y0 = py()
  info('charge_new_game', rd8('ph_lev_charge'))                      -- task 31.3 (R57.9): full at a new game
  pad_now = A; wait(12); pad_now = 0; wait(2); pad_now = A
  local frames, maxt, ystart, yend = 0, 0, nil, nil
  for _ = 1, 200 do
    tick()
    local lt = rd8('ph_lev_charge')
    if (rd8('ph_flags') // 16) % 2 == 1 then                       -- the hover flag (PH_HOVER, bit 4 of ph_flags)
      frames = frames + 1
      if lt > maxt then maxt = lt end
      if not ystart then ystart = py() end
      yend = py()
    elseif frames > 0 then break end
  end
  pad_now = 0
  info('charge_after_hover', rd8('ph_lev_charge'))
  -- task 31.3 (R57.9): a respawn gives a full charge. The charge is set to 5, the Player is killed (ph_state written to PH_ST_DEAD as game_rom.lua does), the flow runs the death sequence and the fade
  wait(150); wr8('ph_lev_charge', 5); wr8('ph_state', 6)
  local left, n = false, 0
  while n < 1500 and not (left and ready()) do tick(); n = n + 1; if not ready() then left = true end end
  info('charge_respawn', rd8('ph_lev_charge')); info('respawned', left and 1 or 0)
  info('hover_frames', frames); info('hover_max_t', maxt); info('hover_y_start', ystart or -1); info('hover_y_end', yend or -2); info('ground_y', y0)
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
