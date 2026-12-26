-- Task 28.5 part 1: the Lights of games/light_world (test_light_world.py). One unlit Room `dark` (Room 0, 64 x 13 Metatiles), the Player's Light on (lt_pt written each frame) with radius LIGHT_R.
-- Route: the title, START, SETTLE standing frames; `off` snapshot (no Light); the Light on, standing; walking right (the Camera scrolls) with a snapshot every SNAP_EVERY frames; standing; the Light off (restore);
-- a Light of slot 1 written into the Light list (what a projectile will do in part 2) on and off; then, with the Player's Light still on, the Player dies and the Room is loaded again (the load burst).
-- Records (info): s<i> = "name,rl_index,rl_orig,rl_cam,ph_x,ph_y,lag so far,ppu pending,staged scroll,lt_r,lt_force,lt_w0,cur x*3,cur y*3,cur r*3,applied x*3,applied y*3,applied r*3,lt_pt,<4096 hex chars: $2000 to $27FF>";
-- n = the snapshots; lag = frames with lag_flag set from the first snapshot on; hit = the Player_Hitbox hbx, hbw, hby, hbh.
local START, RIGHT, LEFT = 0x10, 0x01, 0x02
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function px() return rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) end
local function py() return rd8(sym('ph_y') + 1) + 256 * rd8(sym('ph_y') + 2) end
local function nametables()
  local t = {}
  for i = 0, 2047 do t[#t + 1] = string.format('%02x', ppu_read(0x2000 + i)) end
  return table.concat(t)
end
local function list(name, n)
  local t = {}
  for i = 0, n - 1 do t[#t + 1] = rd8(sym(name) + i) end
  return table.concat(t, ',')
end
local ns, lag, st, t, grounded = 0, 0, 'title', 0, 0
local keep_on = false
local walked, lastx, still = 0, -1, 0
local last_loads
local function snap(name)
  ns = ns + 1
  info('s' .. ns, table.concat({ name, rd8('rl_index'), rd8('rl_orig'), rd16('rl_cam'), px(), py(), lag, (rd8('ppu_head') ~= rd8('ppu_tail')) and 1 or 0, rd8('stream_cam_x') + 256 * (rd8('stream_cam_nt') & 1),
    rd8('lt_r'), rd8('lt_force'), rd8('lt_w0'), list('lt_cx', 3), list('lt_cy', 3), list('lt_cr', 3), list('lt_ax', 3), list('lt_ay', 3), list('lt_ar', 3), rd8('lt_pt'), nametables() }, ','))
end
local function finish_all()
  info('n', ns); info('lag', lag)
  info('hit', table.concat({ rd8('ph_hbx'), rd8('ph_hbw'), rd8('ph_hby'), rd8('ph_hbh') }, ','))
  finish()
  return true
end
local function touch_light() if keep_on then wr8('lt_pt', 255) end end
on_frame(function(f)
  t = t + 1
  if rd8('lag_flag') ~= 0 and ns > 0 then lag = lag + 1 end
  if f > 9000 then expect_true('route finished in time', false, st); return finish_all() end
  touch_light()
  if st == 'title' then
    if rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90 then pad_now = START; st = 'starting'; t = 0 end
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 and t > 5 then st = 'settle'; t = 0 end
  elseif st == 'settle' then
    grounded = (rd8('ph_state') == 0) and grounded + 1 or 0
    if grounded >= SETTLE then snap('off'); keep_on = true; st = 'stand'; t = 0 end
  elseif st == 'stand' then
    if t == 40 then snap('stand'); end
    if t == 60 then snap('stand2'); pad_now = RIGHT; st = 'walk'; t = 0; walked = 0 end
  elseif st == 'walk' then
    walked = walked + 1
    if walked % SNAP_EVERY == 0 then snap('walk') end
    still = (px() == lastx) and still + 1 or 0
    lastx = px()
    if walked >= WALK_FRAMES or still >= 20 then pad_now = 0; st = 'walk_end'; t = 0 end
  elseif st == 'walk_end' then
    if t == 40 then snap('walk_end'); keep_on = false; wr8('lt_pt', 0); st = 'off2'; t = 0 end
  elseif st == 'off2' then
    if t == 8 then snap('off2_early') end
    if t == 60 then snap('off2'); st = 'slot1'; t = 0
      local cam = rd16('rl_cam') >> 4
      wr8(sym('lt_cx') + 1, cam + 6); wr8(sym('lt_cy') + 1, 8); wr8(sym('lt_cr') + 1, 2) end
  elseif st == 'slot1' then
    if t == 60 then snap('slot1_on'); wr8(sym('lt_cr') + 1, 255); st = 'slot1_off'; t = 0 end
  elseif st == 'slot1_off' then
    if t == 60 then snap('slot1_off'); keep_on = true; st = 'reload_wait'; t = 0 end
  elseif st == 'reload_wait' then
    if t == 30 then
      last_loads = rd8('rl_loads')
      wr8('ph_health', 0); wr8('ph_state', 6); st = 'dying'; t = 0
    end
  elseif st == 'dying' then
    if rd8('rl_loads') ~= last_loads then st = 'reloaded'; t = 0 end
  elseif st == 'reloaded' then
    if rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 and t > 5 then snap('play_again'); st = 'play_again'; t = 0 end
  elseif st == 'play_again' then
    if t == 45 then
      snap('reloaded_later'); keep_on = false; wr8('lt_pt', 0)
      wr8(sym('lt_cx') + 1, SWEEP_COL); wr8(sym('lt_cy') + 1, 8); wr8(sym('lt_cr') + 1, 2)
      pad_now = RIGHT; st = 'sweep_r'; t = 0; walked = 0; lastx = -1; still = 0
    end
  elseif st == 'sweep_r' then                             -- a standing Light of slot 1 at Room column SWEEP_COL: the Camera scrolls right past it (it comes in at the right edge and goes out at the left)
    walked = walked + 1
    if walked % SNAP_EVERY == 0 then snap('sweep_r') end
    still = (px() == lastx) and still + 1 or 0
    lastx = px()
    if still >= 20 then pad_now = LEFT; st = 'sweep_l'; t = 0; walked = 0; still = 0 end
  elseif st == 'sweep_l' then                             -- and back: it comes in at the left edge
    walked = walked + 1
    if walked % SNAP_EVERY == 0 then snap('sweep_l') end
    still = (px() == lastx) and still + 1 or 0
    lastx = px()
    if still >= 20 or walked > 900 then pad_now = 0; st = 'sweep_end'; t = 0 end
  elseif st == 'sweep_end' then
    if t == 60 then snap('sweep_end'); return finish_all() end
  end
end)
