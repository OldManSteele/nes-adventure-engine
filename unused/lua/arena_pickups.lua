-- Task 10.7 parts C and E1: pickups of the arena ROM. A sequence of steps over frames: the Player is put on a pickup (Room pixels, the top left of the Sprite), a few frames run, and the weapon state,
-- the collected bits (pk_mask) and the pickup Tiles in the OAM are written as `info` lines (step_<name> = type,val,sel,mask,tiles,ammo0,ammo1,room,loads; tiles = the letter Tiles of the drawn pickups joined by '/'). The Player walks from Room to Room
-- through the Doorways (put next to the Doorway, direction held) or, for the tower, jumps from plank D of the yard into the hole at column 7. Route: yard, armory (rapid_fire, buckshot, lasso), yard,
-- armory again (the bits are cleared), yard, range (dynamite_blast), yard, tower (timed_burst, melee_special). Used by test_arena_pickups.py.
-- Engine fix list item 5: on entering the armory, the range and the tower, `tiles_<step>` = y/tile of every OAM entry that is a pickup (task 13.3 part F2: the builder draws them in the drops and Items category,
-- compact behind the other categories, so they are found by their palette 2 and a letter Tile $41 to $5A).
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
local function pickups()                               -- the pickup entries (palette 2, a letter Tile) of the whole OAM, in OAM order: y/tile
  local t = {}
  for n = 0, 63 do
    local a = sym('oam_buf') + n * 4
    local y, tile, attr = emu.read(a, emu.memType.nesMemory), emu.read(a + 1, emu.memType.nesMemory), emu.read(a + 2, emu.memType.nesMemory)
    if y ~= 0xFF and (attr & 3) == 2 and tile >= 0x41 and tile <= 0x5A then t[#t + 1] = y .. '/' .. tile end
  end
  return t
end
local function snap(name)
  local t = pickups()
  info('tiles_' .. name, table.concat(t, ' '))
  local tiles = {}
  for _, e in ipairs(t) do tiles[#tiles + 1] = e:match('/(%d+)') end
  info('step_' .. name, table.concat({ rd8('wpn_tmp_type'), rd16('wpn_tmp_val'), rd8('wpn_sel'), rd8('pk_mask'), table.concat(tiles, '/'),
    rd8(sym('wpn_ammo')), rd8(sym('wpn_ammo') + 1), rd8('rl_index'), rd8('rl_loads') }, ','))
end
local steps = {}
local function add(wait, fn, cond) steps[#steps + 1] = { wait = wait, fn = fn, cond = cond } end
local function loaded(room) return function() return rd8('rl_index') == room and rd8('tf_mode') == 0 end end
local function go(room, x, y, pad)                      -- through a Doorway into the Room `room`
  add(0, function() poke(x, y); pad_now = pad end, loaded(room))
  add(6, function() pad_now = 0 end)
end
local function collect(name, x, y)                       -- put the Player on a pickup (x, y of the pickup), snapshot 4 frames later
  add(0, function() poke(x - 6, y - 16) end)
  add(4, function() snap(name) end)
end
-- Decision 24: collecting a Special_Item grants its Ability. SELECT (controller input, 2 frames down, 2 up) is pressed until `want` is the wpn_sel, then `sel_<name>` = ability_mask, wpn_sel, presses
-- is written (want = nil: no record) and the Weapon is cycled back to the Main_Weapon so that the later steps see wpn_sel 0.
local function cycle(name, want)
  local n, phase = 0, 0
  add(0, function() n = 0; phase = 0 end, function()
    phase = phase + 1
    if phase == 1 then pad_now = 0x20
    elseif phase == 3 then pad_now = 0
    elseif phase == 5 then
      n = n + 1
      local target = want or 0
      if rd8('wpn_sel') == target or n >= 6 then
        if name then info('sel_' .. name, rd16('ability_mask') .. ',' .. rd8('wpn_sel') .. ',' .. n) end
        return true
      end
      phase = 0
    end
    return false
  end)
end
add(30, function() end)
go(3, 232, 152, 0x01)                                   -- yard east -> armory
add(0, function() snap('armory_first') end)
collect('rapid', 56, 168); collect('buck', 104, 168); collect('lasso', 152, 168); cycle('lasso', 3); cycle(nil, 0); collect('again', 56, 168)
go(0, 24, 152, 0x02)                                    -- armory west -> yard
add(0, function() snap('yard_enter') end)
go(3, 232, 152, 0x01)                                   -- yard east -> armory (a new load: the bits are cleared)
add(0, function() snap('armory_enter') end)
collect('again_rapid', 56, 168)
go(0, 24, 152, 0x02)
go(1, 24, 152, 0x02)                                    -- yard west -> range east
add(0, function() snap('range_enter') end)
add(0, function() poke(240, 88) end)                    -- Minibosses and homing removed: wisp (x 560) was the pickup in view on entering; stand 56 px left of dynamite_blast so that it is in view
add(40, function() poke(240, 88); snap('range_dyn') end)
collect('dyn', 296, 104); cycle('dyn', 1); cycle(nil, 0)
go(0, 736, 152, 0x01)                                   -- range east -> yard west
add(0, function() poke(112, 24); pad_now = 0 end)       -- fix pass H1: the yard walker (then at x 32, x 170 since item 14 of task 10.8a) met the Player at the range Doorway (x 16); stand on plank D first
add(30, function() end)
go(2, 112, 24, 0x80)                                    -- a Full_Jump from plank D into the hole at column 7 -> tower
add(0, function() snap('tower_enter') end)
add(0, function() poke(100, 120) end)                   -- engine fix list item 5: up the tower so that both pickups (y 40 and 232) are on the screen for tiles_tower_mid
add(40, function() poke(100, 120); snap('tower_mid') end)
collect('timed', 40, 232); collect('melee', 40, 40); cycle('melee', 2); cycle(nil, 0)
add(0, function() finish() end)
local idx, left, began = 1, nil, false
on_frame(function(f)
  if f > 6000 then expect_true('route finished in time', false, tostring(idx)); finish(); return true end
  local s = steps[idx]
  if not s then return true end
  if not began then left = s.wait; began = true end
  if left > 0 then left = left - 1; return end
  if left == 0 then left = -1; s.fn() end
  if s.cond and not s.cond() then return end
  idx = idx + 1; began = false
end)
