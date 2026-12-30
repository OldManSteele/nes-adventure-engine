-- PPU scroll check: the HUD is unscrolled and the Playfield scroll equals the Camera, on every frame (R45.14, design 8 P36).
--
-- Built in task 2.5 for the Vertical_Scrolling Room, from the checks of test_scroll_split.py (task 2.3); made the shared
-- check of every Room type and tested on its own in task 2.6 (test_scroll_check.py). Interface in
-- docs/engineering-notes/task-02/2.6-ppu-scroll-check.md.
-- Prepended after lib.lua. It reads the real PPU state of Mesen (v, t, fine X, scanline, dot, mapper registers).
--
--   local sc = scroll_check{ irq_line = 46, last_hud_line = 47, hud_r0 = 0, area_r0 = 4, area_r1 = 6, camera = "symbols" }
--       camera = "symbols": the check reads the Camera at the end of every NMI (label split_nmi_done) from the ROM symbols
--           camera_x, camera_y, camera_nt (the Camera of the frame) and spl_d (distance to the wrap point, 0 if none).
--           active = function() return bool end (optional): frames on which the NMI is not checked (Room not loaded yet).
--       without camera: the test calls sc.expect itself at the end of the NMI of every frame, with an expectation of
--           its own (an independent model of the Camera):
--   sc.expect{ x = camera_x, y = camera_y, nt = camera_nt, second = d }
--       second = 0: no second split; second = d (1..191): the PPU must be pointed at page A row 6 after d Playfield lines
--   sc.errors  -- name -> { n = count, first = detail } ; sc.nerr total ; sc.stats counters
--   sc.report(expect_true)  -- at the end of the run: turn every error into a failed expectation
--
-- The ROM provides these labels and variables: split_nmi_done, irq (first instruction of the handler, for both IRQs of a
-- frame; the variable irq_phase is 0 in the first and 1 in the second), irq_window_start, irq_window_end, irq2_window_start,
-- irq2_window_end (second write in the second IRQ), irqd1_window_start, irqd1_window_end (second write of distance 1, done
-- by the first handler).
-- Task 13.8: the Area CHR banks of the Room that is loaded, from the ROM's area_chr_table (4 bytes per Area since task 13A.13: the background R0 bank, the sprite window base, the animation frame count and frame_time; R1 is R0 + 2 + 2 x frame) and the Engine's rl_area. cfg.area_r0 and
-- cfg.area_r1 can be these functions (area_r0 = rom_area_r0) in a run that changes Area; a number still means one fixed pair (the spike and the single-Area ROMs).
function rom_area_r0() return emu.read(sym("area_chr_table") + 4 * rd8("rl_area"), emu.memType.nesMemory) end
function rom_area_r1() return rom_area_r0() + 2 end
function scroll_check(cfg)
  local SC = { errors = {}, nerr = 0, stats = { frames = 0, first = 0, second_irq = 0, second_d1 = 0, no_second = 0,
                                               first_dot_min = 9999, first_dot_max = -1, second_dot_min = 9999,
                                               second_dot_max = -1, second_end_max = -1 } }
  local exp = nil
  local ev = { first = 0, second = 0 }
  local SECOND_V = cfg.second_v or 0x00C0       -- page A, coarse Y 6, fine Y 0, X 0
  local function bad(name, detail)
    SC.nerr = SC.nerr + 1
    if not SC.errors[name] then SC.errors[name] = { n = 0, first = detail } end
    SC.errors[name].n = SC.errors[name].n + 1
  end
  SC.bad = bad

  local function addr_of(e)
    return ((e.y & 7) << 12) | ((e.nt & 3) << 10) | ((e.y & 0xF8) << 2) | (e.x >> 3)
  end

  -- every frame: close the books of the previous frame, then open this one
  local function close_frame(e)
    if ev.first ~= 1 then bad("the first split runs once per frame", "events " .. ev.first .. " frame " .. frame_number()) end
    if e.second == 0 then
      if ev.second ~= 0 then bad("no second split when the window does not reach the wrap point", "events " .. ev.second) end
      SC.stats.no_second = SC.stats.no_second + 1
    else
      if ev.second ~= 1 then bad("the second split runs once when the window reaches the wrap point",
                                 "distance " .. e.second .. " events " .. ev.second) end
      if e.second == 1 then SC.stats.second_d1 = SC.stats.second_d1 + 1 else SC.stats.second_irq = SC.stats.second_irq + 1 end
    end
  end

  -- the expected Area banks; a function gives the pair of the Room that is loaded. The Engine writes area_r0 and area_r1 in the main loop; the IRQ copies area_r0 into R0 in the same frame
  -- and the NMI copies area_r1 into R1 in the next one (while the Playfield is black), and rl_area changes a little before area_r1 does, so R1 may still hold the previous Area's
  -- value: `prev1` is the expected R1 before the last change of the expected R1 (nil until it has changed)
  local prev1, cur1 = nil, nil
  local function want()
    local a0, a1 = cfg.area_r0, cfg.area_r1
    if type(a0) == "function" then a0 = a0() end
    if type(a1) == "function" then a1 = a1() end
    if a1 ~= cur1 then prev1, cur1 = cur1, a1 end
    return a0, a1, prev1
  end
  on_exec("split_nmi_done", function()
    local st = emu.getState()
    -- HUD: scroll (0, 0), HUD bank in R0, Area bank in R1, IRQ armed
    if st["ppu.tmpVideoRamAddr"] ~= 0 or st["ppu.xScroll"] ~= 0 then
      bad("HUD scroll is (0,0) after the NMI", string.format("t=%04X x=%d", st["ppu.tmpVideoRamAddr"], st["ppu.xScroll"]))
    end
    local w0, w1, old1 = want()
    if st["mapper.registers0"] ~= cfg.hud_r0 or (st["mapper.registers1"] ~= w1 and st["mapper.registers1"] ~= old1) then
      bad("HUD CHR banks set by the NMI", st["mapper.registers0"] .. "," .. st["mapper.registers1"])
    end
    if not st["mapper.irqEnabled"] then bad("IRQ enabled by the NMI", "irqEnabled false") end
  end)

  -- forget the frame in progress (the ROM is about to be reset: the events of its set-up belong to no frame)
  function SC.reset()
    exp = nil
    ev.first, ev.second = 0, 0
  end

  function SC.expect(e)
    if exp ~= nil then close_frame(exp) end
    exp = e
    ev.first, ev.second = 0, 0
    SC.stats.frames = SC.stats.frames + 1
  end

  -- first IRQ entry: the handler's first instruction (irq_phase is 0 until the dispatch increments it)
  on_exec("irq", function()
    if exp == nil then return end
    local st = emu.getState()
    if rd8("irq_phase") == 0 then
      ev.first = ev.first + 1
      if st["ppu.scanline"] ~= cfg.irq_line then bad("IRQ fires on the expected scanline", "scanline " .. st["ppu.scanline"]) end
      if st["ppu.tmpVideoRamAddr"] ~= 0 or st["ppu.xScroll"] ~= 0 then
        bad("HUD scroll is (0,0) while the HUD is drawn", string.format("t=%04X x=%d", st["ppu.tmpVideoRamAddr"], st["ppu.xScroll"]))
      end
      local w0, w1, old1 = want()
      if st["mapper.registers0"] ~= cfg.hud_r0 or (st["mapper.registers1"] ~= w1 and st["mapper.registers1"] ~= old1) then
        bad("HUD CHR banks while the HUD is drawn", st["mapper.registers0"] .. "," .. st["mapper.registers1"])
      end
    end
  end)

  on_exec("irq_window_start", function()
    if exp == nil then return end
    local st = emu.getState()
    local line, dot = st["ppu.scanline"], st["ppu.cycle"]
    if line ~= cfg.last_hud_line then bad("window starts on the last HUD scanline", "scanline " .. line) end
    SC.stats.first_dot_min = math.min(SC.stats.first_dot_min, dot)
    SC.stats.first_dot_max = math.max(SC.stats.first_dot_max, dot)
    if dot + 9 < 257 then bad("fine X is written after the last visible pixel (dot 256)", "instruction starts at dot " .. dot) end
  end)

  on_exec("irq_window_end", function()
    if exp == nil then return end
    local st = emu.getState()
    local dot = st["ppu.cycle"]
    if st["ppu.scanline"] ~= cfg.last_hud_line then bad("window ends on the last HUD scanline", "scanline " .. st["ppu.scanline"]) end
    if dot >= 321 then bad("all writes land before the first tile fetch of the next line (dot 321)", "dot " .. dot) end
    local want = addr_of(exp)
    if st["ppu.videoRamAddr"] ~= want then
      bad("Playfield scroll address equals the Camera", string.format("v=%04X want %04X", st["ppu.videoRamAddr"], want))
    end
    if st["ppu.tmpVideoRamAddr"] ~= want then
      bad("Playfield temporary address equals the Camera", string.format("t=%04X want %04X", st["ppu.tmpVideoRamAddr"], want))
    end
    if st["ppu.xScroll"] ~= (exp.x & 7) then
      bad("Playfield fine X equals the Camera", "x=" .. st["ppu.xScroll"] .. " want " .. (exp.x & 7))
    end
    local w0, w1, old1 = want()
    if st["mapper.registers0"] ~= w0 or (st["mapper.registers1"] ~= w1 and st["mapper.registers1"] ~= old1) then
      bad("Area CHR banks after the split", st["mapper.registers0"] .. "," .. st["mapper.registers1"])
    end
  end)

  -- second split ------------------------------------------------------------------------------------------------
  -- the second IRQ is requested on line 46 + d, one line before the last line that shows page B; the handler's
  -- first instruction (label irq, irq_phase 1) is on that line
  on_exec("irq", function()
    if exp == nil or rd8("irq_phase") ~= 1 then return end
    local st = emu.getState()
    ev.second = ev.second + 1
    if exp.second == 0 then bad("no second IRQ without a second split", "scanline " .. st["ppu.scanline"]); return end
    if st["ppu.scanline"] ~= cfg.irq_line + exp.second then
      bad("second IRQ fires on scanline 46 + distance", "scanline " .. st["ppu.scanline"] .. " want " .. (cfg.irq_line + exp.second))
    end
  end)
  -- the d = 1 path has no entry label of its own; its window start counts as the event
  local function second_start(label)
    on_exec(label, function()
      if exp == nil then return end
      local st = emu.getState()
      local line, dot = st["ppu.scanline"], st["ppu.cycle"]
      if label == "irqd1_window_start" then ev.second = ev.second + 1 end
      local want_line = cfg.last_hud_line + exp.second
      if exp.second == 0 then bad("no second write without a second split", "scanline " .. line); return end
      if line ~= want_line then
        bad("second write on the last scanline before the wrap (47 + distance)", "scanline " .. line .. " want " .. want_line)
      end
      SC.stats.second_dot_min = math.min(SC.stats.second_dot_min, dot)
      SC.stats.second_dot_max = math.max(SC.stats.second_dot_max, dot)
      -- the $2006 write takes effect on the 4th cycle of its instruction (about 12 dots in); it must come after dot 256
      if dot + 9 < 257 then bad("second write is after the last visible pixel of its line (dot 256)", "instruction starts at dot " .. dot) end
    end)
  end
  local function second_end(label)
    on_exec(label, function()
      if exp == nil then return end
      local st = emu.getState()
      local dot = st["ppu.cycle"]
      SC.stats.second_end_max = math.max(SC.stats.second_end_max, dot)
      if exp.second == 0 then return end
      if dot >= 321 then bad("second write lands before the first tile fetch of the next line (dot 321)", "dot " .. dot) end
      if st["ppu.videoRamAddr"] ~= SECOND_V then
        bad("after the second write the PPU points at page A row 6", string.format("v=%04X want %04X", st["ppu.videoRamAddr"], SECOND_V))
      end
      if st["ppu.xScroll"] ~= (exp.x & 7) then bad("fine X unchanged by the second write", "x=" .. st["ppu.xScroll"]) end
    end)
  end
  second_start("irq2_window_start"); second_end("irq2_window_end")
  second_start("irqd1_window_start"); second_end("irqd1_window_end")

  -- attach to the NMI with the Camera read through the symbols (registered after the HUD check above, so a frame's
  -- HUD check and its expectation come from the same NMI)
  if cfg.camera == "symbols" then
    local active = cfg.active or function() return true end
    on_exec("split_nmi_done", function()
      if not active() then return end
      SC.expect{ x = rd8("camera_x"), y = rd8("camera_y"), nt = rd8("camera_nt"), second = rd8("spl_d") }
    end)
  end
  function SC.report(expect_true_fn)
    for name, e in pairs(SC.errors) do expect_true_fn(name, false, e.n .. " frames, first: " .. e.first) end
  end
  return SC
end
