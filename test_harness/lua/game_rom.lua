-- Task 14.1 part B: the game ROM (`nesbuild build games/template --game`, test_game_rom.py): the OAM builder draws from the real state in the game loop (engine/src/game.c). Prelude (the test writes it):
-- IDLE_FRAMES = { {{tile, xoff, yoff}, ...}, ... } the frames of the hero's Sprite_Definition (sprite_table), DEATH_FRAME = {{tile, xoff, yoff}, ...} the frame of its `death` Animation, PLAYER_N = Sprites of a frame.
-- The route: the title (no Sprite), START, the New Game fade (no Sprite), the gameplay frames (the Player's Sprites at entries 0 to PLAYER_N - 1 from ph_x, ph_y less the Camera, nothing after them), the Player dies
-- (ph_state written to PH_ST_DEAD: the flow's death sequence, FL_DEATH, 60 frames: the death frame every frame), then the respawn fade (FL_FADE): no Sprite. Records (info), items joined by ';':
--   title:<frames checked>:<frames with a visible Sprite>   newgame:<frames>:<visible>   play:<frames>:<frames with a wrong entry>:<frames with a visible entry after the Player's>   death:<frames>:<frames with a wrong entry>:<other visible>
--   fade:<frames>:<visible>:<first fd_phase seen>:<tf_mode seen max>
local OAM = 0x200
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function oam(i, k) return emu.read(OAM + 4 * i + k, emu.memType.nesMemory) end
local function visible_from(first)         -- the number of entries from `first` on whose Y is not $FF
  local n = 0
  for i = first, 63 do if oam(i, 0) ~= 0xFF then n = n + 1 end end
  return n
end
-- Does OAM hold exactly `def` (a frame: list of {tile, xoff, yoff}) at the Player's place, facing right?
local function holds(def)
  local px = (rd16('ph_x') // 256 - rd16('rl_cam')) % 256
  local py = rd16('ph_y') // 256
  for i, s in ipairs(def) do
    local e = i - 1
    if oam(e, 1) ~= s[1] or oam(e, 3) ~= (px + s[2]) % 256 or oam(e, 0) ~= py + s[3] + 31 or oam(e, 2) & 0x40 ~= 0 then return false end
  end
  return true
end
local function holds_any(frames) for _, f in ipairs(frames) do if holds(f) then return true end end return false end
local log, c = {}, {}
local function zero() c = { n = 0, bad = 0, other = 0, vis = 0, fd = -1, tf = 0 } end
zero()
local function flush(name) local v = ((name == 'play' or name == 'death') and c.bad) or c.vis
  log[#log + 1] = name .. ':' .. c.n .. ':' .. v .. ':' .. c.other .. ':' .. c.fd .. ':' .. c.tf; zero() end
local st, t = 'title', 0
on_frame(function(f)
  t = t + 1
  if f > 4000 then expect_true('route finished in time', false, st .. ' ' .. table.concat(log, ';')); finish(); return true end
  local ph, tfm, fdp = rd8('fl_phase'), rd8('tf_mode'), rd8('fd_phase')
  if st == 'title' then
    if rd8('fl_mode') == 3 and ph == 2 and t > 60 then
      c.n = c.n + 1; c.vis = c.vis + visible_from(0)
      if t > 90 then flush('title'); pad_now = 0x10; st = 'starting'; t = 0 end
    end
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if ph ~= 0 then c.n = c.n + 1; c.vis = c.vis + visible_from(0) end
    if ph == 0 and tfm == 0 and fdp == 0 and t > 5 then flush('newgame'); st = 'play'; t = 0 end
    if t > 1500 then info('stuck', 'phase ' .. ph); finish(); return true end
  elseif st == 'play' then
    if t > 20 then                                          -- the Player has landed and the Camera is steady
      c.n = c.n + 1
      if not holds_any(IDLE_FRAMES) then c.bad = c.bad + 1 end
      if visible_from(PLAYER_N) > 0 then c.other = c.other + 1 end
    end
    if t == 60 then flush('play'); wr8('ph_state', 6); st = 'dead'; t = 0 end
  elseif st == 'dead' then
    if ph == 1 then
      c.n = c.n + 1
      if not holds(DEATH_FRAME) then c.bad = c.bad + 1 end
      if visible_from(PLAYER_N) > 0 then c.other = c.other + 1 end
    elseif ph == 2 then
      if c.n > 0 then flush('death'); st = 'fade'; t = 0 end
    end
  elseif st == 'fade' then
    c.n = c.n + 1; c.vis = c.vis + visible_from(0)
    if c.fd < 0 and fdp ~= 0 then c.fd = fdp end
    if tfm > c.tf then c.tf = tfm end
    if t >= 30 then flush('fade'); info('route', table.concat(log, ';')); finish(); return true end
  end
end)
