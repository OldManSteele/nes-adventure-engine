from PIL import Image
src = Image.open('mage.png').convert('RGB')
W, H = src.size
COL = {'.': (255,255,255), '0': (0,0,0), '1': (127,127,127), '2': (195,195,195)}
INV = {v: k for k, v in COL.items()}
base = [[INV[src.getpixel((x, y))] for x in range(W)] for y in range(H)]

def mk(edits=None, fn=None):
    g = [r[:] for r in base]
    if fn: fn(g)
    for (y, x), c in (edits or {}).items():
        g[y][x] = c
    return g

def swap(g, rows, only_inside=True):
    for y in rows:
        for x in range(W):
            if g[y][x] == '0': g[y][x] = '1'
            elif g[y][x] == '1': g[y][x] = '0'

def fill(g, y, x0, x1, c):
    for x in range(x0, x1 + 1):
        if g[y][x] != '.': g[y][x] = c

def a1(g):  # face and beard: dark brim shadow, light-blue beard, second eye
    for x in (8, 9): g[8][x] = '0'
    g[12][9] = '1'; g[12][10] = '1'
    g[11][9] = '1'; g[11][10] = '1'
def a2(g):  # belt and robe trim
    fill(g, 19, 4, 9, '1'); fill(g, 18, 5, 8, '0')
    fill(g, 27, 2, 12, '1')
def a3(g):  # light robe body, dark folds, hat unchanged
    swap(g, range(13, 31))
def a4(g):  # full palette swap of blues
    swap(g, range(0, 13)); swap(g, range(13, 31))
def a5(g):  # staff on the right edge (adds a thin line)
    for y in range(16, 31): g[y][15] = '0'
    g[13][15] = '1'; g[14][15] = '2'; g[15][15] = '2'
    g[12][15] = '1'
def a6(g):  # hat band, tidy hem and feet
    for x in range(4, 12):
        if g[6][x] == '0': g[6][x] = '1'
    fill(g, 28, 1, 5, '0'); fill(g, 28, 9, 12, '0')
    for x in (3, 4, 5): 
        if g[29][x] != '.': g[29][x] = '0'

alts = [mk(fn=f) for f in (a1, a2, a3, a4, a5, a6)]
def img(g):
    im = Image.new('RGB', (W, H))
    for y in range(H):
        for x in range(W): im.putpixel((x, y), COL[g[y][x]])
    return im
for i, g in enumerate(alts, 1): img(g).save(f'alts/mage_alt{i}.png')
S = 8; pad = 8
sheet = Image.new('RGB', (pad + 7 * (W * S + pad), H * S + 2 * pad), (255, 255, 255))
for i, g in enumerate([base] + alts):
    sheet.paste(img(g).resize((W * S, H * S), Image.NEAREST), (pad + i * (W * S + pad), pad))
sheet.save('alts/sheet.png')
