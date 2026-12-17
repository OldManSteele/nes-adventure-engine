-- Task 13.6 part D (R8.9, decision 10): the cycles of each Game_Hook call, by function name. Before this script harness/hook_overrun.py defines HOOK_NAMES (the hook functions to time) and RUN_FRAMES.
-- An exec callback on the label of each hook function (the hook bank is mapped: bank_r6 = 0) takes the cycle count at the entry and reads the return address from the hardware stack; a callback on
-- that address, taken when the stack pointer is back where it was before the jsr, takes it again. Interrupts that land inside the call are part of it, as in the frame the Player sees.
-- Records (info): `hook_cycles` = "name:calls:max:total;..." and `hook_frames` = the frames run.
local stats = {}
local function measure(name)
  local c = { calls = 0, max = 0, total = 0, from = nil, sp = nil, rets = {} }
  stats[name] = c
  emu.addMemoryCallback(function()
    if rd8('bank_r6') ~= 0 then return end
    local sp = emu.getState()['cpu.sp']
    local ret = emu.read(0x100 + ((sp + 1) & 255), emu.memType.nesMemory) + emu.read(0x100 + ((sp + 2) & 255), emu.memType.nesMemory) * 256 + 1
    c.from, c.sp = cycles(), sp
    if not c.rets[ret] then
      c.rets[ret] = true
      emu.addMemoryCallback(function()
        if c.from and emu.getState()['cpu.sp'] == ((c.sp + 2) & 255) then
          local d = cycles() - c.from
          c.calls, c.total, c.from = c.calls + 1, c.total + d, nil
          if d > c.max then c.max = d end
        end
      end, emu.callbackType.exec, ret)
    end
  end, emu.callbackType.exec, sym(name))
end
for _, n in ipairs(HOOK_NAMES) do measure(n) end
at_frame(RUN_FRAMES, function()
  local out = {}
  for _, n in ipairs(HOOK_NAMES) do local c = stats[n]; out[#out + 1] = n .. ':' .. c.calls .. ':' .. c.max .. ':' .. c.total end
  info('hook_cycles', table.concat(out, ';')); info('hook_frames', frame_number())
  finish()
end)
