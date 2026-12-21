-- Task 14.1 part C: the Area's sprite CHR window in the game ROM (`nesbuild build games/game_areas --game`, test_game_rom.py). The route: the title, START (New Game: the first Room, Area Meadow), RIGHT to the Door `cave_door`
-- of hub, UP (a Fade_Transition into cave, Area Canyon), then UP at the Door `back` (a Fade_Transition into hub, Meadow). Every write of MMC3 R3, R4 or R5 that changes the register is logged with the state of the screen at that
-- moment (the memory write callback follows the select and data writes of $8000 and $8001). Records (info):
--   writes = items joined by ';': reg:value:fd_phase:rendering (1 when the PPU draws the background or Sprites):rl_index
--   at_<name> = "R3,R4,R5,rl_area,rl_index" read from the mapper state, and chr_<name> = the 3,072 bytes that the PPU reads at $1400 to $1FFF (the sprite window), hex, for the stops
--   title (the boot Room load), play (New Game done), cave (Fade_Transition into Canyon done), hub (back in Meadow).
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local RIGHT, UP, START = 0x01, 0x08, 0x10
local sel, last, writes = 0, {}, {}
emu.addMemoryCallback(function(address, value)
  if address & 1 == 0 then
    sel = value & 7
  elseif sel >= 3 and sel <= 5 and last[sel] ~= value then
    last[sel] = value
    local ms = emu.getState()
    local render = (ms['ppu.mask.backgroundEnabled'] or ms['ppu.mask.spritesEnabled']) and 1 or 0     -- the PPU's own mask, not the shadow byte: the Direct_Load enables its shadow before the banks are set but the NMI writes it later
    writes[#writes + 1] = table.concat({ sel, value, rd8('fd_phase'), render, rd8('rl_index') }, ':')
  end
end, emu.callbackType.write, 0x8000, 0x9FFF)
local function regs()
  local st = emu.getState()
  return table.concat({ st['mapper.registers3'], st['mapper.registers4'], st['mapper.registers5'], rd8('rl_area'), rd8('rl_index') }, ',')
end
local function window()
  local t = {}
  for i = 0x1400, 0x1FFF do t[#t + 1] = string.format('%02x', ppu_read(i)) end
  return table.concat(t)
end
local function stop(name) info('at_' .. name, regs()); info('chr_' .. name, window()) end
local st, t = 'title', 0
local function px() return rd16(sym('ph_x') + 1) end
local function idle() return rd8('fd_phase') == 0 and rd8('tf_mode') == 0 end
on_frame(function(f)
  t = t + 1
  if f > 3000 then expect_true('route finished in time', false, st); info('writes', table.concat(writes, ';')); finish(); return true end
  if st == 'title' then
    if rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 60 then stop('title'); pad_now = START; st = 'starting'; t = 0 end
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if rd8('fl_phase') == 0 and idle() and t > 5 then stop('play'); st = 'walk'; t = 0 end
  elseif st == 'walk' then
    pad_now = RIGHT
    if rd8('rl_index') == 2 and px() >= 180 then pad_now = UP; st = 'door'; t = 0 end
  elseif st == 'door' then
    if rd8('rl_index') == 3 and idle() and t > 5 then pad_now = 0; st = 'in_cave'; t = 0 end
  elseif st == 'in_cave' then
    if t == 1 then stop('cave') end
    if t == 30 then pad_now = UP; st = 'back'; t = 0 end
  elseif st == 'back' then
    if rd8('rl_index') == 2 and idle() and t > 5 then pad_now = 0; stop('hub'); info('writes', table.concat(writes, ';')); finish(); return true end
  end
end)
