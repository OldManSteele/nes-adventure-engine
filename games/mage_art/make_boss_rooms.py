"""Generates the boss room and the pedestal room of games/mage (task 29.4, the first Boss) and the east exit of Room cave:
games/mage/maps/boss_fire.json, tome_room.json, and the Doorway `east` in cave.json. Run from the repository root: .venv/bin/python games/mage_art/make_boss_rooms.py
Idempotent: it rewrites the two rooms, and replaces the Doorway it owns in cave.json. Only Metatiles that exist already are used (no new tiles)."""
import json
from pathlib import Path
import yaml
ROOT = Path(__file__).resolve().parents[2]
MAGE = ROOT / "games" / "mage"
MAPS = MAGE / "maps"
names = [m["name"] for m in yaml.safe_load((MAGE / "config" / "metatiles.yaml").read_text())["metatiles"]]
def cell(name):
    """The Tiled cell value of a Metatile: its place in metatiles.yaml plus 1."""
    return names.index(name) + 1
W, H = 16, 12
def prop(name, kind, value):
    return {"name": name, "type": kind, "value": value}
def obj(oid, cls, name, x, y, w, h, props=None):
    o = {"id": oid, "class": cls, "name": name, "x": x, "y": y, "width": w, "height": h, "visible": True}
    if props:
        o["properties"] = props
    return o
def shell(east_open):
    """A 16 x 12 hall: brick ceiling and walls, the dark back wall, a ground floor; the Doorways are the two gaps in rows 8 and 9 of the side walls (the east one only when `east_open`)."""
    g = [[cell("wall")] * W for _ in range(H)]
    for c in range(W):
        g[0][c] = cell("brick")
        g[10][c] = g[11][c] = cell("ground")
    for r in range(1, 8):
        g[r][0] = g[r][W - 1] = cell("brick")
    if not east_open:
        for r in (8, 9):
            g[r][W - 1] = cell("brick")
    return g
def columns(g, cols):
    for c in cols:
        g[1][c] = cell("column_capital")
        for r in range(2, 9):
            g[r][c] = cell("column_shaft")
        g[9][c] = cell("column_base")
def write_room(name, grid, things):
    template = json.loads((MAPS / "hub.json").read_text())
    template["properties"] = [prop("room_type", "string", "Non_Scrolling"), prop("entry_x", "int", 16), prop("entry_y", "int", 136)]
    template["layers"][0]["data"] = [v for row in grid for v in row]
    template["layers"][1]["objects"] = things
    (MAPS / f"{name}.json").write_text(json.dumps(template, indent=1))
def doorway(oid, name, direction, x, entry_x):
    return obj(oid, "Doorway", name, x, 128, 8, 32, [prop("direction", "string", direction), prop("entry_x", "int", entry_x), prop("entry_y", "int", 136)])
# The boss room: two columns, four torches, the Doorways west (back to the cave) and east (to the tome room). The Boss stands at the right, facing the Player who comes in at the left.
g = shell(east_open=True)
columns(g, (3, 12))
for c in (6, 9):
    g[3][c] = cell("torch")
write_room("boss_fire", g, [
    doorway(1, "west", "left", 0, 736),
    doorway(2, "east", "right", 248, 16),
    obj(3, "Boss", "pyromancer", 184, 128, 0, 0)])
# The tome room: a two-step pedestal of brick in the middle (4 Metatiles wide at the bottom, 2 on top), a torch on each side, a Doorway west (back to the boss room) and one east (the moving
# platforms of Room lava_lifts, R65, 2026-12). The Item sits above the top step.
g = shell(east_open=True)
for c in (3, 12):
    columns(g, (c,))
for c in (5, 10):
    g[4][c] = cell("torch")
for c in range(6, 10):
    g[9][c] = cell("brick")
for c in (7, 8):
    g[8][c] = cell("brick")
write_room("tome_room", g, [
    doorway(1, "west", "left", 0, 224),
    obj(2, "Item", "fire_tome", 124, 112, 0, 0),
    doorway(3, "east", "right", 248, 16)])
# The cave's way on: a Doorway in the east edge (the last two rows of the east wall are open already) and a clear floor to it.
path = MAPS / "cave.json"
d = json.loads(path.read_text())
for r in (8, 9):                                # the two brick posts under the roof at the east end (columns 41 and 45) blocked the way to the Doorway: they become back wall, the roof stays as a shelf
    for c in (41, 45):
        d["layers"][0]["data"][r * d["width"] + c] = cell("wall")
objs = [o for o in d["layers"][1]["objects"] if o["name"] != "east"]
objs.append(doorway(max(o["id"] for o in objs) + 1, "east", "right", 760, 16))
d["layers"][1]["objects"] = objs
path.write_text(json.dumps(d, indent=1))
print("wrote boss_fire, tome_room; Doorway east in cave")
