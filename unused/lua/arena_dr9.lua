-- Task 10.7 part F, DR9: the worst famistudio_update tick of each arena track with both effect streams busy (an effect is restarted on each stream every 24 ticks, as in test_audio_real_song.py).
-- The Player stands in the yard. Phase 1 (frames 40 to 40 + MARS_FRAMES): the Area music, Mars (song 0), a bit over one pass of its 8 patterns. Phase 2: the intro jingle (song 1) is requested
-- (audio_music_req = 2) and runs for INTRO_FRAMES (it loops). HARNESS INFO keys: mars_max, mars_ticks, intro_max, intro_ticks (the number of ticks measured, so that the test can check the run
-- was long enough). MARS_FRAMES, INTRO_FRAMES and SFX_REQ (the effect index + 1 played on both streams) are prepended by test_arena_audio.py.
local ut0, cyc = 0, {}
on_exec('audio_update_begin', function() ut0 = cycles() end)
on_exec('audio_update_end', function()
  local k = rd16('audio_ticks')
  cyc[k] = cycles() - ut0
  if k >= 40 then
    local m = k % 24
    if m == 0 then wr8('audio_sfx_stream', 0); wr8('audio_sfx_req', SFX_REQ or 1)
    elseif m == 1 then wr8('audio_sfx_stream', 15); wr8('audio_sfx_req', SFX_REQ or 1) end
  end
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
