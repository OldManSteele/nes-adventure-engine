-- Task 13.4 part D2: the sound hooks of the boss sprite ROM (games/boss_sprites, --boss-sprites): Item collection, extra life, Ability acquisition, Boss defeat. Prepended: lib.lua and the
-- constants of test_sound_items.py (GEM, HEART, LIFE, RELIC = the Item indexes; AREA = the Area song; LC_DYING_STATE, BF_DEFEAT_ANIM, STEPS = the list of step names).
-- Everything is the ROM's own: the Item is placed on the Player and item_frame collects it (item_a.s, item_collect, item_apply), a Boss in the dying state with one frame of its timer left
-- ends in boss_defeat (boss.c). Logged from the ROM's calls: sound_event (frame:event), famistudio_sfx_play (frame:effect:stream offset), famistudio_music_play (frame:tick:song), snd_pri.
local events, plays, music = {}, {}, {}
on_exec('sound_event', function() events[#events + 1] = { f = frame_number(), e = emu.getState()['cpu.a'] } end)
on_exec('famistudio_sfx_play', function() local st = emu.getState(); plays[#plays + 1] = { f = frame_number(), e = st['cpu.a'], s = st['cpu.x'] } end)
on_exec('famistudio_music_play', function() music[#music + 1] = { f = frame_number(), t = rd16('audio_ticks'), song = emu.getState()['cpu.a'] } end)
local function clear_pool()
  for n = 0, 5 do wr8(sym('item_id') + n, 0xFF); wr8(sym('item_fl') + n, 2); wr8(sym('item_yhi') + n, 0); wr8(sym('item_ylo') + n, 0xFF) end
end
local function give(id)            -- an Item on the Player: item_frame sees the overlap in this frame
  wr8(sym('item_id'), id); wr8(sym('item_fl'), 2); wr8(sym('item_tlo'), 0); wr8(sym('item_thi'), 0)
  wr8(sym('item_xlo'), rd8(sym('ph_x') + 1)); wr8(sym('item_xhi'), rd8(sym('ph_x') + 2))
  wr8(sym('item_ylo'), rd8(sym('ph_y') + 1)); wr8(sym('item_yhi'), rd8(sym('ph_y') + 2))
end
local function boss_dies()         -- the Boss in the dying state with the last frame of the defeat animation: boss_frame calls boss_defeat
  wr8('boss_def', 1); wr8('boss_flags', BF_DEFEAT_ANIM); wr8('boss_timer', 1); wr8('boss_state', LC_DYING_STATE)
end
local function idle() return rd8(sym('famistudio_sfx_ptr_hi')) == 0 and rd16('snd_jt') == 0 end
local function since(list, n, fmt) local t = {}; for i = n + 1, #list do t[#t + 1] = fmt(list[i]) end; return table.concat(t, ',') end
-- Each step: wait for idle, clear the pool, act (the actions are frames apart), look 90 frames after the first action.
local ACTS = {
  gem = { { 0, function() give(GEM) end } },
  heart = { { 0, function() give(HEART) end } },
  life = { { 0, function() give(LIFE) end } },
  relic = { { 0, function() give(RELIC) end } },
  boss = { { 0, boss_dies } },
  item_then_boss = { { 0, function() give(GEM) end }, { 3, boss_dies } },
  boss_then_item = { { 0, boss_dies }, { 3, function() give(GEM) end } },
  boss_and_item_same_frame = { { 0, function() give(GEM); boss_dies() end } },
  item_then_life = { { 0, function() give(GEM) end }, { 3, function() give(LIFE) end } },
}
local results, i, state, at, n_ev, n_pl, n_mu = {}, 1, 'wait', 0, 0, 0, 0
local acts_done
on_frame(function(f)
  if f < 60 then return end
  if state == 'wait' then
    if idle() and f > at + 10 then
      clear_pool(); wr8('boss_state', 0); wr8('snd_pri', 0); wr8('snd_area', AREA)
      n_ev, n_pl, n_mu = #events, #plays, #music; at = f; acts_done = 0; state = 'act'
    end
  end
  if state == 'act' then
    local acts = ACTS[STEPS[i]]
    for k, a in ipairs(acts) do
      if f == at + a[1] and k > acts_done then a[2](); acts_done = k end
    end
    if f >= at + 90 then
      results[#results + 1] = STEPS[i] .. '=' .. since(events, n_ev, function(x) return x.e end) .. '/' .. since(plays, n_pl, function(x) return x.e .. '@' .. x.s end)
        .. '/' .. since(music, n_mu, function(x) return x.song .. '@' .. x.t end) .. '/left' .. (rd8('item_id') == 0xFF and 0 or 1)
      i = i + 1; state = 'wait'; at = f
      if i > #STEPS then info('results', table.concat(results, ';')); finish(); return true end
    end
  end
  if f > 6000 then expect_true('sound items scene finished', false, 'step ' .. i); finish(); return true end
end)
