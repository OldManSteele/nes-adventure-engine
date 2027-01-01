"""The moving platforms of games/mage (R65, 2026-12): the Sprite sheet games/mage/graphics/gantry_lift.png (Sprite_Definition `gantry_lift`, 32 x 8, one frame) and Room lava_lifts
(games/mage/maps/lava_lifts.json, Room 9 of the Fire area, east of the tome room). Run from the repository root after make_boss_rooms.py: .venv/bin/python games/mage_art/make_platform_rooms.py
Idempotent: it rewrites the sheet and the Room. Only Metatiles that exist already are used.
The Room (32 x 12 Metatiles): the west Doorway back to the tome room; a bottomless pit (columns 7 to 16, no floor) that a lift crosses left and right (wooden_lift_across, x 112 to 240); a high ledge
(columns 22 to 30, row 4) that a lift reaches up and down (wooden_lift_up, placed at the top, y 64, level with the ledge, it goes 80 pixels down to y 144 and back, at columns 20 and 21 next to the ledge)."""
import json
from pathlib import Path
import yaml
from PIL import Image
ROOT = Path(__file__).resolve().parents[2]
MAGE = ROOT / "games" / "mage"
MAPS = MAGE / "maps"
GRAY = [0, 0, 0, 85, 85, 85, 170, 170, 170, 255, 255, 255]
# 32 x 8, sprite palette 1 of the Fire area (1 green, 2 brown, 3 pale): a plank with a pale top edge, brown boards with grain, the joints and the iron bands in green-black (colour 1).
LIFT = [
    "33333333333333333333333333333333",
    "32222222212222222222222212222223",
    "22222122212222122221222212222122",
    "21111111111111111111111111111112",
    "22122222212221222222122212222212",
    "22222212212222222122222212212222",
    "12222222212222222222222212222221",
    ".111111111111111111111111111111.",
]
def write_sheet():
    im = Image.new("P", (32, 8))
    im.putpalette(GRAY + [0] * (768 - len(GRAY)))
    for y, row in enumerate(LIFT):
        assert len(row) == 32
        for x, c in enumerate(row):
            im.putpixel((x, y), 0 if c == "." else int(c))
    im.save(MAGE / "graphics" / "gantry_lift.png")
names = [m["name"] for m in yaml.safe_load((MAGE / "config" / "metatiles.yaml").read_text())["metatiles"]]
def cell(name):
    return names.index(name) + 1
W, H = 32, 12
def prop(name, kind, value):
    return {"name": name, "type": kind, "value": value}
def obj(oid, cls, name, x, y, w, h, props=None):
    o = {"id": oid, "class": cls, "name": name, "x": x, "y": y, "width": w, "height": h, "visible": True}
    if props:
        o["properties"] = props
    return o
def write_room():
    g = [[cell("wall")] * W for _ in range(H)]
    for c in range(W):
        g[0][c] = cell("brick")
        g[10][c] = g[11][c] = cell("ground")
    for r in range(1, 8):
        g[r][0] = cell("brick")
    for r in range(1, 10):
        g[r][W - 1] = cell("brick")
    for c in range(7, 17):                          # the bottomless pit: no floor (R19.9 kills a Player that falls out of the Room)
        g[10][c] = g[11][c] = cell("wall")
    for c in range(22, 31):                         # the high ledge, its top at y 64
        g[4][c] = cell("brick")
    for c in (4, 12, 26):
        g[2][c] = cell("torch")
    template = json.loads((MAPS / "hub.json").read_text())
    template["properties"] = [prop("room_type", "string", "Horizontal_Scrolling"), prop("entry_x", "int", 16), prop("entry_y", "int", 136)]
    template["width"], template["height"] = W, H
    template["layers"][0]["data"] = [v for row in g for v in row]
    template["layers"][0]["width"], template["layers"][0]["height"] = W, H
    template["layers"][1]["objects"] = [
        obj(1, "Doorway", "west", 0, 128, 8, 32, [prop("direction", "string", "left"), prop("entry_x", "int", 224), prop("entry_y", "int", 136)]),
        obj(2, "Enemy", "wooden_lift_across", 112, 144, 0, 0),
        obj(3, "Enemy", "wooden_lift_up", 320, 64, 0, 0)]
    (MAPS / "lava_lifts.json").write_text(json.dumps(template, indent=1))
write_sheet()
write_room()
print("wrote gantry_lift.png, lava_lifts.json")
