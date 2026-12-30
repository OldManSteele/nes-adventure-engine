-- The title first and the HUD in gameplay only (test_game_screens.py): a game ROM from power on, a New Game from the title and 60 gameplay frames. Every frame records, joined by ':', the flow state
-- (st: 0 before the screen is on, 1 the title, 2 after START until gameplay, 3 gameplay), the HUD_Band (hidden, hud_y 48: 0; shown, hud_y 0 and its attribute row $23C0 to $23C7 all $FF: 1; else 2), whether background
-- palettes 0 to 2 and the backdrop are all black ($0F: 1, else 0) and whether rendering is on (ppu_mask). Info `rec`: the records joined by ','. Info `boot`: from frame 3 (the PPU is warm) until the screen is
-- on, the frames whose backdrop ($3F00, what the PPU shows with rendering off) is not black, joined by ','; info `loud`: the first frame with an audible APU write (a pulse or noise volume above 0, a triangle linear counter above 0), and `on`: the first frame with rendering on.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = false, b = false, select = false, start = m & 0x10 ~= 0, up = false, down = false, left = false, right = false }, 0)
end, emu.eventType.inputPolled)
local st, t, n = 0, 0, 0
local recs = {}
local boot, loud, first_on = {}, -1, -1
emu.addMemoryCallback(function(addr, v)
  local audible = ((addr == 0x4000 or addr == 0x4004 or addr == 0x400C) and (v & 0x0F) ~= 0) or (addr == 0x4008 and (v & 0x7F) ~= 0)
  if audible and loud < 0 then loud = frame_number() end
end, emu.callbackType.write, 0x4000, 0x400C)
-- Task 30: the band is 6 tile rows, its attribute row 1 is shared with the Playfield, so the Engine hides it with the Y scroll hud_y of its 48 lines (split.s, game.c game_hud_band): 48 shows the Playfield's
-- first rows (black while the band is hidden), 0 the band. Hidden: hud_y 48 (0). Shown: hud_y 0 and the band's attribute row 0 ($23C0 to $23C7) all $FF, palette 3 (1). Anything else: 2.
-- hud_y as the NMI used it (split_nmi_done, in the same NMI as the palette writes), so that it belongs to the picture whose palettes ppu_read sees; the RAM byte is already the next frame's.
local nmi_hud_y = 48
on_exec("split_nmi_done", function() nmi_hud_y = rd8("hud_y") end)
local function band()
  local hy = nmi_hud_y
  if hy == 48 then return 0 end
  if hy ~= 0 then return 2 end
  for i = 0, 7 do
    if ppu_read(0x23C0 + i) ~= 0xFF then return 2 end
  end
  return 1
end
local function black()
  for i = 0, 11 do if ppu_read(0x3F00 + i) ~= 0x0F then return 0 end end
  return 1
end
on_frame(function(f)
  t = t + 1
  if f > 3000 then expect_true('route finished in time', false, st); finish(); return true end
  local on = (rd8('ppu_mask') & 0x18) ~= 0 and 1 or 0
  if st == 0 and on == 0 and f >= 3 and ppu_read(0x3F00) ~= 0x0F then boot[#boot + 1] = f end
  if st == 0 and on == 1 then st = 1; t = 0; first_on = f end
  if st == 1 then
    if rd8('fl_mode') == 3 and t > 90 then pad_now = 0x10; st = 2; t = 0 end
  elseif st == 2 then
    if t == 3 then pad_now = 0 end
    if rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 and t > 5 then st = 3 end
  elseif st == 3 then
    n = n + 1
    if n == 60 then recs[#recs + 1] = table.concat({ st, band(), black(), on }, ':'); info('rec', table.concat(recs, ',')); info('boot', table.concat(boot, ',')); info('loud', loud); info('on', first_on); finish(); return true end
  end
  recs[#recs + 1] = table.concat({ st, band(), black(), on }, ':')
end)
