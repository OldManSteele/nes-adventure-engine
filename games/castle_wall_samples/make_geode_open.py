"""Geode chamber, no rock rind (preview art only). Backdrop 15 (black). Two background palettes (NES colour numbers):
 agate [23, 39, 56] for the ceiling and floor (orange strata, scalloped edges);
 amethyst [3, 35, 51] for everything else: index 1 = the deep violet back wall, 2 = distant crystals, 3 = bright edge crystals and glints, 0 = seams and shadows.
Depth by brightness: back wall (1) < distant crystals (2) < crystals at the edges (3).
Writes drawing_9_geode_open.png (16x9 Metatiles, 4x) and prints the unique 8x8 Tile count."""
import random
from math import hypot, sin, pi, radians, cos, sqrt
from PIL import Image, ImageDraw, ImageFont

RGBN = {0x0F:(0,0,0),0x17:(228,92,16),0x27:(252,160,68),0x38:(248,216,120),0x03:(68,40,188),0x23:(152,120,248),0x33:(216,184,248)}
PALS = {"agate": [0x17,0x27,0x38], "amethyst": [0x03,0x23,0x33]}
W, H = 16, 9
def blank(): return [[0]*16 for _ in range(16)]
def put(g, x, y, v):
    if 0 <= x < 16 and 0 <= y < 16: g[y][x] = v

# ---- agate ceiling and floor
PAT = [3,3,2,2,1,2,2,3,3,2,2,1,3,2,2,1]
def strata(phase):
    return [[PAT[(y + round(1.6 * sin(2*pi*x/16 + phase))) % 16] for x in range(16)] for y in range(16)]
def edge_depth(x):                                   # scalloped bumps, 8 px period, 3-4 px tall
    dx = min(abs((x % 8) - 4), 4)
    return 5 - round(3.6 * sqrt(max(0, 1 - (dx / 4.4) ** 2)))     # y where the bump surface starts (small = taller bump)
def floor_top():
    g = strata(0.5)
    for x in range(16):
        t = edge_depth(x) + 1
        for y in range(16):
            if y < t: g[y][x] = 0
            elif y == t: g[y][x] = 3
    return g
def ceiling_bottom():
    g = strata(2.0)
    for x in range(16):
        b = 15 - (edge_depth(x) + 1)
        for y in range(16):
            if y > b: g[y][x] = 0
            elif y == b: g[y][x] = 3
    return g

# ---- violet back wall: periodic facets with dark seams
rnd = random.Random(21)
SEEDS = [(rnd.uniform(0, 16), rnd.uniform(0, 16), rnd.choice((1, 1, 1, 1))) for _ in range(3)]
def wall(seedset=SEEDS, glints=()):
    g = blank()
    for y in range(16):
        for x in range(16):
            ds = sorted((min(abs(x-sx), 16-abs(x-sx))**2 + min(abs(y-sy), 16-abs(y-sy))**2, t) for sx, sy, t in seedset)
            g[y][x] = 0 if ds[1][0] ** .5 - ds[0][0] ** .5 < 0.9 else ds[0][1]
    for x, y in glints: g[y][x] = 2
    return g
WALL_SEEDS2 = [(rnd.uniform(0, 16), rnd.uniform(0, 16), rnd.choice((1, 1, 1, 1))) for _ in range(3)]
WALLS = [wall(SEEDS, ((3, 4), (12, 11))), wall(WALL_SEEDS2, ((9, 3), (5, 12)))]

# ---- distant crystals (idx 2 face, 3 small left facet, 0 shadow on the right) drawn on top of a wall tile
def prism(d, bx, by, ang, L, w):
    a = radians(ang); dr = (sin(a), -cos(a)); pp = (cos(a), sin(a))
    P = lambda t, s: (bx + dr[0]*t + pp[0]*s, by + dr[1]*t + pp[1]*s)
    d.polygon([P(0,-w), P(.7*L,-w), P(L,0), P(.7*L,w), P(0,w)], fill=2)
    d.polygon([P(0,-w), P(.7*L,-w), P(L,0), P(.5*L,0), P(0,-.2*w)], fill=3)
    d.polygon([P(0,w), P(.7*L,w), P(L,0), P(.7*L,.5*w), P(0,.5*w)], fill=0)
def distant(base, specs, flip=False):
    im = Image.new("P", (16, 16), 255); d = ImageDraw.Draw(im)
    for bx, by, ang, L, w in specs: prism(d, bx, by, ang, L, w)
    if flip: im = im.transpose(Image.FLIP_TOP_BOTTOM)
    g = [row[:] for row in base]
    for y in range(16):
        for x in range(16):
            v = im.getpixel((x, y))
            if v != 255: g[y][x] = v
    return g
FAR = {
    1: [(5, 14, -35, 8, 1.8), (5, 14, -5, 10, 2.2), (5, 14, 28, 7, 1.7), (11, 15, 8, 5, 1.4)],
    2: [(11, 13, -25, 7, 1.8), (11, 13, 12, 9, 2.1), (11, 13, 40, 6, 1.6)],
    3: [(3, 9, 70, 9, 1.8), (3, 9, 45, 11, 2.0), (3, 9, 95, 7, 1.5)],
    4: [(8, 15, -60, 6, 1.5), (8, 15, 0, 11, 2.4), (8, 15, 55, 6, 1.5)],
}
# ---- bright crystals at the edges (idx 3 / 2 / 1), outlined in 0 so the violet one does not vanish on the wall
def spike(mask, cx, length, width, up):
    for k in range(length):
        half = width * (1 - k / length) / 2
        y = k if up else 15 - k
        lo, hi = round(cx - half), round(cx + half)
        for x in range(lo, hi + 1):
            put(mask, x, y, 3 if x <= lo + (hi - lo) // 3 else (1 if x >= hi - (hi - lo) // 3 and hi > lo else 2))
def edge_crystals(base, specs, up):
    m = blank()
    for cx, L, w in specs: spike(m, cx, L, w, up)
    g = [row[:] for row in base]
    for y in range(16):
        for x in range(16):
            if m[y][x] == 0 and any(0 <= x+dx < 16 and 0 <= y+dy < 16 and m[y+dy][x+dx] for dx, dy in ((1,0),(-1,0),(0,1),(0,-1))):
                g[y][x] = 0
    for y in range(16):
        for x in range(16):
            if m[y][x]: g[y][x] = m[y][x]
    return g
EDGE = {"a": [(3, 12, 5), (8, 7, 4), (13, 10, 5)], "b": [(4, 8, 4), (9, 14, 6), (14, 6, 3)], "c": [(5, 10, 5), (11, 5, 4)]}

# ---- assemble
cell = [[None]*W for _ in range(H)]
for x in range(W):
    cell[0][x] = (strata(0.0 if x % 2 else 1.0), "agate"); cell[1][x] = (ceiling_bottom(), "agate")
    cell[7][x] = (floor_top(), "agate"); cell[8][x] = (strata(0.0 if x % 2 else 1.0), "agate")
r2 = random.Random(9)
for y in range(2, 7):
    for x in range(W):
        base = WALLS[(x + y) % 2]
        v = r2.choice((0, 0, 0, 0, 0, 1, 2, 3, 4)) if r2 else 0
        g = distant(base, FAR[v], flip=(y == 2 and r2.random() < .5)) if v else base
        cell[y][x] = (g, "amethyst")
for x, k in ((2, "a"), (7, "b"), (12, "c")):
    cell[2][x] = (edge_crystals(WALLS[x % 2], EDGE[k], up=True), "amethyst")
for x, k in ((4, "b"), (9, "a"), (14, "c")):
    cell[6][x] = (edge_crystals(WALLS[(x + 6) % 2], EDGE[k], up=False), "amethyst")

tiles = {tuple([0]*64)}
img = Image.new("RGB", (W*16, H*16))
for my in range(H):
    for mx in range(W):
        g, p = cell[my][mx]; c = [RGBN[0x0F]] + [RGBN[n] for n in PALS[p]]
        for py in range(16):
            for px in range(16): img.putpixel((mx*16+px, my*16+py), c[g[py][px]])
        for ty in (0, 8):
            for tx in (0, 8): tiles.add(tuple(g[ty+j][tx+i] for j in range(8) for i in range(8)))
img = img.resize((W*64, H*64), Image.NEAREST)
out = Image.new("RGB", (img.width, img.height + 30), (20, 20, 20)); out.paste(img, (0, 0))
ImageDraw.Draw(out).text((20, img.height + 6), "geode chamber, no rind: orange agate ceiling and floor, violet amethyst back wall with distant crystals", fill=(230,230,230), font=ImageFont.load_default(size=14))
out.save("drawing_9_geode_open.png")
print("unique 8x8 tiles incl. blank:", len(tiles))
