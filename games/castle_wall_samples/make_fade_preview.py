"""Preview: columns standing in a black strip, the wall dithering into black over 2 Metatiles on each side.
A stand-in Player (12x16) is drawn only where the background is index 0, the way a sprite with the NES 'behind background' bit is.
Wall = palette b, top/bottom rows and the columns = palette a. Not a game; no engine feature is implied."""
from PIL import Image
import make_castle_set as cs, make_two_tone_preview as tt

BAYER = [[0,8,2,10],[12,4,14,6],[3,11,1,9],[15,7,13,5]]
def fade(level):                       # level = how many of 16 Bayer steps turn to black
    g = cs.big_brick()
    return [[0 if BAYER[y % 4][x % 4] < level else g[y][x] for x in range(16)] for y in range(16)]
FADE_FAR, FADE_NEAR = fade(4), fade(11)

def solid_column(part):                # no see-through pixel inside the column: index 0 between its edges becomes 1
    g = tt.column_black(part)
    for row in g:
        nz = [x for x, v in enumerate(row) if v]
        if nz:
            for x in range(nz[0], nz[-1] + 1):
                if row[x] == 0: row[x] = 1
    return g

W, H = 16, 8
COLS = (3, 12)
def background():
    cells = {}
    for my in range(H):
        for mx in range(W):
            cells[mx, my] = (cs.big_brick(), tt.PAL_A if my in (0, H-1) else tt.PAL_B)
    for c in COLS:
        for my in range(1, 7):
            cells[c - 1, my] = cells[c + 1, my] = ([[0]*16 for _ in range(16)], tt.PAL_B)       # black strip
            cells[c - 2, my] = cells[c + 2, my] = (FADE_NEAR, tt.PAL_B)
            cells[c - 3, my] = cells[c + 3, my] = (FADE_FAR, tt.PAL_B)
        for part, rows in (("capital", [1]), ("shaft", [2, 3, 4, 5]), ("base", [6])):
            for my in rows: cells[c, my] = (solid_column(part), tt.PAL_A)
    cells[7, 2], cells[8, 2] = (cs.arch("left"), tt.PAL_B), (cs.arch("right"), tt.PAL_B)
    for my in (3, 4, 5, 6):
        cells[7, my], cells[8, my] = (cs.arch_side("left"), tt.PAL_B), (cs.arch_side("right"), tt.PAL_B)
    return cells

def render(players, path):
    cells = background()
    idx = [[0]*(W*16) for _ in range(H*16)]
    im = Image.new("RGB", (W*16, H*16))
    for (mx, my), (g, pal) in cells.items():
        c = tt.rgb(pal)
        for y in range(16):
            for x in range(16):
                idx[my*16+y][mx*16+x] = g[y][x]; im.putpixel((mx*16+x, my*16+y), c[g[y][x]])
    for px in players:                  # stand-in Player standing on the floor row
        for y in range(16):
            for x in range(12):
                if y < 5: col = (252, 160, 68) if 2 <= x <= 9 else None      # head
                elif y < 11: col = (248, 56, 0)                                # body
                else: col = (0, 0, 188) if x < 5 or x > 6 else None            # legs
                if y == 2 and x in (4, 7): col = (0, 0, 0)
                X, Y = px + x, 96 + y
                if col and 0 <= X < W*16 and idx[Y][X] == 0: im.putpixel((X, Y), col)
    im.resize((W*16*3, H*16*3), Image.NEAREST).save(path)
render([20, 36, 186], "room_fade_a.png")
render([196, 213, 240], "room_fade_b.png")
