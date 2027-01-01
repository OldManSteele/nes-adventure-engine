"""The scroll HUD of games/mage (task 30.8, the 48-pixel HUD_Band). Run from the repository root: .venv/bin/python games/mage_art/make_hud.py
Writes games/mage/graphics/hud.png (the 128 Tile HUD bank), games/mage/graphics/hud_band.png (the picture of the whole HUD_Band, 256 x 48, which the Build_Tool turns into the `hud_bg` table),
games/mage/config/hud.yaml, and previews in build/mage_art/.

One palette (HUD palette 3): index 1 parchment (NES 0x37), 2 ink (0x0F, black), 3 magic (0x21, light blue). The font of the bank uses index 2 as its background and index 3 as its letters,
so the text screens show light blue letters on black; the space Tile (0) is all index 2, so rows 0 and 1 of the band (the part of the picture that displays hide; the HUD_Safe_Area is
rows 2 to 5) are black.
The band (Tile columns, rows 2 to 5 = pixels 16 to 47):
  0 and 31   the rolled ends of the scroll (a little taller than the sheet)
  1 to 30    the sheet: a torn top and bottom edge, a dotted rule under the top edge and over the bottom edge
  3 and 4    the labels, ink letters 3 x 5 on parchment, two per Tile: row 3 HP, row 4 MP, row 5 LEV (LE at column 3, V at column 4)
  5 to 14    row 3: the Health bar (ink fill), row 4: the Mana bar (blue fill), row 5: the Levitate bar (the Mana set); partial_fill, Tile + k has k pixels lit; row 5 has a straight sheet bottom from column 2 to 15
  15         plain parchment
  18, 21, 24, 27   the four spells (2 x 2 Tiles each, rows 3 and 4)
A spell's Tiles: normal at `tile`, aura frame A at `tile + 2`, aura frame B at `tile + 4` (each 2 x 2 in the 16 Tile wide PNG: t, t + 1, t + 16, t + 17). The Engine draws the selected spell's
aura frame and alternates A and B every `pulse_frames` frames; the others show their normal Tiles (those are also in the band picture)."""
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
GFX = ROOT / "games" / "mage" / "graphics"
CFG = ROOT / "games" / "mage" / "config"
OUT = ROOT / "build" / "mage_art"
NES = {0x0F: (0, 0, 0), 0x37: (228, 196, 144), 0x21: (76, 154, 236)}
PAL = [0x0F, 0x37, 0x0F, 0x21]           # index 0 (never used by the HUD bank), 1 parchment, 2 ink, 3 magic
P, I, M = 1, 2, 3
GRAY = [0, 0, 0, 85, 85, 85, 170, 170, 170, 255, 255, 255]
KEEP = [0, *range(16, 26), *range(33, 59), *range(120, 128)]           # the font (space, 0 to 9, A to Z), the Message_Popup frame and the stripes
SPELL_TILES = {"arcane_missile": 10, "frost_bolt": 64, "fireball": 70, "lightning_strike": 96}   # 6 x 2 free blocks of the bank
SPELL_X = {"arcane_missile": 18, "frost_bolt": 21, "fireball": 24, "lightning_strike": 27}
SPELLS = list(SPELL_TILES)
SPELL_Y = 3
PULSE_FRAMES = 8
BAR_X, BAR_W, HP_Y, MP_Y, LV_Y, LABEL_X = 5, 10, 3, 4, 5, 3
FONT = {}                                 # letter -> its 64 pixels, filled from the bank in main()
W, H = 256, 48
TOP, BOTTOM = 16, 47                      # the band rows 2 to 5
SHEET_X0, SHEET_X1 = 8, 247               # the sheet between the rolls


def grid(w, h, v=0):
    return [[v] * w for _ in range(h)]


def rows(*lines):
    return [[{".": 0, "p": P, "i": I, "m": M}[c] for c in line] for line in lines]


def paste(dst, src, x0, y0, transparent=None):
    for y, row in enumerate(src):
        for x, v in enumerate(row):
            if v != transparent and 0 <= y0 + y < len(dst) and 0 <= x0 + x < len(dst[0]):
                dst[y0 + y][x0 + x] = v


# ---------------------------------------------------------------- the scroll
EDGE_TOP = [18, 18, 17, 17, 18, 18, 18, 19, 19, 18, 18, 17, 18, 18, 18, 18, 19, 18, 18, 17, 17, 18, 18, 18]     # 3 Tiles a period
EDGE_BOTTOM = [44, 44, 45, 44, 44, 44, 44, 44, 45, 44, 45, 45, 44, 44, 44, 44, 45, 44, 44, 45, 44, 44, 44, 44]    # the torn edge is 2 to 3 pixels (y 45 to 47)

ROLL = ["iippppii",          # y 16: the top of the roll, its spiral
        "ipiiiipi",
        "ipippipi",
        "ipiiiipi",
        "iippppii",          # y 20
        "ipppppii",
        "ipppppii",
        "ippppipi",
        "ipppppii",          # y 24: the cylinder repeats every 8 rows
        "ipppppii",
        "ipppppii",
        "ippppipi",
        "ipppppii",
        "ipppppii",
        "ipppppii",
        "ippppipi",
        "ipppppii",          # y 32
        "ipppppii",
        "ipppppii",
        "ippppipi",
        "ipppppii",
        "ipppppii",
        "ipppppii",
        "ippppipi",
        "ipppppii",          # y 40
        "ipppppii",
        "ipppppii",
        "ippppipi",
        "iippppii",          # y 44: the bottom of the roll
        "ipiiiipi",
        "ipippipi",
        "iippppii"]


def scroll():
    g = grid(W, H, I)
    for x in range(SHEET_X0, SHEET_X1 + 1):
        top, bottom = EDGE_TOP[x % 24], EDGE_BOTTOM[x % 24]
        for y in range(top, bottom + 1):
            g[y][x] = P
        if x % 2 == 0:
            g[21][x] = I                         # the dotted rules of a manuscript page
            g[42][x] = I
        if x % 24 in (5, 14):
            g[top + 1][x] = I                    # wear along the torn edges
        if x % 24 in (9, 20):
            g[bottom - 1][x] = I
    for x in range(2 * 8, (BAR_X + BAR_W + 1) * 8):         # the Levitate bar's row (5): the sheet runs to the Tile's last pixel row under columns 2 to 15
        for y in range(40, BOTTOM + 1):                       # no dotted rule at y 42, no torn edge: plain parchment down to y 47
            g[y][x] = P
    for x in range(SHEET_X0, SHEET_X1 + 1):                  # the straight bottom: the sheet runs to y 47 from the left roll to the right roll (no torn bottom edge)
        for y in range(43, BOTTOM + 1):
            g[y][x] = P
    paste(g, rows(*ROLL), 0, TOP)
    paste(g, [r[::-1] for r in rows(*ROLL)], 248, TOP)
    return g


def bar_cell(k, fill):
    """A bar Tile with k pixels (0 to 8) lit from the left: 5 pixel rows at the top of the Tile (row 0 ink, rows 1 to 3 the fill, row 4 ink), rows 5 to 7 parchment."""
    t = grid(8, 8, P)
    for x in range(8):
        t[0][x] = I
        t[4][x] = I
        for y in range(1, 4):
            t[y][x] = fill if x < k else P
    return t


GLYPHS = {"H": ["i.i", "i.i", "iii", "i.i", "i.i"], "P": ["iii", "i.i", "iii", "i..", "i.."],
          "M": ["i.i", "iii", "iii", "i.i", "i.i"], "L": ["i..", "i..", "i..", "i..", "iii"],
          "E": ["iii", "i..", "iii", "i..", "iii"], "V": ["i.i", "i.i", "i.i", "i.i", ".i."]}


def label_cell(text):
    """A label Tile: up to two letters, 3 x 5 ink pixels at x 0 to 2 and 4 to 6, pixel rows 0 to 4, on parchment."""
    t = grid(8, 8, P)
    for n, ch in enumerate(text):
        for y, line in enumerate(GLYPHS[ch]):
            for x, c in enumerate(line):
                if c == "i":
                    t[y][n * 4 + x] = I
    return t


LABEL_TILES = {(LABEL_X, HP_Y): "HP", (LABEL_X, MP_Y): "MP", (LABEL_X, LV_Y): "LE", (LABEL_X + 1, LV_Y): "V"}


def segment(art):
    t = grid(8, 8, P)
    paste(t, rows(*art), 0, 0, transparent=0)
    return t


def band_background():
    """The whole band as a Room load draws it: the scroll, the three labels (font Tiles), the three empty bars (set Tile 0), the four spells without aura."""
    g = scroll()
    for k in range(BAR_W):
        paste(g, bar_cell(0, I), (BAR_X + k) * 8, HP_Y * 8)
        paste(g, bar_cell(0, M), (BAR_X + k) * 8, MP_Y * 8)
        paste(g, bar_cell(0, M), (BAR_X + k) * 8, LV_Y * 8)
    for (cx, cy), text in LABEL_TILES.items():
        paste(g, label_cell(text), cx * 8, cy * 8)
    for name in SPELLS:
        paste(g, rows(*ICONS[name]), SPELL_X[name] * 8, SPELL_Y * 8, transparent=0)
    return g


# ---------------------------------------------------------------- the spells (16 x 16 ink drawings; the aura goes around them)
ICONS = {
    "arcane_missile": ["................",
                       "................",
                       ".........i......",
                       "........iii.....",
                       ".......iipii....",
                       "..iiiiiipppiiii.",
                       "...iippppppppi..",
                       "....iipppppii...",
                       ".....iipppii....",
                       "....iipiiipii...",
                       "....ipii.iipi...",
                       "...iii.....iii..",
                       "...i.........i..",
                       "................",
                       "................",
                       "................"],
    "frost_bolt": ["................",
                   "................",
                   ".......i........",
                   "....i..i..i.....",
                   ".....i.i.i......",
                   "...i..iii..i....",
                   "....iiiiiii.....",
                   "..iiiiipiiiii...",
                   "....iiiiiii.....",
                   "...i..iii..i....",
                   ".....i.i.i......",
                   "....i..i..i.....",
                   ".......i........",
                   "................",
                   "................",
                   "................"],
    "fireball": ["................",
                 "................",
                 ".......i........",
                 ".......ii.......",
                 "......iii.......",
                 "......ipii..i...",
                 ".....iippi..ii..",
                 "....iipppii.ii..",
                 "....ippppiiipi..",
                 "...iippipppppi..",
                 "...ipppiippppi..",
                 "...ipppiipppii..",
                 "...iippiipppi...",
                 "....iippppii....",
                 ".....iiiiii.....",
                 "................"],
    "lightning_strike": ["................",
                         "................",
                         "........iiii....",
                         ".......iiii.....",
                         "......iiii......",
                         ".....iiii.......",
                         "....iiiiiiii....",
                         ".......iiii.....",
                         "......iiii......",
                         ".....iii........",
                         "....iii.........",
                         "...ii...........",
                         "...i............",
                         "................",
                         "................",
                         "................"],
}


def dilate(mask, n):
    out = [row[:] for row in mask]
    for _ in range(n):
        prev = [row[:] for row in out]
        for y in range(16):
            for x in range(16):
                if not prev[y][x] and any(0 <= y + dy < 16 and 0 <= x + dx < 16 and prev[y + dy][x + dx] for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                    out[y][x] = 1
    return out


def aura(name, frame):
    """A: a solid glow 1 pixel around the icon's outline. B: a fainter glow 2 pixels out (every other pixel) and four sparks in the corners."""
    mask = [[1 if v else 0 for v in row] for row in rows(*ICONS[name])]
    g = grid(16, 16, 0)
    if frame == "A":
        d = dilate(mask, 1)
        for y in range(16):
            for x in range(16):
                if d[y][x] and not mask[y][x]:
                    g[y][x] = M
    else:
        d1, d2 = dilate(mask, 1), dilate(mask, 2)
        for y in range(16):
            for x in range(16):
                if d1[y][x] and not mask[y][x] and (x + y) % 2 == 0:
                    g[y][x] = M
                if d2[y][x] and not d1[y][x] and (x + y) % 2 == 1:
                    g[y][x] = M
        for x, y in ((1, 2), (14, 2), (1, 13), (14, 13)):
            g[y][x] = M
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                g[y + dy][x + dx] = M
    return g


def spell_cell(name, frame):
    """The 16 x 16 cell of a spell: the sheet there (plain parchment: rows 3 and 4 have no rule or edge), the aura (frame A or B, or none), the icon on top."""
    x0, y0 = SPELL_X[name] * 8, SPELL_Y * 8
    g = [r[x0:x0 + 16] for r in scroll()[y0:y0 + 16]]
    if frame:
        paste(g, aura(name, frame), 0, 0, transparent=0)
    paste(g, rows(*ICONS[name]), 0, 0, transparent=0)
    return g


# ---------------------------------------------------------------- the bank
def tiles_of(g, w_tiles, h_tiles):
    return [[tuple(g[ty * 8 + y][tx * 8 + x] for y in range(8) for x in range(8)) for tx in range(w_tiles)] for ty in range(h_tiles)]


def main():
    old = Image.open(GFX / "hud.png")
    bank = {}
    for t in KEEP:
        bank[t] = tuple(old.getpixel(((t % 16) * 8 + x, (t // 16) * 8 + y)) for y in range(8) for x in range(8))
    assert set(bank[0]) == {I}, "the space Tile is all index 2 (black)"
    for name, t in SPELL_TILES.items():                      # the spells: normal, A, B side by side (t, t + 2, t + 4)
        for f, frame in enumerate((None, "A", "B")):
            cell = tiles_of(spell_cell(name, frame), 2, 2)
            for ty in range(2):
                for tx in range(2):
                    n = t + 2 * f + 16 * ty + tx
                    assert n not in bank, n
                    bank[n] = cell[ty][tx]
    def take_run(n):                                         # n consecutive free Tiles
        free = [t for t in range(128) if t not in bank]
        return next(t for t in free if all(t + j in free for j in range(n)))
    hp = take_run(9)                                         # the sets: Tile hp + k has k pixels lit
    for k in range(9):
        bank[hp + k] = tuple(v for row in bar_cell(k, I) for v in row)
    mp = take_run(9)
    for k in range(9):
        bank[mp + k] = tuple(v for row in bar_cell(k, M) for v in row)
    band = band_background()
    cells = tiles_of(band, 32, 6)
    by_pixels = {}
    for n in sorted(bank):
        by_pixels.setdefault(bank[n], n)
    used_new = 0
    for ty in range(6):                                      # every other cell of the band picture: reuse a Tile of the bank, or take a free one
        for tx in range(32):
            c = cells[ty][tx]
            if c in by_pixels:
                continue
            free = [n for n in range(128) if n not in bank]
            assert free, "the HUD bank is full"
            bank[free[0]] = c
            by_pixels[c] = free[0]
            used_new += 1
    plain = tuple([P] * 64)
    for n in range(128):
        bank.setdefault(n, plain)                            # unused Tiles: plain parchment (index 0 is never used: R45.28)
    im = Image.new("P", (128, 64))
    im.putpalette(GRAY + [0] * (768 - len(GRAY)))
    for n, t in bank.items():
        for k, v in enumerate(t):
            im.putpixel(((n % 16) * 8 + k % 8, (n // 16) * 8 + k // 8), v)
    im.save(GFX / "hud.png")
    bim = Image.new("P", (W, H))
    bim.putpalette(GRAY + [0] * (768 - len(GRAY)))
    for y in range(H):
        for x in range(W):
            bim.putpixel((x, y), band[y][x])
    bim.save(GFX / "hud_band.png")
    (CFG / "hud.yaml").write_text(f"""# The scroll HUD (task 30.8), generated by games/mage_art/make_hud.py: rows 2 to 5 of the band (the HUD_Safe_Area) hold the scroll, rows 0 and 1 are black.
# `graphics` is the 128-Tile HUD bank (the font, the scroll, the three bar sets and the spells); `background` is the picture of the whole band (32 x 6 Tiles), drawn with every Room load.
graphics: graphics/hud.png
background: graphics/hud_band.png
# Background palette 3, the HUD's own in every Area (R45.12, R45.28): colour 1 parchment, colour 2 ink (black; the font's background), colour 3 magic (light blue; the font's letters, the Mana and Levitate fill, the aura).
palette: [{PAL[1]}, {PAL[2]}, {PAL[3]}]
elements:
  health_bar: {{x: {BAR_X}, y: {HP_Y}, width: {BAR_W}, height: 1, partial_fill: true, tile: {hp}}}       # 80 pixels, ink fill; Tile {hp} + k has k pixels lit
  mana_bar: {{x: {BAR_X}, y: {MP_Y}, width: {BAR_W}, height: 1, partial_fill: true, tile: {mp}}}        # 80 pixels, blue fill
  levitate_bar: {{x: {BAR_X}, y: {LV_Y}, width: {BAR_W}, height: 1, tile: {mp}}}                  # the hover charge, 80 pixels, the Mana set; the labels HP, MP and LEV are parchment Tiles at columns {LABEL_X} and {LABEL_X + 1}
  # The spell bar: every spell's icon at its own `x` (weapon_icons), the selected one with its aura (Tiles tile + 2 and tile + 4, alternating every pulse_frames frames).
  weapon_icon: {{x: {SPELL_X[SPELLS[0]]}, y: {SPELL_Y}, width: 2, height: 2, pulse_frames: {PULSE_FRAMES}}}
weapon_icons:
""" + "".join(f"  - {{weapon: {n}, tile: {SPELL_TILES[n]}, x: {SPELL_X[n]}}}\n" for n in SPELLS))
    OUT.mkdir(parents=True, exist_ok=True)

    def render(g):
        img = Image.new("RGB", (len(g[0]), len(g)))
        for y, row in enumerate(g):
            for x, v in enumerate(row):
                img.putpixel((x, y), NES[PAL[v]])
        return img
    bank_img = Image.new("RGB", (128, 64))
    for n, t in bank.items():
        for k, v in enumerate(t):
            bank_img.putpixel(((n % 16) * 8 + k % 8, (n // 16) * 8 + k // 8), NES[PAL[v]])
    bank_img.resize((512, 256), Image.NEAREST).save(OUT / "hud_bank.png")
    render(band).resize((1024, 192), Image.NEAREST).save(OUT / "hud_band_preview.png")
    print(f"new Tiles for the band: {used_new}; free Tiles left: {sum(1 for n in range(128) if bank[n] == plain and n not in by_pixels.values())}")
    print(f"health_bar tile {hp}, mana_bar tile {mp}")


if __name__ == "__main__":
    main()
