-- Task 13.4 part C: the sound events of the --sound ROM (games/sound_demo). Prepended: lib.lua, apu_log.lua and the constants of test_sound_events.py (SCENE, EV = event index by name,
-- AREA = the Area song, JINGLE_SONG, JINGLE_FRAMES, LOW_HEALTH_EFFECT, LOW_HEALTH_LOOP, MAX_HEALTH, ROTATION = the event list for the DR9 scene, JINGLES = {song, frames}).
-- The test hooks of tour.c: snd_test_ev / snd_test_ev2 (event + 1, two calls of sound_event in one frame), snd_test_jingle (song + 1). Everything is logged from the ROM's own calls:
--   plays   famistudio_sfx_play: frame:effect:stream-offset            music   famistudio_music_play / famistudio_music_stop: frame:tick:play:song or stop
-- Scenes (one per run): priority, jingle, jingle_cancel, jingle_stop, low_health, dr9.
local plays, music = {}, {}
local function tick() return rd16('audio_ticks') end
on_exec('famistudio_sfx_play', function()
  local st = emu.getState()
  plays[#plays + 1] = { f = frame_number(), e = st['cpu.a'], s = st['cpu.x'] }
end)
local nmi_serial, play_serial = 0, -1
on_exec('nmi', function() nmi_serial = nmi_serial + 1 end)
on_exec('famistudio_music_play', function()
  music[#music + 1] = { f = frame_number(), t = tick(), song = emu.getState()['cpu.a'] }; play_serial = nmi_serial
end)
on_exec('famistudio_music_stop', function()          -- famistudio_music_play stops the old song itself: only a stop without a play in the same NMI is a stop request
  if rd8('audio_enabled') ~= 0 and play_serial ~= nmi_serial then music[#music + 1] = { f = frame_number(), t = tick(), song = -1 } end
end)
local function post(ev, ev2) wr8('snd_test_ev', ev + 1); if ev2 then wr8('snd_test_ev2', ev2 + 1) end end
local function busy(stream) return rd8(sym('famistudio_sfx_ptr_hi') + (stream == 1 and 15 or 0)) ~= 0 end
local function plays_since(n) local t = {}; for i = n + 1, #plays do t[#t + 1] = plays[i].e .. '@' .. plays[i].s end; return table.concat(t, ',') end
local function music_list(from)
  local t = {}
  for i = from + 1, #music do t[#t + 1] = music[i].song .. '@' .. music[i].t end
  return table.concat(t, ',')
end
if SCENE == 'priority' then
  -- each step: post at frame `at`, look at what started by `at + 4` (the request is posted in the main loop of the frame, the NMI starts it; the effects last 6 to 36 frames)
  local steps = {}
  local function step(name, ev, ev2, wait_idle) steps[#steps + 1] = { name = name, ev = ev, ev2 = ev2, wait_idle = wait_idle } end
  step('fire_alone', EV.weapon_fire, nil, true)             -- 7 frames
  step('swing_equal_while_fire_plays', EV.melee_swing)      -- equal priority (2): dropped
  step('hurt_over_fire', EV.damage)                         -- 5 > 2: wins
  step('fire_under_hurt', EV.weapon_fire)                   -- 2 < 5: dropped
  step('item_under_hurt', EV.item_collect)                  -- 3 < 5: dropped
  step('idle_fire_after_hurt', EV.weapon_fire, nil, true)   -- the hurt effect is over: the stream is idle, anything plays
  step('same_frame_fire_then_hurt', EV.weapon_fire, EV.damage, true)         -- the pending request keeps the higher priority: only hurt
  step('same_frame_hurt_then_fire', EV.damage, EV.weapon_fire, true)         -- the lower one is dropped
  step('same_frame_fire_then_swing', EV.weapon_fire, EV.melee_swing, true)   -- equal: the first stays
  step('death_over_boss', EV.boss_defeat, EV.death, true)   -- 7 over 6, in one frame
  step('no_ammo', EV.insufficient_ammo, nil, true)          -- 4
  step('ability_equal_no_ammo', EV.ability_acquired)        -- 4 = 4 while no_ammo plays: dropped
  local i, at, n0, state = 1, 0, 0, 'wait'
  local results = {}
  on_frame(function(f)
    if f < 30 then return end
    if state == 'wait' then
      local s = steps[i]
      if not s.wait_idle or not busy(0) then
        n0 = #plays; at = f; post(s.ev, s.ev2); state = 'check'
      end
    elseif f == at + 4 then
      results[#results + 1] = steps[i].name .. '=' .. plays_since(n0) .. '/pri' .. rd8('snd_pri')
      i = i + 1; state = 'wait'
      if i > #steps then info('results', table.concat(results, ';')); finish(); return true end
    end
    if f > 3000 then expect_true('priority scene finished', false, 'step ' .. i); finish(); return true end
  end)
elseif SCENE == 'jingle' or SCENE == 'jingle_cancel' or SCENE == 'jingle_stop' then
  local t_post, state = nil, 0
  on_frame(function(f)
    if f == 40 then
      info('boot_music', music_list(0)); info('speed_before', rd8('famistudio_song_speed'))
      wr8('snd_area', AREA)
      wr8('snd_test_jingle', JINGLE_SONG + 1)
      t_post = f
    elseif t_post and f == t_post + 3 then
      info('jt_at_3', rd16('snd_jt')); info('speed_in_jingle', rd8('famistudio_song_speed'))
    elseif t_post and f == t_post + 12 and SCENE == 'jingle_cancel' then
      wr8('audio_music_req', 1)                            -- a new Area song (AUDIO_PLAY_MUSIC(0)) replaces the jingle
    elseif t_post and f == t_post + 12 and SCENE == 'jingle_stop' then
      wr8('audio_music_req', 0xFF)                         -- AUDIO_STOP_MUSIC
    elseif t_post and f == t_post + JINGLE_FRAMES + 40 then
      info('music', music_list(0)); info('jt_end', rd16('snd_jt')); info('speed_end', rd8('famistudio_song_speed'))
      finish()
      return true
    end
  end)
elseif SCENE == 'low_health' then
  local tri_base, tri_changes, p2_seen = nil, 0, {}
  local marks = {}
  local function health(v) wr8('ph_health', v) end
  on_frame(function(f)
    if f > 100 and f <= 220 then
      local snap = apu_snapshot()
      if apu_channel(snap, 2) ~= tri_base then tri_changes = tri_changes + 1 end
      p2_seen[apu_channel(snap, 1)] = true
    end
    if f == 30 then wr8('audio_music_req', 0xFF) end                -- music stopped: the triangle and pulse 2 are written only by an effect from here
    if f == 40 then health(MAX_HEALTH * 25 // 100 + 1) end          -- 13 of 50: not below 25 percent
    if f == 100 then
      info('plays_at_threshold_plus1', #plays); tri_base = apu_channel(apu_snapshot(), 2)
      health(MAX_HEALTH * 25 // 100 - 1)                            -- 11 of 50: below
    end
    if f == 220 then
      local ts = {}
      for _, p in ipairs(plays) do ts[#ts + 1] = p.f .. ':' .. p.e .. ':' .. p.s end
      info('loop_plays', table.concat(ts, ','))
      local n = 0; for _ in pairs(p2_seen) do n = n + 1 end
      info('triangle_changes', tri_changes); info('p2_values', n); info('low_flag', rd8('snd_low'))
      health(MAX_HEALTH); info('plays_before_recover', #plays)
    elseif f == 224 then
      info('stream1_busy_after_recover', busy(1) and 1 or 0); info('low_flag_after', rd8('snd_low')); info('plays_after_recover', #plays)
    elseif f == 300 then
      info('plays_at_300', #plays); health(0)
    elseif f == 310 then
      info('plays_dead', #plays); health(12)                      -- 12 of 50 is below 25 percent: 12 * 100 < 25 * 50
    elseif f == 320 then
      info('plays_12', #plays); health(13)
    elseif f == 340 then
      info('plays_13', #plays)
      finish()
      return true
    end
  end)
elseif SCENE == 'dr9' then
  -- Worst tick: from sound_nmi (the requests, the jingle count, the priority logic) to the end of famistudio_update, with the low-health loop on stream 1 and the rotation of the 12 events on stream 0.
  local t0, tu, cyc, cyu = 0, 0, {}, {}
  on_exec('sound_nmi', function() t0 = cycles() end)
  on_exec('audio_update_begin', function() tu = cycles() end)
  on_exec('audio_update_end', function() local k = rd16('audio_ticks'); cyc[k] = cycles() - t0; cyu[k] = cycles() - tu end)
  local function worst(a, b)
    local w, n, u = 0, 0, 0
    for k = a, b do if cyc[k] then n = n + 1; if cyc[k] > w then w = cyc[k] end; if cyu[k] > u then u = cyu[k] end end end
    return w, n, u
  end
  local rot, phase, p_start, p_tick, j = 0, 'song', 40, 0, 0
  local results = {}
  wr8('ph_health', 1)                                             -- low health from the start: stream 1 is busy with the loop (the first frames only: the Room load resets nothing of it)
  on_frame(function(f)
    wr8('ph_health', 1)
    if f >= 40 and (f - 40) % 45 == 0 then post(ROTATION[rot % #ROTATION + 1]); rot = rot + 1 end
    if phase == 'song' and f == 40 + 45 * #ROTATION * 2 then
      local w, n, u = worst(tonumber(p_tick) + 40, tick()); results[#results + 1] = 'song:' .. w .. ':' .. n .. ':' .. u
      phase = 'jingle'; j = 1; p_start = f; p_tick = tick() + 3; wr8('snd_test_jingle', JINGLES[1][1] + 1)
    elseif phase == 'jingle' and f == p_start + JINGLES[j][2] + 10 then
      local w, n, u = worst(p_tick, p_tick + JINGLES[j][2] - 4); results[#results + 1] = 'jingle' .. j .. ':' .. w .. ':' .. n .. ':' .. u
      j = j + 1
      if j > #JINGLES then info('worst', table.concat(results, ';')); finish(); return true end
      p_start = f; p_tick = tick() + 3; wr8('snd_test_jingle', JINGLES[j][1] + 1)
    end
    if f > 4000 then expect_true('dr9 scene finished', false, phase); finish(); return true end
  end)
end
