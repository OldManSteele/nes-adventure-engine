-- Task 13.4 part D1: the sound events of the arena ROM, played by the game itself (the SOUND_EVENT hooks of weapon.s, grapple.s and physics.s). Prepended: lib.lua and the constants of
-- test_sound_arena.py (SCENE, EFFECT_PRI = the priority of each effect index, SPECIAL_ROW = the dynamite's wpn_sel, RAPID_ROW = the rapid_fire Temporary_Weapon row, ID = event ids by name).
-- Logged from the ROM's own calls: `ev` every call of _sound_event (frame:id, the A register: the event id of the hook), `plays` every famistudio_sfx_play (frame:effect:busy:priority:previous),
-- where busy is 1 when the stream still plays an effect at that moment (famistudio_sfx_ptr_hi) and previous is the priority of the effect that started before.
-- Scenes (one run each): ammo (insufficient Ammo), fight (a real fight in the cellar: fire, damage over fire, death over damage).
local ev, plays = {}, {}
local cur_pri = -1
on_exec('_sound_event', function() ev[#ev + 1] = { f = frame_number(), id = emu.getState()['cpu.a'] } end)
on_exec('famistudio_sfx_play', function()
  local busy = rd8(sym('famistudio_sfx_ptr_hi')) ~= 0 and 1 or 0
  plays[#plays + 1] = { f = frame_number(), e = emu.getState()['cpu.a'], busy = busy, pri = rd8('snd_pri'), prev = cur_pri }
  cur_pri = rd8('snd_pri')
end)
local function ev_list(from, upto)
  local t = {}
  for i = from + 1, upto or #ev do t[#t + 1] = ev[i].id .. '@' .. ev[i].f end
  return table.concat(t, ',')
end
local function play_list(from, upto)
  local t = {}
  for i = from + 1, upto or #plays do local p = plays[i]; t[#t + 1] = p.e .. '@' .. p.f .. ':' .. p.busy .. ':' .. p.pri .. ':' .. p.prev end
  return table.concat(t, ',')
end
local function dump()
  info('ev', ev_list(0)); info('plays', play_list(0))
end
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
local function live_enemy()
  for i = 0, 3 do if rd8(sym('enemy_state') + i) ~= 0 then return i end end
  return nil
end
local function to_enemy(i)             -- the Player on the Enemy's top left corner: contact damage in the next pass
  local hi = rd8(sym('enemy_xyhi') + i)
  poke(rd8(sym('enemy_xl') + i) + (hi & 15) * 256, rd8(sym('enemy_yl') + i) + (hi >> 4) * 256)
  wr8('ph_inv', 0)
end
local function in_cellar() return rd8('rl_index') == 4 and rd8('tf_mode') == 0 end
local function topup() wr8('ph_health', START_HEALTH); wr8('ability_mask', 0x38) end
local n_in = 0
local function enter_cellar()           -- the Door of the yard (as arena_fight.lua)
  n_in = n_in + 1
  if n_in % 8 == 1 then poke(186, 152); pad_now = 0 elseif n_in % 8 == 5 then pad_now = 0x08 end
end
if SCENE == 'ammo' then
  -- the dynamite selected with no Item_Ammo and B pressed: WF_WARNING, once (the Weapon falls back to the Main_Weapon); then the Main_Weapon's Swing (a melee blade)
  local state, at = 'wait', 0
  on_frame(function(f)
    if f < 30 then return end
    if state == 'wait' then
      poke(96, 152); wr8('ability_mask', 0x38); wr8(sym('wpn_ammo') + SPECIAL_ROW - 1, 0); wr8('wpn_sel', SPECIAL_ROW); wr8('wpn_since_shot', 255)
      info('ev_before', #ev); at = f; pad_now = 0x40; state = 'press'
    elseif state == 'press' and f == at + 2 then
      pad_now = 0; state = 'settle'
    elseif state == 'settle' and f == at + 30 then
      info('wpn_sel_after', rd8('wpn_sel')); info('ev_warn', ev_list(0)); info('plays_warn', play_list(0))
      pad_now = 0x40; state = 'shot'
    elseif state == 'shot' and f == at + 33 then
      pad_now = 0
    elseif state == 'shot' and f == at + 60 then
      dump(); finish(); return true
    end
    if f > 600 then expect_true('ammo scene finished', false, state); finish(); return true end
  end)
elseif SCENE == 'fight' then
  -- the cellar (4 Enemies). B is pressed every 6 frames with rapid_fire (a shot every 6 frames, more often than the 12 frame hurt effect lasts), so fire events keep coming. Steps:
  --   fire:    until a `shot` effect plays; then the Player is put on an Enemy: damage while the shot plays (damage 5 over fire 2)
  --   hurt:    eight frames after the hurt effect starts, Health is set to 1 and the Player is put on an Enemy again: death (7) over damage (5); fire events go on during both effects
  --   dead:    the Player is dead; fire events go on for the whole death effect (they are refused: the stream is busy with priority 7)
  local state, st_n, mark, shot_at = 'enter', 0, {}, nil
  local function feed(f) wr8('wpn_tmp_type', RAPID_ROW); wr16('wpn_tmp_val', 20); pad_now = (f % 6 < 2) and 0x40 or 0 end      -- B pressed again every 6 frames (a press is an edge)
  on_frame(function(f)
    if f < 40 then return end
    if f > 5000 then expect_true('fight scene finished', false, state); dump(); finish(); return true end
    if state == 'enter' then
      if in_cellar() then state = 'fire'; st_n = 0; mark.fire_ev = #ev; mark.fire_pl = #plays; return end
      if rd8('tf_mode') ~= 0 then return end
      topup(); enter_cellar()
    elseif state == 'fire' then
      topup(); feed(f); st_n = st_n + 1
      if st_n < 20 then return end                       -- settle in the Room (the arrival invincibility and the first shots)
      if #plays > mark.fire_pl and plays[#plays].e == 0 and f == plays[#plays].f + 1 then
        local i = live_enemy()
        if i then
          mark.hit_pl, mark.hit_ev, mark.hit_f = #plays, #ev, f
          wr8('ph_health', START_HEALTH); to_enemy(i); state = 'hurt'; st_n = 0
        end
      end
    elseif state == 'hurt' then
      feed(f); st_n = st_n + 1
      local h = plays[#plays]
      if h and #plays > mark.hit_pl and h.e == 1 then
        if not mark.hurt_f then mark.hurt_f = h.f; mark.hurt_pl = #plays end
        if f == mark.hurt_f + 8 then                      -- the hurt effect (12 frames) still plays; fire events keep coming (every 6 frames)
          local i = live_enemy()
          if i then
            mark.kill_ev = #ev; mark.kill_pl = #plays
            wr8('ph_health', 1); to_enemy(i); state = 'dead'; st_n = 0
          end
        end
      elseif st_n > 90 then wr8('ph_health', START_HEALTH); to_enemy(live_enemy() or 0); st_n = 0 end     -- the hit was missed: try again
    elseif state == 'dead' then
      feed(f); st_n = st_n + 1
      if st_n > 70 then
        info('dead_state', rd8('ph_state')); info('hit_f', mark.hit_f or -1); info('hurt_f', mark.hurt_f or -1)
        info('hit_pl', mark.hit_pl or -1); info('hurt_pl', mark.hurt_pl or -1); info('kill_pl', mark.kill_pl or -1); info('kill_ev', mark.kill_ev or -1)
        dump(); finish(); return true
      end
    end
  end)
end
if SCENE == 'dr9' then
  -- DR9 for the whole audio tick of the arena: from sound_nmi (the request, the priority logic and the start of the effect) to the end of famistudio_update. Every 24 ticks the effect EFFECT is requested as
  -- the main loop does (snd_req = effect + 1 and its priority 7 in snd_rpri, so the NMI starts it whatever plays), on stream 0, while the music plays. Phase 1: Mars (MARS_FRAMES), phase 2: the intro
  -- jingle (song 1, INTRO_FRAMES). Reports mars_max, mars_ticks, intro_max, intro_ticks.
  local t0, cyc = 0, {}
  on_exec('sound_nmi', function() t0 = cycles() end)
  on_exec('audio_update_end', function()
    local k = rd16('audio_ticks')
    cyc[k] = cycles() - t0
    if k >= 40 and k % 24 == 0 then wr8('snd_rpri', 7); wr8('snd_req', EFFECT + 1) end
  end)
  local start2
  on_frame(function(f)
    if f == 40 + MARS_FRAMES then
      local worst, n = 0, 0
      for k = 40, rd16('audio_ticks') do if cyc[k] then n = n + 1; if cyc[k] > worst then worst = cyc[k] end end end
      info('mars_max', worst); info('mars_ticks', n)
      start2 = rd16('audio_ticks') + 3
      wr8('audio_music_req', 2)
    elseif start2 and f == 40 + MARS_FRAMES + INTRO_FRAMES then
      local worst, n = 0, 0
      for k = start2, rd16('audio_ticks') do if cyc[k] then n = n + 1; if cyc[k] > worst then worst = cyc[k] end end end
      info('intro_max', worst); info('intro_ticks', n)
      finish()
      return true
    end
  end)
end
