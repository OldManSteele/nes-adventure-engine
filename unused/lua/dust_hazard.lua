-- Hazards and the Bottomless_Pit of the game ROM (test_dust_hazard_game.py, task 18.2). The Python side puts `SCEN = { inv = n, frames = n }` in front of this script: a project copy starts the Player in a
-- Room (starting_state.yaml), a New Game from the title, and from the first active frame the script records every frame (comma separated lists, in info):
--   hp = ph_health, state = ph_state, vx and vy = the velocities (16 bit, signed in Python), x and y = the pixel part of the position, inv = ph_inv, kb = ph_kb, fl = ph_flags.
-- With SCEN.inv above 0 ph_inv is set to it before the first active frame (the Player starts invincible). It also records hbx, hby, hbw, hbh once and `dead` = the first frame with ph_state 6 (DEAD), or -1.
local pad_now = 0
emu.addEventCallback(function()
  emu.setInput({ a = false, b = false, select = false, start = pad_now == 0x10, up = false, down = false, left = false, right = false }, 0)
end, emu.eventType.inputPolled)
local st, t = 0, 0
local rec = { hp = {}, state = {}, vx = {}, vy = {}, x = {}, y = {}, inv = {}, kb = {}, fl = {} }
local dead = -1
local function push(k, v) rec[k][#rec[k] + 1] = v end
on_frame(function(f)
  t = t + 1
  if f > 4000 then expect_true('the game became active', false, st); finish(); return true end
  if st == 0 and rd8('fl_mode') == 3 and t > 90 then pad_now = 0x10; st = 1; t = 0 end
  if st == 1 then
    if SCEN.inv > 0 then wr8('ph_inv', SCEN.inv) end       -- the first gameplay frame may run before the frame in which the phase is seen
    if t == 3 then pad_now = 0 end
    if rd8('fl_phase') == 0 and rd8('fd_phase') == 0 and t > 5 then
      st = 2; t = 0
      if SCEN.inv > 0 then wr8('ph_inv', SCEN.inv) end
      info('hbx', rd8('ph_hbx')); info('hby', rd8('ph_hby')); info('hbw', rd8('ph_hbw')); info('hbh', rd8('ph_hbh'))
    end
  elseif st == 2 then
    push('hp', rd8('ph_health')); push('state', rd8('ph_state')); push('vx', rd16('ph_vx')); push('vy', rd16('ph_vy'))
    push('x', rd16(sym('ph_x') + 1)); push('y', rd16(sym('ph_y') + 1)); push('inv', rd8('ph_inv')); push('kb', rd8('ph_kb')); push('fl', rd8('ph_flags'))
    if dead < 0 and rd8('ph_state') == 6 then dead = t end
    if t == SCEN.frames then
      for k, v in pairs(rec) do info(k, table.concat(v, ',')) end
      info('dead', dead)
      finish(); return true
    end
  end
end)
