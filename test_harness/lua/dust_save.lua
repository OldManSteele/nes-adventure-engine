-- Task 14.2 part C2b: the save of games/dust_and_iron in the game ROM (test_dust_save_game.py). Each project copy starts in the Room under test (starting_state.yaml); the PRG-RAM starts erased
-- (run_rom save_ram) and the emulator reset (emu.reset(): crt0 clears all CPU RAM; the PRG-RAM stays, as the battery RAM of a cartridge does) stands for the power cycle. After a reset the title shows CONTINUE
-- over NEW GAME with CONTINUE selected and START takes it. Prelude from the test: MODE, SETTLE, SLOT_SIZE (two Save_Records, bytes), BOWIE_ROW (weapon_table row of the Bowie knife).
-- MODE 'state':  start in `stream` at x 900; write the state (Ability bits 3, 4, 10, 11, 12, Item_Ammo of dynamite_blast 7, maximum Health 25, wpn_main the Bowie knife, two Collected_Flag bytes), walk RIGHT
--   into `square`: opening it records its Checkpoint (a real save request, fade.c checkpoint_load), flow_frame writes the Save_Record; 30 frames later reset, CONTINUE. Records: pre (snap() before the reset),
--   cont1_snap (after CONTINUE), slot (the Save_Slot bytes), save_room, rec0 (fl_rec at the first title), rec1 and tsel1 (fl_rec and fl_tsel at the second title), cont1_room, cont1_health, cont1_lives.
-- MODE 'boss':   start in the Boss Room `boss` at x 24. Records the title card (frames with BS_CARD, the Player's x while it shows, tr_sealed), then the Player fights the Bandit Chief with the pocketknife
--   (walks to it, B every 8 frames; ph_health is set back to 20 when it falls below 8: refills counts them), phase changes (first Health seen in phase 1), the sound events (frame:id) and, at the defeat,
--   the seal, the Defeated_Flag, the Boss music request, the reward Item in the pool and the Save_Record (the defeat's own save request). The Respawn_Location is the Boss Room (the New Game's start), so
--   CONTINUE comes back to it. Then reset, CONTINUE (cont1: no Boss, seal open, flag set, reward in the pool), the Player collects the reward (maximum Health 25), sv_req is set (the request
--   a Checkpoint makes), the record is written, reset, CONTINUE (cont2: same, and no reward).
-- MODE 'walk':   the Player holds WALK_DIR (and presses up every other frame in the UP_DOORS range of a Room, to take a Door) (A pulses 20 frames in 50) from the start Room with every Ability bit set and Health set back to maximum, until Room index TARGET (and tf_mode 0) or WALK_FRAMES.
--   Records: rooms (rl_index:frame list), scroll ('tf_mode:frames' of each run of tf_mode not 0), lagf (frame:room:tf_mode:x:state of each lag frame), max_pass and max_pass_n (the longest main-loop pass, cycles, and its frame), stuck (most frames at one x), final_room.
UP_DOORS = UP_DOORS or {}                    -- Room index -> {x_low, x_high}: up is pressed every other frame while the Player's x is in the range of the Room (the Door to take); the arrival Door of the next Room is outside its range
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local RIGHT, LEFT, B, A, START = 0x01, 0x02, 0x40, 0x80, 0x10
local FROZEN, DEAD = 7, 6
local function px() return rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) end
local function hex(addr, n) local t = {} for i = 0, n - 1 do t[#t + 1] = string.format('%02x', rd8(addr + i)) end return table.concat(t) end
local function slot() return hex(0x6000, SLOT_SIZE) end
local function snap()
  return table.concat({ hex(sym('ability_mask'), 2), hex(sym('wpn_ammo'), 6), string.format('%02x', rd8('player_health_max')), hex(sym('collected_flags'), 32),
                        hex(sym('defeated_flags'), 4), string.format('%02x', rd8('wpn_main')), string.format('%02x', rd8('rs_room')) }, ' ')
end
local function reward()
  local t = {}
  for i = 0, 5 do local id = rd8(sym('item_id') + i) if id ~= 0xFF then t[#t + 1] = id .. '@' .. (rd8(sym('item_xlo') + i) + 256 * rd8(sym('item_xhi') + i)) .. ',' .. (rd8(sym('item_ylo') + i) + 256 * rd8(sym('item_yhi') + i)) end end
  return table.concat(t, ';')
end
local function bossx() return rd8(sym('boss_x')) + 256 * rd8(sym('boss_x') + 1) end
local function lc() return rd8('boss_state') >> 5 end
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
local st, t, n, lag, dead, grounded = 'title', 0, 0, 0, 0, 0
local cardn, card_first, card_last, card_x0, card_x_same, sealed_card = 0, nil, nil, nil, 1, 0
local rooms, scroll_n, scrolls, last_room, stuck, stuck_x, stuck_t = {}, 0, {}, -1, 0, -1, 0
local sounds, refills, phase_h, phase_f, boss_min = {}, 0, nil, nil, 255
local o = {}
local tmode = nil
local resets = 0
emu.addEventCallback(function() resets = resets + 1; t = 0; pad_now = 0; st = 'title' end, emu.eventType.reset)
emu.addMemoryCallback(function() local s = emu.getState(); sounds[#sounds + 1] = n .. ':' .. s['cpu.a'] end, emu.callbackType.exec, sym('sound_event'))
local wf_last, max_pass, max_pass_n = nil, 0, -1
emu.addMemoryCallback(function()
  -- the main-loop pass: CPU cycles from one wait_frame call to the next (two NMI intervals or more when a pass lags)
  local c = cycles()
  if wf_last and st == 'act' and n > 2 and c - wf_last > max_pass then max_pass = c - wf_last; max_pass_n = n end
  wf_last = c
end, emu.callbackType.exec, sym('wait_frame'))
local function finish_all()
  if PROBE_DUMP then PROBE_DUMP() end
  info('lag', lag); info('dead', dead); info('max_pass', max_pass); info('max_pass_n', max_pass_n)
  for k, v in pairs(o) do info(k, v) end
  finish(); return true
end
local card_tick, last_timer, card_view = 0, nil, 0
local function card(f)
  -- the title card: frames with BS_CARD; frames in which boss_timer counted down; frames with BS_CARD after the fade-in (fd_phase 0), the Player's x and the seal while it shows
  if MODE ~= 'boss' or resets > 0 then return end
  local on = rd8('boss_seen') & 2 ~= 0
  local tm = rd8('boss_timer')
  if lc() == 1 and last_timer and tm == last_timer - 1 then card_tick = card_tick + 1 end
  last_timer = tm
  if on then
    cardn = cardn + 1; card_first = card_first or f; card_last = f
    if rd8('fd_phase') == 0 then card_view = card_view + 1; card_x0 = card_x0 or px(); if px() ~= card_x0 then card_x_same = 0 end; sealed_card = rd8('tr_sealed') end
  end
end
local function boot(f)
  -- the title and the start: after a reset the same steps (START on CONTINUE or on PRESS START)
  if st == 'title' then
    if rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90 then
      o['rec' .. resets] = rd8('fl_rec'); o['tsel' .. resets] = rd8('fl_tsel'); pad_now = START; st = 'starting'; t = 0
    end
    return true
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if ready() and t > (resets >= 1 and 240 or 5) then st = 'settle'; t = 0; grounded = 0 end
    card(f)
    return true
  end
  return false
end
local pre_done = false
on_frame(function(f)
  t = t + 1
  if f > 9000 then expect_true('route finished in time', false, st .. ':' .. MODE); return finish_all() end
  if boot(f) then return end
  if st == 'settle' then
    grounded = (rd8('ph_state') == 0) and grounded + 1 or 0
    card(f)
    if resets >= 1 and ready() and t == 20 then
      -- after a CONTINUE: the state the Engine restored, taken once the Room has settled
      local key = 'cont' .. resets
      o[key .. '_snap'] = snap(); o[key .. '_room'] = rd8('rl_index'); o[key .. '_boss'] = rd8('boss_state'); o[key .. '_sealed'] = rd8('tr_sealed')
      o[key .. '_reward'] = reward(); o[key .. '_health'] = rd8('ph_health'); o[key .. '_lives'] = rd8('lives'); o[key .. '_px'] = px()
      if MODE == 'state' then o.post = snap(); st = 'done'; return finish_all() end
      if MODE == 'boss' then
        if resets == 1 then st = 'collect'; n = 0; t = 0 else st = 'done'; return finish_all() end
      end
      return
    end
    if resets == 0 and grounded >= SETTLE then
      st = 'act'; t = 0; n = 0
      if MODE == 'state' then o.slot_start = slot()
      elseif MODE == 'boss' then
        o.card_frames = cardn; o.mu_card = rd8('boss_mu_req'); o.card_tick = card_tick; o.card_view = card_view; o.card_first = card_first or -1; o.card_last = card_last or -1; o.card_x_same = card_x_same; o.sealed_card = sealed_card; o.boss_lc_card = lc()
      elseif MODE == 'walk' then
        wr8(sym('ability_mask'), 0xFF); wr8(sym('ability_mask') + 1, 0xFF)
        last_room = rd8('rl_index'); rooms[#rooms + 1] = last_room .. ':0'
      end
    end
    return
  end
  if st == 'act' then
    n = n + 1
    if rd8('lag_flag') ~= 0 then lag = lag + 1; o.lagf = (o.lagf and (o.lagf .. ',') or '') .. n .. ':' .. rd8('rl_index') .. ':' .. rd8('tf_mode') .. ':' .. px() .. ':' .. rd8('ph_state') end
    if rd8('ph_state') == DEAD then dead = dead + 1 end
    if MODE == 'state' then
      if n == 1 then
        wr8(sym('ability_mask'), rd8('ability_mask') | 0x18)             -- Dynamite (id 3), Lasso (id 4)
        wr8(sym('ability_mask') + 1, rd8(sym('ability_mask') + 1) | 0x1C) -- Canteen (10), Lantern (11), Red_Key (12)
        wr8(sym('wpn_ammo'), 7)                                          -- dynamite_blast (maximum 9)
        wr8('player_health_max', 25); wr8('ph_health', 25)
        wr8('wpn_main', BOWIE_ROW)
        wr8(sym('collected_flags'), 0x81); wr8(sym('collected_flags') + 1, 0x2A)   -- flags 0, 7, 9, 11, 13: inside the 14 Collected_Flags of the project (save.layout_of flag_bits)
        o.slot_poke = slot(); o.rs_before = rd8('rs_room')
      end
      if not o.saved_f then pad_now = RIGHT | (((n % 50) < 20) and A or 0) end
      if slot() ~= o.slot_poke and not o.saved_f then o.saved_f = n; o.save_room = rd8('rl_index'); pad_now = 0 end
      if o.saved_f and n - o.saved_f == 30 then
        o.pre = snap(); o.slot = slot(); o.rs = rd8('rs_room') .. ':' .. rd16(sym('rs_x'))
        pad_now = 0; emu.reset(); return
      end
      if n > 1500 then expect_true('the save happened', false, 'no record'); return finish_all() end
    elseif MODE == 'boss' then
      if n == 1 then o.slot_fight = slot(); o.rs_fight = rd8('rs_room') .. ':' .. rd16(sym('rs_x')) end
      if rd8('ph_health') < 8 then wr8('ph_health', 20); refills = refills + 1 end
      local bhp = rd8('boss_health')
      if lc() == 2 or lc() == 3 or lc() == 4 then
        if bhp < boss_min then boss_min = bhp end
        if not phase_f and rd8(sym('boss_reserve') + 1) >= 1 then phase_f = n; phase_h = bhp end
      end
      if not o.defeat_f and rd8('boss_state') == 0 and n > 5 then
        o.defeat_f = n; o.mu_req = rd8('boss_mu_req'); o.defeat_flag = rd8('defeated_flags'); o.defeat_sealed = rd8('tr_sealed'); o.defeat_reward = reward()
        o.boss_min = boss_min; o.phase_h = phase_h or -1; o.phase_f = phase_f or -1; o.refills = refills; o.sounds = table.concat(sounds, ','); o.fight_lag = lag
        pad_now = 0
      end
      if o.defeat_f then
        if slot() ~= o.slot_fight and not o.saved_f then o.saved_f = n end
        if n >= o.defeat_f + 30 then
          o.slot = slot(); o.pre = snap(); o.saved_after = o.saved_f and (o.saved_f - o.defeat_f) or -1
          emu.reset(); return
        end
        return
      end
      local dx = (bossx() + 9) - (px() + 8)          -- boss_x is the left edge of the 18 pixel hitbox (the game ROM: the Sprite origin is its center)
      local dir = dx > 0 and RIGHT or LEFT
      if math.abs(dx) > 16 then pad_now = dir
      elseif n % 8 == 0 then pad_now = B | dir
      else pad_now = 0 end
      if n > 4000 then expect_true('the Boss was defeated', false, 'boss_health ' .. bhp); return finish_all() end
    elseif MODE == 'walk' then
      local h = rd8('player_health_max'); if rd8('ph_health') < h then wr8('ph_health', h) end
      local r = rd8('rl_index')
      local tm = rd8('tf_mode')
      if tm ~= 0 then scroll_n = scroll_n + 1; tmode = tmode or tm; if tm ~= tmode then tmode = 9 end
      elseif scroll_n > 0 then scrolls[#scrolls + 1] = tmode .. ':' .. scroll_n; scroll_n = 0; tmode = nil end
      if r ~= last_room then rooms[#rooms + 1] = r .. ':' .. n; last_room = r; stuck_t = 0 end
      if px() == stuck_x then stuck_t = stuck_t + 1 else stuck_t = 0; stuck_x = px() end
      if stuck_t > stuck then stuck = stuck_t end
      pad_now = WALK_DIR | (((n % 50) < 20) and A or 0)
      local ud = UP_DOORS[r]
      if ud and px() >= ud[1] and px() <= ud[2] then pad_now = (n % 2 == 0) and 0x08 or 0 end      -- in front of a Door: stand still, press up every other frame (a Door opens on a new up press)
      if (r == TARGET and rd8('tf_mode') == 0 and t > 5) or n >= WALK_FRAMES then
        o.rooms = table.concat(rooms, ','); o.scroll = table.concat(scrolls, ','); o.stuck = stuck; o.stuck_x = stuck_x; o.final_room = r
        return finish_all()
      end
    end
  elseif st == 'collect' then
    -- boss mode after the first CONTINUE: walk to the reward Item
    n = n + 1
    if rd8('lag_flag') ~= 0 then lag = lag + 1 end
    if n == 1 then o.coll_start = snap(); o.max_before = rd8('player_health_max') end
    local ix = nil
    for i = 0, 5 do if rd8(sym('item_id') + i) ~= 0xFF then ix = rd8(sym('item_xlo') + i) + 256 * rd8(sym('item_xhi') + i) end end
    if ix == nil then
      o.collected_f = o.collected_f or n
      pad_now = 0
      if n - o.collected_f >= 8 then
        o.max_after = rd8('player_health_max'); o.coll_end = snap(); o.reward_after = reward()
        wr8('sv_req', 1)                                                    -- the request a Checkpoint makes (flow_frame writes the record)
        st = 'wait_save'; n = 0
      end
    else
      local dx = ix - (px() + 5)
      pad_now = dx > 3 and RIGHT or (dx < -3 and LEFT or 0)
      if n > 600 then expect_true('the reward was collected', false, 'item at ' .. ix .. ' player ' .. px()); return finish_all() end
    end
  elseif st == 'wait_save' then
    n = n + 1
    if n == 20 then o.slot2 = slot(); pad_now = 0; emu.reset() end
  end
end)
