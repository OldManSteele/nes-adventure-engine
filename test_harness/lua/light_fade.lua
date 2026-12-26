-- Fade experiment (test_light_fade.py): the route of lua/light_vworld.lua (a copy; the Lights of games/light_vworld with lights.fade on) with every slot 1 Light at radius 1, the only radius that fade allows.
-- Same prelude and records; see light_vworld.lua.
-- Task 28.5 part 2B-1: the Lights of games/light_vworld (test_light_vworld.py): a Vertical_Scrolling Room (`climb`, Room 2, 16 x 40) and the Transition_Scrolls down to `hub` (Room 1) and from `start`
-- (Room 0) east to `hub`. The Player's Light is switched on by writing lt_pt each frame (keep_on); slot 1 of the Light list is written by the script (what a projectile does).
-- Route: the title, START, SETTLE standing frames in climb; `v_off`; the Light on, `v_stand`; slot 1 standing at (S1_COL, S1_ROW) radius 2; the Player moved up the Room (ph_y written, 2 pixels a frame) with a stop
-- of STOP frames every STOP_EVERY pixels (`v_stop` at the end of each stop, `v_up` every SNAP_EVERY frames of a move), to TOP_Y, and back down to BOTTOM_Y (`v_down`); every Light off, `v_off2`; slot 1 on near
-- the floor (`v_s1_on`) and moved out of the Room (`v_s1_out`); the Light on again, the Player dropped into the gap of the Doorway `down`: a snapshot in every frame from the hit to the arrival (`vslide`,
-- tf_mode and tx_s in the record); in hub `hub_v_arrive`, `hub_v_dim`, the Light on `hub_v_lit`; walking west (the Doorway west: a Fade_Transition, since hub rests in the vertical ring at an origin the
-- mirroring switch cannot keep) to start: `start_arrive`, `start_lit`; walking east into the Doorway east: `hslide` in every frame of the horizontal Transition_Scroll; in hub `hub_h_arrive`, `hub_h_dim`, `hub_h_lit`.
-- Records (info): s<i> = "name,rl_index,rl_orig,rl_cam,ph_x,ph_y,lag so far,ppu pending,stream_cam_x,stream_cam_nt,stream_cam_y,stream_mirror,lt_r,lt_force,lt_w0,lt_v0,tf_mode,tx_s,
--   camera_x,camera_nt,camera_y (the scroll that the NMI has applied: the picture on the screen),cur x*3,cur y*3,cur r*3,applied x*3,applied y*3,applied r*3,lt_pt,<8192 hex chars: $2000 to $2FFF>"; n; lag (frames with lag_flag set from the first snapshot on); hit = hbx, hbw, hby, hbh.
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
  for i = 0, 4095 do t[#t + 1] = string.format('%02x', ppu_read(0x2000 + i)) end
  return table.concat(t)
end
local function list(name, n)
  local t = {}
  for i = 0, n - 1 do t[#t + 1] = rd8(sym(name) + i) end
  return table.concat(t, ',')
end
local ns, lag, st, t, grounded = 0, 0, 'title', 0, 0
local keep_on = false
local cy, since, stop, dir, mark = 0, 0, 0, -1, 0
local function snap(name)
  ns = ns + 1
  info('s' .. ns, table.concat({ name, rd8('rl_index'), rd8('rl_orig'), rd16('rl_cam'), px(), py(), lag, (rd8('ppu_head') ~= rd8('ppu_tail')) and 1 or 0,
    rd8('stream_cam_x'), rd8('stream_cam_nt'), rd8('stream_cam_y'), rd8('stream_mirror'), rd8('lt_r'), rd8('lt_force'), rd8('lt_w0'), rd8('lt_v0'), rd8('tf_mode'), rd16('tx_s'), rd8('camera_x'), rd8('camera_nt'), rd8('camera_y'),
    list('lt_cx', 3), list('lt_cy', 3), list('lt_cr', 3), list('lt_ax', 3), list('lt_ay', 3), list('lt_ar', 3), rd8('lt_pt'), nametables() }, ','))
end
local function finish_all()
  info('n', ns); info('lag', lag)
  info('hit', table.concat({ rd8('ph_hbx'), rd8('ph_hbw'), rd8('ph_hby'), rd8('ph_hbh') }, ','))
  finish()
  return true
end
local function setpos(x, y) wr8(sym('ph_x'), 0); wr16(sym('ph_x') + 1, x); wr8(sym('ph_y'), 0); wr16(sym('ph_y') + 1, y) end
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
local function slot1(c, r, rad) wr8(sym('lt_cx') + 1, c); wr8(sym('lt_cy') + 1, r); wr8(sym('lt_cr') + 1, rad) end
on_frame(function(f)
  t = t + 1
  if rd8('lag_flag') ~= 0 and ns > 0 then lag = lag + 1 end
  if f > 16000 then expect_true('route finished in time', false, st); return finish_all() end
  if keep_on then wr8('lt_pt', 255) end
  if st == 'title' then
    if rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90 then pad_now = START; st = 'starting'; t = 0 end
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if ready() and t > 5 then st = 'settle'; t = 0 end
  elseif st == 'settle' then
    grounded = (rd8('ph_state') == 0) and grounded + 1 or 0
    if grounded >= SETTLE then snap('v_off'); keep_on = true; st = 'stand'; t = 0 end
  elseif st == 'stand' then
    if t == 45 then snap('v_stand'); slot1(S1_COL, S1_ROW, 1); cy = py(); st = 'climb'; t = 0; since = 0; stop = 0; dir = -1; mark = cy end
  elseif st == 'climb' then                                -- the game ROM has no ladder climbing: the Player is moved by writing ph_y, 2 pixels a frame, with a stop every STOP_EVERY pixels
    if stop > 0 then
      setpos(CLIMB_X, cy); stop = stop - 1
      if stop == 0 then snap('v_stop') end
    else
      cy = cy + 2 * dir; setpos(CLIMB_X, cy)
      since = since + 1
      if since % SNAP_EVERY == 0 then snap(dir < 0 and 'v_up' or 'v_down') end
      if math.abs(cy - mark) >= STOP_EVERY then stop = STOP; mark = cy end
      if dir < 0 and cy <= TOP_Y then dir = 1; stop = STOP; mark = cy end
      if dir > 0 and cy >= BOTTOM_Y then st = 'rest'; t = 0 end
    end
  elseif st == 'rest' then
    if t == 45 then snap('v_stand2'); keep_on = false; wr8('lt_pt', 0); slot1(0, 0, 255); st = 'off2'; t = 0 end
  elseif st == 'off2' then
    if t == 60 then snap('v_off2'); slot1(S1_COL, 36, 1); st = 's1_on'; t = 0 end
  elseif st == 's1_on' then
    if t == 60 then snap('v_s1_on'); slot1(S1_COL, 200, 1); st = 's1_out'; t = 0 end
  elseif st == 's1_out' then
    if t == 60 then snap('v_s1_out'); slot1(0, 0, 255); keep_on = true; st = 'v_lit'; t = 0 end
  elseif st == 'v_lit' then
    if t == 45 then snap('v_drop'); setpos(DROP_X, DROP_Y); st = 'v_fall'; t = 0 end
  elseif st == 'v_fall' or st == 'vslide' then                 -- from the Doorway hit to the arrival: every frame
    if rd8('ph_state') == 8 then keep_on = false; st = 'vslide' end
    if st == 'vslide' then
      snap('vslide')
      if rd8('tf_mode') == 0 and rd8('ph_state') ~= 8 then st = 'hub_v'; t = 0 end
    end
    if t > 300 then expect_true('fell into the Doorway down', false, py()); return finish_all() end
  elseif st == 'hub_v' then
    if t == 1 then snap('hub_v_arrive'); grounded = 0 end
    grounded = (rd8('ph_state') == 0) and grounded + 1 or 0
    if grounded == 40 then snap('hub_v_dim'); keep_on = true; st = 'hub_v_lit'; t = 0 end
  elseif st == 'hub_v_lit' then
    if t == 45 then snap('hub_v_lit'); pad_now = LEFT; st = 'west'; t = 0 end
  elseif st == 'west' then
    if rd8('ph_state') == 8 then keep_on = false end
    if rd8('rl_index') == 0 and ready() and t > 5 then pad_now = 0; st = 'start'; t = 0; grounded = 0 end
    if t > 900 then expect_true('went west to start', false, px()); return finish_all() end
  elseif st == 'start' then
    if t == 1 then snap('start_arrive') end
    grounded = (rd8('ph_state') == 0) and grounded + 1 or 0
    if grounded == 30 then keep_on = true end
    if grounded == 75 then snap('start_lit'); pad_now = RIGHT; st = 'east'; t = 0 end
  elseif st == 'east' or st == 'hslide' then
    if rd8('ph_state') == 8 then keep_on = false; pad_now = 0; st = 'hslide' end
    if st == 'hslide' then
      snap('hslide')
      if rd8('tf_mode') == 0 and rd8('ph_state') ~= 8 then st = 'hub_h'; t = 0 end
    end
    if t > 600 then expect_true('went east to hub', false, px()); return finish_all() end
  elseif st == 'hub_h' then
    if t == 1 then snap('hub_h_arrive'); grounded = 0 end
    grounded = (rd8('ph_state') == 0) and grounded + 1 or 0
    if grounded == 40 then snap('hub_h_dim'); keep_on = true; st = 'hub_h_lit'; t = 0 end
  elseif st == 'hub_h_lit' then
    if t == 45 then snap('hub_h_lit'); return finish_all() end
  end
end)
