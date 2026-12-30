-- Task 14.2 (arrival cycles of the Doorways, test_dust_arrivals_game.py): prepended to lua/dust_save.lua (MODE 'walk'). It records, once the walk has begun (the walk sets Ability_Mask to 0xFF, the title and
-- the Room load never do), the cycles of every main-loop pass (NMI release to frame_end, 29,780 is one frame) in which the Room changed, tf_mode fell to 0, tf_mode was not 0, or the pass is above 29,780,
-- as `arr` = pass|room|tf_mode|cycles per record, ';' separated, and `maxf` the largest pass seen. A pass above 29,780 is a lag frame (`lag_flag`, counted by dust_save.lua as `lag`).
local q_rel, q_n, q_room, q_tf, q_recs, q_max = 0, 0, -1, 0, {}, 0
emu.addMemoryCallback(function() if rd8('main_waiting') == 1 then q_rel = cycles() end end, emu.callbackType.exec, sym('nmi'))
emu.addMemoryCallback(function()
  if rd8(sym('ability_mask')) ~= 0xFF or rd8(sym('ability_mask') + 1) ~= 0xFF then return end
  q_n = q_n + 1
  local tot, room, tf = cycles() - q_rel, rd8('rl_index'), rd8('tf_mode')
  if q_room >= 0 then
    if tot > q_max then q_max = tot end
    if room ~= q_room or tf ~= 0 or q_tf ~= 0 or tot > 29780 then q_recs[#q_recs + 1] = q_n .. '|' .. room .. '|' .. tf .. '|' .. tot end
  end
  q_room, q_tf = room, tf
end, emu.callbackType.exec, sym('frame_end'))
function PROBE_DUMP() info('arr', table.concat(q_recs, ';')); info('maxf', q_max) end
