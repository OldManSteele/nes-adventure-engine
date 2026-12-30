-- Task 10.8 part 4: the assembler draws of the arena ROM against a model (test_arena_fast_draw.py): swing_draw (arena_draw_a.s; since task 13.3 part F2 it leaves the Melee_Hitbox in ob_swing and the OAM builder draws the Tiles), the projectiles (proj_draw and proj_draw_enemy of proj.s until task 13.3 part F1; now the OAM builder oam_build.s) and the
-- status line entries that pt_draw_hud (arena_draw_a.s) queues. Every call of the three draws and of pt_draw_hud is recorded: the inputs at its entry and what it wrote at its return.
-- Forced cases (the tables SW_CASES, PD_CASES, HUD_CASES, prepended by the test) set the inputs at the entry of one call (RAM, and the A register for swing_draw's argument) and put the
-- game's values back at its return, so the game itself runs on unchanged; a multi-Sprite projectile case writes a Sprite_Definition into the PRG ROM (Mesen's nesPrgRom memory) for the one call and writes the bytes back after it.
-- Prepended by the test: RAPID_ROW, SW_CASES, PD_CASES, HUD_CASES. HARNESS INFO keys: hb (the Player_Hitbox), rows (w,h,ox,oy,active of every Weapon id), spark (the projectile Sprite_Definition),
-- sw<n>, pd<n>, hd<n> (one record per call, see rec_* below), counts.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local CPU = emu.memType.nesMemory
local PRG = emu.memType.nesPrgRom
local OAM = sym('oam_buf')
local function oam(i) return emu.read(OAM + i, CPU) end
local function setoam(i, v) emu.write(OAM + i, v, CPU) end
local function reg_a() return emu.getState()['cpu.a'] end
-- a routine of code bank `bank` called by jsr: on_entry at its first instruction, on_return at its return address (found from the stack on the first call)
local function hook(name, bank, on_entry, on_return)
  local armed = {}
  emu.addMemoryCallback(function()
    if rd8('bank_r6') ~= bank then return end
    local sp = emu.getState()['cpu.sp']
    local ret = emu.read(0x100 + ((sp + 1) & 255), CPU) + emu.read(0x100 + ((sp + 2) & 255), CPU) * 256 + 1
    if not armed[ret] then
      armed[ret] = true
      emu.addMemoryCallback(function() if ret >= 0xA000 or rd8('bank_r6') == 6 then on_return() end end, emu.callbackType.exec, ret)
    end
    on_entry()
  end, emu.callbackType.exec, sym(name))
end
-- the Weapon rows (weapon_table: count, then 20 bytes a row; temp_weapon_table: count, then 21 bytes a row) and the Player_Hitbox
local WT, TT = sym('weapon_table'), sym('temp_weapon_table')
local n_main_rows, n_temp_rows = rd8(WT), rd8(TT)
local rows = {}
for id = 0, n_main_rows + n_temp_rows - 1 do
  local r = (id < n_main_rows) and (WT + 1 + id * 20) or (TT + 1 + (id - n_main_rows) * 21)
  rows[#rows + 1] = table.concat({ rd8(r + 8), rd8(r + 9), rd8(r + 10), rd8(r + 11), rd8(r + 13) }, ',')
end
info('rows', table.concat(rows, ';'))
-- the projectile Sprite_Definition (sprite_table entry in the data bank sprite_table_bank, read from the PRG ROM)
local ST_BANK = sym('sprite_table_bank')
local function prg_of(addr) return ST_BANK * 0x2000 + (addr - 0xA000) end
local ST = sym('sprite_table')
local spr_idx = rd8(sym('projectile_box_table') + 1 + 10)                -- R_SPRITE of row 0 (every arena projectile uses the same definition; the test checks the three rows)
local box_sprites = {}
for k = 0, 2 do box_sprites[#box_sprites + 1] = rd8(sym('projectile_box_table') + 1 + k * 16 + 10) end
local ent_off = emu.read(prg_of(ST + 1 + 2 * spr_idx), PRG) + emu.read(prg_of(ST + 2 + 2 * spr_idx), PRG) * 256
local ENT = prg_of(ST + ent_off)
local function spark_bytes(n) local t = {} for k = 0, n - 1 do t[#t + 1] = emu.read(ENT + k, PRG) end return t end
info('spark', table.concat(spark_bytes(13), ',') .. '|' .. table.concat(box_sprites, ','))
-- ---- swing_draw
local sw_n, sw_case, sw_save, sw_in = 0, nil, nil, nil
local sw_tiles = nil                                                    -- the number of the swing record whose Tiles the builder draws at the end of this pass
local function swing_tiles()                                            -- the Swing's entries (the Tile $5B or $5C in palette 3): y/x/tile
  local t = {}
  for e = 0, 63 do
    if oam(e * 4) ~= 0xFF and oam(e * 4 + 2) == 3 and (oam(e * 4 + 1) == 0x5B or oam(e * 4 + 1) == 0x5C) then t[#t + 1] = oam(e * 4) .. '/' .. oam(e * 4 + 3) .. '/' .. oam(e * 4 + 1) end
  end
  return table.concat(t, ' ')
end
local function sw_inputs()
  return table.concat({ reg_a(), rd8('wpn_swing_phase'), rd8('wpn_fire_id'), rd16(sym('ph_x') + 1), rd16(sym('ph_y') + 1), rd8('ph_flags'), rd16('rl_cam'), rd8('rl_type'),
                        rd8('ph_paused'), rd8('ph_state'), rd8('ph_hbx'), rd8('ph_hby'), rd8('ph_hbw'), rd8('ph_hbh') }, ',')
end
local sw_pending = {}                  -- forced cases waiting for a call: added by the route
hook('swing_draw', 6, function()
  sw_case = table.remove(sw_pending, 1)
  if sw_case then
    local c = sw_case
    sw_save = { phase = rd8('wpn_swing_phase'), id = rd8('wpn_fire_id'), x = rd16(sym('ph_x') + 1), y = rd16(sym('ph_y') + 1), flags = rd8('ph_flags'),
                cam = rd16('rl_cam'), typ = rd8('rl_type'), pz = rd8('ph_paused'), st = rd8('ph_state') }
    expect_true('a forced Swing case runs outside a real Swing', reg_a() == 0 and sw_save.phase == 0, reg_a() .. ',' .. sw_save.phase)
    emu.setState({ ['cpu.a'] = c[9] })                                    -- `after`
    wr8('ph_paused', c[10]); wr8('ph_state', c[11])
    wr8('wpn_swing_phase', c[8]); wr8('wpn_fire_id', c[1]); wr16(sym('ph_x') + 1, c[2]); wr16(sym('ph_y') + 1, c[3])
    wr8('ph_flags', (rd8('ph_flags') & 0xFD) | (c[4] ~= 0 and 2 or 0)); wr16('rl_cam', c[5]); wr8('rl_type', c[6])
  end
  sw_in = sw_inputs()
end, function()
  if not sw_in then return end
  local o = {}
  local box = sym('ob_swing')
  for i = 0, 5 do o[#o + 1] = emu.read(box + i, CPU) end
  local a = reg_a()
  if sw_case or sw_in:sub(1, 2) ~= '0,' or a ~= 0 then                    -- the calls that draw or count (most calls are `after` 0 outside a Swing: no output, not recorded)
    sw_n = sw_n + 1
    info('sw' .. sw_n, (sw_case and 'F' or 'N') .. '|' .. sw_in .. '|' .. a .. '|' .. table.concat(o, ','))
    sw_tiles = sw_n
  end
  if sw_case then
    local s = sw_save
    wr8('wpn_swing_phase', s.phase); wr8('wpn_fire_id', s.id); wr16(sym('ph_x') + 1, s.x); wr16(sym('ph_y') + 1, s.y); wr8('ph_flags', s.flags)
    wr16('rl_cam', s.cam); wr8('rl_type', s.typ); wr8('ph_paused', s.pz); wr8('ph_state', s.st)
    emu.setState({ ['cpu.a'] = 0 })                                       -- what the call returns for the game's own inputs (no Swing, `after` 0): tour_run keeps it
    sw_case = nil
  end
  sw_in = nil
end)
-- ---- the projectiles of the OAM builder (task 13.3 part F1: oam_build.s replaces proj_draw and proj_draw_enemy). A forced case sets, for one build, the four slots of one projectile category (the
-- Player's, slots 0 to 3, or the Enemies', slots 4 to 7; the other four slots and the Enemy_Pool are emptied), the Camera (rl_cam along rl_type: a case with vcam is a Vertical_Scrolling Camera) and
-- optionally a Sprite_Definition written into the PRG ROM; the definition slots and the projectile constants of the builder are cleared before and after, and every value is put back after the build.
-- A natural record is a build with a live Player projectile (the shots of the route). Record `pd<n>`: name|F or N|cam,vcam,kind,x,y x 4 (the category's slots)|the 10 header bytes of the
-- definition|its Sprites (tile,dx,dy ...)|the OAM entries 6 to 39 (4 bytes each)|the flicker counter of the build.
local pd_n = 0
local PJ = { 'proj_kind', 'proj_xlo', 'proj_xhi', 'proj_ylo', 'proj_yhi' }
local pd_pending = {}
local function clear_caches()
  for k = 0, 3 do wr8(sym('ob_slots') + 20 * k, 0xFF) end
  wr8('ob_pkind', 0); wr8('ob_pfast', 0)
end
local pd_case, pd_save, pd_inp, pd_patch, pd_first = nil, nil, nil, nil, 0
hook('oam_build', 6, function()
  pd_case = table.remove(pd_pending, 1)
  pd_first = 0
  if pd_case then
    pd_first = pd_case.enemy and 4 or 0
    pd_save = { k = {}, e = {} }
    for s = 0, 7 do for _, a in ipairs(PJ) do pd_save.k[#pd_save.k + 1] = rd8(sym(a) + s) end end
    for i = 0, 3 do pd_save.e[i] = rd8(sym('enemy_state') + i); wr8(sym('enemy_state') + i, 0) end
    pd_save.cam, pd_save.typ = rd16('rl_cam'), rd8('rl_type')
    if pd_case.vcam ~= 0 then wr8('rl_type', 2); wr16('rl_cam', pd_case.vcam) else wr8('rl_type', 0); wr16('rl_cam', pd_case.cam) end
    for s = 0, 7 do wr8(sym('proj_kind') + s, 0) end
    for k = 0, 3 do
      local sl = pd_case.slots[k + 1]
      local s = pd_first + k
      if sl then
        wr8(sym('proj_kind') + s, sl[1]); wr8(sym('proj_xlo') + s, sl[2] & 255); wr8(sym('proj_xhi') + s, sl[2] >> 8); wr8(sym('proj_ylo') + s, sl[3] & 255); wr8(sym('proj_yhi') + s, sl[3] >> 8)
      end
    end
    if pd_case.sprites then                                              -- a Sprite_Definition of #sprites Sprites (tile, dx, dy) for this build
      pd_patch = spark_bytes(10 + 3 * math.max(#pd_case.sprites, 1))
      emu.write(ENT, #pd_case.sprites, PRG)
      for k, sp in ipairs(pd_case.sprites) do for j = 1, 3 do emu.write(ENT + 10 + (k - 1) * 3 + j - 1, sp[j], PRG) end end
    end
    clear_caches()
  end
  local typ, cam = rd8('rl_type'), rd16('rl_cam')
  local t = { typ == 2 and 0 or cam, typ == 2 and cam or 0 }
  for s = pd_first, pd_first + 3 do t[#t + 1] = rd8(sym('proj_kind') + s); t[#t + 1] = rd8(sym('proj_xlo') + s) + rd8(sym('proj_xhi') + s) * 256; t[#t + 1] = rd8(sym('proj_ylo') + s) + rd8(sym('proj_yhi') + s) * 256 end
  local sb = spark_bytes(10)
  local sp = {}
  for k = 0, sb[1] - 1 do for j = 0, 2 do sp[#sp + 1] = emu.read(ENT + 10 + k * 3 + j, PRG) end end
  pd_inp = table.concat(t, ',') .. '|' .. table.concat(sb, ',') .. '|' .. table.concat(sp, ',') .. '|' .. rd8('oam_flicker')
end, function()
  if sw_tiles then info('swt' .. sw_tiles, swing_tiles()); sw_tiles = nil end              -- the Tiles of the Swing of this pass (the builder runs right after swing_draw)
  if not pd_inp then return end
  local live = false
  for s = 0, 3 do if rd8(sym('proj_kind') + s) ~= 0 then live = true end end
  if pd_case or (live and rd8('tf_mode') == 0) then
    local o = {}
    for i = 6 * 4, 64 * 4 - 1 do o[#o + 1] = oam(i) end
    local head, rest = pd_inp:match('^([^|]*)|(.*)$')
    local def, sprites, counter = rest:match('^([^|]*)|([^|]*)|(%d+)$')
    pd_n = pd_n + 1
    info('pd' .. pd_n, (pd_case and (pd_case.enemy and 'enemy' or 'player') or 'player') .. '|' .. (pd_case and 'F' or 'N') .. '|' .. head .. '|' .. def .. '|' .. sprites .. '|' .. table.concat(o, ',') .. '|' .. counter)
  end
  if pd_case then
    local i = 1
    for s = 0, 7 do for _, a in ipairs(PJ) do wr8(sym(a) + s, pd_save.k[i]); i = i + 1 end end
    for k = 0, 3 do wr8(sym('enemy_state') + k, pd_save.e[k]) end
    wr16('rl_cam', pd_save.cam); wr8('rl_type', pd_save.typ)
    if pd_patch then for k, v in ipairs(pd_patch) do emu.write(ENT + k - 1, v, PRG) end; pd_patch = nil end
    clear_caches()
    pd_case = nil
  end
  pd_inp = nil
end)
-- ---- pt_draw_hud: every PPU queue entry it adds, with the state it was built from
local hd_n, hd_case, hd_save, hd_in, hd_tail = 0, nil, nil, nil, 0
local hd_hold = nil                                   -- a forced case is held for several calls (one field a frame)
local BUF, TAIL = sym('ppu_buf'), sym('ppu_tail')
local HUD_ALL = nil                                    -- not a symbol in a ROM whose status line is C (static): the first full line is then not told apart
HUD_ALL = SYM['hud_all']
hook('pt_draw_hud', 6, function()
  hd_case = hd_hold
  if hd_case then
    hd_save = { hp = rd8('ph_health'), vy = rd16('ph_vy'), st = rd8('ph_state'), pz = rd8('ph_paused') }
    wr8('ph_health', hd_case[1]); wr16('ph_vy', hd_case[2] & 0xFFFF); wr8('ph_state', hd_case[3]); wr8('ph_paused', hd_case[4])
  end
  hd_tail = emu.read(TAIL, CPU)
  hd_in = table.concat({ rd8('ph_health'), rd16('ph_vy'), rd8('ph_state'), rd8('ph_paused'), rd8('wpn_warn'), rd8('wpn_sel'), rd8('wpn_tmp_type'), rd16('wpn_tmp_val'),
                         rd8(sym('wpn_ammo')), rd8(sym('wpn_ammo') + 1), rd8(sym('wpn_ammo') + 2), rd8(sym('wpn_ammo') + 3), HUD_ALL and rd8(HUD_ALL) or 0, rd8('playtest_frames') }, ',')
end, function()
  local t = emu.read(TAIL, CPU)
  if t ~= hd_tail then
    local b, i = {}, hd_tail
    while i ~= t do b[#b + 1] = emu.read(BUF + i, CPU); i = (i + 1) & 127 end
    hd_n = hd_n + 1
    info('hd' .. hd_n, (hd_case and 'F' or 'N') .. '|' .. hd_in .. '|' .. table.concat(b, ','))
  end
  if hd_case then
    wr8('ph_health', hd_save.hp); wr16('ph_vy', hd_save.vy); wr8('ph_state', hd_save.st); wr8('ph_paused', hd_save.pz)
    hd_case = nil
  end
end)
-- ---- the route
local steps = {}
local function add(wait, fn, cond) steps[#steps + 1] = { wait = wait, fn = fn, cond = cond } end
local function press(mask, frames) add(0, function() pad_now = mask end); add(frames or 2, function() pad_now = 0 end) end
add(60, function() end)                                   -- the yard: boot and the first full status line
add(0, function() for _, c in ipairs(SW_CASES) do sw_pending[#sw_pending + 1] = c end end)
add(0, function() end, function() return #sw_pending == 0 end)
add(0, function()
  for _, c in ipairs(PD_CASES) do pd_pending[#pd_pending + 1] = c end
  for _, c in ipairs(PD_CASES) do local e = {}; for k, v in pairs(c) do e[k] = v end; e.enemy = true; pd_pending[#pd_pending + 1] = e end
end)
add(0, function() end, function() return #pd_pending == 0 end)
for _, c in ipairs(HUD_CASES) do
  add(0, function() hd_hold = c end)
  add(10, function() hd_hold = nil end)
  add(10, function() end)                                 -- the real values are queued again
end
-- natural Swings: the Main_Weapon (the thin melee blade) and the melee Special_Item, both facings, one with a pause in the frames after the active phase; and shots of a rapid_fire Temporary_Weapon (RAPID_ROW)
add(0, function() end)
add(4, function() end)
press(0x40, 2); add(20, function() end)
press(0x02, 3); add(4, function() end)
press(0x40, 2); add(20, function() end)
add(0, function() wr8('ability_mask', 0x38); wr8('wpn_tmp_type', 255); wr16('wpn_tmp_val', 0); wr8('wpn_sel', 2); wr8(sym('wpn_ammo') + 1, 5) end)
add(4, function() end)
press(0x40, 2)
add(0, function() end, function() return rd8('wpn_swing_phase') == 3 end)
add(1, function() end)
press(0x10, 2); add(8, function() end); press(0x10, 2)          -- START: the pause holds the frames still to draw
add(20, function() end)
press(0x01, 3)
press(0x40, 2); add(20, function() end)
add(0, function() wr8('wpn_sel', 0); wr8('wpn_tmp_type', RAPID_ROW); wr16('wpn_tmp_val', 30) end)          -- rounds of rapid_fire: shots of a ranged weapon
add(4, function() end)
press(0x40, 2); add(6, function() end); press(0x40, 2); add(30, function() end)
add(0, function()
  info('counts', sw_n .. ',' .. pd_n .. ',' .. hd_n)
  finish()
end)
local idx, left, began_step = 1, nil, false
on_frame(function(fr)
  if fr > 6000 then expect_true('route finished in time', false, tostring(idx)); finish(); return true end
  local s = steps[idx]
  if not s then return true end
  if not began_step then left = s.wait; began_step = true end
  if left > 0 then left = left - 1; return end
  if left == 0 then left = -1; s.fn() end
  if s.cond and not s.cond() then return end
  idx = idx + 1; began_step = false
end)
