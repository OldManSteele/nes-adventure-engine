"""Colors mage.png and builds an isolated copy of games/mage (build/mage_preview/mage) whose hero is that sprite,
then takes headless screenshots (never opens the Mesen window). Run: .venv/bin/python games/mage_art/alts/preview_original.py [sprite.png]"""
import shutil, sys, re
from pathlib import Path
from PIL import Image
REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "test_harness")); sys.path.insert(0, str(REPO / "build_tool"))
from harness import load_symbols, run_rom          # noqa: E402
from nesbuild.build import build_project           # noqa: E402
srcs = [Path(a) for a in sys.argv[1:]] or [REPO / "games/mage_art/mage.png"]   # frame 0 (idle), then frames 1 and 2 (walk); missing frames repeat frame 0
srcs = (srcs + [srcs[0]] * 5)[:3] if len(srcs) < 3 else srcs[:3]
WALK = len(sys.argv) > 2
OUT = REPO / "build" / "mage_preview"; GAME = OUT / "mage"
shutil.rmtree(GAME, ignore_errors=True); OUT.mkdir(parents=True, exist_ok=True)
shutil.copytree(REPO / "games/mage", GAME)
IDX = {(255,255,255): 0, (0,0,0): 1, (127,127,127): 2, (195,195,195): 3}   # clear, dark blue, light blue, skin
ims = [Image.open(s).convert("RGB") for s in srcs]; W, H = ims[0].size
sheet = Image.new("P", (W * 5, H)); sheet.putpalette([0,0,0, 85,85,85, 170,170,170, 255,255,255] + [0] * 756)
for f in range(5):
    im = ims[f if f < 3 else 0]
    for y in range(H):
        for x in range(W): sheet.putpixel((f * W + x, y), IDX[im.getpixel((x, y))])
sheet.save(GAME / "graphics/hero.png")
cfg = GAME / "config/sprites.yaml"; t = cfg.read_text()
t = t.replace("frame_height: 3\n    frames: 5", "frame_height: 4\n    frames: 5", 1)
t = t.replace("origin_x: 0\n    origin_y: 0\n    palette: 0", "origin_x: 0\n    origin_y: 8\n    palette: 0", 1)   # draws the 32-pixel frame 8 pixels higher: the feet stay on the old 24-pixel baseline, the hitbox and Entry_Positions are unchanged
cfg.write_text(t)
ar = GAME / "config/areas.yaml"; t = ar.read_text()
t = t.replace("[18, 54, 48]", "[2, 34, 54]")            # sprite palette 0: dark blue 0x02, light blue 0x22, skin 0x36
ar.write_text(t)
# screenshots: reuse the walk script of games/mage_art/screenshots.py
code = (REPO / "games/mage_art/screenshots.py").read_text()
LUA = re.search(r'LUA = """(.*?)"""', code, re.S).group(1)
if WALK:   # a shot every 3 frames while walking right (the walk Animation: 6 ticks per step)
    LUA = LUA.replace("if n == 10 then shot('walk_a') end", "if n >= 4 and n <= 28 and n % 3 == 1 then shot('w' .. string.format('%02d', n)) end")
    LUA = LUA.replace("if n == 20 then shot('walk_b'); k = k + 1;", "if n == 29 then k = k + 1;")
import tempfile
with tempfile.TemporaryDirectory() as tmp:
    assert build_project(GAME, Path(tmp) / "build", game=True) == 0
    b = Path(tmp) / "build" / "mage-game"
    r = run_rom(b / "mage-game.nes", load_symbols(b / "mage-game.lbl"), LUA, save_ram=bytes(8192), timeout_s=200, allow_lag=True)
    for k, v in r.info.items():
        if k.startswith("shot_"):
            (OUT / f"{k}.png").write_bytes(bytes.fromhex(v)); print("wrote", k)
    print(r.exit_code, r.failed)
