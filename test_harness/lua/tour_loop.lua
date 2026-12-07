-- Task 9.6, part 2: drives the tour ROM through each kind of transition once, with scripted input (a small state machine, one step per leg of the route).
-- Used by test_harness/tests/test_tour_loop.py. Each step ends when the transition it started completes (or its own condition holds); the next frames are idle ("settle") so the
-- HUD queue is flushed, then the step's results are written as `info` lines. A step that does not end in its frame cap fails the run.
local PAD = {RIGHT = 0x01, LEFT = 0x02, DOWN = 0x04, UP = 0x08, START = 0x10, SELECT = 0x20, B = 0x40, A = 0x80}
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)

-- Task 9.6 part 3: the Sound_Engine. Needs apu_log.lua before this file (the APU register log). Every call of famistudio_music_play (A = the song) and famistudio_music_stop is
-- an event of the step that is running: "frame in the step : play or stop : song : fd_phase : fd_t : the Playfield is black". The NMI runs the call at the end of the frame
-- whose main loop made the request, after its PPU work, so the palette (the $3F00 to $3F0B colours) and fd_t are those of that frame.
local n = 0
local EV, cur_song, init_song = {}, -1, nil
local function black() for i = 0, 11 do if ppu_read(0x3F00 + i) ~= 0x0F then return false end end return true end
local function ev(kind, song)
  EV[#EV + 1] = string.format('%d:%s:%d:%d:%d:%d', n, kind, song, rd8('fd_phase'), rd16('fd_t'), black() and 1 or 0)
end
-- famistudio_init and famistudio_music_play call famistudio_music_stop themselves: a stop counts only when audio_enabled is 1 and no play came in the same NMI (a request to stop)
local nmi_serial, play_serial = 0, -1
on_exec('nmi', function() nmi_serial = nmi_serial + 1 end)
on_exec('famistudio_music_play', function()
  cur_song = emu.getState()['cpu.a']
  play_serial = nmi_serial
  if init_song == nil then init_song = cur_song end
  ev('play', cur_song)
end)
on_exec('famistudio_music_stop', function()
  if rd8('audio_enabled') == 0 or play_serial == nmi_serial then return end
  cur_song = -1
  ev('stop', -1)
end)
-- APU writes of every sound update while a song plays (famistudio_song_speed is 0 when stopped, bit 7 when paused)
local AP = { playing = 0, min = 1000000, zero = 0, stopped = 0, stopped_writes = 0 }
apu_tick_hook(function(k, snap, writes)
  local sp = rd8('famistudio_song_speed')
  if sp ~= 0 and sp < 0x80 then
    AP.playing = AP.playing + 1
    if writes < AP.min then AP.min = writes end
    if writes == 0 then AP.zero = AP.zero + 1 end
  else
    AP.stopped = AP.stopped + 1
  end
end)
-- the whole NMI (nmi to the rti, IRQs inside it included) and the frame that it opens: the NMI before frame_begin plus the main loop work up to frame_end must fit the 29,780 cycles of a frame
local nmi_t, nmi_d, nmi_max = 0, 0, 0
on_exec('nmi', function() nmi_t = cycles() end)
on_exec('nmi_end', function() nmi_d = cycles() - nmi_t; if nmi_d > nmi_max then nmi_max = nmi_d end end)
local X = { gameplay = 0, camera = 0, scroll = 0, fade = 0, respawn = 0, trigger = 0 }
local function s16(a) local v = rd16(a) if v >= 32768 then v = v - 65536 end return v end
local function px() return s16(sym('ph_x') + 1) end
local function py() return s16(sym('ph_y') + 1) end
local skip = 0          -- frames after a teleport are not measured: a jump of hundreds of pixels is not a frame of play
local function poke(x, y, vy)
  skip = 3
  wr8('ph_x', 0); wr16(sym('ph_x') + 1, x); wr8('ph_y', 0); wr16(sym('ph_y') + 1, y)
  wr16('ph_vx', 0); wr16('ph_vy', (vy or 0) & 0xFFFF)
end

-- cycles of the main loop by kind of frame (frame_begin to frame_end, interrupts inside it included)
local C = { gameplay = 0, camera = 0, scroll = 0, fade = 0, respawn = 0, trigger = 0, lags = 0 }
local CAT = {}
local cb, cam_b, tf_b = 0, 0, 0
on_exec('frame_begin', function() cb = cycles(); cam_b = rd16('rl_cam'); tf_b = rd8('tf_mode') end)
on_exec('frame_end', function()
  if cb == 0 or rd8('playtest_state') ~= 1 or rd16('playtest_frames') < 3 then return end
  local d = cycles() - cb
  local tf_e = rd8('tf_mode')
  local mode = (tf_b ~= 0) and tf_b or tf_e
  local k = 'gameplay'
  if skip > 0 then skip = skip - 1; cb = 0; return end
  if mode == 1 then k = 'scroll'
  elseif mode == 2 then k = (rd8('tf_flags') & 1 ~= 0) and 'respawn' or 'fade'
  elseif rd8('ph_state') == 8 then k = 'trigger'
  elseif rd16('rl_cam') ~= cam_b then k = 'camera' end
  if nmi_d + d > X[k] then X[k] = nmi_d + d end
  if d > C[k] then C[k] = d; CAT[k] = string.format('%s@%d(room %d, state %d, phase %d)', k, rd16('playtest_frames'), rd8('rl_index'), rd8('ph_state'), rd8('fd_phase')) end
  if rd8('lag_flag') ~= 0 then C.lags = C.lags + 1 end
  cb = 0
end)

local T
local function reset_track() T = { len = 0, intro = 0, mode = 0, maxcam = 0, text = '', prev = 0, completed = false, music0 = rd8('mu_seq') } end
reset_track()

local function track()
  local tf = rd8('tf_mode')
  T.completed = false
  if tf ~= 0 then
    T.len = T.len + 1
    if T.mode == 0 then T.mode = tf end
  elseif T.prev ~= 0 then
    T.len = T.len + 1
    T.completed = true
  else
    local cam = rd16('rl_cam')
    if cam > T.maxcam then T.maxcam = cam end
  end
  T.prev = tf
  if rd8('fd_phase') == 2 then
    T.intro = 1
    if rd16('fd_t') == 60 then
      local s = {}
      for i = 0, 31 do local t = ppu_read(0x2220 + i); s[#s + 1] = (t == 0) and ' ' or string.char(t + 32) end
      T.text = table.concat(s):gsub('^%s+', ''):gsub('%s+$', '')
    end
  end
end

local function row3()
  local s = {}
  for i = 0, 26 do local t = ppu_read(0x2062 + i); s[#s + 1] = (t == 0) and ' ' or string.char(t + 32) end
  return table.concat(s)
end

local function row2()                   -- the status line of playtest.c, 28 Tiles from tile row 2, column 2 (the tour's own layout: GROUND H050 X0096 Y0168 VD00)
  local s = {}
  for i = 0, 27 do local t = ppu_read(0x2042 + i); s[#s + 1] = (t == 0) and ' ' or string.char(t + 32) end
  return table.concat(s)
end
local function snap(extra)
  return table.concat({ rd8('rl_index'), rd8('rl_area'), rd8('ph_state'), px(), py(), s16(sym('ph_vx')), s16(sym('ph_vy')), rd16('rl_cam'), rd8('ph_health'), rd8('tf_mode'),
                        rd8('mu_seq') - T.music0, rd8('rs_room'), rd16('rs_x'), rd16('rs_y'), T.len, T.intro, T.maxcam, T.mode, cur_song, rd8('famistudio_song_speed'), T.text }, ',')
end

local steps = {}
local function add(name, start, tick, cap) steps[#steps + 1] = { name = name, start = start, tick = tick, cap = cap or 1700 } end
-- Hold a direction; when the Player stands and has not moved for 2 frames (a step of bricks in the way), jump, holding A while it rises (a Full_Jump, 38 pixels).
local last_x, stall, jumping = nil, 0, false
local function walk(dir)
  return function(n)
    local x, st, vy = px(), rd8('ph_state'), s16(sym('ph_vy'))
    stall = (x == last_x) and stall + 1 or 0
    last_x = x
    local pad = dir
    if st == 0 and stall >= 2 then jumping = true end
    if st == 1 and jumping and vy < 0 then pad = pad | PAD.A elseif st ~= 1 and not (st == 0 and stall >= 2) then jumping = false end
    if st == 0 and stall >= 2 then pad = pad | PAD.A end
    pad_now = pad
    return T.completed
  end
end
local function respawn_after(n0) return function(n) if n == n0 then pad_now = PAD.SELECT elseif n == n0 + 1 then pad_now = 0 end return n > n0 + 1 and T.completed end end
local function force_dead() wr8('ph_state', 6); wr8('ph_health', 0) end

add('boot', nil, function(n) pad_now = 0; return n >= 130 end, 200)
add('start_to_hub', nil, walk(PAD.RIGHT))
add('hub_to_start', nil, walk(PAD.LEFT))
add('start_to_hub_again', nil, walk(PAD.RIGHT))
add('spikes_kill', function() wr8('ph_health', 1) end, function(n) pad_now = PAD.RIGHT; return rd8('ph_state') == 6 end, 400)
add('respawn_start', nil, respawn_after(5), 400)
add('start_to_hub_3', nil, walk(PAD.RIGHT))
add('hub_up', function() poke(112, 4, -0x200) end, function(n) pad_now = 0; return T.completed end, 300)
add('climb_down', nil, function(n) pad_now = (n == 1) and (PAD.DOWN | PAD.A) or PAD.DOWN; return T.completed end, 300)
add('hub_up_again', function() poke(112, 4, -0x200) end, function(n) pad_now = 0; return T.completed end, 300)
add('area_up', function() poke(112, 4, -0x200) end, function(n) pad_now = 0; return T.completed end, 600)
add('death_canyon', force_dead, respawn_after(3), 600)
add('arrival_to_corridor', function() poke(224, 152, 0) end, walk(PAD.RIGHT), 300)
local door_pressed = false
add('door_in', function() poke(928, 152, 0); door_pressed = false end, function(n)
  if not door_pressed and n >= 80 then pad_now = PAD.UP; door_pressed = true
  else pad_now = 0 end
  return T.completed
end, 400)
add('door_out', nil, function(n) pad_now = (n == 1) and PAD.UP or 0; return n > 1 and T.completed end, 300)
add('corridor_to_arrival', function() poke(40, 152, 0) end, function(n)
  pad_now = (n > 6 and rd16('rl_cam') == 0) and PAD.LEFT or 0
  return T.completed
end, 400)
add('area_down', function() poke(112, 184, 0x200) end, function(n) pad_now = 0; return T.completed end, 600)
add('death_meadow', force_dead, respawn_after(3), 600)

local cur, settle = 1, nil
local function begin_step()
  reset_track()
  n = 0
  EV = {}
  settle = nil
  if steps[cur].start then steps[cur].start() end
end
local started = false
on_frame(function(f)
  if not started then started = true; begin_step() end
  track()
  n = n + 1
  local s = steps[cur]
  if settle ~= nil then
    settle = settle - 1
    pad_now = 0
    if settle == 0 then
      info('step_' .. s.name, s.snap1 .. '|' .. snap() .. '|' .. row3() .. '|' .. row2())
      info('events_' .. s.name, table.concat(EV, ';'))
      cur = cur + 1
      if cur > #steps then
        info('cycles', string.format('%d,%d,%d,%d,%d,%d,%d', C.gameplay, C.camera, C.scroll, C.fade, C.respawn, C.trigger, C.lags))
        info('combined', string.format('%d,%d,%d,%d,%d,%d', X.gameplay, X.camera, X.scroll, X.fade, X.respawn, X.trigger))
        info('nmi_max', nmi_max)
        info('audio', string.format('%d,%d,%d,%d,%d', AP.playing, AP.min, AP.zero, AP.stopped, init_song or -1))
        info('steps', #steps)
        local t = {} for _, v in pairs(CAT) do t[#t + 1] = v end
        info('cycles_at', table.concat(t, '; '))
        finish()
        return true
      end
      begin_step()
    end
    return
  end
  if s.tick(n) then
    s.snap1 = snap()
    settle = 8
    pad_now = 0
  elseif n > s.cap then
    expect_true('step ' .. s.name .. ' ended within ' .. s.cap .. ' frames', false)
    s.snap1 = snap()
    settle = 1
  end
end)
