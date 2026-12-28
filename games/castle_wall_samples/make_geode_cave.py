"""Geode cave sample scene (preview art only). Backdrop 15 (black). Three background palettes (NES colour numbers):
 rock [8, 0, 16] (brown-gray rind), agate [23, 39, 56] (orange banding), amethyst [3, 35, 51] (violet crystals; its darkest colour, index 1, also draws the distant crystals).
Layers, outside in: rock, agate rings, druzy crystal edge, deep background with distant crystal clusters, big foreground crystals.
Writes drawing_8_geode_cave.png (16x9 Metatiles, 4x) and prints the unique 8x8 Tile count."""
import random
from math import hypot, sin, cos, radians
from PIL import Image, ImageDraw, ImageFont

RGBN = {0x0F:(0,0,0),0x08:(80,48,0),0x00:(124,124,124),0x10:(188,188,188),0x17:(228,92,16),0x27:(252,160,68),0x38:(248,216,120),
        0x03:(68,40,188),0x23:(152,120,248),0x33:(216,184,248)}
PALS = {"rock": [0x08,0x00,0x10], "agate": [0x17,0x27,0x38], "amethyst": [0x03,0x23,0x33]}
W, H = 16, 9
def blank(): return [[0]*16 for _ in range(16)]
def put(g, x, y, v):
    if 0 <= x < 16 and 0 <= y < 16: g[y][x] = v

# --- rock rind: periodic blobs, two variants
def rock(seed):
    r = random.Random(seed); g = [[2]*16 for _ in range(16)]
    def blob(cx, cy, rx, ry, v):
        for y in range(16):
            for x in range(16):
                dx = min(abs(x-cx), 16-abs(x-cx)); dy = min(abs(y-cy), 16-abs(y-cy))
                if (dx/rx)**2 + (dy/ry)**2 <= 1: g[y][x] = v
    for _ in range(5): blob(r.uniform(0,16), r.uniform(0,16), r.uniform(2,4.5), r.uniform(1.5,3), 1)
    for _ in range(4): blob(r.uniform(0,16), r.uniform(0,16), r.uniform(1,2), r.uniform(1,1.6), 3)
    return g
# --- agate rings by distance d from the cavity side (0) to the rock (15)
def band(d):
    d = int(d)
    if d <= 1: return 3
    if d <= 3: return 2
    if d == 4: return 1
    if d <= 6: return 3
    if d <= 8: return 2
    if d == 9: return 1
    if d <= 11: return 2
    if d <= 13: return 3
    return 1
def agate(kind):
    g = blank()
    for y in range(16):
        for x in range(16):
            d = {"l": 15-x, "r": x, "t": 15-y, "b": y,
                 "tl": hypot(15-x, 15-y), "tr": hypot(x, 15-y), "bl": hypot(15-x, y), "br": hypot(x, y)}[kind]
            g[y][x] = band(d)
    return g
# --- deep background: distant crystal clusters, only indices 0 (black), 1 (dark violet), 2 (sparkle)
def spike(g, cx, length, width, up=True, top=0):
    for k in range(length):
        half = width * (1 - k / length) / 2
        y = top + k if up else 15 - k
        lo, hi = round(cx - half), round(cx + half)
        for x in range(lo, hi + 1):
            put(g, x, y, 3 if x <= lo + (hi - lo) // 3 else (1 if x >= hi - (hi - lo) // 3 and hi > lo else 2))
def cluster(g, cx, cy, lengths):
    for i, L in enumerate(lengths):
        ang = radians(-90 + i * (360 / len(lengths)) + 12)
        for k in range(L):
            half = 1.3 * (1 - k / L)
            px, py = cx + cos(ang) * k, cy + sin(ang) * k
            for dx in range(-1, 2):
                for dy in range(-1, 2):
                    if hypot(dx, dy) <= half + .4: put(g, round(px + dx), round(py + dy), 1)
    put(g, round(cx), round(cy), 2)
def deep(v):
    g = blank()
    if v == 1: cluster(g, 8, 9, [7, 4, 6, 3, 7, 4, 5])
    if v == 2: cluster(g, 4, 5, [4, 3, 5, 3, 4, 3])
    if v == 3: cluster(g, 12, 11, [5, 3, 6, 4, 5, 3])
    if v == 4:
        for cx, L in ((2, 4), (6, 6), (10, 3), (14, 5)): spike_dark(g, cx, L, up=False)
    if v == 5:
        for cx, L in ((3, 5), (8, 3), (12, 6)): spike_dark(g, cx, L, up=True)
    for x, y in {0: ((3,4),(12,9),(7,13)), 1: ((2,2),(14,13)), 2: ((11,3),(10,13)), 3: ((3,12),(7,2)), 4: ((5,3),(13,6)), 5: ((4,13),(11,8))}[v]: g[y][x] = 2
    return g
def spike_dark(g, cx, length, up):
    for k in range(length):
        half = 2.4 * (1 - k / length)
        y = k if up else 15 - k
        for x in range(round(cx - half), round(cx + half) + 1): put(g, x, y, 1)

# --- druzy edge: small crystals along the agate rim, on a plain deep background
def druzy(kind):
    g = deep(0)
    base = blank()
    for cx, L, w in ((3, 7, 5), (7, 4, 4), (11, 9, 6), (14, 5, 4)): spike(base, cx, L, w, up=False)
    for y in range(16):
        for x in range(16):
            sx, sy = {"b": (x, y), "t": (x, 15-y), "r": (y, x), "l": (y, 15-x)}[kind]   # r: transposed b; l: its mirror; t: flipped b
            v = base[sy][sx] if kind in ("b", "t", "r", "l") else 0
            if v: g[y][x] = v
    return g
# --- big foreground crystals (polygons), drawn on a P image where 255 means "nothing"
def crystal(d, bx, by, ang, L, w):
    a = radians(ang); dr = (sin(a), -cos(a)); pp = (cos(a), sin(a))
    P = lambda t, s: (bx + dr[0]*t + pp[0]*s, by + dr[1]*t + pp[1]*s)
    d.polygon([P(0,-w), P(.78*L,-w), P(L,0), P(.78*L,w), P(0,w)], fill=2)
    d.polygon([P(0,-w), P(.78*L,-w), P(L,0), P(.78*L,0), P(0,0)], fill=3)
    d.polygon([P(0,w), P(.78*L,w), P(L,0), P(.78*L,.4*w), P(0,.4*w)], fill=1)
    d.line([P(0,-w), P(.78*L,-w)], fill=3)
def big_cluster(flip):
    im = Image.new("P", (32, 32), 255); d = ImageDraw.Draw(im)
    for bx, ang, L, w in ((3,-34,10,3), (26,26,15,4), (8,-14,19,5), (21,12,23,5), (14,-3,30,6)):
        crystal(d, bx, 31, ang, L, w)
    return im.transpose(Image.FLIP_TOP_BOTTOM) if flip else im

# --- assemble
rnd = random.Random(5)
cell = [[None]*W for _ in range(H)]          # (grid, palette)
def setc(x, y, g, p): cell[y][x] = (g, p)
for x in range(W): setc(x, 0, rock(x % 2), "rock"); setc(x, 8, rock(2 + x % 2), "rock")
for y in range(1, 8):
    for x in (0, 1, 14, 15): setc(x, y, rock((x + y) % 4), "rock")
setc(2, 1, agate("tl"), "agate"); setc(13, 1, agate("tr"), "agate"); setc(2, 7, agate("bl"), "agate"); setc(13, 7, agate("br"), "agate")
for x in range(3, 13): setc(x, 1, agate("t"), "agate"); setc(x, 7, agate("b"), "agate")
for y in range(2, 7): setc(2, y, agate("l"), "agate"); setc(13, y, agate("r"), "agate")
for y in range(2, 7):
    for x in range(3, 13): setc(x, y, deep(rnd.choice((0, 0, 1, 2, 3, 4, 5)) if 0 < y < 7 else 0), "amethyst")
for y in range(2, 7): setc(3, y, druzy("l"), "amethyst"); setc(12, y, druzy("r"), "amethyst")
for x in (4, 5, 8, 11): setc(x, 2, druzy("t"), "amethyst")
for x in (4, 9, 10, 11): setc(x, 6, druzy("b"), "amethyst")
canvas = [[0]*(W*16) for _ in range(H*16)]
pal = [[None]*W for _ in range(H)]
for y in range(H):
    for x in range(W):
        g, p = cell[y][x]; pal[y][x] = p
        for py in range(16):
            for px in range(16): canvas[y*16+py][x*16+px] = g[py][px]
def paste(im, mx, my):
    for y in range(32):
        for x in range(32):
            v = im.getpixel((x, y))
            if v != 255: canvas[my*16+y][mx*16+x] = v
    for j in range(2):
        for i in range(2): pal[my+j][mx+i] = "amethyst"
paste(big_cluster(False), 6, 5)          # grows up from the floor
paste(big_cluster(True), 9, 2)           # hangs from the ceiling
# a few agate-lit glints on the rock
for x, y in ((20, 30), (230, 90), (40, 100), (215, 118)): canvas[y][x] = 3

tiles = {tuple([0]*64)}
img = Image.new("RGB", (W*16, H*16))
for my in range(H):
    for mx in range(W):
        c = [RGBN[0x0F]] + [RGBN[n] for n in PALS[pal[my][mx]]]
        for py in range(16):
            for px in range(16): img.putpixel((mx*16+px, my*16+py), c[canvas[my*16+py][mx*16+px]])
        for ty in (0, 8):
            for tx in (0, 8):
                tiles.add(tuple(canvas[my*16+ty+j][mx*16+tx+i] for j in range(8) for i in range(8)))
img = img.resize((W*64, H*64), Image.NEAREST)
out = Image.new("RGB", (img.width, img.height + 30), (20, 20, 20)); out.paste(img, (0, 0))
ImageDraw.Draw(out).text((20, img.height + 6), "geode cave: rock rind, agate bands, druzy edge, distant crystals in the deep background, amethyst in front", fill=(230,230,230), font=ImageFont.load_default(size=14))
out.save("drawing_8_geode_cave.png")
print("unique 8x8 tiles incl. blank:", len(tiles))
