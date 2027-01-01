"""The art of the two study rooms of games/mage (task 29.3, the studies): Metatiles of a wooden library, drawn as 16 x 16 grids of color indexes 0 to 3 (0 is the backdrop, black).
make_mage_art.py imports STUDY_METATILES and appends them after the castle's, so every older Metatile and Tile keeps its index. The Area `Study` has its own background palettes
(STUDY_BG_PAL, repeated in games/mage/config/areas.yaml):
  palette 0  wood: dark brown, brown, amber (floor, side walls, ceiling beam, desk, door)
  palette 1  shelves and clutter: brown, red, green (the spines and the cauldron)
  palette 2  shelves and clutter: brown, blue, yellow (the spines, the scrolls, the globe, the candle)
A shelf Metatile is the same four Tiles in palette 1 and in palette 2, so the two palettes cost no extra Tile. A shelf is two compartments of books and two boards; the clutter Metatiles lie on the black
floor row under the shelves."""
STUDY_BG_PAL = [[0x07, 0x17, 0x27],
                [0x17, 0x16, 0x1A],
                [0x17, 0x21, 0x28]]
def blank():
    return [[0] * 16 for _ in range(16)]
def rect(g, x, y, w, h, c):
    for yy in range(y, y + h):
        for xx in range(x, x + w):
            if 0 <= xx < 16 and 0 <= yy < 16:
                g[yy][xx] = c
def px(g, pts, c):
    for x, y in pts:
        g[y][x] = c
# ---------------------------------------------------------------- the wooden shell (palette 0)
def floor():
    """The plank floor, top row of the floor: a lit top edge, boards 8 pixels long with a seam between them."""
    g = blank()
    rect(g, 0, 0, 16, 16, 2)
    rect(g, 0, 0, 16, 1, 3)
    rect(g, 0, 1, 16, 1, 3)
    for y in range(2, 7):
        g[y][0] = 1
    rect(g, 0, 7, 16, 1, 1)
    for y in range(8, 15):
        g[y][8] = 1
    rect(g, 0, 15, 16, 1, 1)
    px(g, [(4, 4), (12, 11)], 1)
    return g
def floor_under():
    """The row under the floor: the same boards, a seam half a board away, no lit edge."""
    g = blank()
    rect(g, 0, 0, 16, 16, 2)
    rect(g, 0, 7, 16, 1, 1)
    rect(g, 0, 15, 16, 1, 1)
    for y in range(0, 7):
        g[y][4] = 1
        g[y][12] = 1
    for y in range(8, 15):
        g[y][0] = 1
        g[y][8] = 1
    px(g, [(2, 3), (10, 11)], 1)
    return g
def wall():
    """The side wall: vertical boards of 8 pixels with a seam and a lit edge, and one knot."""
    g = blank()
    for y in range(16):
        for x in range(16):
            g[y][x] = {0: 1, 1: 3}.get(x % 8, 2)
    px(g, [(5, 10), (5, 11), (13, 4)], 1)
    return g
def beam():
    """The ceiling beam under the HUD_Band: a lit top edge, grain, a dark lower edge and a shadow."""
    g = blank()
    rect(g, 0, 0, 16, 1, 1)
    rect(g, 0, 1, 16, 1, 3)
    rect(g, 0, 2, 16, 10, 2)
    rect(g, 2, 5, 5, 1, 1)
    rect(g, 10, 8, 5, 1, 1)
    rect(g, 0, 12, 16, 1, 1)
    rect(g, 0, 13, 16, 1, 1)
    return g
def door():
    """A wooden door of 16 x 32 pixels: round top, an amber frame, boards with two seams, a handle and a keyhole. Returns the top and the bottom Metatile."""
    g = [[0] * 16 for _ in range(32)]
    for y in range(32):
        for x in range(16):
            g[y][x] = 3 if (x < 2 or x > 13 or y < 2) else 2
    for x in (5, 9):
        for y in range(2, 31):
            g[y][x] = 1
    for x in range(2, 14):
        g[14][x] = 1
        g[15][x] = 1
    for x in range(16):
        g[31][x] = 1
    for x, y in ((0, 0), (1, 0), (14, 0), (15, 0), (0, 1), (15, 1)):
        g[y][x] = 0
    for y in (18, 19, 20):
        g[y][11] = 3
        g[y][12] = 3
    g[22][12] = 0
    return g[:16], g[16:]
def desk():
    """The Desk: an open book and an inkwell on a wooden top, a drawer with a knob, two legs. The Player stands in front of it (the Desk placement is the Player's position)."""
    g = blank()
    rect(g, 3, 1, 4, 3, 3)               # the open book: two pages and the spine between them
    rect(g, 8, 1, 4, 3, 3)
    rect(g, 7, 1, 1, 3, 1)
    px(g, [(4, 2), (5, 2), (9, 2), (10, 2)], 1)
    rect(g, 13, 2, 2, 2, 1)              # the inkwell and the quill
    px(g, [(14, 1), (15, 0)], 3)
    rect(g, 0, 4, 16, 2, 3)              # the top
    rect(g, 0, 6, 16, 1, 1)
    rect(g, 0, 7, 3, 9, 2)               # the legs
    rect(g, 13, 7, 3, 9, 2)
    for y in range(7, 16):
        g[y][2] = 1
        g[y][13] = 1
    rect(g, 3, 7, 10, 5, 1)              # the drawer
    rect(g, 4, 8, 8, 3, 2)
    rect(g, 7, 9, 2, 1, 3)
    rect(g, 3, 14, 10, 1, 1)             # the stretcher between the legs
    return g
# ---------------------------------------------------------------- the shelves (palettes 1 and 2)
def books(g, x0, base, specs):
    """Books side by side from x0, standing on row `base`: (width, height, color), a band of the frame color across the tall ones."""
    x = x0
    for w, h, c in specs:
        rect(g, x, base - h + 1, w, h, c)
        if h >= 6 and w >= 3:
            rect(g, x, base - h + 3, w, 1, 1)
        x += w
def shelf_frame():
    g = blank()
    rect(g, 0, 0, 2, 16, 1)
    rect(g, 0, 6, 16, 2, 1)
    rect(g, 0, 14, 16, 2, 1)
    return g
A_FULL = [(3, 6, 2), (2, 5, 3), (3, 6, 2), (2, 4, 3), (2, 6, 2), (2, 5, 3)]
B_FULL = [(2, 5, 3), (3, 6, 2), (2, 6, 3), (3, 5, 2), (2, 6, 3), (2, 4, 2)]
def shelf(kind):
    g = shelf_frame()
    if kind == "full":
        books(g, 2, 5, A_FULL)
        books(g, 2, 13, B_FULL)
    elif kind == "half":
        books(g, 2, 5, A_FULL)
        books(g, 2, 13, [(3, 6, 2), (2, 5, 3), (3, 6, 2)])
        rect(g, 9, 12, 6, 2, 3)          # a book lying flat, and one on top of it
        rect(g, 10, 10, 5, 2, 2)
    elif kind == "lean":
        books(g, 2, 5, [(2, 6, 2), (2, 5, 3), (2, 6, 2), (2, 5, 3)])
        for r in range(6):               # a book leaning on the last one
            px(g, [(13 - (r * 3) // 5, r), (14 - (r * 3) // 5, r)], 3)
        books(g, 2, 13, [(3, 6, 3), (2, 5, 2), (3, 6, 3)])
        rect(g, 10, 12, 6, 2, 2)         # a stack of three flat books
        rect(g, 11, 10, 5, 2, 3)
        rect(g, 11, 8, 4, 2, 2)
    elif kind == "gap":
        books(g, 2, 5, [(3, 6, 2), (2, 5, 3), (3, 6, 2)])
        books(g, 13, 5, [(3, 5, 3)])
        books(g, 2, 13, [(3, 6, 3), (2, 5, 2), (3, 6, 3), (2, 6, 2), (2, 5, 3), (2, 4, 2)])
    else:
        raise ValueError(kind)
    return g
# ---------------------------------------------------------------- the clutter on the floor row (non-solid, palettes 1 and 2)
def book_pile():
    """Three books in a stack (palette 1: red and green covers, brown edges)."""
    g = blank()
    for x, y, w, h, c in ((1, 12, 14, 4, 2), (3, 8, 11, 4, 3), (2, 5, 10, 3, 2)):
        rect(g, x, y, w, h, c)
        rect(g, x, y + h - 1, w, 1, 1)
        rect(g, x, y, 1, h, 1)
    return g
def scrolls():
    """Two rolled scrolls (palette 2: yellow paper, brown ends, a blue ribbon)."""
    g = blank()
    for x, y, w, h, rib in ((1, 12, 14, 4, 7), (3, 8, 10, 4, 9)):
        rect(g, x, y, w, h, 3)
        rect(g, x, y, 1, h, 1)
        rect(g, x + w - 1, y, 1, h, 1)
        rect(g, rib, y, 2, h, 2)
    return g
def globe():
    """A globe on a stand (palette 2: blue sea, yellow land, a brown ring and stand)."""
    g = blank()
    cx, cy = 7.5, 6.5
    for y in range(16):
        for x in range(16):
            d = ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5
            if d <= 5.2:
                g[y][x] = 2
            elif d <= 6.6:
                g[y][x] = 1
    px(g, [(4, 4), (5, 4), (5, 5), (6, 4), (6, 7), (7, 8), (8, 8), (9, 6), (9, 7), (10, 5), (10, 6), (8, 4), (9, 4)], 3)
    rect(g, 7, 13, 2, 1, 1)
    rect(g, 4, 14, 8, 2, 1)
    return g
def candle():
    """A candle in a dish (palette 2: a brown candle and dish, a yellow flame)."""
    g = blank()
    px(g, [(8, 2), (8, 3), (7, 4), (8, 4), (9, 4), (7, 5), (8, 5), (9, 5), (8, 6)], 3)
    px(g, [(8, 7)], 1)
    rect(g, 7, 8, 2, 6, 1)
    rect(g, 5, 13, 6, 1, 1)
    rect(g, 4, 14, 8, 2, 1)
    return g
def cauldron():
    """A cauldron on a fire (palette 1: a brown iron pot, green potion and bubbles, a red fire)."""
    g = blank()
    px(g, [(4, 2), (9, 1), (11, 3), (6, 3)], 3)
    rect(g, 3, 5, 10, 1, 3)
    rect(g, 1, 6, 14, 2, 1)
    for y, (a, b) in zip(range(8, 13), ((2, 13), (1, 14), (1, 14), (2, 13), (3, 12))):
        rect(g, a, y, b - a + 1, 1, 1)
    px(g, [(4, 9), (7, 10), (11, 9)], 0)
    px(g, [(2, 13), (13, 13)], 1)
    rect(g, 3, 15, 10, 1, 2)
    for x in (4, 5, 7, 8, 10, 11):
        g[14][x] = 2
    for x in (5, 8, 11):
        g[13][x] = 2
    return g
# (name, grid, palette, collision); `make_mage_art.py` appends these after the castle's Metatiles
SHELF_KINDS = ("full", "half", "lean", "gap")
def study_metatiles():
    door_top, door_bottom = door()
    out = [("study_floor", floor(), 0, "solid"),
           ("study_floor_under", floor_under(), 0, "solid"),
           ("study_wall", wall(), 0, "solid"),
           ("study_beam", beam(), 0, "solid")]
    for k in SHELF_KINDS:
        out.append((f"study_shelf_{k}_a", shelf(k), 1, None))
        out.append((f"study_shelf_{k}_b", shelf(k), 2, None))
    out += [("study_books", book_pile(), 1, None),
            ("study_scrolls", scrolls(), 2, None),
            ("study_globe", globe(), 2, None),
            ("study_candle", candle(), 2, None),
            ("study_cauldron", cauldron(), 1, None),
            ("study_desk", desk(), 0, None),
            ("study_door_top", door_top, 0, None),
            ("study_door_bottom", door_bottom, 0, None)]
    return out
STUDY_NAMES = [n for n, g, p, c in study_metatiles()]
