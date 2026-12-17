-- Task 13.4 part E: the music of the game flow (games/flow_sound, `--flow-sound`: the --flow ROM with the Sound_Engine; flow_demo turns the music requests of fade.c and flow.c into songs). Prelude (test_sound_flow.py):
-- none. The route is the player's, through the free-running ROM (world_probe.c flow_demo): the title (MU_TITLE), the Story_Scroll after the idle time, START back to the title, START: the New Game (the Ready_Screen,
-- MU_READY, and the fade-in, MU_AREA), SELECT (the stand-in death: MU_DEATH, the death effect, then the respawn with the Ready_Screen), and a last death with one life: the Game Over screen (MU_OVER).
-- Records (info, one per segment), items joined by ';': `play:<song>:<frame>`, `stop:<frame>:<tick>` (famistudio_music_stop), `sfx:<effect>:<frame>`, `mu:<frame>:<mu_req>` (the first frame that mu_seq changes), `mode:<frame>:<fl_mode>`.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local log = {}
-- DR9: the whole Sound_Engine tick of each NMI, from audio_nmi (the music and effect requests) to the end of famistudio_update, for every tick of the run (the five songs and the death effect play in it).
-- The cycles of a split IRQ that lands inside the tick are not the Sound_Engine's and are taken off (irq to irq_exit). A tick that starts a song (famistudio_music_play) is reported apart, as `start`.
local t0, worst_tick, ticks, in_tick, irq_c, irq_t0, played, worst_start, worst_update, tu = 0, 0, 0, false, 0, 0, false, 0, 0, 0
on_exec('audio_nmi', function() t0 = cycles(); in_tick = true; irq_c = 0; played = false end)
on_exec('irq', function() irq_t0 = cycles() end)
on_exec('irq_exit', function() if in_tick then irq_c = irq_c + (cycles() - irq_t0) + 6 end end)
on_exec('audio_update_begin', function() tu = cycles() end)
on_exec('audio_update_end', function()
  local c = cycles() - t0 - irq_c; in_tick = false; ticks = ticks + 1
  if played then if c > worst_start then worst_start = c end
  else
    if c > worst_tick then worst_tick = c end
    local u = cycles() - tu - irq_c; if u > worst_update then worst_update = u end
  end
end)
on_exec('famistudio_music_play', function() played = true; log[#log + 1] = 'play:' .. emu.getState()['cpu.a'] .. ':' .. frame_number() end)
on_exec('famistudio_music_stop', function() log[#log + 1] = 'stop:' .. frame_number() .. ':' .. rd16('audio_ticks') end)
on_exec('famistudio_sfx_play', function() log[#log + 1] = 'sfx:' .. emu.getState()['cpu.a'] .. ':' .. frame_number() end)
local last_seq, last_mode = rd8('mu_seq'), rd8('fl_mode')
local function watch(f)
  local s = rd8('mu_seq')
  if s ~= last_seq then log[#log + 1] = 'mu:' .. f .. ':' .. rd8('mu_req'); last_seq = s end
  local m = rd8('fl_mode')
  if m ~= last_mode then log[#log + 1] = 'mode:' .. f .. ':' .. m; last_mode = m end
end
local steps = {}
local function add(wait, fn, cond) steps[#steps + 1] = { wait = wait, fn = fn, cond = cond } end
local function mark(name) return function() info(name, table.concat(log, ';')); log = {} end end
local function press(b) return function() pad_now = b end end
local function release() pad_now = 0 end
local function mode(m) return function() return rd8('fl_mode') == m and rd8('fl_phase') == 2 end end
local function playing() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
add(0, function() end, mode(FM_TITLE))
add(60, mark('title'))
add(0, function() end, mode(FM_STORY))
add(120, mark('story'))
add(0, press(0x10)); add(2, release)
add(0, function() end, mode(FM_TITLE))
add(60, mark('back'))
add(0, press(0x10)); add(2, release)
add(0, function() end, playing)
add(30, mark('newgame'))
add(0, function() wr8('lives', 2) end)
add(0, press(0x20)); add(2, release)
add(0, function() end, function() return rd8('fl_phase') == 2 end)
add(0, function() end, playing)
add(30, mark('death1'))
add(0, function() wr8('lives', 1) end)
add(0, press(0x20)); add(2, release)
add(0, function() end, mode(FM_CHOICE))
add(30, mark('over'))
add(0, function() info('dr9', worst_tick .. ':' .. ticks .. ':' .. worst_start .. ':' .. worst_update); finish() end)
local idx, left, began = 1, nil, false
on_frame(function(f)
  watch(f)
  if f < 12 then return end
  if f > 9000 then expect_true('route finished in time', false, tostring(idx)); finish(); return true end
  local s = steps[idx]
  if not s then return true end
  if not began then left = s.wait; began = true end
  if left > 0 then left = left - 1; return end
  if left == 0 then left = -1; s.fn() end
  if s.cond and not s.cond() then return end
  idx = idx + 1; began = false
end)
