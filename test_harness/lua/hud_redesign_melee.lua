-- Task 13A.12 part C1: the Weapon_Meter is blank for a melee Main_Weapon (the two knife projects of test_knife_reach.py as --hud fixtures). Records s_<name> = "wpn_sel,wpn_tmp_type,hud_mk,hud_mv|rows 2 and 3 (64 Tiles)"
-- at the boot and after three swings of the Main_Weapon (START steps the test action to 6, the attack gate; B does it). lag_frames as hud_redesign.lua.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function rows()
  local t = {}
  for i = 0, 63 do t[#t + 1] = ppu_read(0x2040 + i) end
  return table.concat(t, ',')
end
local function snap(key) info('s_' .. key, table.concat({ rd8('wpn_sel'), rd8('wpn_tmp_type'), rd8('hud_mk'), rd8('hud_mv') }, ',') .. '|' .. rows()) end
local lag_last, lag_frames = nil, {}
on_frame(function(f)
  local l = rd8('lag_count')
  if lag_last ~= nil and l ~= lag_last then lag_frames[#lag_frames + 1] = f end
  lag_last = l
end)
local steps = {}
local function add(wait, fn, cond) steps[#steps + 1] = { wait = wait, fn = fn, cond = cond } end
local function press(mask, after)
  add(0, function() pad_now = mask end)
  add(2, function() pad_now = 0 end)
  add(after or 3, function() end)
end
add(120, function() snap('boot') end)
for _ = 1, 6 do press(0x10) end                               -- START six times: the action 6 (the attack gate)
for i = 1, 3 do press(0x40, 40); add(0, function() snap('swing' .. i) end) end
add(0, function() info('lag_frames', table.concat(lag_frames, ',')); finish() end)
local idx, left, began = 1, nil, false
on_frame(function(f)
  if f > 3000 then expect_true('route finished in time', false, tostring(idx)); finish(); return true end
  local s = steps[idx]
  if not s then return true end
  if not began then left = s.wait; began = true end
  if left > 0 then left = left - 1; return end
  if left == 0 then left = -1; s.fn() end
  if s.cond and not s.cond() then return end
  idx = idx + 1; began = false
end)
