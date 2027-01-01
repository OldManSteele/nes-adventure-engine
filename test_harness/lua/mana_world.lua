-- Task 28.6: the shared Mana pool in the game ROM of games/mana_world (test_mana.py). The script is one coroutine that waits frame by frame; every value it records goes out with info(key, value).
-- Prelude from the test: MODE ('spells' or 'regen'), SLOT_SIZE (two Save_Records, bytes), ITEM_BIG, ITEM_CRYSTAL, ITEM_POTION (the Item ids of items.yaml sorted by name), BAR_X, BAR_Y, BAR_W (the mana_bar),
-- MAX_FRAMES (the run limit). Pads: the harness feeds pad_now each frame. PRG-RAM starts erased (run_rom save_ram); emu.reset() stands for the power cycle (crt0 clears the CPU RAM, the PRG-RAM stays).
-- MODE 'spells': title, START (New Game), settle on the floor of Room `start` (Mana 30 of 50). Records: start Mana and maximum and the HUD bar Tiles; the Main_Weapon press (arc_*: Mana unchanged, a Swing begins);
--   SELECT, then the spells firebolt (5), frost_nova (12) fired (f1, f2, f3: Mana before and after, wpn_since_shot after, the HUD bar); thunder (20) with 8 Mana (f4: refused, Ammo_Warning, Main_Weapon equipped);
--   Items poked into the pool at the Player (the real item_collect path): mana_potion, big_potion (capped), mana_crystal (maximum + 10), big_potion again; a levitate hover (R57.5: Mana at every frame of the
--   hover); frost_nova fired with a spell selected, a save request (sv_req), reset, CONTINUE: Mana, maximum and wpn_sel after the load, and the Save_Slot bytes before the reset.
-- MODE 'property': STEPS random steps (SELECT, fire, pickups); "mana,max,sel" after each, and the invariant 0 <= Mana <= maximum checked in every frame (viol counts the frames that break it).
-- MODE 'regen': the Mana starts at 0 (the test's copy of the project has regen_frames). Per frame from the title on: samples "fl_phase,fd_phase,tf_mode,paused,mana" in `trace`; gameplay, the cap at the maximum (poked
--   to max - 2), a pause (START) for 60 frames, a walk into the Doorway east (a Transition_Scroll: Mana must stay).
local START, RIGHT, A, B, SELECT = 0x10, 0x01, 0x80, 0x40, 0x20
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function px() return rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) end
local function py() return rd8(sym('ph_y') + 1) + 256 * rd8(sym('ph_y') + 2) end
local function mana() return rd8('wpn_mana') end
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
local function hex(addr, n) local t = {} for i = 0, n - 1 do t[#t + 1] = string.format('%02x', rd8(addr + i)) end return table.concat(t) end
local function bar()
  local t = {}
  for i = 0, BAR_W - 1 do t[#t + 1] = ppu_read(0x2000 + BAR_Y * 32 + BAR_X + i) end
  return table.concat(t, ',')
end
local function rec(k, v) info(k, v) end
local lag, frames = 0, 0
local hud_max, hud_mana_max, hud_t0, hud_mn0, hud_mm0 = 0, 0, nil, 0, 0
local hud_costs = {}
local trace = {}
emu.addMemoryCallback(function() hud_t0 = cycles(); hud_mn0 = rd8('hud_mn'); hud_mm0 = rd8('hud_mm') end, emu.callbackType.exec, sym('hud_update'))
emu.addMemoryCallback(function()
  if not hud_t0 then return end
  local c = cycles() - hud_t0
  if c > hud_max then hud_max = c end
  if rd8('hud_mn') ~= hud_mn0 or rd8('hud_mm') ~= hud_mm0 then
    if c > hud_mana_max then hud_mana_max = c end                 -- a pass in which the Mana bar was queued
    local whole = rd8('hud_mm') ~= hud_mm0                          -- the maximum changed: the whole bar (the first draw after a load, a raised maximum)
    hud_costs[#hud_costs + 1] = c .. (whole and 'W' or 'P') .. '@' .. frames
  end
  hud_t0 = nil
end, emu.callbackType.exec, sym('hud_update_end'))
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local function press(mask, n) pad_now = mask; wait(n or 1); pad_now = 0 end
local function title_start()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  rec('title_rec_' .. (REST or 0), rd8('fl_rec'))
  press(START, 3)
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
end
local function settle(n)
  local g = 0
  while g < n do tick(); if rd8('ph_state') == 0 then g = g + 1 else g = 0 end end
end
local function give(id)
  local s = 0
  while s < 6 and rd8(sym('item_id') + s) ~= 0xFF do s = s + 1 end
  local x, y = px() + 4, py() + 8
  wr8(sym('item_id') + s, id); wr8(sym('item_fl') + s, 2); wr8(sym('item_cf') + s, 0xFF)
  wr8(sym('item_xlo') + s, x & 255); wr8(sym('item_xhi') + s, x >> 8); wr8(sym('item_ylo') + s, y & 255); wr8(sym('item_yhi') + s, y >> 8)
  wr8(sym('item_tlo') + s, 0); wr8(sym('item_thi') + s, 0)
  wait(4)
  return rd8(sym('item_id') + s) == 0xFF
end
local function fire(label)
  local before = mana()
  press(B, 1); wait(2)
  rec(label .. '_before', before); rec(label .. '_after', mana()); rec(label .. '_since', rd8('wpn_since_shot'))
  rec(label .. '_sel', rd8('wpn_sel')); rec(label .. '_warn', rd8('wpn_warn')); rec(label .. '_swing', rd8('wpn_swing_phase'))
  wait(3); rec(label .. '_bar', bar())
  wait(30)
end
local function select_next(label)
  press(SELECT, 1); wait(2); rec(label, rd8('wpn_sel'))
end
local function spells()
  title_start(); settle(30)
  rec('mana0', mana()); rec('max0', rd8('wpn_mana_max')); rec('bar0', bar()); rec('ph_state0', rd8('ph_state'))
  fire('arc')                                           -- the Main_Weapon: no Mana
  select_next('sel1'); fire('f1'); fire('f2')             -- firebolt: 30 -> 25 -> 20
  select_next('sel2')
  local idle = 0                                        -- R56.7: with a spell selected and the Mana unchanged the HUD queues nothing (hud_units: the units queued by the last hud_update)
  for _ = 1, 30 do tick(); idle = idle + rd8('hud_units') end
  rec('idle_units', idle)
  fire('f3')                                            -- frost_nova: 20 -> 8
  select_next('sel3'); fire('f4')                       -- thunder (20) with 8 Mana: refused
  rec('after_refusal_sel', rd8('wpn_sel'))
  rec('potion_taken', give(ITEM_POTION) and 1 or 0); wait(3); rec('potion_mana', mana()); rec('potion_bar', bar())       -- 8 + 20
  rec('big_taken', give(ITEM_BIG) and 1 or 0); wait(3); rec('big_mana', mana()); rec('big_max', rd8('wpn_mana_max')); rec('big_bar', bar())   -- capped at 50
  rec('crystal_taken', give(ITEM_CRYSTAL) and 1 or 0); wait(3); rec('crystal_mana', mana()); rec('crystal_max', rd8('wpn_mana_max')); rec('crystal_bar', bar())   -- maximum 60, Mana 50
  rec('big2_taken', give(ITEM_BIG) and 1 or 0); wait(3); rec('big2_mana', mana()); rec('big2_bar', bar())             -- 60
  -- R57.5: a levitate hover spends no Mana
  local base, changes, hover_max, hover_steps = mana(), 0, 0, 0
  press(A, 12); wait(2)
  pad_now = A
  for _ = 1, 28 do
    tick()
    local t = rd8('ph_lev_charge')
    if (rd8('ph_flags') // 16) % 2 == 1 then hover_steps = hover_steps + 1 end
    if (rd8('ph_flags') // 16) % 2 == 1 and t > hover_max then hover_max = t end
    if mana() ~= base then changes = changes + 1 end
  end
  pad_now = 0
  rec('hover_base', base); rec('hover_steps', hover_steps); rec('hover_max_t', hover_max); rec('hover_changes', changes); rec('hover_after', mana())
  wait(60); settle(20)
  select_next('sel_a')                                  -- a spell is selected when the record is written
  select_next('sel_b')
  rec('pre_sel', rd8('wpn_sel'))
  fire('f5')                                            -- 60 - 12 = 48 (frost_nova is position 2)
  select_next('sel_c')
  rec('pre_sel2', rd8('wpn_sel')); rec('pre_mana', mana()); rec('pre_max', rd8('wpn_mana_max'))
  wr8('ph_lev_charge', 3); wr8('sv_req', 1); wait(6)
  rec('slot', hex(0x6000, SLOT_SIZE))
  pad_now = 0; REST = 1; emu.reset()
  title_start(); settle(20)
  rec('cont_charge', rd8('ph_lev_charge'))                -- task 31.3 (R57.9): CONTINUE gives a full charge (30 frames here; the charge was poked to 3 before the reset)
  rec('cont_mana', mana()); rec('cont_max', rd8('wpn_mana_max')); rec('cont_sel', rd8('wpn_sel')); rec('cont_bar', bar()); rec('cont_main', rd8('wpn_main'))
  wait(3); rec('cont_bar2', bar())
end
local function regen()
  -- the title and the New Game fade are sampled by the on_frame hook below (always); this part only drives the pad
  title_start(); rec('gameplay_start_frame', #trace); settle(30)
  wait(60)
  wr8('wpn_mana', rd8('wpn_mana_max') - 2); rec('cap_poke', mana()); wait(100)       -- reaches the maximum, stays there
  rec('cap_mana', mana())
  wr8('wpn_mana', 0); wait(50)
  rec('pause_from', #trace); pad_now = START; wait(1); pad_now = 0; wait(60)
  rec('pause_paused', rd8('ph_paused')); pad_now = START; wait(1); pad_now = 0; wait(2)
  rec('pause_to', #trace); wait(40)
  local n = 0
  while n < 1500 and rd8('rl_index') == 0 do
    pad_now = RIGHT | ((n % 50 < 20) and A or 0)           -- walk right, a jump every 50 frames (the brick step in the Room)
    tick(); n = n + 1
  end
  rec('walk_frames', n); rec('walk_room', rd8('rl_index'))
  pad_now = 0; wait(60)
end
local viol, mana_min, mana_top, max_top = 0, 255, 0, 0
local function property()
  -- R56.9: STEPS (the test's list) 0 SELECT, 1 fire (B), 2 mana_potion, 3 big_potion, 4 mana_crystal; after each step "mana,max,sel" goes to `prop`, and every frame checks 0 <= Mana <= maximum
  title_start(); settle(30)
  local out = {}
  for i = 1, #STEPS do
    local k = STEPS[i]
    if k == 0 then press(SELECT, 1); wait(2)
    elseif k == 1 then press(B, 1); wait(33)
    elseif k == 2 then give(ITEM_POTION); wait(2)
    elseif k == 3 then give(ITEM_BIG); wait(2)
    else give(ITEM_CRYSTAL); wait(2) end
    out[#out + 1] = string.format('%d,%d,%d', mana(), rd8('wpn_mana_max'), rd8('wpn_sel'))
  end
  rec('prop', table.concat(out, ';'))
  wait(3); rec('prop_bar', bar())
end
local co = coroutine.create(function() if MODE == 'spells' then spells() elseif MODE == 'property' then property() else regen() end end)
local finished = false
local function finish_all()
  if finished then return true end
  finished = true
  rec('lag', lag); rec('viol', viol); rec('mana_min', mana_min); rec('mana_top', mana_top); rec('max_top', max_top); rec('hud_max', hud_max); rec('hud_mana_max', hud_mana_max); rec('hud_costs', table.concat(hud_costs, ','))
  rec('trace', table.concat(trace, ';'))
  finish()
  return true
end
on_frame(function(f)
  frames = frames + 1
  if rd8('lag_flag') ~= 0 then lag = lag + 1 end
  local mv, mx = mana(), rd8('wpn_mana_max')
  if mv > mx then viol = viol + 1 end
  if mv < mana_min then mana_min = mv end
  if mv > mana_top then mana_top = mv end
  if mx > max_top then max_top = mx end
  if MODE == 'regen' then trace[#trace + 1] = string.format('%d,%d,%d,%d,%d', rd8('fl_phase'), rd8('fd_phase'), rd8('tf_mode'), rd8('ph_paused'), mana()) end
  if f > MAX_FRAMES then expect_true('script finished in time', false, 'frame ' .. f); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('script error', false, tostring(err)); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
end)
