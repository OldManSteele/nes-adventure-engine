-- Task 29 part C3 (R63): weak walls in games/weak_world (test_weak.py). One coroutine that waits frame by frame; every value goes out with info(key, value). Prelude from the test: MODE.
-- The wall is the Metatile `cracked` at Room column 10, rows 9 and 10 of `pit` (x 160 to 175, y 144 to 175); its region is weak index 0, Ability id 16, bit 0 of ability_mask byte 2. The Main_Weapons are
-- launcher (row 0, breaks it), spark (row 1, detonates, not named in `by`) and pebble (row 2, no detonation); the script writes wpn_main. The Player (x 24 on the floor) faces right and shoots with B.
-- MODE 'story'  (the ROM of games/weak_world)
--   S1  pebble and spark at the closed wall: the bit stays clear, the wall blocks the Player; S2 the launcher: the bit is set at once, the picture changes within a few frames, the Player walks through;
--   S3  a death in `pit` (respawn at the Starting_State): the bit is still set, the wall is drawn open and the Player walks through; S4 through the Doorway to `yard` (its Checkpoint writes the record) and back:
--       the wall is open and drawn open (the builders of stream.s), the PPU queue is empty at rest; S5 reset (power cycle) and CONTINUE: the record has the bit, the Player is in `yard`, the wall is open
--       and drawn open after the way back; S6 reset and NEW GAME: the bit is clear, the wall closed and drawn closed.
-- MODE 'impact' (a copy of the fixture whose `boom` is an arc or a fast straight projectile): the launcher is shot at the wall from the distances in DISTANCES (pixels between the Player's x and the wall's
--   x 160, the Player on the floor); records for each: the bit afterwards and the frames the projectile flew.
local START, B, RIGHT, LEFT, DOWN = 0x10, 0x40, 0x01, 0x02, 0x04
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local function press(mask, n) pad_now = mask; wait(n or 1); pad_now = 0 end
local function px() return rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) end
local function py() return rd8(sym('ph_y') + 1) + 256 * rd8(sym('ph_y') + 2) end
local function px_set(x) wr8(sym('ph_x') + 1, x & 255); wr8(sym('ph_x') + 2, x >> 8) end
local function bit() return rd8(sym('ability_mask') + 2) & 1 end
local function mask() return string.format('%02x%02x%02x', rd8(sym('ability_mask')), rd8(sym('ability_mask') + 1), rd8(sym('ability_mask') + 2)) end
local function idle(n) local g = 0; local t = 0; while g < n and t < 600 do tick(); t = t + 1; if rd8('ph_state') == 0 then g = g + 1 else g = 0 end end end
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
local function bullets() local n = 0; for s = 0, 3 do if rd8(sym('proj_kind') + s) ~= 0 then n = n + 1 end end; return n end
local function slot() local t = {}; for i = 0, SLOT_SIZE - 1 do t[#t + 1] = string.format('%02x', rd8(0x6000 + i)) end; return table.concat(t) end
-- the four Tiles of Room cell (c, r) as the PPU holds them (the layout of test_gate_picture.py: the HUD_Band is the first 4 Tile rows)
local function cell(c, r)
  local k = (c + rd8('rl_orig')) & 31
  local base = (k & 16) ~= 0 and 0x400 or 0
  local a = 0x2000 + base + 0x80 + 64 * r + 2 * (k & 15)
  return ppu_read(a) .. '.' .. ppu_read(a + 1) .. '.' .. ppu_read(a + 32) .. '.' .. ppu_read(a + 33)
end
local function wall_picture() return cell(10, 9) .. '|' .. cell(10, 10) end
local function queue_len() return (rd8('ppu_head') - rd8('ppu_tail')) & 255 end
-- fire and wait until the projectile is gone; returns the frames it flew
local function shoot()
  press(RIGHT, 2); wait(8)                       -- facing right (a step back to the wall); the Player is on the floor again
  wr8('wpn_since_shot', 255)
  press(B, 1)
  local n = 0
  while bullets() == 0 and n < 5 do tick(); n = n + 1 end
  n = 0
  while bullets() > 0 and n < 300 do tick(); n = n + 1 end
  wait(3)
  return n
end
local function walk_right(limit) local n = 0; while px() < limit and n < 400 do pad_now = RIGHT; tick(); n = n + 1 end; pad_now = 0; wait(2) end
local function walk_left(limit) local n = 0; while px() > limit and n < 600 do pad_now = LEFT; tick(); n = n + 1 end; pad_now = 0; wait(2) end
local resets = 0
local function boot(choice)
  -- the title: START on PRESS START / CONTINUE, or DOWN then START for NEW GAME
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  if choice == 'new' then press(DOWN, 1); wait(4) end
  press(START, 3)
  if choice == 'new' then wait(20); press(DOWN, 1); wait(4); press(START, 3) end         -- the erase confirmation of NEW GAME over a record: YES, START
  t = 0
  while not (ready() and t > 20) do tick(); t = t + 1; if t > 1500 then break end end
  idle(10)
end
emu.addEventCallback(function() resets = resets + 1; pad_now = 0 end, emu.eventType.reset)
local function story()
  boot()
  info('room0', rd8('rl_index')); info('mask0', mask()); info('pic_closed', wall_picture()); info('start_x', px())
  -- the closed wall blocks the Player
  walk_right(200); info('blocked_x', px())
  walk_left(40)
  -- S1 no detonation, and a detonation of another Weapon
  wr8('wpn_main', 2); info('pebble_frames', shoot()); info('pebble_bit', bit()); info('pebble_pic', wall_picture())
  wr8('wpn_main', 1); info('spark_frames', shoot()); info('spark_bit', bit()); info('spark_pic', wall_picture())
  walk_right(200); info('spark_blocked_x', px()); walk_left(40)
  -- S2 the launcher
  wr8('wpn_main', 0)
  info('launch_frames', shoot()); info('launch_bit', bit()); info('launch_mask', mask())
  local q0 = queue_len()
  wait(4)
  info('launch_pic', wall_picture()); info('queue_rest', queue_len()); info('queue_q0', q0)
  walk_right(200); info('through_x', px()); walk_left(40)
  -- S3 a death in pit: the respawn is the Starting_State
  wr8('ph_state', 6); wr8('ph_health', 0)
  local t = 0
  while not (ready() and t > 60 and rd8('ph_state') ~= 6) do tick(); t = t + 1; if t > 900 then break end end
  idle(10)
  info('death_room', rd8('rl_index')); info('death_x', px()); info('death_mask', mask()); info('death_pic', wall_picture())
  walk_right(200); info('death_through_x', px()); walk_left(40)
  -- S4 through the Doorway to yard (its Checkpoint writes the record) and back
  local rec0 = slot()
  walk_right(600)
  t = 0
  while not (rd8('rl_index') == 1 and ready()) and t < 600 do pad_now = RIGHT; tick(); t = t + 1 end
  pad_now = 0; idle(20); wait(40)
  info('yard_room', rd8('rl_index')); info('yard_mask', mask())
  local rec1 = slot()
  info('slot_changed', rec1 ~= rec0 and 1 or 0); info('slot', rec1); info('rs_room', rd8('rs_room'))
  t = 0
  while not (rd8('rl_index') == 0 and ready()) and t < 900 do pad_now = LEFT; tick(); t = t + 1 end
  pad_now = 0; idle(20); wait(10)
  info('back_room', rd8('rl_index')); info('back_mask', mask()); info('back_pic', wall_picture()); info('back_queue', queue_len())
  walk_right(200); info('back_through_x', px())
  -- S5 power cycle and CONTINUE
  emu.reset(); wait(2)
  boot()
  info('cont_room', rd8('rl_index')); info('cont_mask', mask()); info('cont_rec', rd8('fl_rec'))
  t = 0
  while not (rd8('rl_index') == 0 and ready()) and t < 900 do pad_now = LEFT; tick(); t = t + 1 end
  pad_now = 0; idle(20); wait(10)
  info('cont_back_room', rd8('rl_index')); info('cont_pic', wall_picture())
  walk_right(200); info('cont_through_x', px())
  -- S6 power cycle and NEW GAME
  emu.reset(); wait(2)
  boot('new')
  info('new_room', rd8('rl_index')); info('new_mask', mask()); info('new_pic', wall_picture())
  walk_right(200); info('new_blocked_x', px())
end
local DISTANCES = { 100, 99, 98, 97, 96, 95, 94, 93, 60, 30 }
local function impact()
  boot()
  wr8('wpn_main', 0)
  for i, d in ipairs(DISTANCES) do
    wr8(sym('ability_mask') + 2, 0)
    wait(3)
    wr8('ph_state', 0); px_set(160 - 8 - d); wr8(sym('ph_vx'), 0); wr8(sym('ph_vx') + 1, 0)
    idle(20)
    local x0 = px()
    local n = shoot()
    info('d' .. i .. '_x', x0); info('d' .. i .. '_frames', n); info('d' .. i .. '_bit', bit())
  end
end
local co = coroutine.create(MODE == 'impact' and impact or story)
local finished = false
local function finish_all() if finished then return true end finished = true; finish(); return true end
on_frame(function(f)
  if f > 14000 then expect_true('script finished in time', false, 'frame ' .. f); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('script error', false, tostring(err)); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
end)
