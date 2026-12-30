-- Task 14.2 part C2a: the Items, the belt, the water and the weapons of games/dust_and_iron in the game ROM (test_dust_items_game.py). Each project copy starts in the Room under test
-- (starting_state.yaml). The route: title, START, SETTLE frames standing (PH_ST_GROUNDED), then the MODE below. Prelude from the test: MODE, SETTLE, FROZEN, APPLY_CORE (the address of apply_core in
-- combat.s: the shared damage function of Swings and projectiles, A = Weapon id, X = target), ARM (the Enemy definition index of the armadillo), AP_ROW, BUCKSHOT_ROW, RAPID_ROW (temp_weapon_table rows),
-- BOWIE_ROW, POCKET_ROW (weapon_table rows), FRAMES, and for the pack modes START_TYPE and START_VAL (the Temporary_Weapon the Player holds before the pickup).
-- MODE 'canteen' (a Message_Popup since task 15A.2; oam_ff stays 1 only if no Sprite shows, so it is now 0; oam_vis = Sprites on screen at the 60th frozen frame; pvars, nt_first, nt_during, nt_after = the popup variables and nametables at the 1st and 60th frozen frame and 4 frames after): LEFT until the Player is frozen (the Ability message), then until it is free again. Records: frozen (frames in PH_ST_FROZEN), still (1 if x and y never changed while frozen), lag (lag frames from the
--   first gameplay frame to 4 frames after), oam_ff (1 if every OAM Y is 255 on the 60th frozen frame), nt_changed (1 if the nametables differ from the frame before the message), mask_before, mask_after.
-- MODE 'belt': no input for FRAMES frames. Records: belt = per frame "state:x:drift:health" of the first 40 frames, r1 = per frame area_r1, pat = per frame the sum of the 64 bytes the PPU reads at $0800 (Tiles 128 to 131), lag.
-- MODE 'fight': the Player walks to the armadillo (DIR 'right', 'left' or 'toward': the side of the armadillo at each press) pressing B every 8 frames (the direction is held on the frame of the press only, so the Player faces it and hardly moves) for FRAMES frames, with the Weapon set by WEAPON ('knife', 'bowie', 'rapid', 'buckshot',
--   'ap'). Records: calls = "weapon:target" of every apply_core call (frame:weapon:target), slot = the armadillo's Enemy_Pool index, ahp = the armadillo's Health at the end, ahp_min, hseen (the Health values the armadillo had), shots = frames at which wpn_tmp_val fell, maxproj = most live projectile slots at once,
--   travel = per projectile 'pixels flown:age in updates:last x:camera:Player x' when its slot was freed, dead = frames in PH_ST_DEAD, lag.
-- MODE 'pickup': teleport the Player to (TX, TY) after the settle, holding START_TYPE/START_VAL as the Temporary_Weapon; wait FRAMES frames. Records: tmp_type, tmp_val, collected (collected_flags hex).
-- MODE 'bowie': RIGHT and LEFT alternately over the Item (3 round trips), then FRAMES frames. Records: main_before, main_after, width_before, width_after (melee width of the Main_Weapon's row), main_reset (the row the script wrote back), main_final, collected_before, collected_after, collected_final.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local RIGHT, LEFT, B, START = 0x01, 0x02, 0x40, 0x10
local function px() return rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) end
local function py() return rd8(sym('ph_y') + 1) + 256 * rd8(sym('ph_y') + 2) end
local function mask() return rd8(sym('ability_mask') + 1) end
local function nt() local t = {} for a = 0x2000, 0x27FF do t[a] = ppu_read(a) end return t end
local function bytes(name, n) local t = {} for i = 0, n - 1 do t[#t + 1] = string.format('%02x', rd8(sym(name) + i)) end return table.concat(t) end
local function width_of(row) return rd8(sym('weapon_table') + 1 + 20 * row + 8) end
local st, t, grounded, n, lag = 'title', 0, 0, 0, 0
local fz, still, first, oam_ff, nt0, nt_changed, since, mb = 0, 1, nil, 0, nil, 0, 0, nil
local belt, r1s, pats, patnow = {}, {}, {}, 0
local calls, shots, last_val, maxproj, dead, ahp_min = {}, {}, nil, 0, 0, 255
local pj, travel = {}, {}
local main_before, c_before, c_after, main_reset, main_pick
local trips, aslot, lagf, hs = 0, -1, {}, {}
local pvars, nt_first, nt_during, nt_after, oam_vis = '', '', '', '', 0
local function nt_hex() local t = {} for a = 0x2000, 0x2FFF do t[#t + 1] = string.format('%02x', ppu_read(a)) end return table.concat(t) end
local function popup_vars()                                        -- the VARS of test_message_popup.py
  return table.concat({ rd8('stream_cam_x'), rd8('stream_cam_y'), rd8('stream_cam_nt'), rd8('pp_state'), rd8('pp_top'), rd8('pp_h'), rd8('pp_off'), rd8('pp_lines'), rd8('pp_text'),
                        rd8('p_u'), rd8('p_off'), rd8('pop_run'), rd8('area_r0'), rd8('area_r1'), rd16('rl_cam'), rd16('rl_ring'), rd8('pp_vert'), rd8('ph_state'), rd8('rl_type'),
                        rd8('camera_y'), rd8('camera_nt'), rd8('camera_x') }, ',')
end
if MODE == 'belt' then
  on_exec('irq_window_end', function() local s = 0 for a = 0x0800, 0x083F do s = s + ppu_read(a) * (1 + (a & 7)) end patnow = s end)
end
if MODE == 'fight' then
  emu.addMemoryCallback(function()
    if rd8('bank_r6') ~= 0 then return end                          -- the $8000 window holds code bank 0 (combat.s) only then
    local s = emu.getState()
    calls[#calls + 1] = n .. ':' .. s['cpu.a'] .. ':' .. s['cpu.x']
  end, emu.callbackType.exec, APPLY_CORE)
end
local function arm_slot()
  for i = 0, 3 do if rd8(sym('enemy_state') + i) ~= 0 and rd8(sym('enemy_def') + i) == ARM then return i end end
  return nil
end
local function toward_right()                                      -- DIR 'toward': face the armadillo (its origin is the middle of its frame; the Player's middle is its x + 8)
  for i = 0, 3 do
    if rd8(sym('enemy_state') + i) ~= 0 and rd8(sym('enemy_def') + i) == ARM then
      return rd8(sym('enemy_xl') + i) + 256 * (rd8(sym('enemy_xyhi') + i) & 15) > px() + 8
    end
  end
  return false
end
local function finish_all()
  info('lag', lag); info('lagf', table.concat(lagf, ',')); info('dead', dead)
  if MODE == 'canteen' then
    info('frozen', fz); info('still', still); info('oam_ff', oam_ff); info('oam_vis', oam_vis); info('pvars', pvars); info('nt_first', nt_first); info('nt_during', nt_during); info('nt_after', nt_after); info('nt_changed', nt_changed); info('mask_before', mb); info('mask_after', mask())
  elseif MODE == 'belt' then
    info('belt', table.concat(belt, ',')); info('r1', table.concat(r1s, ',')); info('pat', table.concat(pats, ','))
  elseif MODE == 'fight' then
    local s = arm_slot()
    info('calls', table.concat(calls, ',')); info('slot', aslot); info('ahp', s and rd8(sym('enemy_health') + s) or 0); info('ahp_min', ahp_min); local hl = {} for h = 0, 255 do if hs[h] then hl[#hl + 1] = h end end; info('hseen', table.concat(hl, ','))
    info('shots', table.concat(shots, ',')); info('maxproj', maxproj); info('travel', table.concat(travel, ','))
  elseif MODE == 'pickup' then
    info('tmp_type', rd8('wpn_tmp_type')); info('tmp_val', rd8('wpn_tmp_val') + 256 * rd8(sym('wpn_tmp_val') + 1)); info('collected', bytes('collected_flags', 8))
  elseif MODE == 'bowie' then
    info('main_before', main_before); info('main_after', main_pick); info('width_before', width_of(main_before)); info('width_after', width_of(main_pick or 255))
    info('main_reset', main_reset); info('main_final', rd8('wpn_main')); info('collected_before', c_before); info('collected_after', c_after); info('collected_final', bytes('collected_flags', 8))
  end
  finish(); return true
end
on_frame(function(f)
  t = t + 1
  if f > 6000 then expect_true('route finished in time', false, st); return finish_all() end
  local frozen = rd8('ph_state') == FROZEN
  if st == 'title' then
    if rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90 then pad_now = START; st = 'starting'; t = 0 end
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 and t > 5 then st = 'settle'; t = 0 end
  elseif st == 'settle' then
    grounded = (rd8('ph_state') == 0) and grounded + 1 or 0
    if grounded >= SETTLE then
      st = 'act'; t = 0; n = 0
      if MODE == 'canteen' then pad_now = LEFT; mb = mask(); nt0 = nt()
      elseif MODE == 'fight' then
        if WEAPON == 'bowie' then wr8('wpn_main', BOWIE_ROW) end
        if WEAPON == 'knife' then wr8('wpn_main', POCKET_ROW) end
        local row = ({ rapid = RAPID_ROW, buckshot = BUCKSHOT_ROW, ap = AP_ROW })[WEAPON]
        if row then wr8('wpn_tmp_type', row); wr16(sym('wpn_tmp_val'), 10); wr8('wpn_sel', 0) end
        last_val = rd16(sym('wpn_tmp_val'))
      elseif MODE == 'pickup' then
        wr8('wpn_tmp_type', START_TYPE); wr16(sym('wpn_tmp_val'), START_VAL)
        wr8(sym('ph_x'), 0); wr16(sym('ph_x') + 1, TX); wr8(sym('ph_y'), 0); wr16(sym('ph_y') + 1, TY)
      elseif MODE == 'bowie' then
        main_before = rd8('wpn_main'); c_before = bytes('collected_flags', 8); pad_now = RIGHT
      end
    end
  elseif st == 'act' then
    n = n + 1
    if rd8('lag_flag') ~= 0 then lag = lag + 1; lagf[#lagf + 1] = n .. ':' .. px() .. ':' .. rd8('ph_state') end
    if rd8('ph_state') == 6 then dead = dead + 1 end
    if MODE == 'canteen' then
      if frozen then
        pad_now = 0; fz = fz + 1
        if fz == 1 then first = px() .. ':' .. py(); nt_first = nt_hex() end
        if px() .. ':' .. py() ~= first then still = 0 end
        if fz == 60 then
          local ok = 1
          for i = 0, 63 do if emu.read(0x200 + 4 * i, emu.memType.nesMemory) ~= 0xFF then ok = 0 end end
          oam_ff = ok
          for i = 0, 63 do if emu.read(0x200 + 4 * i, emu.memType.nesMemory) ~= 0xFF then oam_vis = oam_vis + 1 end end
          pvars = popup_vars(); nt_during = nt_hex()
          local b = nt()
          for a = 0x2000, 0x27FF do if b[a] ~= nt0[a] then nt_changed = 1 break end end
        end
      elseif fz > 0 then
        since = since + 1
        if since == 4 then nt_after = nt_hex(); return finish_all() end
      elseif n > 600 then expect_true('the Canteen was picked up', false, px()); return finish_all() end
    elseif MODE == 'belt' then
      local s = rd8('ph_state')
      if n <= 40 then belt[#belt + 1] = s .. ':' .. px() .. ':' .. rd8('ph_drift') .. ':' .. rd8('ph_health') end
      r1s[#r1s + 1] = rd8('area_r1'); pats[#pats + 1] = patnow
      if n == FRAMES then return finish_all() end
    elseif MODE == 'fight' then
      pad_now = NOPAD == 1 and 0 or NOPAD == 2 and RIGHT or NOPAD == 3 and ((n % 8) < 2 and B or 0) or (n % 8) == 0 and (((DIR == 'right' or (DIR == 'toward' and toward_right())) and RIGHT or LEFT) | B) or ((n % 8) == 1 and B or 0)
      local s = arm_slot()
      if s then aslot = s end
      if s then local h = rd8(sym('enemy_health') + s); if h < ahp_min then ahp_min = h end; hs[h] = true end
      local v = rd16(sym('wpn_tmp_val'))
      if v < last_val then shots[#shots + 1] = n end
      last_val = v
      local live = 0
      for i = 0, PROJ_N - 1 do
        local k = rd8(sym('proj_kind') + i)
        local x = (rd8(sym('proj_xlo') + i) + 256 * rd8(sym('proj_xhi') + i)) / 16
        if k ~= 0 then
          live = live + 1
          if not pj[i] then pj[i] = { x0 = x, age = 0 } end
          pj[i].x1 = x; pj[i].age = pj[i].age + 1
        elseif pj[i] then
          travel[#travel + 1] = math.floor(math.abs(pj[i].x1 - pj[i].x0)) .. ':' .. pj[i].age .. ':' .. math.floor(pj[i].x1) .. ':' .. rd16('rl_cam') .. ':' .. px(); pj[i] = nil
        end
      end
      if live > maxproj then maxproj = live end
      if n == FRAMES then return finish_all() end
    elseif MODE == 'pickup' then
      if n == FRAMES then return finish_all() end
    elseif MODE == 'bowie' then
      local x = px()
      if not c_after and rd8('wpn_main') ~= main_before then       -- the pickup: remember the state, put the pocketknife back
        c_after = bytes('collected_flags', 8); main_pick = rd8('wpn_main'); main_reset = main_before; wr8('wpn_main', main_before)
      end
      if trips < 3 then
        if pad_now == RIGHT and x >= 224 then pad_now = LEFT end
        if pad_now == LEFT and x <= 130 then pad_now = RIGHT; trips = trips + 1 end
        if trips == 3 then pad_now = 0 end
      end
      if n > 20 and trips == 3 then since = since + 1; if since == FRAMES then return finish_all() end end
    end
  end
end)
