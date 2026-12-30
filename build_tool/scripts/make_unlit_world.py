"""Write the Game_Project `games/unlit_world` (task 28.4 part B): the fixture of an unlit Room (Environment kind `unlit`, R58.1, R58.2) for test_harness/tests/test_unlit_world.py.
It is games/game_env (the template's assets, the plain game ROM `nesbuild build games/unlit_world --game`) with two Rooms of the Area Meadow instead of the template's three:
  - `lit`   (Horizontal_Scrolling, 32 x 13 Metatiles, the smallest width): the Player starts on its ground; ground is palette 0, brick palette 1; the east Doorway leads to `unlit`;
  - `unlit` (Horizontal_Scrolling, 64 x 13 Metatiles): the same ground and bricks, a back wall of the new Metatile `rock` (opaque dirt Tiles, palette 1, no collision: an opaque Tile hides the shared backdrop colour, which a Dim_Palette cannot darken), and no Metatile of palette 2 or 3.
    Its map property `environment` names the Environment `cellar` (areas.yaml, kind unlit), so the Build_Tool stores the dim twins (palette 2, a dark Dim_Palette) in its map.
The two Rooms are joined both ways by a Transition_Scroll (the same Area, both Horizontal_Scrolling, the Transition_Axis is the Scroll_Axis). No gates, no Items placed.
    .venv/bin/python build_tool/scripts/make_unlit_world.py [--out DIR]       # default: games/unlit_world
It reads games/game_env and writes only the output directory."""
from __future__ import annotations
import argparse
import json
import shutil
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "games" / "game_env"
GAME_ID = "unlit_world"
SKY, GROUND, BRICK, WALL, ROCK = 1, 2, 3, 6, 9                      # the Tiled cell values (the Metatile index plus 1) of config/metatiles.yaml; ROCK is added below
LIT_W, UNLIT_W, H = 32, 64, 13
AREAS = """# The Area Meadow with two Rooms (task 28.4 part B). The order of `rooms` is the Room index: lit is Room 0, unlit is Room 1.
# Background palette 3 belongs to the HUD, so only palettes 0 to 2 are listed. Palette 2 is the Dim_Palette of the unlit Rooms (R58.1): three very dark colours, so that the same
# Tiles look dim there. The Environment `cellar` is named by the map property `environment` of the Room `unlit`.
environments:
  - {name: cellar, kind: unlit}
areas:
  - name: Meadow
    tileset: graphics/tiles.png
    backdrop: 17                  # blue sky
    background_palettes:
      - [26, 23, 7]               # palette 0: grass, dirt, dark soil (the ground)
      - [22, 55, 6]               # palette 1: brick red, cream, dark red (bricks and the wall pattern). A colour of the light row (55) keeps the fade-in of the title test (test_game_screens.py): the band shows when the Playfield does
      - [1, 12, 15]               # palette 2: the Dim_Palette (dark blue, dark teal and black)
    sprite_palettes:
      - [22, 39, 48]              # palette 0: the Player
      - [39, 55, 48]              # palette 1: shots and sparks
      - [26, 42, 48]
      - [18, 33, 48]
    music: theme
    save_on_enter: true
    rooms: [lit, unlit]
"""
CONNECTIONS = """# Which Doorway leads to which, both ways (R11.12). lit and unlit are both Horizontal_Scrolling and the Doorways are on the horizontal axis: a Transition_Scroll (the same Area).
connections:
  - {room: lit, doorway: east, to_room: unlit, to_doorway: west}
  - {room: unlit, doorway: west, to_room: lit, to_doorway: east}
"""
STARTING_STATE = "room: lit\nentry_x: 24\nentry_y: 152\nmax_health: 50\nmain_weapon: short_blade\n"
def prop(name: str, kind: str, value) -> dict:
    return {"name": name, "type": kind, "value": value}
def doorway(oid: int, name: str, x: int, direction: str, entry_x: int) -> dict:
    return {"id": oid, "class": "Doorway", "name": name, "x": x, "y": 144, "width": 8, "height": 32, "visible": True,
            "properties": [prop("direction", "string", direction), prop("entry_x", "int", entry_x), prop("entry_y", "int", 152)]}
def grid(w: int, fill: int) -> list[list[int]]:
    g = [[fill] * w for _ in range(H)]
    for r in (11, 12):
        g[r] = [GROUND] * w
    for r in range(0, 11):                                  # the side walls; rows 9 and 10 stay open for a Doorway
        if r < 9:
            g[r][0] = g[r][w - 1] = BRICK
    return g
def lit_room() -> list[int]:
    g = grid(LIT_W, SKY)
    for c in (2, 3, 20, 21):
        for r in range(1, 5):
            g[r][c] = WALL
    for r in (9, 10):
        g[r][0] = SKY
    for c in range(5, 9):
        g[8][c] = BRICK
    for c in range(24, 29):
        g[6][c] = BRICK
    return [v for row in g for v in row]
def unlit_room() -> list[int]:
    g = grid(UNLIT_W, ROCK)
    for r in range(0, 11):                                  # the wall pattern fills the picture; the doorway column stays open
        g[r][UNLIT_W - 1] = BRICK
    for r in (9, 10):
        g[r][0] = SKY
        g[r][UNLIT_W - 1] = BRICK
    for c0, r in ((5, 8), (14, 6), (23, 8), (31, 6), (40, 8), (49, 6), (56, 8)):
        for c in range(c0, c0 + 4):
            g[r][c] = BRICK
    return [v for row in g for v in row]
def map_doc(w: int, data: list[int], props: list[dict], objects: list[dict]) -> dict:
    return {"type": "map", "orientation": "orthogonal", "infinite": False, "width": w, "height": H, "tilewidth": 16, "tileheight": 16, "properties": props,
            "tilesets": [{"firstgid": 1, "source": "metatiles.tsx"}],
            "layers": [{"type": "tilelayer", "name": "metatiles", "width": w, "height": H, "data": data, "visible": True, "opacity": 1, "x": 0, "y": 0},
                       {"type": "objectgroup", "name": "things", "objects": objects, "visible": True, "opacity": 1, "x": 0, "y": 0}]}
def write_unlit_world(out: Path, base: Path = BASE) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(base, out)
    c, m = out / "config", out / "maps"
    for name in ("start", "climb", "hub"):
        (m / f"{name}.json").unlink()
    (c / "game.yaml").write_text((c / "game.yaml").read_text().replace("id: game_env", f"id: {GAME_ID}"))
    with (c / "metatiles.yaml").open("a") as f:
        f.write("# Task 28.4 part B: the back wall of the unlit Room (cell value 9): the lower ground Tiles, palette 1, no collision.\n  - {name: rock, tiles: [9, 9, 9, 9], palette: 1}\n")
    (c / "areas.yaml").write_text(AREAS)
    (c / "connections.yaml").write_text(CONNECTIONS)
    (c / "starting_state.yaml").write_text(STARTING_STATE)
    room = [prop("room_type", "string", "Horizontal_Scrolling"), prop("entry_x", "int", 24), prop("entry_y", "int", 152)]
    lit = map_doc(LIT_W, lit_room(), room, [doorway(1, "east", 16 * LIT_W - 8, "right", 16)])
    unlit = map_doc(UNLIT_W, unlit_room(), room + [prop("environment", "string", "cellar")], [doorway(1, "west", 0, "left", 16 * LIT_W - 24)])
    for name, doc in (("lit", lit), ("unlit", unlit)):
        (m / f"{name}.json").write_text(json.dumps(doc, indent=1) + "\n")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import trim_room_row                                                       # task 30: the Rooms above are drawn 13 rows tall, 12 are legal
    problems = trim_room_row.trim_project(out)
    if problems:
        raise SystemExit("trim_room_row: " + "; ".join(problems))
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=None, help="the Game_Project directory (default games/unlit_world)")
    a = ap.parse_args()
    write_unlit_world(a.out or ROOT / "games" / GAME_ID)
if __name__ == "__main__":
    main()
