-- Task 13.3 parts F1 and F2: the arena ROM draws every Sprite with the OAM builder (oam_build.s): the Player, the Player projectiles and the Swing, the Enemies, the Enemy projectiles, the pickups, the Grapple_Point rings
-- and the explosion. Controller input and the Player's
-- position for the Room changes only (as arena_shots.lua). Every frame: at the entry of `oam_build` the state that the builder reads (`st_<n>`: tf_mode, rl_type, rl_cam, ph_x, ph_y, ph_flags, ph_state, ph_vx, ph_land,
-- ph_inv, playtest_frames, tx_px, tx_py, rl_index, the flicker counter, the 8 projectile slots, the 4 Enemy_Pool entries, tx_oam_first and tx_oam_count, then part F2: the Swing's box (ob_swing, 6 bytes), the pickups (ob_pickups: the address and
-- the number of records, pk_mask, 8 records of x, y and the letter Tile) and the explosion (the blast_t that oam_build gets in A and X: x, y, t)) and, when the builder is done, the OAM entries 0 to 63 (`oam_<n>`).
-- ROUTE 'C' and 'D' (part F2): the lasso Room with every category forced busy at the entry of every build (4 Enemies, 8 projectiles, a Swing box of 6 Tiles, the 3 pickups of the armory's records, an explosion at t 6; the 2 rings are the Room's): C on the
-- ROM as built, D on a ROM whose Sprite_Budget rows are smaller than the demand (the test patches them), so that every category flickers.
-- ROUTE (prepended by the test) 'A': the yard (a forward shot of rapid_fire, given by a RAM write, at the walker), the cellar (Enemies and Enemy shots) until 360 frames, the tower and back to the yard (a Transition_Scroll and fades on
-- the way); 'B': the cellar only for 420 frames. The Player's Health is kept up in the cellar. Used by test_sprites_arena.py (RAPID_ROW, the rapid_fire Temporary_Weapon row, is prepended).
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local CPUMEM = emu.memType.nesMemory
local function poke(x, y)
  wr8('ph_x', 0); wr16(sym('ph_x') + 1, x); wr8('ph_y', 0); wr16(sym('ph_y') + 1, y)
  wr16('ph_vx', 0); wr16('ph_vy', 0)
end
local n, cur = 0, nil
-- oam_build is in code bank 6; its cold part runs in code bank 0 at $8000 addresses too, so a hook checks that bank 6 is mapped (as arena_cycles.lua does)
local function bank6() return rd8('bank_r6') == 6 end
local FORCE = false
local function enemy(i, def, x, y, flags)
  local function w(name, v) wr8(sym(name) + i, v) end
  w('enemy_def', def); w('enemy_state', 0x40); w('enemy_timer', 0); w('enemy_xf', 0); w('enemy_xl', x & 255)
  w('enemy_xyhi', ((x >> 8) & 15) | (((y >> 8) & 15) << 4)); w('enemy_yf', 0); w('enemy_yl', y & 255)
  w('enemy_vyl', 0); w('enemy_vyh', 0); w('enemy_health', 3); w('enemy_flags', flags); w('enemy_place', 0); w('enemy_hit', 0)
  w('enemy_aphase', 0); w('enemy_atimer', 0)
  for k = 0, 7 do wr8(sym('enemy_astate') + i * 8 + k, 0) end
end
local function force_everything(blast)
  local cam = rd16('rl_cam')
  for i = 0, 3 do enemy(i, i % 2, cam + 20 + 40 * i, 140, i % 2) end
  for k = 0, 7 do
    local x, y = (cam + 30 + 24 * k) * 16, (60 + 8 * (k % 4)) * 16
    wr8(sym('proj_kind') + k, 1); wr8(sym('proj_xlo') + k, x & 255); wr8(sym('proj_xhi') + k, x >> 8); wr8(sym('proj_ylo') + k, y & 255); wr8(sym('proj_yhi') + k, y >> 8)
  end
  local box = sym('ob_swing')                                   -- x 100, y 60 (Playfield pixels), 20 by 16: 6 Tiles
  for i, v in ipairs({ 100, 0, 60, 0, 20, 16 }) do emu.write(box + i - 1, v, CPUMEM) end
  local pk = sym('ob_pickups')                                  -- the three records of the armory (the table is sorted by Room: yard 0, range 1, tower 2, armory 3)
  local first = sym('pickup_table') + 3 * 8
  emu.write(pk, first & 255, CPUMEM); emu.write(pk + 1, first >> 8, CPUMEM); emu.write(pk + 2, 3, CPUMEM)
  wr8('pk_mask', 0)
  local cx, cy = cam + 128, 110                                 -- the explosion's center, t 6
  for i, v in ipairs({ cx & 255, cx >> 8, cy & 255, cy >> 8, 6 }) do emu.write(blast + i - 1, v, CPUMEM) end
end
on_exec('oam_build', function()
  if not bank6() then return end
  local st = emu.getState()
  local blast = st['cpu.a'] | (st['cpu.x'] << 8)
  if FORCE and rd8('tf_mode') == 0 then force_everything(blast) end
  local t = { rd8('tf_mode'), rd8('rl_type'), rd16('rl_cam'), rd16(sym('ph_x') + 1), rd16(sym('ph_y') + 1), rd8('ph_flags'), rd8('ph_state'), rd16('ph_vx'), rd8('ph_land'), rd8('ph_inv'),
              rd16('playtest_frames'), rd16('tx_px'), rd16('tx_py'), rd8('rl_index'), rd8('oam_flicker') }
  for i = 0, 7 do
    t[#t + 1] = rd8(sym('proj_kind') + i); t[#t + 1] = rd8(sym('proj_xlo') + i); t[#t + 1] = rd8(sym('proj_xhi') + i); t[#t + 1] = rd8(sym('proj_ylo') + i); t[#t + 1] = rd8(sym('proj_yhi') + i)
  end
  for i = 0, 3 do
    t[#t + 1] = rd8(sym('enemy_state') + i); t[#t + 1] = rd8(sym('enemy_def') + i); t[#t + 1] = rd8(sym('enemy_xl') + i); t[#t + 1] = rd8(sym('enemy_xyhi') + i)
    t[#t + 1] = rd8(sym('enemy_yl') + i); t[#t + 1] = rd8(sym('enemy_flags') + i)
  end
  t[#t + 1] = rd8('tx_oam_first'); t[#t + 1] = rd8('tx_oam_count')
  for i = 0, 5 do t[#t + 1] = emu.read(sym('ob_swing') + i, CPUMEM) end
  local ptr = emu.read(sym('ob_pickups'), CPUMEM) | (emu.read(sym('ob_pickups') + 1, CPUMEM) << 8)
  t[#t + 1] = ptr; t[#t + 1] = emu.read(sym('ob_pickups') + 2, CPUMEM); t[#t + 1] = rd8('pk_mask')
  for i = 0, 7 do                                                     -- the records the builder may read: x, y, the letter Tile
    local r = ptr + 8 * i
    t[#t + 1] = emu.read(r + 1, CPUMEM) | (emu.read(r + 2, CPUMEM) << 8); t[#t + 1] = emu.read(r + 3, CPUMEM) | (emu.read(r + 4, CPUMEM) << 8); t[#t + 1] = emu.read(r + 7, CPUMEM)
  end
  t[#t + 1] = emu.read(blast, CPUMEM) | (emu.read(blast + 1, CPUMEM) << 8); t[#t + 1] = emu.read(blast + 2, CPUMEM) | (emu.read(blast + 3, CPUMEM) << 8); t[#t + 1] = emu.read(blast + 4, CPUMEM)
  cur = table.concat(t, ',')
end)
on_exec('oam_build_done', function()
  if cur == nil or not bank6() then return end
  n = n + 1
  local o = {}
  for k = 0, 255 do o[#o + 1] = emu.read(sym('oam_buf') + k, CPUMEM) end
  info('st_' .. n, cur)
  info('oam_' .. n, table.concat(o, ','))
  cur = nil
end)
local steps = {}
local function add(wait, fn, cond) steps[#steps + 1] = { wait = wait, fn = fn, cond = cond } end
local function loaded(room) return function() return rd8('rl_index') == room and rd8('tf_mode') == 0 end end
local function go(room, x, y, pad)
  add(0, function() poke(x, y); pad_now = 0 end)
  add(6, function() pad_now = pad end, loaded(room))
  add(2, function() pad_now = 0 end)
end
local function wait_frames(count)
  local k = 0
  add(0, function() k = 0 end)
  add(0, function() end, function() wr8('ph_health', 50); k = k + 1; return k >= count end)
end
add(20, function() end, loaded(0))
if ROUTE == 'C' or ROUTE == 'D' then
  go(3, 232, 152, 0x01)                                        -- yard east -> armory
  go(5, 232, 152, 0x01)                                        -- armory east -> lasso (a Fade_Transition)
  add(0, function() poke(48, 152) end)
  add(40, function() wr8('ph_health', 50); poke(48, 152) end)
  add(0, function() FORCE = true end)
  wait_frames(300)
  add(0, function() FORCE = false end)
elseif ROUTE == 'E' then
  -- the yard Door `gate` (x 192 to 207) with the Player facing left (the Sprite is drawn over the Door, decision 11): face left, stand at x 186, press up (the cellar loads), then run in the cellar
  add(0, function() poke(196, 152); pad_now = 0x02 end)
  add(3, function() pad_now = 0 end)
  add(0, function() poke(186, 152) end)
  add(4, function() end)
  go(4, 186, 152, 0x08)
  wait_frames(310)
elseif ROUTE == 'A' then
  add(0, function() wr8('wpn_tmp_type', RAPID_ROW); wr16('wpn_tmp_val', 30) end)          -- rapid_fire rounds: the Main_Weapon is a melee blade
  add(0, function() pad_now = 0x01 end)
  add(2, function() pad_now = 0 end)
  add(1, function() pad_now = 0x40 end)
  add(2, function() pad_now = 0 end)
  wait_frames(60)
  go(4, 186, 152, 0x08)                                        -- the cellar (a Door: fade out, fade in)
  wait_frames(360)
  add(0, function() poke(106, 152); pad_now = 0 end)
  add(6, function() pad_now = 0x08 end, loaded(0))             -- the cellar's Door -> yard
  add(2, function() pad_now = 0 end)
  go(2, 112, 24, 0x80)                                         -- a Full_Jump from plank D into the hole at column 7 -> tower (Vertical_Scrolling)
  wait_frames(60)
  go(0, 112, 470, 0x00)                                        -- tower bottom -> yard (a Transition_Scroll)
  add(0, function() pad_now = 0x02 end)
  wait_frames(40)
else
  go(4, 186, 152, 0x08)
  wait_frames(420)
end
add(0, function() finish() end)
local idx, left, began = 1, nil, false
on_frame(function(f)
  if f > 4000 then expect_true('route finished in time', false, tostring(idx)); finish(); return true end
  local s = steps[idx]
  if not s then return true end
  if not began then left = s.wait; began = true end
  if left > 0 then left = left - 1; return end
  if left == 0 then left = -1; s.fn() end
  if s.cond and not s.cond() then return end
  idx = idx + 1; began = false
end)
