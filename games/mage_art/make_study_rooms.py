"""Generates the two study rooms of games/mage (task 29.3) and their Doors: games/mage/maps/study_castle.json and study_fire.json, and the arched Door cells and Door objects in hub.json (castle study) and
cave.json (fire study). Run from the repository root after make_mage_art.py: .venv/bin/python games/mage_art/make_study_rooms.py
Idempotent: it sets the cells and replaces the Door objects it owns (study_door), so it can be run again after the art changes."""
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
KINDS = ("full", "half", "lean", "gap")
W, H = 16, 12
def study(door_col, clutter, shift, swap):
    """A study of 16 x 12 Metatiles: ceiling beam, wooden side walls, shelves on the back wall (kind and palette by a fixed pattern), clutter and the Desk on the row above the floor, a Door in the back wall."""
    g = [[cell("sky")] * W for _ in range(H)]
    for c in range(W):
        g[0][c] = cell("study_beam")
        g[10][c] = cell("study_floor")
        g[11][c] = cell("study_floor_under")
    for r in range(1, 10):
        g[r][0] = g[r][W - 1] = cell("study_wall")
    for r in range(1, 9):
        for c in range(1, W - 1):
            kind = KINDS[(c * 7 + r * 3 + c * r + shift) % 4]
            pal = "a" if (c + r + swap) % 2 == 0 else "b"
            g[r][c] = cell(f"study_shelf_{kind}_{pal}")
    g[8][door_col] = cell("study_door_top")
    g[9][door_col] = cell("study_door_bottom")
    for c, name in clutter.items():
        g[9][c] = cell(name)
    return [v for row in g for v in row]
def prop(name, kind, value):
    return {"name": name, "type": kind, "value": value}
def obj(oid, cls, name, x, y, w, h, props=None):
    o = {"id": oid, "class": cls, "name": name, "x": x, "y": y, "width": w, "height": h, "visible": True}
    if props:
        o["properties"] = props
    return o
def write_room(name, door_col, clutter, shift, swap, back_name, back_entry):
    """`back_name`: the Door's name; `back_entry`: (x, y) in the Room it leads to."""
    template = json.loads((MAPS / "hub.json").read_text())
    template["properties"] = [prop("room_type", "string", "Non_Scrolling"), prop("entry_x", "int", door_col * 16), prop("entry_y", "int", 136), prop("palette", "string", "study_wood")]   # R10.32: the study palette set of areas.yaml
    template["layers"][0]["data"] = study(door_col, clutter, shift, swap)
    template["layers"][1]["objects"] = [
        obj(1, "Door", back_name, door_col * 16, 128, 16, 32, [prop("entry_x", "int", back_entry[0]), prop("entry_y", "int", back_entry[1])]),
        obj(2, "Desk", "desk", 128, 136, 0, 0)]
    (MAPS / f"{name}.json").write_text(json.dumps(template, indent=1))
def edit_door(room, col, row_top, door_x, door_y, name, entry):
    """The arch of a Door (arch_left, arch_right on the row above the trigger region, the two arch sides on its four rows) and the Door object `name`; the entry is the Player's place in the study."""
    path = MAPS / f"{room}.json"
    d = json.loads(path.read_text())
    w = d["width"]
    data = d["layers"][0]["data"]
    data[(row_top - 1) * w + col], data[(row_top - 1) * w + col + 1] = cell("arch_left"), cell("arch_right")
    for r in range(row_top, row_top + 4):
        data[r * w + col], data[r * w + col + 1] = cell("arch_side_left"), cell("arch_side_right")
    objs = [o for o in d["layers"][1]["objects"] if o["name"] != name]
    oid = max(o["id"] for o in objs) + 1
    objs.append(obj(oid, "Door", name, door_x, door_y, 32, 64, [prop("entry_x", "int", entry[0]), prop("entry_y", "int", entry[1])]))
    d["layers"][1]["objects"] = objs
    path.write_text(json.dumps(d, indent=1))
CASTLE_DOOR_COL, FIRE_DOOR_COL = 2, 13
write_room("study_castle", CASTLE_DOOR_COL, {4: "study_books", 6: "study_candle", 8: "study_desk", 10: "study_globe", 12: "study_scrolls"}, 0, 0, "hub_door", (24, 136))
write_room("study_fire", FIRE_DOOR_COL, {3: "study_cauldron", 5: "study_scrolls", 8: "study_desk", 10: "study_candle", 11: "study_books"}, 2, 1, "cave_door", (168, 136))
edit_door("hub", 1, 6, 16, 96, "study_door", (CASTLE_DOOR_COL * 16, 136))
edit_door("cave", 10, 6, 160, 96, "study_door", (FIRE_DOOR_COL * 16, 136))
print("wrote study_castle, study_fire; doors in hub and cave")
