"""Builds games/mage/graphics/hero.png: the 16 x 32 mage of games/mage_art/mage.png in 11 frames. Frame 0 is the original drawing; every
other frame is a PLACEHOLDER made by moving pixels of it (nothing is redrawn), to be replaced by real art later. Run:
    .venv/bin/python games/mage_art/make_hero_sheet.py
Frames: 0 idle, 1 walk A, 2 walk B, 3 fallen (death), 4 climb (back), 5 jump, 6 fall, 7 land, 8 attack (cast), 9 hurt, 10 slide.
Colours of mage.png: white clear, black index 1 (dark blue), mid grey index 2 (light blue), light grey index 3 (skin);
sprite palette 0 is [dark blue, light blue, skin] in games/mage/config/areas.yaml. Also writes games/mage_art/hero_frames.png (labelled, 8x)."""
from pathlib import Path
from PIL import Image, ImageDraw
HERE = Path(__file__).parent
src = Image.open(HERE / "mage.png").convert("RGB"); W, H = src.size
IDX = {(255, 255, 255): 0, (0, 0, 0): 1, (127, 127, 127): 2, (195, 195, 195): 3}
base = [[IDX[src.getpixel((x, y))] for x in range(W)] for y in range(H)]
def copy(g=None): return [r[:] for r in (g or base)]
def move(g, rows, cols, dx, dy=0):
    """Moves the pixels of rows x cols by (dx, dy); vacated cells become clear, moved pixels overwrite."""
    px = {(y, x): g[y][x] for y in rows for x in cols if g[y][x]}
    for (y, x) in px: g[y][x] = 0
    for (y, x), c in px.items():
        if 0 <= y + dy < H and 0 <= x + dx < W: g[y + dy][x + dx] = c
def bob(g0, head_dy, body_dy):
    """Head (rows 0 to 12) down head_dy, body (13 to 27) down body_dy, legs (28 to 30) stay; covered rows are dropped."""
    g = [[0] * W for _ in range(H)]
    for y in range(28, 31): g[y] = g0[y][:]
    for y in range(13, 28):
        if y + body_dy < 28: g[y + body_dy] = g0[y][:]
    for y in range(13): g[y + head_dy] = g0[y][:]
    return g
LEFT, RIGHT = range(3, 8), range(9, 16)
FEET = (29, 30)
def idle(): return copy()
def walk_a():
    g = bob(base, 2, 1); move(g, FEET, LEFT, -2); move(g, FEET, RIGHT, +1); return g
def walk_b():
    g = bob(base, 1, 0); move(g, FEET, LEFT, +2, -1); move(g, FEET, RIGHT, -1); return g
def fallen():                                   # placeholder: the mage squashed to a quarter of its height, on the floor
    g = [[0] * W for _ in range(H)]
    for i in range(8): g[24 + i] = base[i * 4][:]
    return g
def climb():                                    # placeholder: the face turned to the wall (skin of the face becomes dark hair); the hand stays
    g = copy()
    for y in range(8, 13):
        for x in range(8, 13):
            if g[y][x] == 3: g[y][x] = 1
    return g
def jump():                                     # placeholder: the feet tucked up 2 rows into the robe
    g = copy(); move(g, FEET, range(W), 0, -2); return g
def fall():                                     # placeholder: the legs spread wide and the hand up one row
    g = copy(); move(g, FEET, LEFT, -2); move(g, FEET, RIGHT, +1); move(g, (13, 14, 15), range(13, 16), 0, -1); return g
def land():                                     # placeholder: the walk contact pose (a crouch: head and body lower, legs wide); it shares the walk A tiles, which the 64-tile Shared_Sprite_Bank needs
    return walk_a()
def attack():                                   # placeholder: the casting hand raised 3 rows, the head leaning forward one column
    g = copy(); move(g, (13, 14, 15), range(13, 16), 0, -3); move(g, range(13), range(W), +1); return g
def hurt():                                     # placeholder: the head knocked down 3 rows and forward, the legs apart
    g = bob(base, 3, 1); move(g, range(3, 16), range(W), +1); move(g, FEET, LEFT, -1); move(g, FEET, RIGHT, +1); return g
def slide():                                    # placeholder: the whole mage squashed into the bottom 12 rows (the slide hitbox is 12 pixels tall, bottom edge kept)
    g = [[0] * W for _ in range(H)]
    for i in range(12): g[20 + i] = base[min(30, (i * 31) // 11)][:]
    return g
FRAMES = [("0 idle", idle), ("1 walk A", walk_a), ("2 walk B", walk_b), ("3 fallen", fallen), ("4 climb", climb),
          ("5 jump", jump), ("6 fall", fall), ("7 land", land), ("8 attack", attack), ("9 hurt", hurt), ("10 slide", slide)]
if __name__ == "__main__":
    grids = [f() for _, f in FRAMES]
    sheet = Image.new("P", (W * len(grids), H)); sheet.putpalette([0, 0, 0, 85, 85, 85, 170, 170, 170, 255, 255, 255] + [0] * 756)
    for i, g in enumerate(grids):
        for y in range(H):
            for x in range(W): sheet.putpixel((i * W + x, y), g[y][x])
    out = HERE.parent / "mage" / "graphics" / "hero.png"; sheet.save(out); print("wrote", out, sheet.size)
    rgb = {0: (0, 64, 77), 1: (20, 18, 167), 2: (146, 144, 255), 3: (254, 204, 197)}     # the castle wall and palette 0 as the game shows them
    S, pad = 8, 10
    prev = Image.new("RGB", (pad + len(grids) * (W * S + pad), H * S + 2 * pad + 14), (30, 30, 30)); d = ImageDraw.Draw(prev)
    for i, (name, _) in enumerate(FRAMES):
        t = Image.new("RGB", (W, H))
        for y in range(H):
            for x in range(W): t.putpixel((x, y), rgb[grids[i][y][x]])
        x0 = pad + i * (W * S + pad)
        prev.paste(t.resize((W * S, H * S), Image.NEAREST), (x0, pad)); d.text((x0, H * S + pad + 3), name, fill=(255, 255, 255))
    prev.save(HERE / "hero_frames.png"); print("wrote", HERE / "hero_frames.png")
