-- APU register log (task 3.1). Prepended after lib.lua.
--
-- The APU registers are write-only, so the log keeps a shadow of the last value written to each register and counts the
-- writes. The ROM labels audio_update_begin and audio_update_end (engine/src/audio.s) bracket one Sound_Engine update:
--   apu.writes       number of APU register writes since audio_update_begin
--   apu_snapshot()   the shadow of $4000-$400F, $4015 as one string (one tick of the sound engine)
--   apu_tick_hook(fn) calls fn(k, snapshot, writes) at the end of every sound update; k is the ROM's tick counter (audio_ticks),
--                    the number of updates before this one
apu = { shadow = {}, writes = 0 }
local WATCH = {}
for a = 0x4000, 0x400F do table.insert(WATCH, a) end
table.insert(WATCH, 0x4015)

emu.addMemoryCallback(function(addr, value)
  apu.shadow[addr] = value
  apu.writes = apu.writes + 1
end, emu.callbackType.write, 0x4000, 0x4017)

function apu_snapshot()
  local t = {}
  for i, a in ipairs(WATCH) do t[i] = string.format("%02X", apu.shadow[a] or 0) end
  return table.concat(t, "")
end

-- the snapshot of one channel: pulse 1 = 0, pulse 2 = 1, triangle = 2, noise = 3 (four registers each, $4000 + 4 * n)
function apu_channel(snapshot, n)
  return snapshot:sub(n * 8 + 1, n * 8 + 8)
end

function apu_tick_hook(fn)
  on_exec("audio_update_begin", function() apu.writes = 0 end)
  on_exec("audio_update_end", function() fn(rd16("audio_ticks"), apu_snapshot(), apu.writes) end)
end
