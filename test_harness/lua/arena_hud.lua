-- Task 10.7 parts D2 and E1, changed in task 13.1 part H: the weapon state of the arena and the Weapon_Meter that shows it (engine/src/hud_a.s, hud.yaml weapon_meter at row 2, columns 19 to 22; before part H the
-- weapon field of the status line, engine/src/playtest.c). A sequence of steps over frames: collect a rounds weapon (rapid_fire, Room `armory`, task 13A.7), a second use-limited one (buckshot,
-- Room `armory`), a time-limited one (timed_burst, Room `tower`) and Item_Ammo weapons (dynamite_blast, Room `range`; melee_special, Room `tower`) by the pickup path (the Player is put on the pickup, and walks from Room to Room through
-- the Doorways, or jumps from plank D of the yard into the tower's hole), fire down to zero, SELECT through the cycle. The Ability_Mask bits of
-- Dynamite (3) and Melee_Skill (7) are set by a RAM write (the Ability pickup is task 11.4). After each step `s_<name>` = sel,tmp_type,tmp_val,ammo0,ammo1,warn,room | the 27 Tiles of the status
-- line as read from the nametable at $2042 (what the PPU shows) | palette 3 colour 1 ($3F0D). `f_warn` = palette 3 colour 1 of every frame from the empty press to 60 frames after it. Used by test_arena_hud.py.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function poke(x, y)
  wr8('ph_x', 0); wr16(sym('ph_x') + 1, x); wr8('ph_y', 0); wr16(sym('ph_y') + 1, y)
  wr16('ph_vx', 0); wr16('ph_vy', 0)
end
local function snap(name)
  local t = {}
  for i = 0, 26 do t[#t + 1] = ppu_read(0x2042 + i) end
  info('s_' .. name, table.concat({ rd8('wpn_sel'), rd8('wpn_tmp_type'), rd16('wpn_tmp_val'), rd8(sym('wpn_ammo')), rd8(sym('wpn_ammo') + 1), rd8('wpn_warn'), rd8('rl_index') }, ',')
    .. '|' .. table.concat(t, ',') .. '|' .. ppu_read(0x3F0D))
end
local rec, series = false, {}
local steps = {}
local function add(wait, fn, cond) steps[#steps + 1] = { wait = wait, fn = fn, cond = cond } end
local function loaded(room) return function() return rd8('rl_index') == room and rd8('tf_mode') == 0 end end
local function go(room, x, y, pad)                      -- through a Doorway into the Room `room`
  add(0, function() poke(x, y); pad_now = pad end, loaded(room))
  add(6, function() pad_now = 0 end)
end
local function press(mask) add(0, function() pad_now = mask end); add(2, function() pad_now = 0 end) end
add(40, function() snap('init') end)
go(3, 232, 152, 0x01)                                                        -- yard east -> armory
add(0, function() poke(56 - 6, 152) end)                                    -- rapid_fire, 30 rounds
add(8, function() snap('rapid') end)
add(400, function() snap('rapid_later') end)                                -- rounds do not run with the time
add(0, function() poke(104 - 6, 152) end)                                   -- buckshot, 10 uses (replaces rapid_fire)
add(8, function() snap('buck10') end)
for k = 9, 0, -1 do
  press(0x40)                                                                -- B: a spread, one use (the interval is 30 frames)
  add(100, function() snap('buck' .. k) end)                                -- the three bullets of a spread are gone by then (max_projectiles 3: one spread at a time)
end
press(0x40)                                                                  -- the Main_Weapon (a melee blade) swings: no count, no warning
add(20, function() snap('main') end)
go(0, 24, 152, 0x02)                                                         -- armory west -> yard
go(2, 112, 24, 0x80)                                                         -- a Full_Jump from plank D into the hole at column 7 -> tower
add(0, function() poke(40 - 6, 232 - 16) end)                               -- timed_burst, 20 seconds
add(8, function() snap('timed') end)
add(400, function() snap('timed_later') end)
add(0, function() wr8('wpn_tmp_type', 255); wr16('wpn_tmp_val', 0) end)         -- the time-limited weapon is dropped by a RAM write: the next steps are about Item_Ammo.
go(0, 112, 470, 0x00)                                                        -- tower down -> yard up
go(1, 24, 152, 0x02)                                                         -- yard west -> range east
add(0, function() wr8('ability_mask', 0x88); poke(296 - 6, 104 - 16) end)                                    -- dynamite_blast (its Item_Ammo is at its start value from the New Game)
add(8, function() snap('dyn_held') end)
press(0x20)                                                                  -- SELECT
add(6, function() snap('dyn_sel') end)
for k = 2, 0, -1 do
  press(0x40)
  add(100, function() snap('dyn' .. k) end)                                  -- the grenade is gone by then
end
add(0, function() rec = true end)
press(0x40)                                                                  -- no Item_Ammo: Ammo_Warning
add(8, function() snap('warn') end)
add(45, function() snap('warn_over') end)
add(10, function() rec = false; info('f_warn', table.concat(series, ',')) end)
-- Task 13A.12 (carried from 13A.7): the meter updates during an Ammo_Warning flash whatever the frame phase. Four rounds, each starting the empty press on another phase of playtest_frames & 3: SELECT back to
-- the empty dynamite, wait for the phase, press B (Ammo_Warning), note the phase of the first frame with wpn_warn > 0 (the flash events then fall on that phase every 4 frames), change the weapon state by a RAM
-- write (rapid_fire, 30 rounds; the Temporary_Weapons are in name order: buckshot 0, rapid_fire 1) and snap the line 12 frames later, still inside the 30 frame flash.
local warn_first, warn_phase = false, nil
for k = 0, 3 do
  press(0x20)                                                                -- SELECT: the dynamite with 0 left
  add(20, function() end, function() return rd16('playtest_frames') & 3 == k end)
  add(0, function() warn_first = true; warn_phase = nil end)
  press(0x40)
  add(3, function() snap('fl' .. k .. 'a'); wr8('wpn_tmp_type', 1); wr16('wpn_tmp_val', 30) end)
  add(12, function() snap('fl' .. k .. 'b'); info('ph_fl' .. k, tostring(warn_phase)); warn_first = false; wr8('wpn_tmp_type', 255); wr16('wpn_tmp_val', 0) end)
  add(50, function() end)                                                    -- the flash ends, the meter is the Main_Weapon's again
end
go(0, 736, 152, 0x01)                                                        -- range east -> yard west
go(2, 112, 24, 0x80)                                                         -- yard -> tower
add(0, function() poke(40 - 6, 40 - 16) end)                                -- melee_special
add(8, function() snap('pick_held') end)
press(0x20); add(6, function() snap('cycle1') end)                           -- dynamite (0 left), still in the cycle
press(0x20); add(6, function() snap('cycle2') end)                           -- melee_special
press(0x20); add(6, function() snap('cycle0') end)                           -- back to the Main_Weapon
add(0, function() finish() end)
-- a step waits `wait` frames, runs fn, and (when it has a cond) then waits until cond() is true
local idx, left, began = 1, nil, false
on_frame(function(f)
  if warn_first and not warn_phase and rd8('wpn_warn') > 0 then warn_phase = rd16('playtest_frames') & 3 end
  if rec then series[#series + 1] = ppu_read(0x3F0D) end
  for i = 0, 3 do wr8(sym('enemy_state') + i, 0) end                    -- part E2: the Rooms hold Enemies now; this test is about the HUD field, so the pool stays empty (no hits, no lag from the Enemies)
  if f > 9000 then expect_true('route finished in time', false, tostring(idx)); finish(); return true end
  local s = steps[idx]
  if not s then return true end
  if not began then left = s.wait; began = true end
  if left > 0 then left = left - 1; return end
  if left == 0 then left = -1; s.fn() end
  if s.cond and not s.cond() then return end
  idx = idx + 1; began = false
end)
