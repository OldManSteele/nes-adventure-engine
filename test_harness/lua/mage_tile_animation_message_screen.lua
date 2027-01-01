-- Task 29.5: a Message_Screen holds the Tile animation frame (test_mage_tile_animation_message_screen.py). The copy of games/mage starts in Room cave (Area Fire, tile_animation of 3 frames, frame_time 12) at x 700.
-- The mage walks east into Room boss_fire: the Boss title card is the Message_Screen (ph_state PH_ST_FROZEN). Per frame: ph_state, area_r1, anim_timer, the R1 register at irq_window_end, the count of anim_tick calls.
-- For each change of R1 the PPU pattern bytes $0800 to $0FFF (hex). Prepended by the test: nothing.
local START, RIGHT = 0x10, 0x01
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local rows, regs, hold = {}, {}, {}
local prev1, tick_count = nil, 0
on_exec("irq_window_end", function()
  local r1 = emu.getState()["mapper.registers1"]
  regs[frame_number() + 1] = r1
  if r1 ~= prev1 then
    local t = {}
    for a = 0x0800, 0x0FFF do t[#t + 1] = string.format("%02x", ppu_read(a)) end
    hold[#hold + 1] = (frame_number() + 1) .. "," .. r1 .. "," .. table.concat(t)
  end
  prev1 = r1
end)
on_exec("anim_tick", function() tick_count = tick_count + 1 end)
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local function lifecycle() return rd8('boss_state') >> 5 end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  pad_now = START; wait(3); pad_now = 0
  wait(30)
  pad_now = RIGHT
  t = 0
  while rd8('rl_index') ~= 7 and t < 900 do tick(); t = t + 1 end
  pad_now = 0
  info('boss_room', rd8('rl_index'))
  t = 0
  while lifecycle() ~= 2 and t < 600 do tick(); t = t + 1 end   -- the title card is over
  info('card_over', lifecycle())
  wait(60)
end
local co = coroutine.create(run)
local finished = false
local function finish_all()
  if finished then return true end
  finished = true
  info("rows", table.concat(rows, ";"))
  info("pats", table.concat(hold, ";"))
  finish()
  return true
end
on_frame(function(f)
  rows[#rows + 1] = table.concat({ rd8("ph_state"), rd8("area_r1"), rd8("anim_timer"), regs[f] or -1, tick_count }, ":")
  if f > 4000 then expect_true('script finished in time', false, 'frame ' .. f); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('script error', false, tostring(err)); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
end)
