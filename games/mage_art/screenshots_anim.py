"""Headless screenshots of the mage's animations in games/mage (never opens the Mesen window): build/mage_art/anim_*.png and the strip build/mage_art/anim_strip.png.
Run: .venv/bin/python games/mage_art/screenshots_anim.py"""
import sys, tempfile
from pathlib import Path
from PIL import Image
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
on_frame(function(f)
  t = t + 1
  if f > 3000 then finish(); return true end
  if st == 'title' then
    if t == 200 then pad_now = 0x10 end
    if t == 205 then pad_now = 0; st = 'play'; t = 0 end
  elseif st == 'play' and t > 400 then
    n = n + 1
    if n == 1 then pad_now = 0x01 end            -- walk right
    if n == 31 then pad_now = 0 end              -- stand
    if n == 61 then pad_now = 0x80 end           -- jump
    if n == 80 then pad_now = 0 end
    if n == 140 then pad_now = 0x40 end          -- cast
    if n == 150 then pad_now = 0 end
    if n % 3 == 0 and n <= 180 then shot(string.format('%03d', n)) end
    if n == 180 then finish(); return true end
  end
end)
"""
with tempfile.TemporaryDirectory() as tmp:
    assert build_project(REPO / "games" / "mage", Path(tmp) / "build", game=True) == 0
    b = Path(tmp) / "build" / "mage-game"
    r = run_rom(b / "mage-game.nes", load_symbols(b / "mage-game.lbl"), LUA, save_ram=bytes(8192), timeout_s=200, allow_lag=True)
out = REPO / "build" / "mage_art"; out.mkdir(parents=True, exist_ok=True)
SK = {(20, 18, 167), (146, 144, 255), (254, 204, 197)}
tiles = []
for k in sorted(r.info):
    if not k.startswith("shot_"): continue
    p = out / f"anim_{k[5:]}.png"; p.write_bytes(bytes.fromhex(r.info[k]))
    im = Image.open(p).convert("RGB")
    pts = [(x, y) for y in range(40, 240) for x in range(256) if im.getpixel((x, y)) in SK]
    if pts:
        x0 = min(q[0] for q in pts); y1 = max(q[1] for q in pts)
        tiles.append((k[5:], im.crop((max(0, x0 - 8), y1 - 44, x0 + 24, y1 + 4)).resize((96, 144), Image.NEAREST)))
cols = 15; rows = (len(tiles) + cols - 1) // cols
strip = Image.new("RGB", (cols * 100, rows * 148), (30, 30, 30))
for i, (_, t) in enumerate(tiles): strip.paste(t, ((i % cols) * 100, (i // cols) * 148))
strip.save(out / "anim_strip.png"); print(len(tiles), "shots;", r.exit_code, r.failed)
