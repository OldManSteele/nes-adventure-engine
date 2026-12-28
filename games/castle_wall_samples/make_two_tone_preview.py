"""Preview only: castle set with palette a (light) on the top and bottom rows and the columns, palette b (dark) on the wall and arch.
Colours are NES numbers (decimal) shown with an approximate RGB table; real colours depend on the emulator/TV."""
from PIL import Image
import make_castle_set as cs

NES = {0x0F:(0,0,0), 0x2D:(84,84,84), 0x00:(124,124,124), 0x10:(188,188,188), 0x3D:(216,216,216), 0x20:(248,248,248)}
PAL_A = [0x10, 0x3D, 0x20]      # light: edge 188, face 216, highlight 248
PAL_B = [0x2D, 0x00, 0x10]      # dark:  edge 84,  face 124, highlight 188
def rgb(pal): return [NES[0x0F]] + [NES[c] for c in pal]

def column_black(part):          # same column, black behind it instead of brick
    keep = cs.brick_bg; cs.brick_bg = lambda: [[0]*16 for _ in range(16)]
    try: return cs.column(part)
    finally: cs.brick_bg = keep

def build(black_behind_columns, path):
    W, H = 16, 8
    im = Image.new("RGB", (W*16, H*16))
    def put(mx, my, g, pal):
        c = rgb(pal)
        for y in range(16):
            for x in range(16): im.putpixel((mx*16+x, my*16+y), c[g[y][x]])
    brick = cs.big_brick()
    for my in range(H):
        for mx in range(W): put(mx, my, brick, PAL_A if my in (0, H-1) else PAL_B)
    colg = {"capital": 1, "shaft": 2, "base": 6}
    for part, rows in (("capital", [1]), ("shaft", [2, 3, 4, 5]), ("base", [6])):
        g = column_black(part) if black_behind_columns else cs.column(part)
        for my in rows:
            for mx in (2, 13): put(mx, my, g, PAL_A)
    put(7, 2, cs.arch("left"), PAL_B); put(8, 2, cs.arch("right"), PAL_B)
    for my in (3, 4, 5, 6):
        put(7, my, cs.arch_side("left"), PAL_B); put(8, my, cs.arch_side("right"), PAL_B)
    im.resize((im.width*3, im.height*3), Image.NEAREST).save(path)
build(False, "room_two_tone_brick_behind.png")
build(True, "room_two_tone_black_behind.png")
