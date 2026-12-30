"""Write the Game_Project `games/study_world` (task 28.9): the fixture of the Desk save and the teleport (R59, design 5.25) for test_harness/tests/test_studies_build.py, test_study_world_build.py
and the Engine tests of the Teleport_Menu.
It is games/game_env (the template's assets, the plain game ROM `nesbuild build games/study_world --game`) with four one-screen Studies (Non_Scrolling, 16 x 13 Metatiles) in two Areas:
    Area Meadow: study_a (Room 0), study_b (Room 1)        Area Cave: study_c (Room 2), study_d (Room 3)
each with a Desk (placement `Desk`, x 128, y 152) and a floor at rows 11 and 12. Doorways join a to b, b to c and c to d (the east Doorway of one Room leads to the west Doorway of the next), so the Player walks
from the Meadow into the Cave. game.yaml: `saves: true`, `mana` (max 50, start 20; the three spells and the mana_bar of games/mana_world) and `studies` (a MEADOW GATE, b MEADOW HALL, c CAVE MOUTH, d CAVE DEEP).
Every other Save_Point is off (no `save_on_enter`, no Checkpoint, no `save_on_defeat`, no `save_on_collect`): the Desk is the only place that writes a Save_Record. The Starting_State is Room study_a at x 24.
    .venv/bin/python build_tool/scripts/make_study_world.py [--out DIR]       # default: games/study_world
It reads games/game_env and writes only the output directory."""
from __future__ import annotations
import argparse
import json
import shutil
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_mana_world as mana_world     # noqa: E402  (the spells, projectile and Mana of the Mana fixture)
ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "games" / "game_env"
GAME_ID = "study_world"
SKY, GROUND, BRICK, DESK_CELL = 1, 2, 3, 6                                        # the Tiled cell values (the Metatile index plus 1) of config/metatiles.yaml
W, H = 16, 13
DESK_X, DESK_Y = 128, 152
ROOMS = ("study_a", "study_b", "study_c", "study_d")
STUDIES = (("study_a", "MEADOW GATE"), ("study_b", "MEADOW HALL"), ("study_c", "CAVE MOUTH"), ("study_d", "CAVE DEEP"))
AREAS = """# Two Areas of two one-screen Studies each (task 28.9). Background palette 3 belongs to the HUD, so only palettes 0 to 2 are listed. No Area has save_on_enter: the Desks are the Save_Points (R59.5).
areas:
  - name: Meadow
    tileset: graphics/tiles.png
    backdrop: 17                  # blue sky
    background_palettes:
      - [26, 23, 7]               # palette 0: grass, dirt, dark soil (the ground)
      - [22, 55, 6]               # palette 1: brick red, cream, dark red
      - [1, 12, 15]               # palette 2
    sprite_palettes:
      - [22, 39, 48]              # palette 0: the Player
      - [39, 55, 48]              # palette 1: shots and sparks
      - [26, 42, 48]
      - [18, 33, 48]
    music: theme
    rooms: [study_a, study_b]
  - name: Cave
    tileset: graphics/tiles.png
    backdrop: 1                   # dark blue
    background_palettes:
      - [26, 23, 7]
      - [22, 55, 6]
      - [1, 12, 15]
    sprite_palettes:
      - [22, 39, 48]
      - [39, 55, 48]
      - [26, 42, 48]
      - [18, 33, 48]
    music: theme
    rooms: [study_c, study_d]
"""
CONNECTIONS = """# The east Doorway of a Room leads to the west Doorway of the next one, and back (R11.12).
connections:
  - {room: study_a, doorway: east, to_room: study_b, to_doorway: west}
  - {room: study_b, doorway: west, to_room: study_a, to_doorway: east}
  - {room: study_b, doorway: east, to_room: study_c, to_doorway: west}
  - {room: study_c, doorway: west, to_room: study_b, to_doorway: east}
  - {room: study_c, doorway: east, to_room: study_d, to_doorway: west}
  - {room: study_d, doorway: west, to_room: study_c, to_doorway: east}
"""
STARTING_STATE = "room: study_a\nentry_x: 24\nentry_y: 152\nmax_health: 50\nmain_weapon: arcane_blast\nabilities: [Firebolt, Frost, Thunder]\n"
ABILITIES = "\n".join(ln for ln in mana_world.ABILITIES.splitlines() if "Levitate" not in ln) + "\n"
TEXT = ("title: TEMPLATE GAME\nready: GET READY\ngame_over: GAME OVER\ncontinue: CONTINUE\nend: END\nareas:\n  Meadow: MEADOW\n  Cave: CAVE\nstrings:\n  msg.canteen: CANTEEN\n"
        "  msg.firebolt: FIREBOLT\n  msg.frost: FROST\n  msg.thunder: THUNDER\n")
def prop(name: str, kind: str, value) -> dict:
    return {"name": name, "type": kind, "value": value}
def study_cells() -> list[int]:
    """A floor at rows 11 and 12, a ceiling at row 0 and brick side walls with an opening at rows 9 and 10 (the Doorways)."""
    g = [[SKY] * W for _ in range(H)]
    for r in (11, 12):
        g[r] = [GROUND] * W
    g[0] = [BRICK] * W
    g[10][DESK_X // 16] = DESK_CELL                                 # the Desk is drawn: the non-solid `wall` Metatile (index 5, cell 6) on the floor at the Desk's column, so a human can see where to stand
    for r in range(1, 9):
        g[r][0] = BRICK
        g[r][W - 1] = BRICK
    return [v for row in g for v in row]
def doorway(i: int, name: str, west: bool) -> dict:
    """The `west` Doorway is at x 0 and the Player arrives at the east side of the previous Room; the east one the other way (the Rooms are 256 pixels wide)."""
    return {"id": i, "class": "Doorway", "name": name, "x": 0 if west else 248, "y": 144, "width": 8, "height": 32, "visible": True,
            "properties": [prop("direction", "string", "left" if west else "right"), prop("entry_x", "int", 224 if west else 16), prop("entry_y", "int", 152)]}
def map_doc(index: int) -> dict:
    things = []
    if index > 0:
        things.append(doorway(1, "west", True))
    if index < len(ROOMS) - 1:
        things.append(doorway(2, "east", False))
    things.append({"id": 3, "class": "Desk", "name": "desk", "x": DESK_X, "y": DESK_Y, "width": 0, "height": 0, "visible": True})
    props = [prop("room_type", "string", "Non_Scrolling"), prop("entry_x", "int", 24), prop("entry_y", "int", 152)]
    return {"type": "map", "orientation": "orthogonal", "infinite": False, "width": W, "height": H, "tilewidth": 16, "tileheight": 16, "properties": props,
            "tilesets": [{"firstgid": 1, "source": "metatiles.tsx"}],
            "layers": [{"type": "tilelayer", "name": "metatiles", "width": W, "height": H, "data": study_cells(), "visible": True, "opacity": 1, "x": 0, "y": 0},
                       {"type": "objectgroup", "name": "things", "objects": things, "visible": True, "opacity": 1, "x": 0, "y": 0}]}
def write_study_world(out: Path, base: Path = BASE) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(base, out)
    c, m = out / "config", out / "maps"
    for name in ("start", "climb", "hub"):
        (m / f"{name}.json").unlink()
    studies = "studies:\n" + "".join(f"  - {{room: {r}, name: {n}}}\n" for r, n in STUDIES)
    game = (c / "game.yaml").read_text().replace("id: game_env", f"id: {GAME_ID}")
    (c / "game.yaml").write_text(game.rstrip("\n") + "\n" + mana_world.MANA + studies)
    (c / "areas.yaml").write_text(AREAS)
    (c / "connections.yaml").write_text(CONNECTIONS)
    (c / "abilities.yaml").write_text(ABILITIES)
    (c / "weapons.yaml").write_text(mana_world.WEAPONS)
    (c / "projectiles.yaml").write_text(mana_world.PROJECTILES)
    (c / "starting_state.yaml").write_text(STARTING_STATE)
    (c / "text.yaml").write_text(TEXT)
    hud = (c / "hud.yaml").read_text().rstrip("\n")
    (c / "hud.yaml").write_text(hud + "\n  mana_bar: {x: 12, y: 3, width: 10, height: 1, segment_size: 6, tile: 60}\n")
    for i, name in enumerate(ROOMS):
        (m / f"{name}.json").write_text(json.dumps(map_doc(i), indent=1) + "\n")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import trim_room_row                                                       # task 30: the Rooms above are drawn 13 rows tall, 12 are legal
    problems = trim_room_row.trim_project(out)
    if problems:
        raise SystemExit("trim_room_row: " + "; ".join(problems))
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=None, help="the Game_Project directory (default games/study_world)")
    a = ap.parse_args()
    write_study_world(a.out or ROOT / "games" / GAME_ID)
if __name__ == "__main__":
    main()
