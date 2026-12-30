-- Task 13.4 part E: the music switching of the boss sprite ROM (games/boss_sprites, --boss-sprites). Prelude (test_sound_music.py): ANNEX, YARD, CELLAR (Room indexes), LC_DYING_STATE, BF_DEFEAT_ANIM.
-- The route (everything is the ROM's own code): boot in the annex (the Room load spawns the Boss), the Boss defeat (boss_state dying with one frame of its timer left: boss_frame calls boss_defeat),
-- the Doorway west to the yard, the Defeated_Flag cleared by the test, the Doorway east back to the annex (the Room load spawns the Boss again), the second defeat, the Doorway to the yard and the
-- Door `gate` to the cellar (a Fade_Transition with the Area_Intro jingle).
-- The Boss code is in code bank 4: the banks 0, 2, 4 and 6 share the $8000 window, so the exec callbacks of boss_room_load and boss_defeat check bank_r6.
-- Records (info, one per segment): items joined by ';': `play:<song>:<frame>:<tick>` (famistudio_music_play), `stop:<frame>:<tick>` (famistudio_music_stop), `load:<frame>` (boss_room_load),
-- `defeat:<frame>` (boss_defeat), `in:<frame>` (the first frame of the fade-in phase FP_IN), `mu:<frame>:<seq>` (the first frame a new boss_mu_seq is seen).
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local log = {}
on_exec('famistudio_music_play', function() log[#log + 1] = 'play:' .. emu.getState()['cpu.a'] .. ':' .. frame_number() .. ':' .. rd16('audio_ticks') end)
on_exec('famistudio_music_stop', function() log[#log + 1] = 'stop:' .. frame_number() .. ':' .. rd16('audio_ticks') end)
on_exec('boss_room_load', function() if rd8('bank_r6') ~= 4 then return end log[#log + 1] = 'load:' .. frame_number() end)
on_exec('boss_defeat', function() if rd8('bank_r6') ~= 4 then return end log[#log + 1] = 'defeat:' .. frame_number() end)
local last_seq, in_seen = rd8('boss_mu_seq'), false
local function watch(f)
  local s = rd8('boss_mu_seq')
  if s ~= last_seq then log[#log + 1] = 'mu:' .. f .. ':' .. s; last_seq = s end
  local p = rd8('fd_phase')
  if p == 5 and not in_seen then log[#log + 1] = 'in:' .. f; in_seen = true elseif p ~= 5 then in_seen = false end
end
local function poke(x, y)
  wr8('ph_x', 0); wr16(sym('ph_x') + 1, x); wr8('ph_y', 0); wr16(sym('ph_y') + 1, y)
  wr16('ph_vx', 0); wr16('ph_vy', 0)
end
local function boss_dies() wr8('boss_def', 0); wr8('boss_flags', BF_DEFEAT_ANIM); wr8('boss_timer', 1); wr8('boss_state', LC_DYING_STATE) end
local function loaded(room) return function() return rd8('rl_index') == room and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end end
local steps = {}
local function add(wait, fn, cond) steps[#steps + 1] = { wait = wait, fn = fn, cond = cond } end
local function mark(name) return function() info(name, table.concat(log, ';')); log = {} end end
add(100, mark('boot'))
add(0, boss_dies)
add(40, mark('defeat'))
add(0, function() wr8('defeated_flags', 0); poke(12, 152); pad_now = 0x02 end, loaded(YARD))
add(0, function() pad_now = 0 end)
add(30, mark('leave'))
add(0, function() poke(232, 152); pad_now = 0x01 end, loaded(ANNEX))
add(0, function() pad_now = 0 end)
add(40, mark('reenter'))
add(0, boss_dies)
add(40, mark('defeat2'))
add(0, function() poke(12, 152); pad_now = 0x02 end, loaded(YARD))
add(0, function() pad_now = 0 end)
add(30, function() log = {}; poke(196, 152); pad_now = 0x08 end)
add(0, function() pad_now = 0 end, loaded(CELLAR))
add(60, mark('door'))
add(0, function() finish() end)
local idx, left, began = 1, nil, false
on_frame(function(f)
  watch(f)
  if f > 4000 then expect_true('route finished in time', false, tostring(idx)); finish(); return true end
  local s = steps[idx]
  if not s then return true end
  if not began then left = s.wait; began = true end
  if left > 0 then left = left - 1; return end
  if left == 0 then left = -1; s.fn() end
  if s.cond and not s.cond() then return end
  idx = idx + 1; began = false
end)
