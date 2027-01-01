-- Task 29.3: the two study rooms of games/mage in the game ROM (test_mage_studies.py). One coroutine that waits frame by frame; every value goes out with info(key, value).
-- Prelude from the test: SLOT_SIZE (two Save_Records, bytes), TEXT_SAVE, TEXT_TELEPORT, TEXT_FIRST (pop_text ids, config_generated.h), MAX_FRAMES. The helpers (pads, menu, teleport) are those of study_world.lua.
-- The walk goes through the real Doors and Doorways: the hub's Door to study_castle (Room 4, Desk at x 128), back, the hub's west Doorway to the hall, the hall's Door to the cave, the cave's Door to study_fire (Room 6).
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
local function bgpal() local t = {} for i = 0, 11 do t[#t + 1] = string.format('%02x', ppu_read(0x3F00 + i) & 0x3F) end return table.concat(t) end
local function nt1() local t = {} for i = 0, 1023 do t[#t + 1] = string.format('%02x', ppu_read(0x2400 + i)) end return table.concat(t) end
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
-- Walk along the floor until the Player has stood at x within `tol` of `target` for 8 frames.
local function walk_x(target, tol)
  tol = tol or 3
  local stable, guard = 0, 0
  while stable < 8 and guard < 3000 do
    guard = guard + 1
    if not ready() then pad_now = 0; stable = 0
    else
      local x = px()
      if x < target - tol then pad_now = RIGHT; stable = 0
      elseif x > target + tol then pad_now = LEFT; stable = 0
      else pad_now = 0; stable = stable + 1 end
    end
    tick()
  end
  pad_now = 0
  settle(6)
end
-- Up at a Door; returns the phases seen of the Fade_Transition (bit 2 is the Area_Intro) and the frames until the game is ready again.
local function through_door()
  reset_watch()
  local f0 = frames
  press(UP, 2)
  local g = 0
  while (rd8('fd_phase') == 0 and rd8('tf_mode') == 0) and g < 20 do tick(); g = g + 1 end
  local w = 0
  while not ready() and w < 900 do tick(); w = w + 1 end
  wait(2)
  return ph_seen, frames - f0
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

local function main()
  title_start(); settle(20)
  rec('start_pos', pos())
  -- hub: Up at the Door (x 24 is inside it) to the castle study; the Area changes (Castle to Study): the Area_Intro shows
  local ph, fr = through_door()
  rec('in_castle', pos() .. ',' .. rd8('rl_area')); rec('in_castle_phases', ph); rec('in_castle_flags', fl_seen)
  rec('pal_castle_study', bgpal())
  walk_x(128); rec('castle_desk_pos', pos())
  local slot0 = slot()
  local nt_before = nt1()
  open_menu(); rec('menu_text', text())
  press(A, 2); wait_closed(); wait(3)
  rec('nt1_same', nt1() == nt_before and 1 or 0)
  rec('castle_save_slot', slot()); rec('castle_save_flags', rd8('defeated_flags')); rec('castle_save_rs', rs_line()); rec('slot_before', slot0)
  open_menu(); rec('list_castle_only', list_texts()); press(B, 2); wait_closed(); wait(2)
  -- back out through the study's Door (x 32) to the hub (Study to Castle: Area_Intro)
  walk_x(32)
  ph, fr = through_door()
  rec('out_castle', pos() .. ',' .. rd8('rl_area')); rec('out_castle_phases', ph); rec('pal_hub', bgpal())
  -- hub west Doorway to the hall, the hall's Door (x 240) to the cave, the cave's Door (x 160) to the fire study
  pad_now = LEFT
  local g = 0
  while rd8('rl_index') ~= 3 and g < 1500 do tick(); g = g + 1 end
  pad_now = 0
  local w = 0
  while not ready() and w < 600 do tick(); w = w + 1 end
  settle(6)
  rec('in_hall', pos())
  walk_x(248)
  through_door()
  rec('in_cave', pos() .. ',' .. rd8('rl_area'))
  walk_x(168)
  ph, fr = through_door()
  rec('in_fire', pos() .. ',' .. rd8('rl_area')); rec('in_fire_phases', ph); rec('pal_fire_study', bgpal())
  walk_x(128); rec('fire_desk_pos', pos())
  open_menu(); press(A, 2); wait_closed(); wait(3)
  rec('fire_save_slot', slot()); rec('fire_save_flags', rd8('defeated_flags')); rec('fire_save_rs', rs_line())
  open_menu(); rec('list_both', list_texts())
  -- teleport fire desk to castle desk and back: the same Area, so no music request, no Area_Intro, no save request
  local before = string.format('%s|%s|%s', state_line(), rs_line(), slot())
  local t1 = teleport_to(0)
  tele_rec('tele_to_castle', t1); rec('pal_tele_to_castle', bgpal()); rec('tele_to_castle_ok', t1.ok and 1 or 0)
  rec('after_tele1', pos() .. ',' .. rd8('rl_area') .. '|' .. state_line() .. '|' .. rs_line() .. '|' .. slot()); rec('before_tele1', before)
  open_menu()
  local t2 = teleport_to(1)
  tele_rec('tele_to_fire', t2); rec('pal_tele_to_fire', bgpal()); rec('tele_to_fire_ok', t2.ok and 1 or 0)
  rec('after_tele2', pos() .. ',' .. rd8('rl_area'))
  rec('lag_total', lag)
  -- the reload: power cycle and CONTINUE; the Player stands at the Desk of the last Save (the fire study)
  pad_now = 0; REST = 1; emu.reset()
  title_start(); settle(20)
  rec('pal_continue', bgpal())
  rec('cont_pos', pos() .. '|' .. rs_line() .. '|' .. rd8('defeated_flags'))
  open_menu(); rec('cont_list', list_texts()); press(B, 2); wait_closed()
end

local co = coroutine.create(function() main() end)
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
