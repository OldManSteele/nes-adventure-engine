-- Task 4.3: replay a recorded session through the spike ROM, check it, and record the per-frame state (R50.2).
-- Docs: docs/engineering-notes/task-04/4.3-recorded-session-replay.md.
-- Use with a recording (REC), after scroll_check.lua, with the Room chosen by a global:
--   harness run <rom> <recording> --script lua/scroll_check.lua --script lua/session_check.lua --define SESSION_ROOM=horizontal
-- The script plays the part of a menu: at frame 10 it picks the Room, starts it and switches the spike's controller mapping on
-- (t_pad_mode). From then on the Player moves only through the controller; nothing else is written to the ROM's RAM.
--
-- Checks (each a PASS or FAIL line; the 4.2 limits are checked by the runner on every run):
--   * the controller byte the ROM read in a frame equals the recording line of that frame;
--   * the Player position equals an independent model of the mapping (walk 2, run with B 16, clamped to the Room);
--   * the Camera stays in the Room and moves at most 16 pixels a frame;
--   * the shared PPU scroll check (scroll_check.lua, Camera read from the ROM) on every frame;
--   * no lag frame, one logic frame per frame;
--   * the session reaches both ends of the Room (Player and Camera) and both Camera speeds (walk and run).
--
-- Per-frame state (read at the end of every frame, the same moment in every run). Printed as INFO session_fields=<names> and
-- sf<frame>=<values>; harness/statehash.py turns it into one hash per frame:
local FIELDS = {
  "pad",           -- t_pad: the controller byte the ROM read
  "pad_reads",     -- t_pad_reads (8 bit counter)
  "dx",            -- t_player_dx as a signed number: the step the mapping chose
  "logic_frames",  -- t_logic_frames (16 bit)
  "player",        -- Player position in pixels: player_x (Horizontal) or vplayer_y (Vertical)
  "cam",           -- Camera in pixels: cam_x or vcam_y
  "ring_c",        -- vring_c, the ring pixel of the first Playfield line (Vertical; 0 in a Horizontal Room)
  "ring_origin",   -- vring_origin, the ring slot of Room row 0 (Vertical; 0 in a Horizontal Room)
  "camera_x", "camera_y", "camera_nt",  -- the Camera registers that the NMI gave the PPU
  "spl_d",         -- distance to the second split (Vertical; 0 if none)
  "queued", "flushed",  -- stream_queued, stream_flushed: Streaming entries published and written
  "lag_count",     -- lag frames so far
  "audio_ticks",   -- sound updates done (16 bit)
  "nt_changed",    -- how many of the 64 nametable rows (32 bytes each; 30 tile rows and 2 attribute rows per nametable) differ from the frame before
  "nt_hash",       -- FNV-1a over the checksums of the 64 rows
}
local ROOM = SESSION_ROOM
local ok_room = (ROOM == "horizontal" or ROOM == "vertical")
if not ok_room then
  expect_true("session room", false,
              "SESSION_ROOM must be defined as horizontal or vertical (--define SESSION_ROOM=horizontal), got " .. tostring(ROOM))
  finish()
elseif REC == nil then
  expect_true("session recording", false, "this script needs a recording")
  finish()
else
  local VERT = ROOM == "vertical"
  -- Room size (spike Rooms: 81 x 13 Metatiles, 16 x 45 Metatiles); a change of the Room data shows as a failed end-of-Room check
  local PMAX = VERT and (45 * 16 - 1) or (81 * 16 - 1)
  local CMAX = VERT and (45 * 16 - 208) or (81 * 16 - 256)
  local LOW, HIGH = VERT and 104 or 128, VERT and 104 or 128        -- the Camera keeps the Player on the centre (R2.13, R2.14, task 13A.1)
  local WALK, RUN = 2, 16
  local PLAYER, CAM = VERT and "vplayer_y" or "player_x", VERT and "vcam_y" or "cam_x"
  local FWD, BACK = VERT and 0x04 or 0x01, VERT and 0x08 or 0x02    -- Down / Up, or Right / Left
  local NT_BASE = VERT and { 0x2000, 0x2800 } or { 0x2000, 0x2400 }  -- the two physical nametables (horizontal / vertical mirroring)
  local SETUP_FRAME = 10
  local N = #REC

  local function model_dx(pad)
    local f, b = pad & FWD ~= 0, pad & BACK ~= 0
    local speed = (pad & 0x40 ~= 0) and RUN or WALK
    if f and not b then return speed elseif b and not f then return -speed end
    return 0
  end
  local function signed8(v) if v >= 128 then return v - 256 end return v end

  -- nametable rows: 32 bytes each, 2 x 32 rows
  local PPUMEM = emu.memType.nesPpuMemory
  local row_sum, prev_sum = {}, {}
  local function fnv(h, b) return ((h ~ b) * 16777619) & 0xFFFFFFFF end
  local function nametables()
    local changed, h = 0, 2166136261
    local n = 0
    for _, base in ipairs(NT_BASE) do
      for r = 0, 31 do
        local s = 2166136261
        local a = base + r * 32
        for i = 0, 31 do s = fnv(s, emu.read(a + i, PPUMEM)) end
        n = n + 1
        if prev_sum[n] ~= s then changed = changed + 1 end
        prev_sum[n] = s
        h = fnv(fnv(fnv(fnv(h, s & 255), (s >> 8) & 255), (s >> 16) & 255), (s >> 24) & 255)
      end
    end
    return changed, h
  end

  local SC = scroll_check{ irq_line = 30, last_hud_line = 31, hud_r0 = 0, area_r0 = 4, area_r1 = 6, camera = "symbols",
                           active = function() return rd8("room_ready") == 1 end }

  local rows = {}
  local S = { ready_at = nil, last_logic = nil, model = 0, pad_bad = 0, pad_first = nil, player_bad = 0, player_first = nil,
              cam_bad = 0, cam_first = nil, logic_bad = 0, logic_first = nil, pmin = 99999, pmax = 0, cmin = 99999, cmax = 0,
              prev_cam = nil, speeds = {}, lag_bad = 0 }

  at_frame(SETUP_FRAME, function()
    wr16("t_room_start", 0)
    wr8("t_room_mode", VERT and 2 or 1)
    wr8("t_ring_origin", 0)
    wr8("t_pad_mode", 1)
    wr8("t_frame_mode", 1)
  end)

  on_frame(function(f)
    local ready = rd8("room_ready") == 1
    local logic = rd16("t_logic_frames")
    local player, cam = rd16(PLAYER), rd16(CAM)
    local pad = rd8("t_pad")
    if ready then
      if S.ready_at == nil then
        S.ready_at, S.last_logic, S.prev_cam = f, logic, cam
        S.model = player
      elseif (logic - S.last_logic) & 0xFFFF ~= 1 then
        S.logic_bad = S.logic_bad + 1
        S.logic_first = S.logic_first or string.format("frame %d: %d logic frames since the frame before", f, (logic - S.last_logic) & 0xFFFF)
        S.last_logic = logic
      else
        S.last_logic = logic
        -- the controller byte of this frame, the step the mapping must choose and the Player it must reach
        if pad ~= REC[f] then
          S.pad_bad = S.pad_bad + 1
          S.pad_first = S.pad_first or string.format("frame %d: ROM read 0x%02X, recording has 0x%02X", f, pad, REC[f])
        end
        local m = S.model + model_dx(REC[f])
        if m < 0 then m = 0 elseif m > PMAX then m = PMAX end
        S.model = m
        if player ~= m then
          S.player_bad = S.player_bad + 1
          S.player_first = S.player_first or string.format("frame %d: Player %d, model %d", f, player, m)
        end
        local d = math.abs(cam - S.prev_cam)
        if cam > CMAX or d > 16 then
          S.cam_bad = S.cam_bad + 1
          S.cam_first = S.cam_first or string.format("frame %d: Camera %d (moved %d, Room limit %d)", f, cam, d, CMAX)
        end
        if d > 0 then S.speeds[d] = true end
        S.prev_cam = cam
      end
      S.pmin, S.pmax = math.min(S.pmin, player), math.max(S.pmax, player)
      S.cmin, S.cmax = math.min(S.cmin, cam), math.max(S.cmax, cam)
    end
    local changed, nt_hash = nametables()
    rows[f] = table.concat({
      pad, rd8("t_pad_reads"), signed8(rd8("t_player_dx")), logic, player, cam,
      VERT and rd16("vring_c") or 0, VERT and rd8("vring_origin") or 0,
      rd8("camera_x"), rd8("camera_y"), rd8("camera_nt"), rd8("spl_d"),
      rd8("stream_queued"), rd8("stream_flushed"), rd8("lag_count"), rd16("audio_ticks"),
      changed, nt_hash }, ",")
    if f == N then
      local speed_list = {}
      for d in pairs(S.speeds) do table.insert(speed_list, d) end
      table.sort(speed_list)
      expect_true("ROM read the recorded controller state on every frame", S.pad_bad == 0, (S.pad_first or "") .. " (" .. S.pad_bad .. " frames differ)")
      expect_true("Player position equals the controller mapping model", S.player_bad == 0, (S.player_first or "") .. " (" .. S.player_bad .. " frames differ)")
      expect_true("Camera stays in the Room and moves at most 16 pixels a frame", S.cam_bad == 0, (S.cam_first or "") .. " (" .. S.cam_bad .. " frames)")
      expect_true("one logic frame per frame", S.ready_at ~= nil and S.logic_bad == 0, S.ready_at == nil and "the Room never became ready" or ((S.logic_first or "") .. " (" .. S.logic_bad .. " frames)"))
      expect_true("no lag frames", rd8("lag_count") == 0, "lag count " .. rd8("lag_count"))
      SC.report(expect_true)
      expect_true("PPU scroll check ran on the session", SC.nerr == 0 and SC.stats.frames >= N - 20,
                  SC.nerr .. " failures, " .. SC.stats.frames .. " frames checked of " .. N)
      expect_true("session reaches both ends of the Room (Player 0 and " .. PMAX .. ", Camera 0 and " .. CMAX .. ")",
                  S.pmin == 0 and S.pmax == PMAX and S.cmin == 0 and S.cmax == CMAX,
                  string.format("Player %d to %d, Camera %d to %d", S.pmin, S.pmax, S.cmin, S.cmax))
      expect_true("session shows both Camera speeds (walk 2 and run 16)", S.speeds[WALK] == true and S.speeds[RUN] == true,
                  "Camera steps seen: " .. table.concat(speed_list, ","))
      info("camera_steps", table.concat(speed_list, ","))
      info("player_range", S.pmin .. "-" .. S.pmax)
      info("camera_range", S.cmin .. "-" .. S.cmax)
      info("session_fields", table.concat(FIELDS, ","))
      for i = 1, N do print("HARNESS INFO sf" .. i .. "=" .. rows[i]) end
      finish()
      return true
    end
  end)
end
