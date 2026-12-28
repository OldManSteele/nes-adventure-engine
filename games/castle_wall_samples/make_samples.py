"""Generates 10 interior castle wall Metatile samples (16x16 px, 2-bit colors 0-3).
Writes tiles.png (128x128, 8x8 Tiles, deduplicated), metatiles.yaml and preview.png.
Color 0 = black, 1 = dark gray, 2 = mid gray, 3 = light gray/white (same grayscale palette as the other games)."""
from PIL import Image
import random

def blank(c=1): return [[c]*16 for _ in range(16)]

def rect(g, x0, y0, x1, y1, c):
    for y in range(y0, y1):
        for x in range(x0, x1):
            g[y][x] = c

def brick(g, h=4):
    # mortar = 0; brick face 2 with light top edge (3) and dark bottom edge (1); rows offset by half a brick
    rect(g, 0, 0, 16, 16, 0)
    for i, y in enumerate(range(0, 16, h)):
        shift = 0 if i % 2 == 0 else 4
        for bx in range(shift - 8, 16, 8):
            x0, x1 = max(bx, 0), min(bx + 7, 16)   # 7 wide, 1 px mortar after
            if x1 <= x0: continue
            rect(g, x0, y, x1, y + h - 1, 2)
            rect(g, x0, y, x1, y + 1, 3)
            rect(g, x0, y + h - 2, x1, y + h - 1, 1)

def s_brick():
    g = blank(); brick(g); return g

def s_blocks():
    g = blank(0)
    for by in (0, 8):
        for bx in (0, 8):
            rect(g, bx, by, bx + 7, by + 7, 2)
            rect(g, bx, by, bx + 7, by + 1, 3)
            rect(g, bx, by, bx + 1, by + 7, 3)
            rect(g, bx + 6, by + 1, bx + 7, by + 7, 1)
            rect(g, bx + 1, by + 6, bx + 7, by + 7, 1)
    return g

def s_cracked():
    g = s_brick()
    for x, y in [(8,0),(7,1),(7,2),(6,3),(6,4),(5,5),(6,6),(7,7),(7,8),(8,9),(8,10),(9,11),(9,12),(10,13),(10,14),(11,15)]:
        g[y][x] = 0
    for x, y in [(7,6),(8,6)]: g[y][x] = 0
    return g

def s_mossy():
    # Palette 1 (moss): index 1 = green, used ONLY for moss. The brick's dark bottom edge is drawn with index 0.
    g = s_brick(); r = random.Random(7)
    for y in range(16):
        for x in range(16):
            if g[y][x] == 1: g[y][x] = 0
    for y in range(16):
        for x in range(16):
            if y > 5 and g[y][x] in (2, 3) and r.random() < (y - 4) / 12:
                g[y][x] = 1
    return g

def s_slit():
    g = s_brick()
    rect(g, 6, 2, 10, 14, 1); rect(g, 7, 3, 9, 13, 0)
    rect(g, 5, 2, 6, 14, 3); rect(g, 10, 2, 11, 14, 1)
    return g

def s_arch_window():
    g = s_blocks()
    rect(g, 3, 5, 13, 16, 3)
    rect(g, 4, 6, 12, 16, 0)
    for x, y in [(4,5),(5,4),(6,3),(7,3),(8,3),(9,3),(10,4),(11,5),(12,5)]:
        g[y][x] = 3
    rect(g, 6, 4, 10, 6, 0); rect(g, 5, 5, 11, 6, 0)
    rect(g, 4, 6, 12, 7, 0)
    rect(g, 7, 6, 9, 16, 1)   # window bar / moonlit gap
    rect(g, 7, 9, 9, 10, 2)
    return g

def s_pillar():
    g = blank(1)
    rect(g, 0, 0, 16, 16, 0)
    rect(g, 3, 0, 13, 16, 2)
    rect(g, 3, 0, 5, 16, 3); rect(g, 5, 0, 6, 16, 2)
    rect(g, 11, 0, 13, 16, 1)
    for y in (0, 1, 15): rect(g, 2, y, 14, y + 1, 3 if y != 15 else 1)
    rect(g, 2, 7, 14, 8, 1)
    return g

def s_banner():
    # Palette 2: index 1 = red cloth, 2 = gray brick, 3 = gold (rod, crest).
    g = blank(0)
    for i, y in enumerate(range(0, 16, 4)):
        shift = 0 if i % 2 == 0 else 4
        for bx in range(shift - 8, 16, 8):
            x0, x1 = max(bx, 0), min(bx + 7, 16)
            if x1 > x0: rect(g, x0, y, x1, y + 3, 2)
    rect(g, 2, 0, 14, 2, 3)                        # gold rod
    rect(g, 3, 2, 13, 13, 1)                       # red cloth
    for i in range(5):                             # swallowtail
        h = (5 - i + 1) // 2
        rect(g, 3 + i, 13, 4 + i, 13 + h, 1)
        rect(g, 12 - i, 13, 13 - i, 13 + h, 1)
    for d, (x0, x1) in enumerate([(7,9),(6,10),(5,11),(6,10),(7,9)]):
        rect(g, x0, 4 + d, x1, 5 + d, 3)           # gold diamond
    rect(g, 7, 6, 9, 7, 0)
    return g

def s_frieze():
    g = blank(0)
    rect(g, 0, 0, 16, 3, 3); rect(g, 0, 3, 16, 4, 1)           # top trim
    rect(g, 0, 4, 16, 12, 2)
    for x0 in (0, 8):                                            # repeating diamond relief
        for d, (a, b) in enumerate([(3,5),(2,6),(1,7),(2,6),(3,5)]):
            rect(g, x0 + a, 5 + d, x0 + b, 6 + d, 3 if d < 2 else 1)
        rect(g, x0 + 3, 7, x0 + 5, 8, 0)
    rect(g, 0, 12, 16, 13, 1); rect(g, 0, 13, 16, 16, 2)
    rect(g, 0, 13, 16, 14, 3)
    return g

def s_grate():
    g = s_blocks()
    rect(g, 2, 2, 14, 14, 0)
    for x in (3, 6, 9, 12): rect(g, x, 2, x + 2, 14, 2); rect(g, x, 2, x + 1, 14, 3)
    for y in (5, 10): rect(g, 2, y, 14, y + 1, 1)
    rect(g, 2, 2, 14, 3, 3)
    return g

SAMPLES = [
    ("brick", s_brick), ("blocks", s_blocks), ("cracked_brick", s_cracked),
    ("mossy_brick", s_mossy), ("arrow_slit", s_slit), ("arch_window", s_arch_window),
    ("pillar", s_pillar), ("banner", s_banner), ("frieze", s_frieze), ("grate", s_grate),
]
# Palette index (0-2) per sample; NES colour numbers (decimal) for colours 1-3 of each palette, backdrop 15 (black).
SAMPLE_PALETTE = {"mossy_brick": 1, "banner": 2}
BG_PALETTES = [
    [0, 16, 32],     # palette 0 stone: gray, light gray, near white
    [26, 16, 32],    # palette 1 moss: green, light gray, near white
    [22, 16, 40],    # palette 2 banner: red, light gray, gold
]
BACKDROP = 15
NES_RGB = {0x00:(124,124,124),0x10:(188,188,188),0x20:(248,248,248),0x30:(252,252,252),0x0F:(0,0,0),
           0x1A:(0,168,0),0x16:(248,56,0),0x28:(248,184,0)}
PAL = [0,0,0, 85,85,85, 170,170,170, 255,255,255]

def put_pal(im): im.putpalette(PAL + [0]*(768-len(PAL)))

tiles = [tuple([0]*64)]; entries = []
sheet = Image.new("P", (16*len(SAMPLES), 16)); put_pal(sheet)
for i, (name, fn) in enumerate(SAMPLES):
    g = fn(); idx = []
    for ty in (0, 8):
        for tx in (0, 8):
            t = tuple(g[ty+y][tx+x] for y in range(8) for x in range(8))
            if t not in tiles: tiles.append(t)
            idx.append(tiles.index(t))
    entries.append((name, idx))
    for y in range(16):
        for x in range(16): sheet.putpixel((i*16+x, y), g[y][x])
assert len(tiles) <= 256
atlas = Image.new("P", (128, 128)); put_pal(atlas)
for n, t in enumerate(tiles):
    for k, v in enumerate(t): atlas.putpixel(((n % 16)*8 + k % 8, (n // 16)*8 + k // 8), v)
atlas.save("tiles.png")
sheet.save("metatiles.png")
sheet.resize((sheet.width*6, sheet.height*6), Image.NEAREST).convert("RGB").save("preview.png")
with open("metatiles.yaml", "w") as f:
    f.write("# 10 interior castle wall Metatile samples: four Tiles of tiles.png each (top left, top right, bottom left, bottom right).\n"
            "# Generated by make_samples.py. Not part of any game; collision is solid for every wall. Palettes: see palettes.yaml.\nmetatiles:\n")
    for n, idx in entries:
        f.write(f"  - {{name: {n}, tiles: {idx}, palette: {SAMPLE_PALETTE.get(n, 0)}, collision: solid}}\n")
print(len(tiles), "unique tiles")

# Colour preview and palettes snippet
with open("palettes.yaml", "w") as f:
    f.write("# Paste into an Area of a game's areas.yaml. NES colours are numbers 0 to 63; index 0 of every palette is the backdrop.\n")
    f.write(f"backdrop: {BACKDROP}                  # black\n")
    f.write("background_palettes:\n")
    names = ["stone: gray, light gray, near white (every wall except the two below)",
             "moss: green, light gray, near white (mossy_brick; green is used only for the moss)",
             "banner: red, light gray, gold (banner)"]
    for p, n in zip(BG_PALETTES, names): f.write(f"  - {p}    # palette {BG_PALETTES.index(p)} {n}\n")
col = Image.new("RGB", (16*len(SAMPLES), 16))
for i, (name, fn) in enumerate(SAMPLES):
    pal = [NES_RGB[BACKDROP]] + [NES_RGB[c] for c in BG_PALETTES[SAMPLE_PALETTE.get(name, 0)]]
    g = fn()
    for y in range(16):
        for x in range(16): col.putpixel((i*16+x, y), pal[g[y][x]])
col.resize((col.width*6, col.height*6), Image.NEAREST).save("preview_color.png")
