-- Task 8.7: the recorded session of the playable demo. Docs: docs/engineering-notes/task-08/8.7-playable-demo.md.
-- Prepended before this script (by test_playtest.py): lib.lua (by the runner), then the globals
--   RUN_FRAMES   the frame at which the run ends
--   HUD_FRAMES   a table of frames at which the 27 Tiles of the HUD status line are read from the PPU (info key hud<frame>)
-- The script reads the ROM's state by symbol and writes nothing to it. It prints, as `HARNESS INFO` keys:
--   session_fields, sf<frame>   the per-frame state, in the format of harness/statehash.py (the fields are listed in FIELDS)
--   hud<frame>                  the 27 HUD Tiles of the status line at the frames of HUD_FRAMES, as hex
--   hitbox                      ph_hbx,ph_hby,ph_hbw,ph_hbh read once the main loop runs
--   vblank_max                  the largest cycles of the NMI's PPU work (nmi to nmi_ppu_done) in a frame that did not lag
--   cyc_total, cyc_input, cyc_hazard, cyc_physics, cyc_box, cyc_hud, logic_frames   the largest cycles of each part of a frame of the main loop (after the Room load)
-- Cycle parts, each from one label of the main loop to the next one (the frame begins at frame_begin and ends at frame_end):
--   input    _pad_read_stable to _pt_touching_hazard (the frames in which the test ran): the controller read, from inside its banked call, and the edge logic
--   hazard   _pt_touching_hazard to _physics_step (the frames in which the test ran)
--   physics  _physics_step to _pt_draw_box: the banked call, the Physics_Step and the return
--   box      _pt_draw_box to _pt_draw_hud: the stand-in box in the OAM shadow buffer
--   hud      _pt_draw_hud to frame_end: the status line, including the entry queued for the NMI
local FIELDS = { "pf", "pad", "x", "y", "vx", "vy", "state", "flags", "hp", "inv", "drop", "coyote", "buffer", "land", "ev", "kb", "paused",
                 "hazard", "oam_y0", "oam_x0", "oam_tile0", "lag_count" }
local function s16(a)
  local v = rd16(a)
  if v >= 32768 then v = v - 65536 end
  return v
end
local function pos(name) return s16(sym(name) + 1) end          -- the pixel part of a 3 byte position (fraction, low, high)
local function fields()
  return { rd16("playtest_frames"), rd8("playtest_pad"), pos("ph_x"), pos("ph_y"), s16("ph_vx"), s16("ph_vy"), rd8("ph_state"), rd8("ph_flags"),
           rd8("ph_health"), rd8("ph_inv"), rd8("ph_drop"), rd8("ph_coyote"), rd8("ph_buffer"), rd8("ph_land"), rd8("ph_ev"), rd8("ph_kb"), rd8("ph_paused"),
           rd8("playtest_hazard"), emu.read(0x200, emu.memType.nesMemory), emu.read(0x203, emu.memType.nesMemory), emu.read(0x201, emu.memType.nesMemory),
           rd8("lag_count") }
end
info("session_fields", table.concat(FIELDS, ","))
local want_hud = {}
for _, f in ipairs(HUD_FRAMES) do want_hud[f] = true end
local function hud_line()
  local t = {}
  for a = 0x2042, 0x2042 + 26 do t[#t + 1] = string.format("%02x", ppu_read(a)) end
  return table.concat(t)
end
-- Cycles of the parts of a frame of the main loop.
local C = { total = 0, input = 0, hazard = 0, physics = 0, box = 0, hud = 0 }
local cur, counted = {}, 0
on_exec("frame_begin", function() cur = {}; if rd8("playtest_state") == 1 then cur.begin = cycles() end end)     -- the frame that loads the Room has no begin
on_exec("_pad_read_stable", function() cur.pad = cycles() end)
on_exec("_pt_touching_hazard", function() cur.haz = cycles() end)
on_exec("_physics_step", function() cur.phys = cycles() end)
on_exec("_pt_draw_box", function() cur.box = cycles() end)
on_exec("_pt_draw_hud", function() cur.hud = cycles() end)
on_exec("frame_end", function()
  if rd8("playtest_state") ~= 1 or not (cur.begin and cur.phys and cur.box and cur.hud) then return end
  local now = cycles()
  local function mx(k, v) if v > C[k] then C[k] = v; C[k .. "_at"] = frame_number() + 1 end end
  mx("total", now - cur.begin)
  if cur.haz and cur.pad then mx("input", cur.haz - cur.pad) end
  if cur.haz then mx("hazard", cur.phys - cur.haz) end
  mx("physics", cur.box - cur.phys)
  mx("box", cur.hud - cur.box)
  mx("hud", now - cur.hud)
  counted = counted + 1
  cur = {}
end)
-- The PPU work of the NMI (OAM DMA, the buffer flush with the status line entries, the registers, the split set-up) must end inside vblank (2,273 cycles).
local nmi_start, vblank_max = nil, 0
on_exec("nmi", function() nmi_start = cycles() end)
on_exec("nmi_ppu_done", function()
  if nmi_start and rd8("playtest_state") == 1 and rd8("lag_flag") == 0 then vblank_max = math.max(vblank_max, cycles() - nmi_start) end
end)
local hitbox_done = false
on_frame(function(f)
  if not hitbox_done and rd8("playtest_state") == 1 then
    hitbox_done = true
    info("hitbox", table.concat({ rd8("ph_hbx"), rd8("ph_hby"), rd8("ph_hbw"), rd8("ph_hbh") }, ","))
  end
  local v = fields()
  info("sf" .. f, table.concat(v, ","))
  if want_hud[f] then info("hud" .. f, hud_line()) end
  if f == RUN_FRAMES then
    for k, name in pairs({ total = "cyc_total", input = "cyc_input", hazard = "cyc_hazard", physics = "cyc_physics", box = "cyc_box", hud = "cyc_hud" }) do
      info(name, C[k])
      info(name .. "_frame", C[k .. "_at"])
    end
    info("logic_frames", counted)
    info("vblank_max", vblank_max)
    finish()
  end
end)
