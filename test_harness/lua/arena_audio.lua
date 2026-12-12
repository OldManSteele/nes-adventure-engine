-- Prepended before this script: lib.lua and apu_log.lua (apu.writes).
-- Task 10.7 part F: the music of the arena ROM. Logs every Sound_Engine request (a play with its song number, a stop that is a request) with the frame, while the Player stays in the
-- yard for 150 frames and then walks yard -> armory (Transition_Scroll) -> lasso (Fade_Transition into another Area: stop, Area_Intro jingle, Area music). Positions are RAM writes, as in
-- arena_rooms.lua. HARNESS INFO keys: events = "frame:play:song" or "frame:stop" separated by ";", ticks_at_150 and writes_at_150 (APU writes of the last update), speed (the song speed
-- is not 0 while music plays), room_at_end, apu_ticks_with_writes (updates with at least one APU write among the 120 frames after frame 30). Used by test_arena_audio.py.
local events = {}
local nmi_serial, play_serial = 0, -1
on_exec('nmi', function() nmi_serial = nmi_serial + 1 end)
on_exec('famistudio_music_play', function()
  events[#events + 1] = string.format('%d:play:%d', frame_number(), emu.getState()['cpu.a']); play_serial = nmi_serial
end)
on_exec('famistudio_music_stop', function()
  if rd8('audio_enabled') == 0 or play_serial == nmi_serial then return end
  events[#events + 1] = string.format('%d:stop', frame_number())
end)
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
local with_writes = 0
local stage, stage_frame = 0, 0
on_frame(function(f)
  if f > 30 and f <= 150 and apu.writes > 0 then with_writes = with_writes + 1 end
  if f == 150 then
    info('ticks_at_150', rd16('audio_ticks')); info('speed', rd8('famistudio_song_speed')); info('room_at_150', rd8('rl_index'))
    poke(232, 152); pad_now = 0x01; stage = 1
  elseif stage == 1 and rd8('rl_index') == 3 and rd8('tf_mode') == 0 then       -- armory: the Transition_Scroll made no request
    pad_now = 0; stage = 2; stage_frame = f
    info('scroll_events', #events)
  elseif stage == 2 and f == stage_frame + 10 then
    poke(232, 152); pad_now = 0x01; stage = 3
  elseif stage == 3 and rd8('rl_index') == 5 and rd8('tf_mode') == 0 then       -- lasso: the Fade_Transition is over
    pad_now = 0; stage = 4; stage_frame = f
  elseif stage == 4 and f == stage_frame + 30 then
    info('events', table.concat(events, ';')); info('apu_ticks_with_writes', with_writes); info('room_at_end', rd8('rl_index'))
    info('speed_end', rd8('famistudio_song_speed'))
    finish()
    return true
  end
  if f > 3000 then expect_true('route finished in time', false, 'stage ' .. stage); finish(); return true end
end)
