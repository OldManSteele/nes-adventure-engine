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

function expect_eq(name, got, want)
  if got == want then
    passes = passes + 1
    print("HARNESS PASS " .. name)
  else
    failures = failures + 1
    print(string.format("HARNESS FAIL %s: got %s, want %s", name, tostring(got), tostring(want)))
  end
end

function expect_true(name, cond, detail)
  if cond then
    passes = passes + 1
    print("HARNESS PASS " .. name)
  else
    failures = failures + 1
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
