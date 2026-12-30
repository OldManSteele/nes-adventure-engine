-- The Bandit Chief fights back (test_dust_boss_game.py): a project copy starts the Player in the Boss Room `boss` at x 24; a New Game from the title, then the Player stands still (Health is set back to 20
-- whenever it falls below 8, so that the run sees 600 active frames). Records (info), from the first active frame of the Boss (Lifecycle_State 2) for 600 frames:
--   xs = boss_x (the left edge of the hitbox) every 10 frames, joined by ','; turns = direction changes (boss_reserve BRS_DIR); shots = calls of eproj_spawn while the Boss is active (its Shooter block);
--   bottom = boss_y + the hitbox height (the floor top is 176); card = frames of the title card (Lifecycle_State 1); songs = the songs started (famistudio_music_play, A) after the New Game began.
local pad_now = 0
emu.addEventCallback(function()
  emu.setInput({ a = false, b = false, select = false, start = pad_now == 0x10, up = false, down = false, left = false, right = false }, 0)
end, emu.eventType.inputPolled)
local st, t, n, card, turns, shots, last_dir = 0, 0, 0, 0, 0, 0, nil
local xs = {}
local base = sym('boss_reserve')
local songs = {}
emu.addMemoryCallback(function() if st >= 1 then songs[#songs + 1] = emu.getState()['cpu.a'] end end, emu.callbackType.exec, sym('famistudio_music_play'))
emu.addMemoryCallback(function() if st == 2 and (rd8('boss_state') >> 5) == 2 then shots = shots + 1 end end, emu.callbackType.exec, sym('eproj_spawn'))
on_frame(function(f)
  t = t + 1
  if f > 4000 then expect_true('the Boss became active', false, st); finish(); return true end
  if st == 0 and rd8('fl_mode') == 3 and t > 90 then pad_now = 0x10; st = 1; t = 0 end
  if st == 1 then
    if t == 3 then pad_now = 0 end
    if rd8('fl_phase') == 0 and rd8('fd_phase') == 0 and t > 5 then st = 2 end
  elseif st == 2 then
    if rd8('ph_health') < 8 then wr8('ph_health', 20) end
    local lc = rd8('boss_state') >> 5
    if lc == 1 then card = card + 1 end
    if lc == 2 then
      n = n + 1
      local d = rd8(base + 2)
      if last_dir ~= nil and d ~= last_dir then turns = turns + 1 end
      last_dir = d
      if n % 10 == 0 then xs[#xs + 1] = rd16('boss_x') end
      if n == 600 then
        info('xs', table.concat(xs, ',')); info('turns', turns); info('shots', shots); info('card', card); info('songs', table.concat(songs, ','))
        info('bottom', rd16('boss_y') + rd8(base + 9))
        finish(); return true
      end
    end
  end
end)
