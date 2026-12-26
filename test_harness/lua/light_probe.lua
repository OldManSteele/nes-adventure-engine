-- Task 28.5, a MEASUREMENT tool (not a check): the cycles of the Light routines of games/light_world, prepended to lua/light_world.lua by test_harness/measure_light_frame.py.
-- A routine is timed from its entry to its return address (the return address is read from the stack at the entry), and a call that an NMI interrupted (ppu.frameCount changed) is dropped.
-- Info keys: probe_NAME = "calls,max,mean" ; probe_byte_Q_lightsN = "calls,max,mean" of lt_byte for Q lit quadrants (0 to 4, from the applied list) with N Lights on ; probe_frame_K = "calls,max,mean" of _light_frame while K is
-- idle (no flight), flight (a flight ran) or window; probe_dropped = the calls that an NMI interrupted.
local PCPU = emu.memType.nesMemory
local stats, dropped = {}, 0
local function put(key, d)
  local s = stats[key]
  if not s then s = { n = 0, max = 0, sum = 0 }; stats[key] = s end
  s.n = s.n + 1; s.sum = s.sum + d
  if d > s.max then s.max = d end
end
local function frames() return emu.getState()['ppu.frameCount'] end
local function probe(name, classify)
  local from, fc, sp, cls
  local rets = {}
  emu.addMemoryCallback(function()
    if rd8('bank_r6') ~= 6 then return end
    from = cycles(); fc = frames(); sp = emu.getState()['cpu.sp']; cls = classify and classify() or name
    local ret = emu.read(0x100 + ((sp + 1) & 255), PCPU) + emu.read(0x100 + ((sp + 2) & 255), PCPU) * 256 + 1
    if not rets[ret] then
      rets[ret] = true
      emu.addMemoryCallback(function()
        if from and emu.getState()['cpu.sp'] == ((sp + 2) & 255) then
          if frames() ~= fc then dropped = dropped + 1 else put(cls, cycles() - from) end
          from = nil
        end
      end, emu.callbackType.exec, ret)
    end
  end, emu.callbackType.exec, sym(name))
end
local function lit_quadrants()
  local c, r = rd8('lt_c'), rd8('lt_r')
  local n, act = 0, 0
  for i = 0, 2 do if rd8(sym('lt_ar') + i) ~= 255 then act = act + 1 end end
  for dc = 0, 1 do for dr = 0, 1 do
    for i = 0, 2 do
      local cr = rd8(sym('lt_ar') + i)
      if cr ~= 255 and math.abs(c + dc - rd8(sym('lt_ax') + i)) <= cr and math.abs(r + dr - rd8(sym('lt_ay') + i)) <= cr then n = n + 1; break end
    end
  end end
  return 'byte_' .. n .. '_lights' .. act
end
local flight_at_entry = false
probe('lt_byte', lit_quadrants)
probe('lt_emit')
probe('lt_start')
probe('lt_window')
probe('lt_player')
probe('light_frame', function() return (rd8('lt_r') ~= 255) and 'frame_flight' or 'frame_idle' end)
if PROBE_EXIT then probe('light_exit') end                 -- task 28.5 part 2B-1: the frames before a Transition_Scroll (measure_light_frame.py --vworld)
local real_finish = finish
function finish()
  for k, s in pairs(stats) do info('probe_' .. k, s.n .. ',' .. s.max .. ',' .. string.format('%.0f', s.sum / s.n)) end
  info('probe_dropped', dropped)
  real_finish()
end
