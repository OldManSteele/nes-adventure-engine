"""Five drawings of castle adornments on the big brick wall (preview art only; each drawing may use its own accent palette).
Palettes are NES colour numbers (colours 1-3; index 0 = backdrop 15 black); RGB is an approximation."""
from math import hypot, atan2, pi
from PIL import Image, ImageDraw, ImageFont
import make_castle_set as cs

RGBN = {0x0F:(0,0,0),0x2D:(84,84,84),0x00:(124,124,124),0x10:(188,188,188),0x3D:(216,216,216),0x20:(248,248,248),
        0x16:(248,56,0),0x28:(248,184,0),0x27:(252,160,68),0x38:(248,216,120),0x08:(80,48,0),0x18:(172,124,0),
        0x02:(0,0,188),0x21:(60,188,252),0x17:(228,92,16)}
PALS = {"a": [0x10,0x3D,0x20], "b": [0x2D,0x00,0x10], "torch": [0x10,0x27,0x38], "banner": [0x16,0x00,0x28],
        "window": [0x02,0x00,0x21], "door": [0x08,0x18,0x10]}
def rgb(name): return [RGBN[0x0F]] + [RGBN[c] for c in PALS[name]]
BRICK = cs.big_brick()          # 0 mortar, 1 edge, 2 face, 3 highlight

class Scene:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.px = [[BRICK[y % 16][x % 16] for x in range(w*16)] for y in range(h*16)]
        self.pal = [["b"]*w for _ in range(h)]
        for x in range(w): self.pal[0][x] = self.pal[h-1][x] = "a"
        self.caps = []
    def metatiles(self, mx, my, w, h, pal, bg):
        for j in range(h):
            for i in range(w):
                self.pal[my+j][mx+i] = pal
                for y in range(16):
                    for x in range(16):
                        v = BRICK[y][x]
                        if bg == "flat": v = 2 if v in (1, 2, 3) else 0
                        elif bg == "black": v = 0
                        self.px[(my+j)*16+y][(mx+i)*16+x] = v
    def set(self, X, Y, v):
        if 0 <= X < self.w*16 and 0 <= Y < self.h*16: self.px[Y][X] = v
    def rect(self, x, y, w, h, v):
        for j in range(h):
            for i in range(w): self.set(x+i, y+j, v)
    def caption(self, mx, my, w, text): self.caps.append((mx, my, w, text))
    def save(self, path, scale=4):
        im = Image.new("RGB", (self.w*16, self.h*16))
        for my in range(self.h):
            for mx in range(self.w):
                c = rgb(self.pal[my][mx])
                for y in range(16):
                    for x in range(16): im.putpixel((mx*16+x, my*16+y), c[self.px[my*16+y][mx*16+x]])
        im = im.resize((im.width*scale, im.height*scale), Image.NEAREST)
        out = Image.new("RGB", (im.width, im.height + 30), (20, 20, 20)); out.paste(im, (0, 0))
        d = ImageDraw.Draw(out); f = ImageFont.load_default(size=14)
        for mx, my, w, t in self.caps:
            tw = d.textlength(t, font=f); d.text((mx*16*scale + (w*16*scale - tw)/2, im.height + 6), t, fill=(230,230,230), font=f)
        out.save(path)

# 1. Torches (niche in the wall: black recess, gray frame, orange flame, yellow core)
def torch(s, mx, my, lit, frame):
    s.metatiles(mx, my, 1, 1, "torch", "black")
    X, Y = mx*16, my*16
    for i in range(16):
        for k in (0, 1, 14, 15): s.set(X+i, Y+k, 1); s.set(X+k, Y+i, 1)
    s.rect(X+7, Y+9, 2, 5, 1); s.rect(X+5, Y+13, 6, 1, 1); s.rect(X+6, Y+8, 4, 1, 1)           # handle, base plate, cup
    if lit:
        sh = 1 if frame else 0
        for y, (a, b) in enumerate([(7,8),(6,9),(6,9),(5,10),(5,10),(6,9),(6,9)]):
            s.rect(X+a+(sh if y < 2 else 0), Y+2+y+(1 if frame and y == 0 else 0), b-a+1, 1, 2)
        s.rect(X+7, Y+5, 2, 3, 3)
    else:
        s.rect(X+7, Y+7, 2, 1, 1)
s1 = Scene(12, 3)
torch(s1, 2, 1, True, 0); torch(s1, 5, 1, True, 1); torch(s1, 8, 1, False, 0)
s1.caption(2, 2, 1, "torch"); s1.caption(5, 2, 1, "torch, frame 2"); s1.caption(8, 2, 1, "unlit")
s1.save("drawing_1_torches.png", 5)

# 2. Banners and a shield (1x2 Metatiles, flat bricks behind)
def banner(s, mx, my, kind):
    s.metatiles(mx, my, 1, 2, "banner", "flat")
    X, Y = mx*16, my*16
    s.rect(X+1, Y+1, 14, 2, 3)                                                                  # gold rod
    if kind in ("crest", "stripe", "tatter"):
        h = 24 if kind != "tatter" else 15
        s.rect(X+3, Y+3, 10, h, 1)
        if kind == "crest":
            for d, (a, b) in enumerate([(7,8),(6,9),(5,10),(4,11),(5,10),(6,9),(7,8)]): s.rect(X+a, Y+8+d, b-a+1, 1, 3)
            s.rect(X+7, Y+11, 2, 1, 1)
            for i in range(5): s.rect(X+3+i, Y+3+h, 1, (5-i+1)//2, 1); s.rect(X+12-i, Y+3+h, 1, (5-i+1)//2, 1)
        if kind == "stripe":
            s.rect(X+7, Y+3, 2, h, 3); s.rect(X+3, Y+3, 1, h, 3); s.rect(X+12, Y+3, 1, h, 3)
            for i in range(5): s.rect(X+3+i, Y+3+h, 1, (5-i+1)//2, 1); s.rect(X+12-i, Y+3+h, 1, (5-i+1)//2, 1)
        if kind == "tatter":
            for i, d in enumerate([0, 3, 1, 4, 2, 5, 1, 3, 0, 2]): s.rect(X+3+i, Y+3+h, 1, d, 1)
            s.rect(X+5, Y+7, 2, 2, 2); s.rect(X+9, Y+11, 2, 1, 2)                               # holes show the wall
            s.rect(X+7, Y+4, 2, 2, 3)
    if kind == "shield":
        s.rect(X+7, Y+3, 2, 26, 0); 
        for y in range(8, 26):
            half = 6 if y < 18 else max(0, 6 - (y - 17))
            s.rect(X+8-half, Y+y, half*2, 1, 3)
            if half > 1: s.rect(X+9-half, Y+y, half*2-2, 1, 1)
        s.rect(X+7, Y+4, 2, 24, 2); s.rect(X+5, Y+9, 6, 2, 2); s.rect(X+6, Y+10, 4, 1, 3)       # sword with a cross guard
        s.rect(X+7, Y+2, 2, 2, 3)
s2 = Scene(12, 5)
for i, k in enumerate(("crest", "stripe", "tatter", "shield")): banner(s2, 2+i*2+(0), 1, k)
s2.caption(2, 4, 1, "crest"); s2.caption(4, 4, 1, "striped"); s2.caption(6, 4, 1, "tattered"); s2.caption(8, 4, 1, "shield + sword")
s2.save("drawing_2_banners.png", 4)

# 3. Wear and damage (dark palette only)
def crack(s, mx, my, pts):
    for x, y in pts: s.set(mx*16+x, my*16+y, 0)
def hole(s, mx, my):
    X, Y = mx*16, my*16
    s.rect(X+2, Y+8, 8, 5, 0); s.rect(X+2, Y+8, 8, 1, 1); s.rect(X+2, Y+12, 8, 1, 3)
def web(s, mx, my):
    X, Y = mx*16, my*16
    for r in range(1, 14):
        for ang in range(0, 91, 18):
            import math
            s.set(X+int(r*math.cos(math.radians(ang))), Y+int(r*math.sin(math.radians(ang))), 3)
    for r in (4, 8, 12):
        for ang in range(0, 91, 3):
            import math
            s.set(X+int(r*math.cos(math.radians(ang))), Y+int(r*math.sin(math.radians(ang))), 3)
s3 = Scene(12, 3)
crack(s3, 2, 1, [(8,0),(7,1),(7,2),(6,3),(6,4),(5,5),(6,6),(7,7),(7,8),(8,9),(8,10),(9,11),(9,12),(10,13),(10,14),(11,15)])
crack(s3, 4, 1, [(2,2),(3,3),(4,3),(5,4),(6,5),(7,5),(8,6),(9,7),(10,8),(11,8),(12,9),(13,10),(14,11),(11,12),(10,13),(9,14)])
hole(s3, 6, 1); web(s3, 8, 1)
s3.caption(2, 2, 1, "crack"); s3.caption(4, 2, 1, "crack 2"); s3.caption(6, 2, 1, "missing brick"); s3.caption(8, 2, 1, "cobweb")
s3.save("drawing_3_wear.png", 5)

# 4. Gates: portcullis closed, half raised, and a wooden door
def opening(x, y, side, w_is_left):
    xx = x if w_is_left else 15 - x
    if side == "top": return hypot(16-(xx+.5), 16-(y+.5)) < 13
    return 16-(xx+.5) < 13
def archway(s, mx, my, rows, bars_rows):
    for i, (piece, left) in enumerate((("l", True), ("r", False))):
        for j in range(rows):
            g = cs.arch("left" if left else "right") if j == 0 else cs.arch_side("left" if left else "right")
            for y in range(16):
                for x in range(16): s.px[(my+j)*16+y][(mx+i)*16+x] = g[y][x]
    for j in range(bars_rows):
        for i, left in enumerate((True, False)):
            for y in range(16):
                for x in range(16):
                    if opening(x, y, "top" if j == 0 else "side", left):
                        X, Y = (mx+i)*16+x, (my+j)*16+y
                        v = 0
                        if X % 6 in (2, 3): v = 3 if X % 6 == 2 else 1
                        if Y % 8 in (3, 4) and v == 0: v = 2
                        s.px[Y][X] = v
def spikes(s, mx, my, rows):
    Y0 = (my+rows)*16 - 0
    for i in range(0, 32, 6):
        X = mx*16 + 4 + i
        for k in range(5): s.rect(X + (k//3), Y0 - 1 + 0 + k - 0, 1 if k < 4 else 1, 1, 0) if False else None
def door(s, mx, my):
    s.metatiles(mx, my, 1, 2, "door", "black")
    X, Y = mx*16, my*16
    s.rect(X, Y, 16, 32, 2); s.rect(X, Y, 16, 4, 3); s.rect(X, Y+3, 16, 1, 1)                  # stone lintel
    for x in (0, 15): s.rect(X+x, Y+4, 1, 28, 1)
    for x in (4, 8, 12): s.rect(X+x, Y+4, 1, 28, 1)                                              # plank gaps
    for y in (9, 23): s.rect(X+1, Y+y, 14, 2, 3); s.set(X+3, Y+y, 1); s.set(X+12, Y+y, 1)       # iron straps
    s.rect(X+11, Y+16, 2, 2, 3)                                                                  # ring handle
s4 = Scene(12, 6)
archway(s4, 1, 1, 4, 4)
archway(s4, 5, 1, 4, 2)
door(s4, 9, 3)
s4.caption(1, 5, 2, "portcullis, closed"); s4.caption(5, 5, 2, "portcullis, raised"); s4.caption(8, 5, 3, "wooden door")
s4.save("drawing_4_gates.png", 4)

# 5. Windows
def slit(s, mx, my):
    X, Y = mx*16, my*16
    s.rect(X+5, Y+2, 6, 12, 1); s.rect(X+6, Y+2, 4, 12, 0); s.rect(X+5, Y+2, 1, 12, 3)
def arched(s, mx, my):
    s.metatiles(mx, my, 1, 2, "window", "flat")
    X, Y = mx*16, my*16
    cx, cy, R = 8, 11, 5
    for y in range(4, 28):
        for x in range(2, 14):
            inside = (y >= cy and 4 <= x <= 11) or hypot(x - cx + .5, y - cy + .5) < R + 1
            if y < cy and not hypot(x - cx + .5, y - cy + .5) < R + 1: inside = False
            if inside: s.set(X+x, Y+y, 0)
    for y in range(5, 28):
        for x in range(3, 13):
            if (y >= cy and 5 <= x <= 10) or (y < cy and hypot(x - cx + .5, y - cy + .5) < R): s.set(X+x, Y+y, 1)
    s.rect(X+7, Y+5, 2, 23, 0); s.rect(X+5, Y+17, 6, 1, 0)                                         # mullion and transom
    for x, y in ((6,13),(10,21),(5,24),(10,9)): s.set(X+x, Y+y, 3)                                  # moonlit glints
def rose(s, mx, my):
    s.metatiles(mx, my, 2, 2, "window", "flat")
    X, Y = mx*16, my*16
    for y in range(32):
        for x in range(32):
            r = hypot(x - 15.5, y - 15.5); a = (atan2(y - 15.5, x - 15.5) % (2*pi)) / (2*pi) * 8
            if r < 14: s.set(X+x, Y+y, 1 if int(a) % 2 == 0 else 3)
            if 13 <= r < 14.5: s.set(X+x, Y+y, 0)
            if r < 14 and (abs(a - round(a)) < 0.045 * 14 / max(r, 1) and r > 3): s.set(X+x, Y+y, 0)
            if r < 3.5: s.set(X+x, Y+y, 2 if r > 2.4 else 0)
s5 = Scene(12, 5)
slit(s5, 1, 2); arched(s5, 4, 1); rose(s5, 7, 1)
s5.caption(1, 3, 1, "arrow slit"); s5.caption(4, 3, 1, "arched window"); s5.caption(7, 3, 2, "rose window")
s5.save("drawing_5_windows.png", 4)
