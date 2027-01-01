"""Headless check of the cast pose and the slide in games/mage (never opens the Mesen window). Casts (B) standing, then slides (Down + Right + B); records ph_state, wpn_since_shot and the
Player's Animation each frame and takes screenshots into build/mage_art/cs_*.png. Run: .venv/bin/python games/mage_art/check_cast_slide.py"""
import sys, tempfile
from pathlib import Path
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "test_harness")); sys.path.insert(0, str(REPO / "build_tool"))
from harness import load_symbols, run_rom          # noqa: E402
from nesbuild.build import build_project           # noqa: E402
LUA = """
local START, A, B, DOWN, RIGHT = 0x10, 0x80, 0x40, 0x04, 0x01
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function shot(name)
  local png = emu.takeScreenshot(); local h = {}
  for i = 1, #png do h[i] = string.format('%02x', png:byte(i)) end
  info('shot_' .. name, table.concat(h))
end
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local log = {}
local function rec(tag) log[#log + 1] = tag .. ':' .. rd8('ph_state') .. '/' .. rd8('wpn_since_shot') .. '/' .. rd8('ph_x', 1) end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  pad_now = START; wait(3); pad_now = 0
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  local g = 0
  while g < 20 do tick(); if rd8('ph_state') == 0 then g = g + 1 else g = 0 end end
  shot('stand')
  pad_now = B; tick(); pad_now = 0
  for i = 1, 12 do rec('c'); if i == 3 then shot('cast') end; if i == 12 then shot('after_cast') end; tick() end
  wait(30)
  pad_now = DOWN | RIGHT; wait(2); pad_now = DOWN | RIGHT | B
  for i = 1, 24 do rec('s'); if i == 6 then shot('slide') end; tick(); if i == 2 then pad_now = 0 end end
  info('log', table.concat(log, ' '))
  finish()
end
local co = coroutine.create(run)
on_frame(function(f)
  if f > 4000 then finish(); return true end
  local ok, err = coroutine.resume(co)
  if not ok then info('err', tostring(err)); finish(); return true end
  if coroutine.status(co) == 'dead' then return true end
end)
"""
with tempfile.TemporaryDirectory() as tmp:
    assert build_project(REPO / "games" / "mage", Path(tmp) / "build", game=True) == 0
    b = Path(tmp) / "build" / "mage-game"
    r = run_rom(b / "mage-game.nes", load_symbols(b / "mage-game.lbl"), LUA, save_ram=bytes(8192), timeout_s=200, allow_lag=True)
out = REPO / "build" / "mage_art"; out.mkdir(parents=True, exist_ok=True)
for k, v in r.info.items():
    if k.startswith("shot_"): (out / f"cs_{k[5:]}.png").write_bytes(bytes.fromhex(v))
    else: print(k, str(v)[:2000])
print(r.exit_code, r.failed)
