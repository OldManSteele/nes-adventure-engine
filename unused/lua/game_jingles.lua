-- Task 15 part B5: the second sound stream of the game ROM (games/dust_and_iron --game, -D SOUND_JINGLES): the low-health loop and the Item jingles (test_game_jingles.py). Each project copy starts in the Room
-- under test (starting_state.yaml). The route: title, START, SETTLE frames standing (PH_ST_GROUNDED), then the MODE below. Prelude from the test: MODE, SETTLE, MAX (the maximum Health), LOW_OK (the lowest Health
-- that is not low), LOW (a Health below the threshold), TX, TY (the teleport of MODE 'ability'), JINGLE (song + 1 written to snd_jreq in MODE 'boss').
-- Logged from the ROM's own calls (every mode): plays = famistudio_sfx_play n:effect:stream offset; music = famistudio_music_play n:tick:song and the stop requests n:tick:-1 (n = frames since the act started,
-- negative before it). Records: lag (lag frames in the act, before a death), area0 (snd_area at the act start), low (snd_low per marked frame).
-- MODE 'low': n 1 Health LOW_OK (not low) for 60 frames; n 61 Health LOW; n 181 Health MAX (recovered); n 301 Health LOW again; n 361 Health 0 and PH_ST_DEAD (a death); then until 80 frames after the
--   respawn's fade-in ended. Records low_at (snd_low at n 60, 180, 190, 330, 365), busy1 (stream 1 busy at n 190 and 370), death_n (n of the pass flow.c began FL_DEATH), back_n (n of the first FL_PLAY after it),
--   health_back (ph_health then).
-- MODE 'item': RIGHT until the Item's jingle starts (or 300 frames), then nothing for 120 frames.
-- MODE 'ability': the Player put at (TX, TY) on the act's first frame, then nothing for 300 frames (the Ability message freezes the Player for its time).
-- MODE 'boss': nothing for 30 frames, then snd_jreq = JINGLE and snd_any = 1 (a jingle as item.c asks for it through sound_jingle), then 120 frames.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local RIGHT, START = 0x01, 0x10
local st, t, grounded, n = 'title', 0, 0, -100000
local plays, music, lag = {}, {}, 0
local low_at, busy1, death_n, back_n, health_back, area0, jingle_n = {}, {}, -1, -1, -1, -1, -1
local nmi_serial, play_serial = 0, -1
local function tick() return rd16('audio_ticks') end
local function busy(stream) return rd8(sym('famistudio_sfx_ptr_hi') + (stream == 1 and 15 or 0)) ~= 0 end
on_exec('famistudio_sfx_play', function()
  local s = emu.getState()
  plays[#plays + 1] = n .. ':' .. s['cpu.a'] .. ':' .. s['cpu.x']
end)
on_exec('nmi', function() nmi_serial = nmi_serial + 1 end)
on_exec('famistudio_music_play', function()
  music[#music + 1] = n .. ':' .. tick() .. ':' .. emu.getState()['cpu.a']; play_serial = nmi_serial
  if jingle_n < 0 and st == 'act' and MODE == 'item' and emu.getState()['cpu.a'] == ITEM_SONG then jingle_n = n end
end)
on_exec('famistudio_music_stop', function()          -- famistudio_music_play stops the old song itself: only a stop without a play in the same NMI is a stop request
  if rd8('audio_enabled') ~= 0 and play_serial ~= nmi_serial then music[#music + 1] = n .. ':' .. tick() .. ':-1' end
end)
local function finish_all()
  info('plays', table.concat(plays, ',')); info('music', table.concat(music, ',')); info('lag', lag); info('area0', area0)
  info('low_at', table.concat(low_at, ',')); info('busy1', table.concat(busy1, ',')); info('death_n', death_n); info('back_n', back_n); info('health_back', health_back)
  info('jingle_n', jingle_n); info('mask', rd16('ability_mask'))
  finish(); return true
end
on_frame(function(f)
  t = t + 1
  if f > 6000 then expect_true('route finished in time', false, st); return finish_all() end
  if st == 'title' then
    if rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90 then pad_now = START; st = 'starting'; t = 0 end
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 and t > 5 then st = 'settle'; t = 0 end
  elseif st == 'settle' then
    grounded = (rd8('ph_state') == 0) and grounded + 1 or 0
    if grounded >= SETTLE then
      st = 'act'; n = 0; area0 = rd8('snd_area')
    end
  elseif st == 'act' then
    n = n + 1
    if rd8('lag_flag') ~= 0 and death_n < 0 then lag = lag + 1 end
    if MODE == 'low' then
      if n == 1 then wr8('ph_health', LOW_OK) end
      if n == 61 then wr8('ph_health', LOW) end
      if n == 181 then wr8('ph_health', MAX) end
      if n == 301 then wr8('ph_health', LOW) end
      if n == 361 then wr8('ph_health', 0); wr8('ph_state', 6) end           -- PH_ST_DEAD with Health 0, as damage_player leaves a fatal hit
      if n == 60 or n == 180 or n == 190 or n == 330 or n == 365 then low_at[#low_at + 1] = rd8('snd_low') end
      if n == 190 or n == 370 then busy1[#busy1 + 1] = busy(1) and 1 or 0 end
      if death_n < 0 and rd8('fl_phase') == 1 then death_n = n end
      if death_n >= 0 and back_n < 0 and rd8('fl_phase') == 0 and rd8('fd_phase') == 0 and rd8('tf_mode') == 0 then back_n = n; health_back = rd8('ph_health') end
      if back_n >= 0 and n == back_n + 80 then return finish_all() end
    elseif MODE == 'item' then
      pad_now = (jingle_n < 0) and RIGHT or 0
      if (jingle_n >= 0 and n >= jingle_n + 120) or (jingle_n < 0 and n > 300) then return finish_all() end
    elseif MODE == 'ability' then
      if n == 1 then wr8(sym('ph_x'), 0); wr16(sym('ph_x') + 1, TX); wr8(sym('ph_y'), 0); wr16(sym('ph_y') + 1, TY) end
      if n == 300 then return finish_all() end
    elseif MODE == 'boss' then
      if n == 30 then wr8('snd_jreq', JINGLE); wr8('snd_any', 1) end           -- as sound_jingle writes them
      if n == 150 then return finish_all() end
    end
  end
end)
