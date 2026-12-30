"""Walk frames for the original mage.png (../mage.png). The game plays walk_1, idle, walk_2, idle (6 ticks each).
 walk_1  contact: wide stance (left foot back 2, right foot forward 1), body 1 row lower, head 2 rows lower (the head bob).
 walk_2  step:    left foot lifted and swung forward, right foot under the body, head 1 row lower, body at full height.
Idle (the original) is the passing pose, head and body at full height. The hat, face, robe and hand are never redrawn,
only moved. Writes mage_walk_1.png, mage_walk_2.png, walk_strip.png, walk.gif."""
from pathlib import Path
from PIL import Image
here = Path(__file__).parent
src = Image.open(here.parent / "mage.png").convert("RGB"); W, H = src.size
C = (255, 255, 255)
base = [[src.getpixel((x, y)) for x in range(W)] for y in range(H)]
blank = lambda: [C] * W
def move(g, rows, cols, dx, dy=0):
    """Move the pixels of rows x cols by (dx, dy); vacated cells become clear, moved pixels overwrite."""
    px = {(y, x): g[y][x] for y in rows for x in cols if g[y][x] != C}
    for (y, x) in px: g[y][x] = C
    for (y, x), c in px.items(): g[y + dy][x + dx] = c
def bob(head_dy, body_dy):
    """The head (rows 0 to 12) moves down head_dy, the body (rows 13 to 27) down body_dy; the legs (28 to 30) stay.
    The rows the shifted parts cover are dropped, so the neck and the waist get shorter."""
    g = [blank() for _ in range(H)]
    for y in range(28, 31): g[y] = base[y][:]
    for y in range(13, 28):
        if y + body_dy < 28: g[y + body_dy] = base[y][:]
    for y in range(0, 13): g[y + head_dy] = base[y][:]
    return g
f1 = bob(2, 1)
move(f1, (29, 30), range(3, 8), -2)          # left foot back
move(f1, (29, 30), range(9, 16), +1)         # right foot forward
f2 = bob(1, 0)
move(f2, (29, 30), range(3, 8), +2, -1)      # left foot lifted and swung forward (overwrites the hem)
move(f2, (29, 30), range(9, 16), -1)         # right foot under the body
def img(g):
    im = Image.new("RGB", (W, H))
    for y in range(H):
        for x in range(W): im.putpixel((x, y), g[y][x])
    return im
frames = [src, img(f1), img(f2)]
frames[1].save(here / "mage_walk_1.png"); frames[2].save(here / "mage_walk_2.png")
S, pad = 10, 10
strip = Image.new("RGB", (pad + 3 * (W * S + pad), H * S + 2 * pad), (255, 255, 255))
for i, f in enumerate(frames): strip.paste(f.resize((W * S, H * S), Image.NEAREST), (pad + i * (W * S + pad), pad))
strip.save(here / "walk_strip.png")
pal = [frames[i].resize((W * 8, H * 8), Image.NEAREST) for i in (1, 0, 2, 0)]
pal[0].save(here / "walk.gif", save_all=True, append_images=pal[1:], duration=100, loop=0)
