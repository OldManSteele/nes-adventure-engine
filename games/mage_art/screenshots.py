"""Headless screenshots of games/mage (never opens the Mesen window): build/mage_art/shot_*.png. Run: .venv/bin/python games/mage_art/screenshots.py"""
import sys, tempfile
from pathlib import Path
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "test_harness")); sys.path.insert(0, str(REPO / "build_tool"))
from harness import load_symbols, run_rom          # noqa: E402
from nesbuild.build import build_project           # noqa: E402
LUA = """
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
local st, t, n = 'title', 0, 0
local xs = {0, 330, 560}
local k = 0
on_frame(function(f)
  t = t + 1
  if f > 3000 then finish(); return true end
  if st == 'title' then
    if t == 200 then pad_now = 0x10 end
    if t == 205 then pad_now = 0; st = 'play'; t = 0 end
  elseif st == 'play' then
    if t > 400 then
      n = n + 1
      if n == 1 then pad_now = 0x01 end
      if n == 10 then shot('walk_a') end
      if n == 20 then shot('walk_b'); k = k + 1; local x = xs[2]; wr8(sym('ph_x') + 1, x & 255); wr8(sym('ph_x') + 2, x >> 8) end
      if n == 80 then shot('mid'); local x = xs[3]; wr8(sym('ph_x') + 1, x & 255); wr8(sym('ph_x') + 2, x >> 8) end
      if n == 140 then shot('goblin'); finish(); return true end
    end
  end
end)
"""
with tempfile.TemporaryDirectory() as tmp:
    assert build_project(REPO / "games" / "mage", Path(tmp) / "build", game=True) == 0
    b = Path(tmp) / "build" / "mage-game"
    r = run_rom(b / "mage-game.nes", load_symbols(b / "mage-game.lbl"), LUA, save_ram=bytes(8192), timeout_s=200, allow_lag=True)
    out = REPO / "build" / "mage_art"; out.mkdir(parents=True, exist_ok=True)
    for k, v in r.info.items():
        if k.startswith("shot_"):
            (out / f"{k}.png").write_bytes(bytes.fromhex(v)); print("wrote", k)
    print(r.exit_code, r.failed)
