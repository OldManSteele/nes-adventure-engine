"""Ice cave sample scene (preview art only). Palettes (NES colour numbers, backdrop 15 black):
 light ice [34, 49, 48] (ceiling, floor, snow, formations); dark ice [2, 18, 33] (the near cave wall); crystal [28, 44, 48] (crystals, frozen pool).
Writes drawing_7_ice_cave.png (16x8 Metatiles, 4x) and prints how many unique 8x8 Tiles it needs."""
import random
from math import hypot
from PIL import Image, ImageDraw, ImageFont

RGBN = {0x0F:(0,0,0),0x02:(0,0,188),0x12:(0,88,248),0x21:(60,188,252),0x22:(104,136,252),0x31:(164,228,252),0x30:(252,252,252),
        0x1C:(0,136,136),0x2C:(0,232,216)}
PALS = {"ice": [0x22,0x31,0x30], "wall": [0x02,0x12,0x21], "crystal": [0x1C,0x2C,0x30]}
def blank(): return [[0]*16 for _ in range(16)]
def put(g, x, y, v):
    if 0 <= x < 16 and 0 <= y < 16: g[y][x] = v

def spike(g, cx, length, width, up=True, top=0):
    """An icicle (hangs from y=top) or a stalagmite (rises from y=15). Left edge light 3, middle 2, right shade 1."""
    for k in range(length):
        half = width * (1 - k / length) / 2
        y = top + k if up else 15 - k
        lo, hi = round(cx - half), round(cx + half)
        for x in range(lo, hi + 1):
            put(g, x, y, 3 if x <= lo + (hi - lo) // 3 else (1 if x >= hi - (hi - lo) // 3 and hi > lo else 2))

# near wall: periodic Voronoi facets, so neighbouring Metatiles join
rnd = random.Random(11)
SEEDS = [(rnd.uniform(0, 16), rnd.uniform(0, 16), rnd.choice((2, 2, 3, 2))) for _ in range(4)]
def wall():
    g = blank()
    for y in range(16):
        for x in range(16):
            ds = sorted((min(abs(x-sx), 16-abs(x-sx))**2 + min(abs(y-sy), 16-abs(y-sy))**2, t) for sx, sy, t in SEEDS)
            d1, d2 = ds[0][0] ** .5, ds[1][0] ** .5
            g[y][x] = 1 if d2 - d1 < 1.5 else ds[0][1]
    for x, y in ((3, 4), (4, 4), (11, 11), (12, 11), (8, 14)): g[y][x] = 3
    return g
JAG = [0, 1, 2, 1, 0, -1, -2, -1]
def wall_edge(right):
    g = wall()
    for y in range(16):
        bx = 11 + JAG[y % 8] if right else 4 - JAG[y % 8]
        for x in range(16):
            if (x > bx) if right else (x < bx): g[y][x] = 0
            elif x == bx: g[y][x] = 3
    return g
def ceiling():
    g = [[2]*16 for _ in range(16)]
    for x in range(16):
        low = 13 + [0,1,2,1,0,2,1,0,1,2,0,1,2,1,0,1][x]
        for y in range(16):
            if y >= low: g[y][x] = 0
            elif y == low - 1: g[y][x] = 1
            elif y == low - 2: g[y][x] = 3
    for x, y in ((3, 3), (4, 3), (10, 6), (11, 6), (7, 1)): g[y][x] = 3
    for x in range(5, 10): g[4][x] = 1
    return g
def floor(streak_x=2):
    g = [[2]*16 for _ in range(16)]
    for x in range(16):
        top = 1 + [0,0,1,1,0,0,1,0,0,1,1,0,0,1,0,0][x]
        for y in range(16):
            if y < top: g[y][x] = 0
            elif y == top: g[y][x] = 3
            elif y >= 14: g[y][x] = 1
    for i in range(5): put(g, streak_x + i, 6 + i // 2, 3); put(g, 9 + i, 9 + i // 2, 3)
    for x in range(1, 7): put(g, x, 11, 1)
    return g
def stal_a():
    g = blank(); spike(g, 3, 7, 5); spike(g, 8, 12, 7); spike(g, 13, 5, 4); return g
def stal_long_top():
    g = blank(); spike(g, 8, 16, 12); return g
def stal_long_tip():
    g = blank()
    for k in range(10):
        half = 3 * (1 - k / 10)
        lo, hi = round(8 - half), round(8 + half)
        for x in range(lo, hi + 1): put(g, x, k, 3 if x <= lo + (hi - lo) // 3 else (1 if x >= hi - (hi - lo) // 3 and hi > lo else 2))
    for k in range(10):   # the top of the tip is as wide as the bottom of stal_long_top: widen it at k=0
        pass
    return g
def stal_small():
    g = blank(); spike(g, 5, 6, 4); spike(g, 11, 9, 5); return g
def stalagmite():
    g = blank(); spike(g, 4, 6, 5, up=False); spike(g, 10, 13, 8, up=False); return g
def pillar(part):
    g = blank()
    for y in range(16):
        if part == "top": half = 8 - (y / 15) * 3.5      # flares out into the ceiling
        elif part == "base": half = 4.5 + ((y) / 15) * 3.5
        else: half = 4.5
        lo, hi = round(8 - half), round(8 + half) - 1
        for x in range(lo, hi + 1):
            g[y][x] = 3 if x <= lo + 1 else (1 if x >= hi - 1 else 2)
    for y in range(3, 16, 5):
        if part == "shaft":
            for x in range(6, 10): g[y][x] = 1
    return g
def snow():
    g = blank()
    for x in range(16):
        h = round(7 * max(0, 1 - ((x - 7.5) / 8.3) ** 2) ** .6)
        for k in range(h): g[15 - k][x] = 3 if k > 1 else 2
    for x, y in ((6, 10), (9, 11)): g[y][x] = 2
    g[15] = [1 if v else 0 for v in g[15]]
    return g
def crystals():
    g = blank()
    def crystal(x0, x1, ytop):
        mid = (x0 + x1) // 2
        for y in range(ytop, 16):
            tip = y - ytop
            lo = x0 + max(0, (3 - tip)) if tip < 3 else x0
            hi = x1 - max(0, (3 - tip)) if tip < 3 else x1
            for x in range(lo, hi + 1): g[y][x] = 3 if x <= lo + 1 and tip >= 1 else (1 if x >= hi - 1 and tip >= 1 else 2)
        g[ytop + 5][mid] = 3
    crystal(2, 5, 7); crystal(6, 10, 0); crystal(11, 14, 9)
    return g
def pool():
    g = [[2]*16 for _ in range(16)]
    for x in range(16): g[0][x] = 3; g[1][x] = 2; g[15][x] = 1; g[14][x] = 1
    for y, xs in ((4, (1, 2, 3, 4)), (7, (8, 9, 10, 11, 12)), (10, (2, 3, 4)), (12, (9, 10, 11, 12, 13))):
        for x in xs: g[y][x] = 1
    for x, y in ((6, 3), (13, 5), (5, 8), (11, 11)): g[y][x] = 3
    return g

SCENE = [[None]*16 for _ in range(8)]
def at(x, y, g, pal): SCENE[y][x] = (g, pal)
for x in range(16): at(x, 0, ceiling(), "ice")
for y in range(1, 7):
    for x in (0, 1, 14, 15): at(x, y, wall(), "wall")
    at(2, y, wall_edge(True), "wall"); at(13, y, wall_edge(False), "wall")
for x in range(16):
    at(x, 7, floor(2 if x % 2 else 5), "ice")
at(6, 7, pool(), "crystal"); at(7, 7, pool(), "crystal")
at(4, 1, stal_a(), "ice"); at(7, 1, stal_long_top(), "ice"); at(7, 2, stal_long_tip(), "ice")
at(11, 1, stal_small(), "ice"); at(3, 1, stal_small(), "ice")
at(9, 1, pillar("top"), "ice")
for y in range(2, 6): at(9, y, pillar("shaft"), "ice")
at(9, 6, pillar("base"), "ice")
at(5, 6, crystals(), "crystal"); at(11, 6, stalagmite(), "ice"); at(3, 6, snow(), "ice"); at(12, 6, snow(), "ice")

tiles = set(); img = Image.new("RGB", (256, 128))
for y in range(8):
    for x in range(16):
        cell = SCENE[y][x]
        g, pal = cell if cell else (blank(), "ice")
        c = [RGBN[0x0F]] + [RGBN[n] for n in PALS[pal]]
        for py in range(16):
            for px in range(16): img.putpixel((x*16+px, y*16+py), c[g[py][px]])
        for ty in (0, 8):
            for tx in (0, 8):
                tiles.add(tuple(g[ty+j][tx+i] for j in range(8) for i in range(8)))
img = img.resize((1024, 512), Image.NEAREST)
out = Image.new("RGB", (1024, 542), (20, 20, 20)); out.paste(img, (0, 0))
ImageDraw.Draw(out).text((20, 516), "ice cave: light ice (ceiling, floor, formations), dark ice (near wall), crystal (crystals, frozen pool)", fill=(230,230,230), font=ImageFont.load_default(size=14))
out.save("drawing_7_ice_cave.png")
print("unique 8x8 tiles incl. blank:", len(tiles | {tuple([0]*64)}))
