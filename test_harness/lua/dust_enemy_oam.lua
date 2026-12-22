-- Slice Enemies' OAM mirroring (test_dust_enemy_oam_game.py): from the street (start by starting_state.yaml) each Enemy def 0 to NDEFS-1 is poked into pool slot 0 at Camera + 120, y 100, facing right and
-- then left (EF_LEFT = 1); 5 frames later info 'e<def>_<facing>' = state,x,y,flags,camera | OAM entries 6 to 63 as y/tile/attr/x (the pool is read back with the OAM, so an AI turn shows).
local pad_now = 0
emu.addEventCallback(function()
  emu.setInput({ start = pad_now & 0x10 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local CPUMEM = emu.memType.nesMemory
local function oam(n, k) return emu.read(sym('oam_buf') + n * 4 + k, CPUMEM) end
local st, t, step = 'title', 0, 0
local function poke(def, x, y, flags)
  local function w(name, v) wr8(sym(name), v) end
  for i = 1, 3 do wr8(sym('enemy_state') + i, 0) end
  w('enemy_def', def); w('enemy_state', 0x40); w('enemy_timer', 0); w('enemy_xf', 0); w('enemy_xl', x & 255)
  w('enemy_xyhi', ((x >> 8) & 15) | (((y >> 8) & 15) << 4)); w('enemy_yf', 0); w('enemy_yl', y & 255)
  w('enemy_vyl', 0); w('enemy_vyh', 0); w('enemy_health', 30); w('enemy_flags', flags); w('enemy_place', 0); w('enemy_hit', 0)
  w('enemy_aphase', 0); w('enemy_atimer', 0)
  for k = 0, 7 do wr8(sym('enemy_astate') + k, 0) end
end
local function snap(name)
  local o = {}
  for k = 6, 63 do o[#o + 1] = oam(k, 0) .. '/' .. oam(k, 1) .. '/' .. oam(k, 2) .. '/' .. oam(k, 3) end
  local x = rd8('enemy_xl') + 256 * (rd8('enemy_xyhi') & 15)
  local y = rd8('enemy_yl') + 256 * (rd8('enemy_xyhi') >> 4)
  info(name, rd8('enemy_state') .. ',' .. x .. ',' .. y .. ',' .. rd8('enemy_flags') .. ',' .. rd16('rl_cam') .. '|' .. table.concat(o, ' '))
  local pl = {}
  for i = 0, 3 do pl[#pl + 1] = rd8(sym('enemy_state') + i) .. ',' .. rd8(sym('enemy_def') + i) .. ',' .. rd8(sym('enemy_xl') + i) .. ',' .. rd8(sym('enemy_yl') + i) .. ',' .. rd8(sym('enemy_flags') + i) end
  info(name .. '_pool', table.concat(pl, ';'))
end
-- one pass per def: poke it at the middle of the screen with the Player on its right, 45 frames later put the Player on its left (the Shooter and the Patrols turn on their own); every frame the
-- first snapshot of each facing is kept (key e<def>_<EF_LEFT bit of the pool flags>), so both facings are read from the real turn, whatever the AI does.
local seen = {}
local function px(p) wr8('ph_x', 0); wr16(sym('ph_x') + 1, p) end
local def = 0
on_frame(function(f)
  t = t + 1
  if f > 4000 then expect_true('route finished in time', false, st); finish(); return true end
  if st == 'title' then
    if rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90 then pad_now = 0x10; st = 'starting'; t = 0 end
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 and t > 5 then st = 'run'; t = 0 end
  elseif st == 'run' then
    if t < 30 then return end
    wr8('ph_health', 20); PS = math.max(PS or 0, rd8('ph_state')); info('pstate_max', PS)   -- the Shooter's bullets must not kill the Player; the Player must stay in the street (8 = in a transition)
    local k = (t - 30) % 40
    local cam = rd16('rl_cam')
    if k == 0 and def >= NDEFS then finish(); return true end
    if k == 0 then seen = {} end
    if k < 32 and k % 2 == 0 then          -- 16 tries: four positions, both facings, the Player on the right/left; the next frame's pool and OAM belong together
      local n = k // 2
      poke(def, cam + 90 + (n // 4) * 16, YS[def + 1], n % 2); px(cam + (n % 4 < 2 and 200 or 24))
    elseif k < 32 then
      local key = 'e' .. def .. '_' .. (rd8('enemy_flags') & 1)
      if not seen[key] and rd8('enemy_state') ~= 0 then seen[key] = true; snap(key) end
    elseif k == 39 then def = def + 1 end
  end
end)
