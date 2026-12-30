-- Harness Lua library. The runner prepends `SYM`, a table of symbol name -> address.
-- Output lines start with "HARNESS " so the runner can find them among Mesen's own messages.

local CPU = emu.memType.nesMemory
local failures = 0
local passes = 0
local frame = 0
local frame_handlers = {}

function sym(name)
  local a = SYM[name]
  if a == nil then
    -- An unknown symbol is a failed test, not a hang: report it and stop the run with a failure code.
    failures = failures + 1
    print("HARNESS FAIL unknown symbol: " .. tostring(name))
    emu.stop(1)
    error("unknown symbol: " .. tostring(name))
  end
  return a
end

function rd8(name_or_addr)
  local a = type(name_or_addr) == "string" and sym(name_or_addr) or name_or_addr
  return emu.read(a, CPU)
end

function rd16(name_or_addr)
  local a = type(name_or_addr) == "string" and sym(name_or_addr) or name_or_addr
  return emu.read(a, CPU) + emu.read(a + 1, CPU) * 256
end

function wr8(name_or_addr, value)
  local a = type(name_or_addr) == "string" and sym(name_or_addr) or name_or_addr
  emu.write(a, value, CPU)
end

function wr16(name_or_addr, value)
  local a = type(name_or_addr) == "string" and sym(name_or_addr) or name_or_addr
  emu.write(a, value % 256, CPU)
  emu.write(a + 1, math.floor(value / 256) % 256, CPU)
end

-- Read a byte of PPU memory (nametables, pattern tables, palettes).
function ppu_read(addr) return emu.read(addr, emu.memType.nesPpuMemory) end

-- CPU cycles since power on.
function cycles() return emu.getState()["cpu.cycleCount"] end

-- Call fn() every time the CPU is about to execute the instruction at the symbol (the cycle counter hook).
function on_exec(name, fn)
  emu.addMemoryCallback(fn, emu.callbackType.exec, sym(name))
end

function info(key, value) print("HARNESS INFO " .. key .. "=" .. tostring(value)) end

-- RAM dumps for failure artifacts (task 4.4; harness/artifacts.py): the 2,048 bytes of CPU RAM and, if the cartridge has PRG-RAM
-- ($6000-$7FFF: Mesen's save RAM, else its work RAM), that. Hex text; the runner moves the `ram_*` info keys into RunResult.ram.
local function ram_hex(mem_type)
  local t = {}
  for i = 0, emu.getMemorySize(mem_type) - 1 do t[#t + 1] = string.format("%02x", emu.read(i, mem_type)) end
  return table.concat(t)
end
local function ram_dump(suffix)
  info("ram_cpu_" .. suffix, ram_hex(emu.memType.nesInternalRam))
  for _, m in ipairs({ emu.memType.nesSaveRam, emu.memType.nesWorkRam }) do
    if emu.getMemorySize(m) > 0 then info("ram_prg_" .. suffix, ram_hex(m)); break end
  end
end
local first_failure_dumped = false
local function note_failure()
  failures = failures + 1
  if not first_failure_dumped then
    first_failure_dumped = true
    info("ram_fail_frame", frame)
    ram_dump("fail")
  end
end

function expect_eq(name, got, want)
  if got == want then
    passes = passes + 1
    print("HARNESS PASS " .. name)
  else
    note_failure()
    print(string.format("HARNESS FAIL %s: got %s, want %s", name, tostring(got), tostring(want)))
  end
end

function expect_true(name, cond, detail)
  if cond then
    passes = passes + 1
    print("HARNESS PASS " .. name)
  else
    note_failure()
    print("HARNESS FAIL " .. name .. ": " .. (detail or "condition false"))
  end
end

function frame_number() return frame end

-- Call fn(frame) on every frame; fn may return true to stop receiving calls.
function on_frame(fn) table.insert(frame_handlers, { fn = fn, done = false }) end

-- Call fn once, at the end of frame n.
function at_frame(n, fn)
  on_frame(function(f)
    if f == n then fn(f); return true end
  end)
end

-- ---- Measurements of every run (task 4.2; R9.25, R49.8, R49.9). finish() prints them as `measure_*` info keys and the runner
-- (harness/limits.py) fails the run on a lag frame, a frame over one NMI interval or a stack within 16 bytes of its size.
-- "Frame N" is the N-th frame of the run, counted like the recording lines: frame N begins at the end-of-frame event N-1.
local NMI_INTERVAL = 29780
local M = { frames = 0, cycles_sum = 0, cycles_max = 0, cycles_max_frame = 0, lag_n = 0, over_n = 0,
            hw_peak = 0, hw_peak_frame = 0, soft_peak = 0, soft_peak_frame = 0 }
local function current_frame() return frame + 1 end
-- Cycles per frame: the main loop's logic of one frame runs from `frame_begin` (wait_frame returns) to the next `frame_end`
-- (wait_frame is called), interrupts that land inside it included. The frame is lagging when the NMI found the main loop still
-- busy: the NMI sets lag_flag, and only the next NMI that finds the main loop waiting clears it, so the flag is still set at
-- `frame_end` exactly when the logic of this frame ran across an NMI. Frames are numbered by the frame in which the logic began.
local began_at = nil
local began_frame = 0
if SYM["frame_begin"] and SYM["frame_end"] then
  emu.addMemoryCallback(function() began_at, began_frame = cycles(), current_frame() end, emu.callbackType.exec, SYM["frame_begin"])
  emu.addMemoryCallback(function()
    if not began_at then return end            -- the first call, from the start of the frame loop: no frame has begun
    local d = cycles() - began_at
    M.frames = M.frames + 1
    M.cycles_sum = M.cycles_sum + d
    if d > M.cycles_max then M.cycles_max, M.cycles_max_frame = d, began_frame end
    if SYM["lag_flag"] and emu.read(SYM["lag_flag"], CPU) ~= 0 then
      M.lag_n = M.lag_n + 1
      if M.lag_n == 1 then M.lag_frame, M.lag_cycles = began_frame, d end
      M.lag_last = began_frame
    end
    if d > NMI_INTERVAL then
      M.over_n = M.over_n + 1
      if M.over_n == 1 then M.over_frame, M.over_cycles = began_frame, d end
    end
    began_at = nil
  end, emu.callbackType.exec, SYM["frame_end"])
end
-- Hardware stack: a write callback on the stack page sees every push (jsr, pha, php and the three bytes of an interrupt), so the
-- peak is the true low-water mark: depth = $200 - lowest address written. It starts at the entry of `main`, after the C runtime
-- start-up has cleared RAM (those writes are not pushes); the two bytes of the `jsr _main` itself are added from SP at that moment.
-- The software stack is armed at the same moment (the start-up clears zero page, sp included, before it sets sp).
local hw_armed = SYM["_main"] == nil
local soft_armed = hw_armed
local function hw_note(depth)
  if depth > M.hw_peak then M.hw_peak, M.hw_peak_frame = depth, current_frame() end
end
-- Task 14.1: the game ROM keeps data in the low part of the stack page (the PAGE1 memory area, $0100 up); the watcher starts above it.
local hw_low = (SYM["__PAGE1_START__"] and SYM["__PAGE1_SIZE__"]) and (SYM["__PAGE1_START__"] + SYM["__PAGE1_SIZE__"]) or 0x100
emu.addMemoryCallback(function(addr)
  if hw_armed then hw_note(0x200 - addr) end
end, emu.callbackType.write, hw_low, 0x1FF)
-- Software stack (cc65): `sp` is a 16-bit zero-page pointer to the lowest used byte, starting at the top of the stack region
-- (__RAM_START__ + __RAM_SIZE__ + __STACKSIZE__) and moving down. cc65 changes it with two single-byte writes. Between them sp is
-- 256 bytes off (an interrupt, or a callback that reads at once, would see a depth 256 too deep or too shallow). The two orders:
--   low byte first, then the high byte on a carry or borrow (addysp, subysp, incsp): the state between is `S +- 256` of the end state;
--   high byte first when the low byte is 0, then the low byte (the decsp family): the state between is `S +- 256` of the start state.
-- A write callback sees every write to sp (before the write happens). Writes that store the value already there (the first,
-- dummy write of `inc`/`dec`, a read-modify-write instruction) change nothing and are ignored. Every other write gives a new state.
-- A new state is held as pending, and decided when the next write arrives. A pending state is the middle of an update, and is not counted, when
--   (A) the next write is to the high byte and moves sp by exactly 256: the pending low-byte write was the first of a pair; or
--   (B) the pending state came from a high-byte write that moved sp by exactly 256 and the next write is to the low byte: the
--       pending write was the first of a pair.
-- The state reached by the second write of a pair is marked as an end and is never taken for the middle of the next pair.
-- All other states are counted. Accuracy: exact for the updates cc65 does (the tests build a copy of the Engine that reserves and
-- gives back 1 to 140 bytes). One pattern is read wrongly: a lone low-byte update (no carry) directly followed by a high-byte-first
-- pair is taken for the first half of one pair, so the state after the lone update is not counted; the peak can then be
-- short by the size of that one update. The frame number of a peak is the frame in which the next write happened.
-- Where the run ends or the emulator resets there is no next write to decide with, so the CPU decides: the pending state is the
-- middle of an update, and is not counted, when it is not the end of a pair and the code about to run (from the program counter,
-- through a branch decided by the current flags) writes the other byte of sp (`sta`/`stx`/`sty`/`inc`/`dec` of that zero-page
-- byte), allowing a few simple instructions in between (`lda #`, `tya`, `clc` ...). Accuracy: exact for cc65's addysp, subysp, incsp
-- and decsp, where that write is at most 4 instructions ahead and no branch follows another instruction. A pair with an
-- instruction this table does not know between its writes, or a stop exactly between two writes of code not built like that, is
-- counted as it stands (a depth 256 too deep or too shallow, as before this rule); the report then fails loudly, never silently.
local SP, soft_top = SYM["sp"], nil
if SYM["__RAM_START__"] and SYM["__RAM_SIZE__"] and SYM["__STACKSIZE__"] then
  soft_top = SYM["__RAM_START__"] + SYM["__RAM_SIZE__"] + SYM["__STACKSIZE__"]
end
local pend = nil                                  -- { v = value, hi = written byte was the high one, step = hi write that moved sp by 256, last = end of a pair }
local function soft_note(value)
  local d = soft_top - value
  if d > M.soft_peak then M.soft_peak, M.soft_peak_frame = d, current_frame() end
end
if SP and soft_top then
  emu.addMemoryCallback(function(addr, value)
    if not soft_armed then return end
    local lo, hi = emu.read(SP, CPU), emu.read(SP + 1, CPU)
    local is_hi = addr == SP + 1
    if (is_hi and hi == value) or (not is_hi and lo == value) then return end     -- a dummy write: sp does not change
    if is_hi then hi = value else lo = value end
    local now = lo + hi * 256
    local new = { v = now, hi = is_hi, step = false, last = false }
    if pend then
      local d = now - pend.v
      new.step = is_hi and (d == 256 or d == -256)
      local middle = (pend.hi ~= is_hi) and not pend.last and ((is_hi and new.step) or (pend.step and not is_hi))
      if middle then new.last = true else soft_note(pend.v) end
    end
    pend = new
  end, emu.callbackType.write, SP, SP + 1)
end
-- Is the update that left `pend` unfinished, i.e. does the code about to run write the other byte of sp? See the note above.
local BRANCH_TAKEN = {                            -- opcode -> function(flags) -> branch taken
  [0x90] = function(ps) return ps & 0x01 == 0 end, [0xB0] = function(ps) return ps & 0x01 ~= 0 end,   -- bcc, bcs
  [0xD0] = function(ps) return ps & 0x02 == 0 end, [0xF0] = function(ps) return ps & 0x02 ~= 0 end,   -- bne, beq
  [0x10] = function(ps) return ps & 0x80 == 0 end, [0x30] = function(ps) return ps & 0x80 ~= 0 end,   -- bpl, bmi
}
local SIMPLE_LEN = {                              -- instructions that may sit between the two writes, and their length
  [0xA9] = 2, [0xA2] = 2, [0xA0] = 2, [0xA5] = 2, [0x69] = 2, [0xE9] = 2, [0x65] = 2, [0xE5] = 2,    -- lda# ldx# ldy# lda adc# sbc# adc sbc
  [0x98] = 1, [0x8A] = 1, [0xAA] = 1, [0xA8] = 1, [0x18] = 1, [0x38] = 1, [0x48] = 1, [0x68] = 1,    -- tya txa tax tay clc sec pha pla
}
local SP_WRITES = { [0x85] = true, [0x86] = true, [0x84] = true, [0xE6] = true, [0xC6] = true }   -- sta stx sty inc dec (zero page)
local function update_unfinished()
  if not pend or pend.last or not SP then return false end
  local other = pend.hi and SP or SP + 1
  local st = emu.getState()
  local pc, ps, flags_known = st["cpu.pc"], st["cpu.ps"], true
  -- A stop inside an instruction (2026-12): Mesen reports the program counter one byte past an opcode it has fetched, so the byte at pc is the
  -- operand of that write (the stop in pusha between `dec sp+1` and `dec sp` of the spike ROM). That write is about to happen.
  if SP_WRITES[emu.read(pc - 1, CPU)] and emu.read(pc, CPU) == other then return true end
  for _ = 1, 4 do
    local op = emu.read(pc, CPU)
    if SP_WRITES[op] then return emu.read(pc + 1, CPU) == other end
    local taken = BRANCH_TAKEN[op]
    if taken and flags_known then
      local off = emu.read(pc + 1, CPU)
      pc = pc + 2 + (taken(ps) and (off >= 128 and off - 256 or off) or 0)
    elseif SIMPLE_LEN[op] then
      pc, flags_known = pc + SIMPLE_LEN[op], false
    else
      return false
    end
  end
  return false
end
local function settle_pending()
  if pend and not update_unfinished() then soft_note(pend.v) end
  pend = nil
end
-- At the entry of main: the hardware stack holds the return address of `jsr _main`, and sp has its start value.
if SYM["_main"] then
  emu.addMemoryCallback(function()
    if not hw_armed then hw_armed = true; hw_note(255 - emu.getState()["cpu.sp"]) end
    if not soft_armed then
      soft_armed = true
      if SP and soft_top then pend = { v = emu.read(SP, CPU) + emu.read(SP + 1, CPU) * 256, hi = false, step = false, last = true } end
    end
  end, emu.callbackType.exec, SYM["_main"])
end
-- A reset of the emulator (emu.reset(), as the Room tests do between sequences): crt0 runs again and clears all CPU RAM, the stack page
-- and `sp` included, then reloads both stack pointers. None of that is stack use, so at the reset both watchers are disarmed and the
-- pending software stack state is settled; they are armed again at the next entry of `main`, as at power on. The peaks found so far
-- stay (the peak of the run is the maximum over all its sequences). The frame in progress is dropped: the main loop starts over, so its
-- measurement would run from before the reset to after it. The cycle and lag figures start again at the first frame of the new run.
if SYM["_main"] then
  emu.addEventCallback(function()
    settle_pending()
    hw_armed, soft_armed = false, false
    began_at = nil
  end, emu.eventType.reset)
end
local function measure_report()
  settle_pending()
  print(string.format("HARNESS INFO measure_frames=%d", M.frames))
  print(string.format("HARNESS INFO measure_frame_cycles_max=%d", M.cycles_max))
  print(string.format("HARNESS INFO measure_frame_cycles_max_frame=%d", M.cycles_max_frame))
  print(string.format("HARNESS INFO measure_frame_cycles_mean=%d", M.frames > 0 and M.cycles_sum // M.frames or 0))
  print(string.format("HARNESS INFO measure_lag_frames=%d", M.lag_n))
  if M.lag_n > 0 then
    print(string.format("HARNESS INFO measure_lag_first_frame=%d", M.lag_frame))
    print(string.format("HARNESS INFO measure_lag_first_cycles=%d", M.lag_cycles))
    print(string.format("HARNESS INFO measure_lag_last_frame=%d", M.lag_last))
  end
  print(string.format("HARNESS INFO measure_over_frames=%d", M.over_n))
  if M.over_n > 0 then
    print(string.format("HARNESS INFO measure_over_first_frame=%d", M.over_frame))
    print(string.format("HARNESS INFO measure_over_first_cycles=%d", M.over_cycles))
  end
  print(string.format("HARNESS INFO measure_hw_stack_peak=%d", M.hw_peak))
  print(string.format("HARNESS INFO measure_hw_stack_peak_frame=%d", M.hw_peak_frame))
  if soft_top then
    print(string.format("HARNESS INFO measure_soft_stack_peak=%d", M.soft_peak))
    print(string.format("HARNESS INFO measure_soft_stack_peak_frame=%d", M.soft_peak_frame))
  end
end
function finish()
  if REC ~= nil and frame ~= #REC then
    failures = failures + 1
    if frame > #REC then
      print(string.format("HARNESS FAIL recording length: the run ended at frame %d but the recording has %d frames (%d frames past its end)",
                          frame, #REC, frame - #REC))
    else
      print(string.format("HARNESS FAIL recording length: the run ended at frame %d but the recording has %d frames (%d lines unused)",
                          frame, #REC, #REC - frame))
    end
  end
  measure_report()
  ram_dump("end")
  print(string.format("HARNESS INFO frames=%d", frame))
  emu.stop(failures == 0 and 0 or 1)
end

-- Input recording (R49.3). REC[k] is the controller 1 byte for frame k (A = bit 7 ... Right = bit 0). Whenever the ROM
-- polls the controller, the state of the frame in progress is applied. Frames past the end of REC press nothing.
if REC ~= nil then
  emu.addEventCallback(function()
    local m = REC[frame + 1] or 0
    emu.setInput({
      a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
      up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0,
    }, 0)
  end, emu.eventType.inputPolled)
end

emu.addEventCallback(function()
  frame = frame + 1
  for _, h in ipairs(frame_handlers) do
    if not h.done and h.fn(frame) then h.done = true end
  end
end, emu.eventType.endFrame)
