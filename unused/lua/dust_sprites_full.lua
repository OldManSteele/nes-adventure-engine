-- Task 15 part C2 (carried from 13.9): the recording of the slice game ROM with every Sprite category at its content maximum (test_dust_sprites_full_game.py). A project copy starts the Player in the Boss Room
-- (starting_state: boss, x 24, as dust_win.lua), a New Game from the title. The ROM runs its own code: the HUD (with the Boss bar), the Boss (the Bandit Chief: title card, then active, his bullets), the Boss
-- music, the Player, the Enemies, the projectiles and the explosion. What the route writes (RAM, from the first active frame of the Boss, and nothing that a frame builds by itself):
--   * Health and the Temporary_Weapon's uses are kept full, the Boss's Health is kept at 40 (the Player's shots never end the fight), Ability Dynamite with 9 sticks is given;
--   * the Enemy_Pool is kept at 4 outlaws (Shooters, def OUTLAW; a free slot is filled again with the Enemy's entry) in the right half of the Room;
--   * 4 Items (a heart each) are put in the Item pool slots 2 to 5, out of the Player's reach (y 40);
--   * B is pressed every 6 frames (rapid_fire: shots in flight); every 100 frames the Dynamite is selected for one frame, thrown (B pressed) and the rapid_fire is selected again (wpn_sel 0), so that 3 shots, the stick and,
--     at its detonation, the explosion are on the screen together.
-- Prelude from the test: WITH_BOSS (true: wait for the Boss's first active frame; false: the street, 120 frames after the start), N_ENEMY (Enemies kept in the pool), DEF_OUTLAW, TMP_ROW (rapid_fire), HEART (Item index), RUN_FRAMES.
-- Per frame (info sf<frame>, harness/statehash.py): the state of FIELDS, the entities of each category (pools), the OAM entries (total, and the entries of the explosion: Tile $5B in palette 1), the cycles of the
-- frame (frame_begin to frame_end, the NMI included) and of the NMI. info `songs` = the calls of famistudio_music_play (frame:song).
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = false, b = m & 0x40 ~= 0, select = false, start = m & 0x10 ~= 0, up = false, down = false, left = false, right = false }, 0)
end, emu.eventType.inputPolled)
local CPUMEM = emu.memType.nesMemory
local B, START = 0x40, 0x10
local FIELDS = { "room", "tf", "px", "py", "inv", "health", "bstate", "bhealth", "bbar", "wsel", "wtmp", "ammo", "n_pshot", "n_enemy", "n_eshot", "n_item", "n_fx", "oam_n", "oam_hash", "band_hash",
                 "ticks", "lag", "cycles", "nmicycles", "bx" }
local function s16(a) local v = rd16(a) if v >= 32768 then v = v - 65536 end return v end
local function fnv(t)
  local h = 0x811C9DC5
  for _, v in ipairs(t) do h = ((h ~ (v & 0xFF)) * 0x01000193) & 0xFFFFFFFF end
  return h
end
local nmi_t, nmi_d, cb, d_loop = 0, 0, 0, 0
on_exec('nmi', function() nmi_t = cycles() end)
on_exec('nmi_end', function() nmi_d = cycles() - nmi_t end)
on_exec('frame_begin', function() cb = cycles() end)
on_exec('frame_end', function() if cb ~= 0 then d_loop = cycles() - cb; cb = 0 end end)
local songs = {}
local cur_f = 0
on_exec('famistudio_music_play', function() songs[#songs + 1] = cur_f .. ':' .. emu.getState()['cpu.a'] end)
local function px() return rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) end
local function poke_enemy(i, x)
  local y = 150
  wr8(sym('enemy_def') + i, DEF_OUTLAW); wr8(sym('enemy_state') + i, 0x40); wr8(sym('enemy_timer') + i, 0); wr8(sym('enemy_xf') + i, 0); wr8(sym('enemy_xl') + i, x & 255)
  wr8(sym('enemy_xyhi') + i, ((x >> 8) & 15) | (((y >> 8) & 15) << 4)); wr8(sym('enemy_yf') + i, 0); wr8(sym('enemy_yl') + i, y & 255)
  wr8(sym('enemy_vyl') + i, 0); wr8(sym('enemy_vyh') + i, 0); wr8(sym('enemy_health') + i, 3); wr8(sym('enemy_flags') + i, 1); wr8(sym('enemy_place') + i, 0); wr8(sym('enemy_hit') + i, 0)
  wr8(sym('enemy_aphase') + i, 0); wr8(sym('enemy_atimer') + i, 0)
  for k = 0, 7 do wr8(sym('enemy_astate') + 8 * i + k, 0) end
end
local function poke_items()
  for n = 2, 5 do
    wr8(sym('item_id') + n, HEART); wr8(sym('item_fl') + n, 2); wr8(sym('item_tlo') + n, 0); wr8(sym('item_thi') + n, 0)
    wr8(sym('item_xlo') + n, 90 + 20 * n); wr8(sym('item_xhi') + n, 0); wr8(sym('item_ylo') + n, 40); wr8(sym('item_yhi') + n, 0)
  end
end
local function band()
  local t = {}
  for i = 0, 127 do t[#t + 1] = ppu_read(0x2000 + i) end
  return t
end
local function count_ne(name, first, last, v)
  local n = 0
  for i = first, last do if rd8(sym(name) + i) ~= v then n = n + 1 end end
  return n
end
info('session_fields', table.concat(FIELDS, ','))
local st, t, n, active = 'title', 0, 0, 0
local last_band, band_hex = nil, ''
local pulse = 0
on_frame(function(f)
  cur_f = f
  t = t + 1
  local oam, cnt, fx = {}, 0, 0
  for k = 0, 255 do oam[#oam + 1] = emu.read(sym('oam_buf') + k, CPUMEM) end
  for k = 1, 256, 4 do
    if oam[k] < 0xEF then
      cnt = cnt + 1
      if oam[k + 1] == 0x5B and (oam[k + 2] & 3) == 1 then fx = fx + 1 end
    end
  end
  local b = band()
  local bh = fnv(b)
  if bh ~= last_band then
    local h = {}
    for _, v in ipairs(b) do h[#h + 1] = string.format('%02x', v) end
    info('ht' .. f, table.concat(h)); last_band = bh
  end
  info('sf' .. f, table.concat({ rd8('rl_index'), rd8('tf_mode'), s16(sym('ph_x') + 1), s16(sym('ph_y') + 1), rd8('ph_inv'), rd8('ph_health'), rd8('boss_state'), rd8('boss_health'), rd8('boss_bar'),
    rd8('wpn_sel'), rd8('wpn_tmp_type'), rd8('wpn_ammo'), count_ne('proj_kind', 0, 3, 0), count_ne('enemy_state', 0, 3, 0), count_ne('proj_kind', 4, 7, 0), count_ne('item_id', 0, 5, 0xFF), fx, cnt, fnv(oam), bh,
    rd16('audio_ticks'), rd8('lag_count'), d_loop, nmi_d, rd16('boss_x') }, ','))
  if f > RUN_FRAMES + 600 then expect_true('the run finished in time', false, st); finish(); return true end
  local ph = rd8('fl_phase')
  if st == 'title' then
    if rd8('fl_mode') == 3 and ph == 2 and t > 90 then pad_now = START; st = 'starting'; t = 0 end
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if ph == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 and t > 5 then st = 'wait'; t = 0; info('start_frame', f) end
  elseif st == 'wait' then
    if rd8('ph_health') < 8 then wr8('ph_health', 20) end
    if ((rd8('boss_state') >> 5) == 2) or (not WITH_BOSS and t > 120) then st = 'act'; t = 0; n = 0; info('active_frame', f); wr8('ability_mask', 0x08); wr8('wpn_tmp_type', TMP_ROW); wr16(sym('wpn_tmp_val'), 30) end
  elseif st == 'act' then
    n = n + 1
    wr8('ph_health', 20); wr16(sym('wpn_tmp_val'), 30); wr8('boss_health', 40); wr8('wpn_ammo', 9)
    if n > 60 then poke_items() end                                   -- the Enemies and the Items come 60 frames after the Boss's first active frame
    for i = 0, (n > 60 and N_ENEMY or 0) - 1 do if rd8(sym('enemy_state') + i) == 0 then poke_enemy(i, 120 + 25 * i) end end
    local k = n % 100
    if k == 0 then wr8('wpn_sel', 1); pad_now = B                     -- the Dynamite is selected and B is pressed afresh
    elseif k == 1 then pad_now = 0
    elseif k == 2 then wr8('wpn_sel', 0)                              -- rapid_fire is equipped again
    elseif k > 2 then pad_now = (k % 6 == 0) and B or 0 end           -- and B is pressed every 6 frames (its fire_interval)
    if n >= RUN_FRAMES then
      local s = {}
      for _, v in ipairs(songs) do s[#s + 1] = v end
      info('songs', table.concat(s, ';')); finish(); return true
    end
  end
end)
