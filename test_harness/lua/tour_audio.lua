-- Task 9.7: the Sound_Engine across the transitions of the tour (R14.6, requirement 12 criterion 6). Replays the recording of the tour and writes, for every frame,
-- the number of Sound_Engine updates so far (audio_ticks), the number of APU register writes of the last update, the transition mode and flags, the Area_Intro phase and
-- the number of music play and stop requests so far. Prepended before this script: lib.lua, apu_log.lua and the global RUN_FRAMES. Reads the ROM by symbol, writes nothing.
-- HARNESS INFO key: audio = "ticks,writes,tf,tfflags,phase,plays,stops;..." (one entry per frame, frame 1 first). Used by test_tour_audio.py.
local plays, stops = 0, 0
local nmi_serial, play_serial = 0, -1
on_exec('nmi', function() nmi_serial = nmi_serial + 1 end)
on_exec('famistudio_music_play', function() play_serial = nmi_serial; plays = plays + 1 end)
on_exec('famistudio_music_stop', function()
  if rd8('audio_enabled') == 0 or play_serial == nmi_serial then return end     -- the stop that music_play makes itself is not a request
  stops = stops + 1
end)
local rows = {}
on_frame(function(f)
  rows[#rows + 1] = string.format('%d,%d,%d,%d,%d,%d,%d', rd16('audio_ticks'), apu.writes, rd8('tf_mode'), rd8('tf_flags'), rd8('fd_phase'), plays, stops)
  if f == RUN_FRAMES then
    info('audio', table.concat(rows, ';'))
    finish()
    return true
  end
end)
