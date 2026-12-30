"""Walk example with an upper-body twist (the original sprite is never redrawn, only moved):
 twist_1  contact: head leans forward 1 column, chest rows 13 to 15 turn forward 1 column (the hand stays), body 1 row and head 2 rows lower, wide stance.
 twist_2  step:    chest and arm rows 13 to 17 pulled back 1 column, head 1 row lower, left foot lifted and swung forward.
Writes mage_twist_1.png, mage_twist_2.png, twist_strip.png and twist.gif (the game order: 1, idle, 2, idle)."""
from pathlib import Path
from PIL import Image
here = Path(__file__).parent
src = Image.open(here.parent / "mage.png").convert("RGB"); W, H = src.size
C = (255, 255, 255)
base = [[src.getpixel((x, y)) for x in range(W)] for y in range(H)]
def move(g, rows, cols, dx, dy=0):
    px = {(y, x): g[y][x] for y in rows for x in cols if g[y][x] != C}
    for (y, x) in px: g[y][x] = C
    for (y, x), c in px.items(): g[y + dy][x + dx] = c
def bob(g0, head_dy, body_dy):
    g = [[C] * W for _ in range(H)]
    for y in range(28, 31): g[y] = g0[y][:]
    for y in range(13, 28):
        if y + body_dy < 28: g[y + body_dy] = g0[y][:]
    for y in range(0, 13): g[y + head_dy] = g0[y][:]
    return g
a = [r[:] for r in base]
move(a, range(0, 13), range(W), +1)            # head leans forward
move(a, range(13, 16), range(0, 13), +1)       # chest turns forward, the hand (columns 13 to 15) stays
f1 = bob(a, 2, 1)
move(f1, (29, 30), range(3, 8), -2); move(f1, (29, 30), range(9, 16), +1)
b = [r[:] for r in base]
move(b, range(13, 18), range(W), -1)           # chest and arm pulled back
f2 = bob(b, 1, 0)
move(f2, (29, 30), range(3, 8), +2, -1); move(f2, (29, 30), range(9, 16), -1)
def img(g):
    im = Image.new("RGB", (W, H))
    for y in range(H):
        for x in range(W): im.putpixel((x, y), g[y][x])
    return im
frames = [src, img(f1), img(f2)]
frames[1].save(here / "mage_twist_1.png"); frames[2].save(here / "mage_twist_2.png")
S, pad = 10, 10
strip = Image.new("RGB", (pad + 4 * (W * S + pad), H * S + 2 * pad), (255, 255, 255))
for i, f in enumerate([frames[1], src, frames[2], src]): strip.paste(f.resize((W * S, H * S), Image.NEAREST), (pad + i * (W * S + pad), pad))
strip.save(here / "twist_strip.png")
pal = [frames[i].resize((W * 8, H * 8), Image.NEAREST) for i in (1, 0, 2, 0)]
pal[0].save(here / "twist.gif", save_all=True, append_images=pal[1:], duration=100, loop=0)
