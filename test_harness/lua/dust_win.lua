-- The end of games/dust_and_iron (test_dust_win_game.py): a project copy starts the Player in the Boss Room `boss` at x 24. A New Game from the title; when the Bandit Chief is active his Health is set to 2,
-- then the Player walks to him and attacks (B every 8 frames) until the pocketknife's hit defeats him (the real hit path, boss_defeat sets the Defeated_Flag). Health is set back to 20 below 8.
-- Then the ending: frames in FL_WIN (fl_phase 4) before the fade, the ending screen (fl_mode 6): the PPU rows 17 and 19 of nametable 0 (hex), the backdrop, the HUD_Band attribute row, the songs started
-- (famistudio_music_play, A = song) from the defeat on; START is pressed 30 calls into the screen (ignored: fl_mode stays 6) and again after 150 (the title, fl_mode 3). On the title CONTINUE
-- (the defeat saved the game) is taken; 200 frames of play follow and the phase must stay FL_PLAY (a won game continued does not end again). Info: see the test.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = false, b = m & 0x40 ~= 0, select = false, start = m & 0x10 ~= 0, up = false, down = false, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local RIGHT, LEFT, B, START = 0x01, 0x02, 0x40, 0x10
local st, t, n = 'title', 0, 0
local songs, won_frames, defeat_f = {}, 0, nil
local o = {}
emu.addMemoryCallback(function() if defeat_f then songs[#songs + 1] = emu.getState()['cpu.a'] end end, emu.callbackType.exec, sym('famistudio_music_play'))
local function row(r) local t = {} for c = 0, 31 do t[#t + 1] = string.format('%02x', ppu_read(0x2000 + 32 * r + c)) end return table.concat(t) end
local function px() return rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) end
on_frame(function(f)
  t = t + 1
  if f > 9000 then expect_true('route finished', false, st); finish(); return true end
  if rd8('ph_health') < 8 and rd8('ph_health') > 0 then wr8('ph_health', 20) end
  local ph, mode = rd8('fl_phase'), rd8('fl_mode')
  if st == 'title' then
    if mode == 3 and ph == 2 and t > 90 then pad_now = START; st = 'starting'; t = 0 end
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if ph == 0 and rd8('fd_phase') == 0 and t > 5 then st = 'fight'; t = 0 end
  elseif st == 'fight' then
    local lc = rd8('boss_state') >> 5
    if lc == 2 and not o.cut then wr8('boss_health', 2); o.cut = 1 end
    if not defeat_f and rd8('boss_state') == 0 and o.cut then defeat_f = f; pad_now = 0; st = 'ending'; t = 0; return end
    local dx = (rd16('boss_x') + 9) - (px() + 8)
    local dir = dx > 0 and RIGHT or LEFT
    if math.abs(dx) > 16 then pad_now = dir elseif t % 8 == 0 then pad_now = B | dir else pad_now = 0 end
    if t > 3000 then expect_true('the Boss was defeated', false, rd8('boss_health')); finish(); return true end
  elseif st == 'ending' then
    if ph == 4 then won_frames = won_frames + 1 end
    if mode == 6 and ph == 2 and rd8('fd_phase') == 3 then
      n = n + 1
      if n == 20 then o.row17 = row(17); o.row19 = row(19); o.backdrop = ppu_read(0x3F00); o.band = ppu_read(0x23C0); o.hud_attr = ppu_read(0x23C0 + 3) end
      if n == 30 then pad_now = START end
      if n == 33 then pad_now = 0 end
      if n == 40 then o.mode_after_early = rd8('fl_mode') end
      if n == 150 then pad_now = START end
      if n == 153 then pad_now = 0 end
    end
    if n >= 150 and mode == 3 then
      o.title_after = 1; o.won_frames = won_frames; o.songs = table.concat(songs, ','); o.defeat_to_screen = n
      st = 'title2'; t = 0; pad_now = 0
    end
    if t > 1500 then expect_true('the ending screen ended', false, mode); finish(); return true end
  elseif st == 'title2' then
    if t == 60 then pad_now = START end                  -- CONTINUE is selected first (the defeat wrote the record)
    if t == 63 then pad_now = 0 end
    if t > 63 and ph == 0 and rd8('fd_phase') == 0 then st = 'continued'; t = 0; o.cont_room = rd8('rl_index') end
    if t > 1500 then expect_true('continued', false, ph); finish(); return true end
  elseif st == 'continued' then
    if ph ~= 0 then o.cont_phase = ph end
    if t == 200 then
      o.cont_phase = o.cont_phase or 0
      for k, v in pairs(o) do info(k, v) end
      finish(); return true
    end
  end
end)
