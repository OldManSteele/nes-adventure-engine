-- Task 9.6, part 4: replays test_harness/recordings/tour.txt (fed by run_rom's `recording`) and writes the per-frame state of the tour ROM. Used by test_tour_session.py.
-- Prepended before this script: lib.lua (by the runner), then the global RUN_FRAMES (the frame at which the run ends). It reads the ROM's state by symbol and writes nothing to it.
-- HARNESS INFO keys: session_fields and sf<frame> (the format of harness/statehash.py); cycles (the worst main-loop cycles by kind of frame: gameplay, camera, scroll, fade, respawn,
-- trigger, lag frames), combined (the NMI before the frame plus the frame), nmi_max, cycles_at (where each worst frame was), music (play and stop calls), intro_text (the Area name
-- read from the nametable in the middle of each Area_Intro: "frame:text;...").
local FIELDS = { "pad", "room", "area", "rtype", "state", "x", "y", "vx", "vy", "cam", "hp", "tf", "tfflags", "phase", "fdt", "museq", "rsroom", "rsx", "rsy", "song", "plays", "stops",
                 "mirror", "pal3", "lag" }
local function s16(a) local v = rd16(a) if v >= 32768 then v = v - 65536 end return v end
local function pos(name) return s16(sym(name) + 1) end

-- the Sound_Engine calls: a play (A = the song) and a stop that is a request to stop (not the stop that famistudio_init and music_play make themselves)
local cur_song, plays, stops = -1, 0, 0
local nmi_serial, play_serial = 0, -1
on_exec('nmi', function() nmi_serial = nmi_serial + 1 end)
on_exec('famistudio_music_play', function() cur_song = emu.getState()['cpu.a']; play_serial = nmi_serial; plays = plays + 1 end)
on_exec('famistudio_music_stop', function()
  if rd8('audio_enabled') == 0 or play_serial == nmi_serial then return end
  cur_song = -1; stops = stops + 1
end)

local function pal3()                 -- the background palette 3 (the HUD palette, $3F0C to $3F0F), as one number
  local h = 0
  for _, a in ipairs({ 0x3F0C, 0x3F0D, 0x3F0E, 0x3F0F }) do h = (h * 61 + ppu_read(a)) % 4294967291 end
  return h
end
local function fields()
  return { rd8('playtest_pad'), rd8('rl_index'), rd8('rl_area'), rd8('rl_type'), rd8('ph_state'), pos('ph_x'), pos('ph_y'), s16('ph_vx'), s16('ph_vy'), rd16('rl_cam'), rd8('ph_health'),
           rd8('tf_mode'), rd8('tf_flags'), rd8('fd_phase'), rd16('fd_t'), rd8('mu_seq'), rd8('rs_room'), rd16('rs_x'), rd16('rs_y'), cur_song, plays, stops, rd8('stream_mirror'),
           pal3(), rd8('lag_count') }
end
info('session_fields', table.concat(FIELDS, ','))

-- cycles by kind of frame (frame_begin to frame_end, interrupts inside), as in tour_loop.lua
local nmi_t, nmi_d, nmi_max, nmi_at = 0, 0, 0, 0
on_exec('nmi', function() nmi_t = cycles() end)
on_exec('nmi_end', function() nmi_d = cycles() - nmi_t; if nmi_d > nmi_max then nmi_max = nmi_d; nmi_at = rd16('playtest_frames') end end)
local C = { gameplay = 0, camera = 0, scroll = 0, fade = 0, respawn = 0, trigger = 0, refusal = 0, lags = 0 }
local X = { gameplay = 0, camera = 0, scroll = 0, fade = 0, respawn = 0, trigger = 0, refusal = 0 }
local CAT = {}
local cb, cam_b, tf_b = 0, 0, 0
on_exec('frame_begin', function() cb = cycles(); cam_b = rd16('rl_cam'); tf_b = rd8('tf_mode') end)
on_exec('frame_end', function()
  if cb == 0 or rd8('playtest_state') ~= 1 or rd16('playtest_frames') < 3 then return end
  local d = cycles() - cb
  local mode = (tf_b ~= 0) and tf_b or rd8('tf_mode')
  local k = 'gameplay'
  if mode == 2 and tf_b == 0 and (rd8('tf_flags') & 2) ~= 0 then k = 'refusal'     -- the frame in which transition_begin refused a Transition_Scroll and the fade took its place
  elseif mode == 1 then k = 'scroll'
  elseif mode == 2 then k = (rd8('tf_flags') & 1 ~= 0) and 'respawn' or 'fade'
  elseif rd8('ph_state') == 8 then k = 'trigger'
  elseif rd16('rl_cam') ~= cam_b then k = 'camera' end
  if nmi_d + d > X[k] then X[k] = nmi_d + d end
  if d > C[k] then C[k] = d; CAT[k] = string.format('%s@%d(room %d, state %d, phase %d)', k, rd16('playtest_frames'), rd8('rl_index'), rd8('ph_state'), rd8('fd_phase')) end
  if rd8('lag_flag') ~= 0 then C.lags = C.lags + 1 end
  cb = 0
end)

local texts = {}
on_frame(function(f)
  info('sf' .. f, table.concat(fields(), ','))
  if rd8('fd_phase') == 2 and rd16('fd_t') == 60 then            -- the middle of the Area_Intro: the Area name in tile row 17
    local s = {}
    for i = 0, 31 do local t = ppu_read(0x2220 + i); s[#s + 1] = (t == 0) and ' ' or string.char(t + 32) end
    texts[#texts + 1] = f .. ':' .. table.concat(s):gsub('^%s+', ''):gsub('%s+$', '')
  end
  if f == RUN_FRAMES then
    info('cycles', string.format('%d,%d,%d,%d,%d,%d,%d,%d', C.gameplay, C.camera, C.scroll, C.fade, C.respawn, C.trigger, C.refusal, C.lags))
    info('combined', string.format('%d,%d,%d,%d,%d,%d,%d', X.gameplay, X.camera, X.scroll, X.fade, X.respawn, X.trigger, X.refusal))
    info('nmi_max', nmi_max)
    info('nmi_at', nmi_at)
    local t = {} for _, v in pairs(CAT) do t[#t + 1] = v end
    info('cycles_at', table.concat(t, '; '))
    info('intro_text', table.concat(texts, ';'))
    finish()
    return true
  end
end)
