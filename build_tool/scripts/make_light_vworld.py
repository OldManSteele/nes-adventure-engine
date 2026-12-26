"""Write the Game_Project `games/light_vworld` (task 28.5 part 2B-1): the fixture of the Lights in a Vertical_Scrolling Room and across a Transition_Scroll (R58.4 to R58.6) for test_harness/tests/test_light_vworld.py.
It is games/unlit_world (the template's assets, the plain game ROM `nesbuild build games/light_vworld --game`) with three unlit Rooms of the Area Meadow (all with the map property `environment` = the Environment `cellar`):
  - `start` (Room 0, Horizontal_Scrolling, 48 x 13 Metatiles): back wall `rock`, bricks on the walls and in the air, a Doorway `east` at the right end;
  - `hub`   (Room 1, Non_Scrolling, 16 x 13): back wall `wall` (other Tiles than `rock`, so a picture of one Room is told from the other), a Doorway `west` and a Doorway `up`;
  - `climb` (Room 2, Vertical_Scrolling, 16 x 40): back wall `rock`, bricks and sky patches in the wall, ground on rows 38 and 39 with a gap in column 7 (no ladder: a ladder is palette 2, the Dim_Palette), a Doorway `down` in the gap.
`start` and `hub` join through `east` and `west` (a Transition_Scroll on the horizontal Transition_Axis), `hub` and `climb` through `up` and `down` (a Transition_Scroll on the vertical axis). The Player starts in `climb` on its floor.
lights: {max: 3, max_bytes_per_frame: 1, player_radius: 1}; ground is palette 0, bricks, rock and wall palette 1, sky palette 0, the Dim_Palette is palette 2.
    .venv/bin/python build_tool/scripts/make_light_vworld.py [--out DIR]       # default: games/light_vworld
It reads games/unlit_world and writes only the output directory."""
from __future__ import annotations
import argparse
import json
import shutil
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_unlit_world import H, map_doc, prop
ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "games" / "unlit_world"
GAME_ID = "light_vworld"
SKY, GROUND, BRICK, WALL, ROCK = 1, 2, 3, 6, 9              # the Tiled cell values (the Metatile index plus 1) of config/metatiles.yaml
START_W, HUB_W, CLIMB_H = 48, 16, 40
LIGHTS = "lights: {max: 3, max_bytes_per_frame: 1, player_radius: 1}\n"
AREAS_ROOMS = "rooms: [start, hub, climb]"
CONNECTIONS = """# Which Doorway leads to which, both ways (R11.12). start (Horizontal_Scrolling) and climb (Vertical_Scrolling) connect only through hub (Non_Scrolling), R11.6 and R11.7.
connections:
  - {room: start, doorway: east, to_room: hub, to_doorway: west}
  - {room: hub, doorway: west, to_room: start, to_doorway: east}
  - {room: hub, doorway: up, to_room: climb, to_doorway: down}
  - {room: climb, doorway: down, to_room: hub, to_doorway: up}
"""
STARTING_STATE = "room: climb\nentry_x: 48\nentry_y: 584\nmax_health: 50\nmain_weapon: short_blade\n"
def doorway(oid: int, name: str, x: int, y: int, w: int, h: int, direction: str, entry_x: int, entry_y: int) -> dict:
    return {"id": oid, "class": "Doorway", "name": name, "x": x, "y": y, "width": w, "height": h, "visible": True,
            "properties": [prop("direction", "string", direction), prop("entry_x", "int", entry_x), prop("entry_y", "int", entry_y)]}
def put(g: list[list[int]], c0: int, r0: int, w: int, h: int, v: int) -> None:
    for r in range(r0, r0 + h):
        for c in range(c0, c0 + w):
            g[r][c] = v
def start_room() -> list[int]:
    g = [[ROCK] * START_W for _ in range(H)]
    put(g, 0, 11, START_W, 2, GROUND)
    put(g, 0, 0, 1, 9, BRICK)
    put(g, 0, 9, 1, 2, BRICK)                               # no Doorway on the left
    put(g, START_W - 1, 0, 1, 9, BRICK)                     # rows 9 and 10 of the right edge stay open: the Doorway east
    put(g, START_W - 1, 9, 1, 2, SKY)
    for c0, r in ((5, 8), (14, 6), (23, 8), (31, 6), (40, 8)):
        put(g, c0, r, 4, 1, BRICK)
    for c0 in (9, 18, 27, 36):                              # sky patches (palette 0) in the wall
        put(g, c0, 2, 2, 2, SKY)
    return [v for row in g for v in row]
def hub_room() -> list[int]:
    g = [[WALL] * HUB_W for _ in range(H)]
    put(g, 0, 11, HUB_W, 2, GROUND)
    put(g, 0, 0, 1, 9, BRICK)
    put(g, HUB_W - 1, 0, 1, 11, BRICK)
    put(g, 0, 9, 1, 2, SKY)                                 # the Doorway west
    put(g, 0, 0, HUB_W, 1, BRICK)
    put(g, 7, 0, 1, 1, SKY)                                 # the Doorway up
    put(g, 2, 3, 3, 1, SKY)
    put(g, 9, 5, 3, 2, BRICK)
    return [v for row in g for v in row]
def climb_room() -> list[int]:
    g = [[ROCK] * HUB_W for _ in range(CLIMB_H)]
    put(g, 0, 0, 1, CLIMB_H, BRICK)
    put(g, HUB_W - 1, 0, 1, CLIMB_H, BRICK)
    put(g, 1, 38, HUB_W - 2, 2, GROUND)
    put(g, 7, 38, 1, 2, SKY)                                # the gap of the Doorway down
    for i, r in enumerate(range(35, 1, -3)):                # bricks and sky patches up the wall
        c0 = 2 if i % 2 == 0 else 9
        put(g, c0, r, 4, 1, BRICK)
        put(g, 15 - c0 - 3, r - 1, 2, 1, SKY)
    return [v for row in g for v in row]
def vmap_doc(w: int, h: int, data: list[int], props: list[dict], objects: list[dict]) -> dict:
    doc = map_doc(w, data, props, objects)
    doc["height"] = h
    for layer in doc["layers"]:
        layer["height"] = h
    return doc
def write_light_vworld(out: Path, base: Path = BASE) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(base, out)
    c, m = out / "config", out / "maps"
    for name in ("lit", "unlit"):
        (m / f"{name}.json").unlink()
    text = (c / "game.yaml").read_text().replace("id: unlit_world", f"id: {GAME_ID}")
    (c / "game.yaml").write_text(text.rstrip("\n") + "\n" + LIGHTS)
    areas = (c / "areas.yaml").read_text().replace("rooms: [lit, unlit]", AREAS_ROOMS)
    areas = areas.replace("with two Rooms (task 28.4 part B). The order of `rooms` is the Room index: lit is Room 0, unlit is Room 1.", "with three unlit Rooms (task 28.5 part 2B-1). The order of `rooms` is the Room index: start is Room 0, hub is Room 1, climb is Room 2.")
    (c / "areas.yaml").write_text(areas)
    (c / "connections.yaml").write_text(CONNECTIONS)
    (c / "starting_state.yaml").write_text(STARTING_STATE)
    env = prop("environment", "string", "cellar")
    start = map_doc(START_W, start_room(), [prop("room_type", "string", "Horizontal_Scrolling"), prop("entry_x", "int", 24), prop("entry_y", "int", 152), env],
                    [doorway(1, "east", 16 * START_W - 8, 144, 8, 32, "right", 16, 152)])
    hub = map_doc(HUB_W, hub_room(), [prop("room_type", "string", "Non_Scrolling"), prop("entry_x", "int", 96), prop("entry_y", "int", 152), env],
                  [doorway(1, "west", 0, 144, 8, 32, "left", 16 * START_W - 24, 152), doorway(2, "up", 112, 0, 16, 8, "up", 112, 592)])
    climb = vmap_doc(HUB_W, CLIMB_H, climb_room(), [prop("room_type", "string", "Vertical_Scrolling"), prop("entry_x", "int", 48), prop("entry_y", "int", 584), env],
                     [doorway(1, "down", 112, 16 * CLIMB_H - 8, 16, 8, "down", 112, 24)])
    for name, doc in (("start", start), ("hub", hub), ("climb", climb)):
        (m / f"{name}.json").write_text(json.dumps(doc, indent=1) + "\n")
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=None, help="the Game_Project directory (default games/light_vworld)")
    a = ap.parse_args()
    write_light_vworld(a.out or ROOT / "games" / GAME_ID)
if __name__ == "__main__":
    main()
