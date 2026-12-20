-- Task 11.4 part D, changed in 13A.12 part C1 (a Special_Item's Ability has no icon any more): the pickup of an Item that grants an Ability, seen by the HUD (R39.4, R43.8, R45.12; games/hud_item = games/hud_boss plus the Item dynamite_item, row 0, which grants Dynamite 3). Prelude (test_hud_item.py):
-- ICON_ADDR (the PPU address of the first cell of the key icon area, where Dynamite draws nothing), WICON_ADDR (the first Tile of the weapon icon), CF (the Collected_Flag index of the Item).
-- The route: the ROM boots, a direct write of ability_mask bit 3 (the rule: only ability_grant tells the HUD), the mask is cleared again, the Item is put into pool entry 0 and item_collect(0) (the pickup of
-- item_frame) is called from the main loop at the entry of wait_frame through call_bank (bank 6; its rts returns to the caller of wait_frame). Records: <key> = Tile of the icon cell,ability_mask low byte,Collected_Flag byte of CF,hud_dirty,first Tile of the weapon icon.
local pending = false
local CPU = emu.memType.nesMemory
local function snap(key)
  info(key, table.concat({ ppu_read(ICON_ADDR), rd8('ability_mask'), (rd8(sym('collected_flags') + (CF >> 3)) >> (CF & 7)) & 1, rd8('hud_dirty'), ppu_read(WICON_ADDR) }, ','))
end
on_exec('wait_frame', function()
  if not pending then return end
  pending = false
  wr16('ptr4', sym('item_collect')); wr8('tmp4', 6)                    -- the banked call of item.h (call_bank, bank 6), as the loop calls item_frame: its rts returns to the caller of wait_frame
  emu.setState({ ['cpu.a'] = 0, ['cpu.x'] = 0, ['cpu.pc'] = sym('call_bank') })
end)
local steps = {}
local function add(wait, fn) steps[#steps + 1] = { wait = wait, fn = fn } end
add(120, function() snap('boot') end)
add(0, function() wr8('ability_mask', 8) end)                           -- a direct write: no ability_grant, no icon
add(40, function() snap('direct'); wr8('ability_mask', 0) end)
add(10, function() snap('cleared')
  wr8('item_id', 0); wr8('item_fl', 6); wr8('item_cf', CF)               -- IF_PROTECTED | IF_FLAGGED
  pending = true end)
add(1, function() snap('collected') end)                                -- the frame after the call: the mask bit and the flag are set
add(40, function() snap('drawn') end)
add(0, function() finish() end)
local idx, left, began = 1, nil, false
on_frame(function(f)
  if f > 2000 then expect_true('route finished in time', false, tostring(idx)); finish(); return true end
  local s = steps[idx]
  if not s then return true end
  if not began then left = s.wait; began = true end
  if left > 0 then left = left - 1; return end
  if left == 0 then left = -1; s.fn() end
  idx = idx + 1; began = false
end)
