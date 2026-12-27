-- Task 28.9: the Desk, the Teleport_Menu, the Save and the teleport in the game ROM of games/study_world (test_studies.py, test_study_world.py). One coroutine that waits frame by frame; every value goes out with info(key, value).
-- Prelude from the test: MODE ('main', 'walk' or 'property'), SLOT_SIZE (two Save_Records, bytes), TEXT_SAVE, TEXT_TELEPORT, TEXT_FIRST (pop_text ids, config_generated.h), PLAN (property: the steps, see there), MAX_FRAMES.
-- Pads: the harness feeds pad_now each frame. PRG-RAM starts erased (run_rom save_ram); emu.reset() stands for the power cycle (CONTINUE). The Studies are the Rooms 0 to 3 (study_a to study_d), the Desk of each at x 128, y 152;
-- the walk goes through the real Doorways (a to b a Transition_Scroll, b to c across the two Areas a Fade_Transition, c to d a scroll).
local START, UP, DOWN, LEFT, RIGHT, A, B, SELECT = 0x10, 0x08, 0x04, 0x02, 0x01, 0x80, 0x40, 0x20
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function px() return rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) end
local function py() return rd8(sym('ph_y') + 1) + 256 * rd8(sym('ph_y') + 2) end
local function hex(addr, n) local t = {} for i = 0, n - 1 do t[#t + 1] = string.format('%02x', rd8(addr + i)) end return table.concat(t) end
local function rec(k, v) info(k, v) end
local function slot() return hex(0x6000, SLOT_SIZE) end
local function pos() return string.format('%d,%d,%d', rd8('rl_index'), px(), py()) end
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local function press(mask, n) pad_now = mask; wait(n or 1); pad_now = 0 end
-- accumulators of on_frame (reset by `reset_watch`)
local lag, frames, sv_seen = 0, 0, 0
local ph_seen, fl_seen, tf_seen, busy_seen = 0, 0, 0, 0
local pmin_x, pmax_x, pmin_y, pmax_y = 99999, -1, 99999, -1
local function reset_watch()
  ph_seen, fl_seen, tf_seen, busy_seen = 0, 0, 0, 0
  pmin_x, pmax_x, pmin_y, pmax_y = 99999, -1, 99999, -1
end
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 and rd8('ph_state') == 0 end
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
-- Walk (the real Doorways) to the Desk of Study j and stand still on it (x 124 to 132 for 8 frames).
local function walk_to(j)
  local stable, guard = 0, 0
  while stable < 8 and guard < 4000 do
    guard = guard + 1
    if not ready() then
      pad_now = 0; stable = 0; tick()
    else
      local r, x = rd8('rl_index'), px()
      if r == j then
        if x < 124 then pad_now = RIGHT; stable = 0
        elseif x > 132 then pad_now = LEFT; stable = 0
        else pad_now = 0; stable = stable + 1 end
      elseif r < j then pad_now = RIGHT; stable = 0
      else pad_now = LEFT; stable = 0 end
      tick()
    end
  end
  pad_now = 0
  return guard
end
-- The menu. pp_state 2 is PP_HOLD (the band is drawn), pp_r 2 to 4 is a redraw of the two text rows, 5 its end.
local open_frozen = 0
local function open_menu()
  press(UP, 2)
  local f, fz = 2, nil
  while rd8('pp_state') ~= 2 and f < 300 do tick(); f = f + 1; if not fz and rd8('ph_state') == 7 then fz = f end end
  open_frozen = fz or 0
  wait(1)
  return f
end
local function menu_press(mask)
  press(mask, 2)
  local f, seen = 2, false
  while f < 40 do
    local r = rd8('pp_r')
    if r >= 2 and r <= 4 then seen = true elseif seen and r == 5 then break end
    if not seen and f > 8 then break end
    tick(); f = f + 1
  end
  wait(1)
  return seen and f or 0
end
local function wait_closed()
  local f = 0
  while (rd8('popup_busy') ~= 0 or rd8('pp_state') ~= 0 or rd8('ph_state') == 7) and f < 400 do tick(); f = f + 1 end
  return f
end
local function wait_ready()
  local f = 0
  while not ready() and f < 800 do tick(); f = f + 1 end
  wait(2)
  return f
end
local function text() return rd8('pp_text') end
local function state_line()
  local a = sym('wpn_ammo')
  return string.format('%d,%d,%d,%d,%d,%d,%d', rd8('ph_health'), rd8('wpn_mana'), rd8(a), rd8(a + 1), rd8(a + 2), rd8('wpn_tmp_type'), rd8('defeated_flags'))
end
local function rs_line() return string.format('%d,%d,%d', rd8('rs_room'), rd16('rs_x'), rd16('rs_y')) end
-- The TELEPORT list, read at an open menu with the cursor on SAVE: down to TELEPORT, A, then Right until the first text comes again. Leaves the menu as it was (cursor on SAVE).
local function list_texts()
  menu_press(DOWN)
  menu_press(A)
  local out = {}
  if text() >= TEXT_FIRST then
    local first = text()
    out[1] = first
    for _ = 1, 20 do
      menu_press(RIGHT)
      if text() == first then break end
      out[#out + 1] = text()
    end
    menu_press(B)                     -- back to the first menu text (TELEPORT)
  end
  menu_press(UP)                      -- cursor on SAVE
  return table.concat(out, ',')
end
-- A teleport from an open menu with the cursor on SAVE: to Study j (the list is cycled with Right until its text shows).
local function teleport_to(j)
  menu_press(DOWN); menu_press(A)
  local g = 0
  while text() ~= TEXT_FIRST + j and g < 20 do menu_press(RIGHT); g = g + 1 end
  local ok = (text() == TEXT_FIRST + j)
  reset_watch()
  local m0, s0 = rd8('mu_seq'), sv_seen
  local f0 = frames
  press(A, 2)
  wait_ready()
  return { mu = (rd8('mu_seq') - m0) % 256, sv = sv_seen - s0, frames = frames - f0, ph = ph_seen, fl = fl_seen, tf = tf_seen, busy = busy_seen, ok = ok }
end
local function tele_rec(k, t)
  rec(k, string.format('%d,%d,%d,%d,%d,%d,%d', t.mu, t.sv, t.frames, t.ph, t.fl, t.tf, t.busy))
end

local function walk_mode()
  title_start(); settle(20)
  rec('slot_new', slot())
  walk_to(3); rec('slot_d', slot()); rec('pos_d', pos())
  walk_to(0); rec('slot_a', slot()); rec('pos_a', pos())
  walk_to(2); rec('slot_c', slot())
  walk_to(1); rec('slot_b', slot())
  rec('sv_seen', sv_seen)
end

local function main()
  title_start(); settle(20)
  rec('slot_new', slot())
  rec('start_state', state_line())
  -- an Up press away from a Desk: nothing opens; cycles of desk_use measured at its entry and the return address (banked wrapper not included)
  local t0, ret, ret_hook = nil, nil, false
  local up_cost = {}
  local armed = false
  emu.addMemoryCallback(function()
    if not armed then return end
    armed = false
    local sp = emu.getState()['cpu.sp']
    ret = rd8(0x100 + sp + 1) + 256 * rd8(0x100 + sp + 2) + 1
    t0 = cycles()
    if not ret_hook then
      ret_hook = true
      emu.addMemoryCallback(function()
        if t0 then up_cost[#up_cost + 1] = cycles() - t0; t0 = nil end
      end, emu.callbackType.exec, ret)
    end
  end, emu.callbackType.exec, sym('desk_use'))
  walk_to(0)
  pad_now = LEFT; wait(40); pad_now = 0; wait(10)                  -- away from the Desk (x about 70)
  rec('away_pos', pos())
  armed = true
  press(UP, 2); wait(30)
  armed = false
  rec('away_busy', rd8('popup_busy')); rec('away_state', rd8('ph_state')); rec('away_cost', table.concat(up_cost, ','))
  walk_to(0)
  -- in the air at the Desk: Up opens nothing
  press(A, 1); wait(6)
  rec('air_state', rd8('ph_state'))
  press(UP, 1); wait(10)
  rec('air_busy', rd8('popup_busy'))
  settle(20)
  walk_to(0)
  -- the first menu: freeze, cursor, B
  local pre = pos()
  local f_open = open_menu()
  rec('open_frames', f_open); rec('open_frozen_at', open_frozen); rec('open_text', text()); rec('open_state', rd8('ph_state')); rec('lag_open', lag)
  reset_watch()
  pad_now = RIGHT; wait(40); pad_now = 0
  rec('freeze_x', string.format('%d,%d,%d,%d', pmin_x, pmax_x, pmin_y, pmax_y)); rec('freeze_pre', pre)
  local function nts() local t = {} for i = 0, 4095 do t[#t + 1] = string.format('%02x', ppu_read(0x2000 + i)) end return table.concat(t) end
  wait(3); rec('nt_save', nts())                                  -- the nametables with the cursor on SAVE (the redraw must replace the text rows, not add rows)
  local f_down = menu_press(DOWN)
  wait(3); rec('nt_tele', nts())
  rec('down_text', text()); rec('down_frames', f_down)
  local f_a = menu_press(A)
  rec('empty_a_frames', f_a); rec('empty_a_text', text()); rec('empty_a_busy', rd8('popup_busy'))
  menu_press(UP)
  rec('up_text', text())
  local slot_before = slot()
  press(B, 2)
  local f_close = wait_closed()
  rec('cancel_close_frames', f_close); rec('cancel_state', rd8('ph_state')); rec('cancel_pos', pos()); rec('cancel_slot_same', slot() == slot_before and 1 or 0); rec('cancel_busy', rd8('popup_busy'))
  rec('cancel_flags', rd8('defeated_flags')); rec('cancel_text_state', rd8('pp_state'))
  wait(20); rec('after_cancel_pos', pos())
  -- Save at c (damaged, Mana low, Item_Ammo set)
  walk_to(2)
  wr8('ph_health', 20); wr8('wpn_mana', 10); wr8('wpn_ammo', 7); wr8(sym('wpn_ammo') + 1, 5); wr8(sym('wpn_ammo') + 2, 3)
  rec('c_before', state_line())
  open_menu()
  local seq_before = slot()
  press(A, 2)
  rec('c_close_frames', wait_closed()); wait(3)
  rec('c_after', state_line()); rec('c_rs', rs_line()); rec('c_slot', slot()); rec('c_slot_before', seq_before); rec('c_flags', rd8('defeated_flags'))
  -- at a: only c is listed; back; save a
  walk_to(0)
  wr8('ph_health', 30); wr8('wpn_mana', 12)
  open_menu()
  menu_press(DOWN); menu_press(A)
  rec('list_c_only', text()); menu_press(B); rec('back_text', text()); menu_press(UP); rec('save_text', text())
  press(A, 2); wait_closed(); wait(3)
  rec('a_after', state_line()); rec('a_rs', rs_line()); rec('a_slot', slot()); rec('a_flags', rd8('defeated_flags'))
  -- the list: a and c, in the order of `studies` (c was visited first), the cycle wraps
  open_menu()
  menu_press(DOWN); menu_press(A)
  local seq = { text() }
  menu_press(RIGHT); seq[#seq + 1] = text()
  menu_press(RIGHT); seq[#seq + 1] = text()
  menu_press(LEFT); seq[#seq + 1] = text()
  menu_press(DOWN); seq[#seq + 1] = text()
  menu_press(UP); seq[#seq + 1] = text()
  rec('cycle', table.concat(seq, ','))
  menu_press(RIGHT)                                                   -- on a (the Study the Player stands in)
  rec('tele1_target', text())
  rec('before_tele1', string.format('%s|%s|%s|%s', state_line(), rs_line(), pos(), slot()))
  reset_watch()
  local m0, s0, f0 = rd8('mu_seq'), sv_seen, frames
  press(A, 2)
  wait_ready()
  local t1 = { mu = (rd8('mu_seq') - m0) % 256, sv = sv_seen - s0, frames = frames - f0, ph = ph_seen, fl = fl_seen, tf = tf_seen, busy = busy_seen }
  tele_rec('tele1', t1)
  rec('after_tele1', string.format('%s|%s|%s|%s', state_line(), rs_line(), pos(), slot()))
  -- a to c (the Area changes: the music is asked for), the Player first stepped away so that the Desk is reached again by the teleport
  open_menu()
  local t2 = teleport_to(2)
  tele_rec('tele2', t2); rec('tele2_ok', t2.ok and 1 or 0)
  rec('after_tele2', string.format('%s|%s|%s|%s', state_line(), rs_line(), pos(), slot()))
  rec('tele2_area', rd8('rl_area'))
  -- c to a again, then the menu at a for the reload check
  open_menu()
  local t3 = teleport_to(0)
  tele_rec('tele3', t3)
  rec('after_tele3', pos()); rec('lag_total', lag)
  rec('sv_total', sv_seen)
  -- the reload: the power cycle, CONTINUE; the Player stands at the Desk of a (the Respawn_Location of the last Save)
  pad_now = 0; REST = 1; emu.reset()
  title_start(); settle(20)
  rec('cont_state', state_line() .. '|' .. rs_line() .. '|' .. pos())
  open_menu()
  rec('cont_list', list_texts())
  press(B, 2); wait_closed()
end

local function property()
  title_start(); settle(20)
  local out = {}
  for i = 1, #PLAN do
    local code = PLAN[i]
    local j, kind, save = code // 4, (code // 2) % 2, code % 2
    if kind == 1 then
      open_menu()
      teleport_to(j)
      wait_ready()
    else
      walk_to(j)
    end
    if save == 1 then
      open_menu(); press(A, 2); wait_closed(); wait(3)
    end
    open_menu()
    out[#out + 1] = string.format('%d:%d:%s:%s', rd8('rl_index'), rd8('defeated_flags'), list_texts(), slot() == '' and '' or 'x')
    press(B, 2); wait_closed(); wait(2)
  end
  rec('steps', table.concat(out, ';'))
  rec('final_flags', rd8('defeated_flags')); rec('final_slot', slot())
  pad_now = 0; REST = 1; emu.reset()
  title_start(); settle(20)
  rec('reload_flags', rd8('defeated_flags'))
  open_menu()
  rec('reload_list', list_texts())
  press(B, 2); wait_closed()
end

local co = coroutine.create(function() if MODE == 'main' then main() elseif MODE == 'walk' then walk_mode() else property() end end)
local finished = false
local function finish_all()
  if finished then return true end
  finished = true
  rec('lag', lag); rec('frames', frames)
  finish()
  return true
end
on_frame(function(f)
  frames = frames + 1
  if rd8('lag_flag') ~= 0 then lag = lag + 1 end
  if rd8('sv_req') ~= 0 then sv_seen = sv_seen + 1 end
  local ph = rd8('fd_phase')
  if ph ~= 0 then ph_seen = ph_seen | (1 << ph); fl_seen = fl_seen | rd8('fd_flags') end
  if rd8('tf_mode') ~= 0 then tf_seen = tf_seen | rd8('tf_mode') end
  if rd8('popup_busy') ~= 0 then busy_seen = busy_seen + 1 end
  local x, y = px(), py()
  if x < pmin_x then pmin_x = x end
  if x > pmax_x then pmax_x = x end
  if y < pmin_y then pmin_y = y end
  if y > pmax_y then pmax_y = y end
  if f > MAX_FRAMES then expect_true('script finished in time', false, 'frame ' .. f); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('script error', false, tostring(err)); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
end)
