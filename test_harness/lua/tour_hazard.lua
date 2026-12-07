-- Task 9.7: a hazard hurts in every Room type and size. Boots the tour ROM, waits for the loop to run, puts the Player at (HX, HY) (Room pixels, the top left of the Player
-- Sprite) with no velocity, runs 4 frames and reports the Health before and after. HX and HY are globals set before this file. Used by test_tour_hazard.py.
local before
on_frame(function(f)
  if f == 20 then
    before = rd8('ph_health')
    wr16(sym('ph_x') + 1, HX)
    wr16(sym('ph_y') + 1, HY)
    wr16('ph_vx', 0)
    wr16('ph_vy', 0)
  elseif f == 24 then
    info('hazard', string.format('%d,%d,%d,%d', rd8('rl_index'), before, rd8('ph_health'), rd8('ph_state')))
    finish()
    return true
  end
end)
