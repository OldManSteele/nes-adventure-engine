-- Task 13.9 part B: the full-feature recording of the group check (presentation) on the boss sprite ROM (games/boss_sprites, --boss-sprites). Used by test_group_presentation.py.
-- Prepended by the test: lib.lua (the runner), the globals RUN_FRAMES, WINDOW_START, GEM, HEART, LIFE, RELIC (Item indexes), BF_DEFEAT_ANIM, LC_DYING_STATE, BAR_X, BAR_Y, BAR_W (the Boss bar), HEALTH_X, HEALTH_Y.
-- Nothing is injected into the ROM's control flow: the Boss (the warden) is spawned by the Room load and runs its own code, the HUD, the music, the item and Boss code are the ROM's. What the route writes:
--   * every frame at the entry of oam_build (restored at oam_build_done): the Boss drawn as the Segmented colossus of three parts (12 Sprites, the whole Bosses budget), as test_sprites_boss_items.py does;
--   * every frame at that entry: four Items (sparks) in the pool slots 2 to 5 (the drops and Items budget 4), away from the Player; the Player's 6 Sprites make 22 entries with the two above;
--   * at fixed frames: an Item on the Player (item_frame collects it: life = a sound event, heart = the Item jingle, relic = the Ability jingle and the Boots icon), Health, the Weapon_Meter's
--     Temporary_Weapon uses, and at DEFEAT_FRAME the Boss's last defeat frame (boss_frame calls boss_defeat: the defeat effect, the Area music again, the Boss bar goes).
-- Per frame (info sf<frame>, harness/statehash.py): the state in FIELDS, the cycles of the frame (frame_begin to frame_end, the NMI included) and of the NMI, the cost of oam_build, hud_update and the
-- music tick of the frame. ht<frame> = the 128 Tiles of the HUD_Band (rows 0 to 3 of $2000) when they changed. info `audio` = the calls the ROM made: ev (sound_event), sfx (famistudio_sfx_play), mu (famistudio_music_play).
local CPUMEM = emu.memType.nesMemory
local DEFEAT_FRAME = 3000
local FIELDS = { "room", "tf", "px", "py", "inv", "health", "maxhp", "bstate", "bhealth", "bbar", "wtype", "wval", "mask0", "mask1", "hudfl", "dirty", "ticks", "snd_pri", "snd_jt", "n_ev", "n_sfx", "n_mu",
                 "oam_n", "oam_hash", "band_hash", "lag", "cycles", "nmicycles", "c_oam", "c_hud", "c_snd" }
local function s16(a) local v = rd16(a) if v >= 32768 then v = v - 65536 end return v end
local function fnv(t)
  local h = 0x811C9DC5
  for _, v in ipairs(t) do h = ((h ~ (v & 0xFF)) * 0x01000193) & 0xFFFFFFFF end
  return h
end
-- ---- cycles of the frame and of the NMI, and the cost of a routine from its entry to its return (the NMIs inside a call are taken out whole, as test_sprites_builder.py COST_LUA does)
local nmi_t, nmi_d, nmi_total, cb, d_loop = 0, 0, 0, 0, 0
on_exec('nmi', function() nmi_t = cycles() end)
on_exec('nmi_end', function() nmi_d = cycles() - nmi_t; nmi_total = nmi_total + nmi_d + 13 end)
on_exec('frame_begin', function() cb = cycles() end)
on_exec('frame_end', function() if cb ~= 0 then d_loop = cycles() - cb; cb = 0 end end)
local cost_now = { oam = 0, hud = 0, snd = 0 }              -- the sum of the calls of this frame
local cost_max = { oam = { 0, 0 }, hud = { 0, 0 }, snd = { 0, 0 } }     -- { cycles, frame }
local cost_n = { oam = 0, hud = 0, snd = 0 }
local function ret_of(name, strict)
  local sp = emu.getState()['cpu.sp']
  local back = emu.read(0x100 + sp + 1, CPUMEM) + emu.read(0x100 + sp + 2, CPUMEM) * 256
  if strict and (emu.read(back - 2, CPUMEM) ~= 0x20 or emu.read(back - 1, CPUMEM) + emu.read(back, CPUMEM) * 256 ~= sym(name)) then return nil end
  return back + 1
end
local on_return = nil                                       -- fn(entry hook) -> registers a callback at the return address once
local registered = {}
local function watch(name, key, strict, at_entry, at_return)
  local open = nil
  on_exec(name, function()
    local ret = ret_of(name, strict)
    if ret == nil then return end
    open = { cycles(), nmi_total }
    if at_entry then at_entry() end
    if not registered[key .. ret] then
      registered[key .. ret] = true
      emu.addMemoryCallback(function()
        if not open then return end
        local d = cycles() - open[1] - (nmi_total - open[2])
        open = nil
        cost_now[key] = cost_now[key] + d
        cost_n[key] = cost_n[key] + 1
        if d > cost_max[key][1] and frame_number() >= WINDOW_START then cost_max[key] = { d, frame_number() } end
        if at_return then at_return() end
      end, emu.callbackType.exec, ret)
    end
  end)
end
-- ---- what the route writes at the builder's entry
local saved = nil
local function put(name, off, v) saved[#saved + 1] = { name, off, rd8(sym(name) + off) }; wr8(sym(name) + off, v) end
local function draw_full()
  saved = {}
  put('boss_def', 0, 0)                                    -- colossus: Segmented, parts of `giant` (2 x 2 Tiles = 4 Sprites each)
  put('boss_x', 0, 140); put('boss_x', 1, 0); put('boss_y', 0, 40); put('boss_y', 1, 0)
  put('boss_reserve', 17, 2)
  for k, p in ipairs({ { 156, 40 }, { 172, 40 } }) do
    local o = 18 + 4 * (k - 1)
    put('boss_reserve', o, p[1]); put('boss_reserve', o + 1, 0); put('boss_reserve', o + 2, p[2]); put('boss_reserve', o + 3, 0)
  end
  for n = 2, 5 do                                           -- four sparks (1 Sprite each) = the budget 4 of the drops and Items category, far from the Player
    wr8(sym('item_id') + n, LIFE); wr8(sym('item_fl') + n, 2); wr8(sym('item_tlo') + n, 0); wr8(sym('item_thi') + n, 0)
    wr8(sym('item_xlo') + n, 100 + 24 * n); wr8(sym('item_xhi') + n, 0); wr8(sym('item_ylo') + n, 110); wr8(sym('item_yhi') + n, 0)
  end
end
local entered = false
watch('oam_build', 'oam', true, function()
  entered = true
  if frame_number() + 1 >= WINDOW_START then draw_full() end
end)
on_exec('oam_build_done', function()
  if not entered then return end
  entered = false
  if saved then for _, s in ipairs(saved) do wr8(sym(s[1]) + s[2], s[3]) end; saved = nil end
end)
watch('hud_update', 'hud', false)
watch('sound_nmi', 'snd', false)
-- ---- the calls the ROM makes (audio)
local n_ev, n_sfx, n_mu, audio = 0, 0, 0, {}
on_exec('sound_event', function() n_ev = n_ev + 1; audio[#audio + 1] = 'ev:' .. frame_number() .. ':' .. emu.getState()['cpu.a'] end)
on_exec('famistudio_sfx_play', function() n_sfx = n_sfx + 1; audio[#audio + 1] = 'sfx:' .. frame_number() .. ':' .. emu.getState()['cpu.a'] end)
on_exec('famistudio_music_play', function() n_mu = n_mu + 1; audio[#audio + 1] = 'mu:' .. frame_number() .. ':' .. emu.getState()['cpu.a'] end)
-- ---- the route
local function give(id)             -- an Item on the Player: item_frame sees the overlap in the next frame
  wr8('item_id', id); wr8('item_fl', 2); wr8('item_tlo', 0); wr8('item_thi', 0)
  wr8('item_xlo', rd8(sym('ph_x') + 1)); wr8('item_xhi', rd8(sym('ph_x') + 2))
  wr8('item_ylo', rd8(sym('ph_y') + 1)); wr8('item_yhi', rd8(sym('ph_y') + 2))
end
local ACTIONS = {
  [300] = function() wr8('wpn_tmp_type', 0); wr16('wpn_tmp_val', 7) end,
  [360] = function() wr16('wpn_tmp_val', 3) end,
  [420] = function() wr16('wpn_tmp_val', 100) end,
  [600] = function() give(LIFE) end,
  [1000] = function() wr8('ph_health', 30) end,
  [1300] = function() give(HEART) end,
  [1800] = function() give(RELIC) end,
  [2400] = function() wr16('wpn_tmp_val', 42) end,
  [2700] = function() wr8('ph_health', 20) end,
  [DEFEAT_FRAME] = function() wr8('boss_def', 1); wr8('boss_flags', BF_DEFEAT_ANIM); wr8('boss_timer', 1); wr8('boss_state', LC_DYING_STATE) end,
}
local function band()
  local t = {}
  for i = 0, 127 do t[#t + 1] = ppu_read(0x2000 + i) end
  return t
end
info('session_fields', table.concat(FIELDS, ','))
local last_band = nil
on_frame(function(f)
  local oam, n = {}, 0
  for k = 0, 255 do oam[#oam + 1] = emu.read(sym('oam_buf') + k, CPUMEM) end
  for k = 1, 256, 4 do if oam[k] < 0xEF then n = n + 1 end end
  local t = band()
  local hex = {}
  for _, v in ipairs(t) do hex[#hex + 1] = string.format('%02x', v) end
  hex = table.concat(hex)
  local row = { rd8('rl_index'), rd8('tf_mode'), s16(sym('ph_x') + 1), s16(sym('ph_y') + 1), rd8('ph_inv'), rd8('ph_health'), rd8('ph_max_health'), rd8('boss_state'), rd8('boss_health'), rd8('boss_bar'),
                rd8('wpn_tmp_type'), rd16('wpn_tmp_val'), rd8('ability_mask'), rd8(sym('ability_mask') + 1), rd8('hud_fl'), rd8('hud_dirty'), rd16('audio_ticks'), rd8('snd_pri'), rd16('snd_jt'),
                n_ev, n_sfx, n_mu, n, fnv(oam), fnv(t), rd8('lag_count'), d_loop, nmi_d, cost_now.oam, cost_now.hud, cost_now.snd }
  info('sf' .. f, table.concat(row, ','))
  if hex ~= last_band then info('ht' .. f, hex); last_band = hex end
  cost_now.oam, cost_now.hud, cost_now.snd = 0, 0, 0
  if ACTIONS[f] then ACTIONS[f]() end
  if f == RUN_FRAMES then
    info('audio', table.concat(audio, ';'))
    for _, k in ipairs({ 'oam', 'hud', 'snd' }) do info('cost_max_' .. k, cost_max[k][1] .. '@' .. cost_max[k][2]); info('cost_n_' .. k, cost_n[k]) end
    finish()
    return true
  end
end)
