"""Preview: the wall gets darker toward each column by shifting colour indices of the brick (no dithering, no extra palette).
Palette b indices: 1 = dark gray edge, 2 = gray face, 3 = light highlight. Step 1 (dim): 3->2, 2->1, 1->0. Step 2 (ghost): 3->1, 2->0, 1->0.
Then the black strip, then the column. Uses the stand-in Player of make_fade_preview.py."""
import make_fade_preview as fp, make_castle_set as cs

def remap(table):
    return [[table[v] for v in row] for row in cs.big_brick()]
DIM   = remap({0: 0, 1: 0, 2: 1, 3: 2})
GHOST = remap({0: 0, 1: 0, 2: 0, 3: 1})
fp.FADE_FAR, fp.FADE_NEAR = DIM, GHOST
fp.render([20, 36, 186], "room_shade_a.png")
fp.render([196, 213, 240], "room_shade_b.png")
