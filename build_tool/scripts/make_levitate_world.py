"""Write the Game_Project `games/levitate_world` (task 28.8): the fixture of the levitate Ability (R57, design 5.23) for test_harness/tests/test_levitate.py and test_levitate_world.py.
It is games/game_env (the template's assets, the plain game ROM `nesbuild build games/levitate_world --game`) with one Room `field` of the Area Meadow (Horizontal_Scrolling, 48 x 13 Metatiles):
a floor at rows 11 and 12, a pit of 7 Metatiles (columns 12 to 18, its floor at row 12) that a full jump cannot cross, and beyond it a ledge two Metatiles higher (rows 9 to 12, columns 19 to 47)
that a Player reaches only by hovering across the pit. The Ability `Levitate` (id 5, 90 frames) is in the Starting_State. No Doorways, no Items placed.
    .venv/bin/python build_tool/scripts/make_levitate_world.py [--out DIR]       # default: games/levitate_world
It reads games/game_env and writes only the output directory."""
from __future__ import annotations
import argparse
import json
import shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "games" / "game_env"
GAME_ID = "levitate_world"
SKY, GROUND, BRICK = 1, 2, 3                                        # the Tiled cell values (the Metatile index plus 1) of config/metatiles.yaml
W, H = 48, 13
PIT_FIRST, PIT_LAST, LEDGE_TOP = 12, 18, 9
FRAMES = 90
AREAS = """# The Area Meadow with one Room (task 28.8). Background palette 3 belongs to the HUD, so only palettes 0 to 2 are listed.
areas:
  - name: Meadow
    tileset: graphics/tiles.png
    backdrop: 17                  # blue sky
    background_palettes:
      - [26, 23, 7]               # palette 0: grass, dirt, dark soil (the ground)
      - [22, 55, 6]               # palette 1: brick red, cream, dark red. A colour of the light row (55) keeps the fade-in of the title test (test_game_screens.py)
      - [1, 12, 15]               # palette 2
    sprite_palettes:
      - [22, 39, 48]              # palette 0: the Player
      - [39, 55, 48]              # palette 1: shots and sparks
      - [26, 42, 48]
      - [18, 33, 48]
    music: theme
    save_on_enter: true
    rooms: [field]
"""
STARTING_STATE = "room: field\nentry_x: 24\nentry_y: 152\nmax_health: 50\nmain_weapon: short_blade\nabilities: [Levitate]\n"
ABILITIES = f"""# The key item of the template (the Item `canteen` grants it) and the hover of task 28.8 (R57): {FRAMES} frames, the second press in the air, held.
abilities:
  - {{name: Canteen, id: 10, effect: key, message: msg.canteen}}
  - {{name: Levitate, id: 5, effect: levitate, params: {{frames: {FRAMES}}}, message: msg.levitate}}
"""
def prop(name: str, kind: str, value) -> dict:
    return {"name": name, "type": kind, "value": value}
def field_room() -> list[int]:
    g = [[SKY] * W for _ in range(H)]
    for r in (11, 12):
        g[r] = [GROUND] * W
    for c in range(PIT_FIRST, PIT_LAST + 1):
        g[11][c] = SKY
    for r in range(LEDGE_TOP, 11):
        for c in range(PIT_LAST + 1, W):
            g[r][c] = GROUND
    for r in range(0, 11):                                  # the side walls
        g[r][0] = BRICK
        g[r][W - 1] = BRICK
    return [v for row in g for v in row]
def map_doc(data: list[int], props: list[dict]) -> dict:
    return {"type": "map", "orientation": "orthogonal", "infinite": False, "width": W, "height": H, "tilewidth": 16, "tileheight": 16, "properties": props,
            "tilesets": [{"firstgid": 1, "source": "metatiles.tsx"}],
            "layers": [{"type": "tilelayer", "name": "metatiles", "width": W, "height": H, "data": data, "visible": True, "opacity": 1, "x": 0, "y": 0},
                       {"type": "objectgroup", "name": "things", "objects": [], "visible": True, "opacity": 1, "x": 0, "y": 0}]}
def write_levitate_world(out: Path, base: Path = BASE) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(base, out)
    c, m = out / "config", out / "maps"
    for name in ("start", "climb", "hub"):
        (m / f"{name}.json").unlink()
    (c / "game.yaml").write_text((c / "game.yaml").read_text().replace("id: game_env", f"id: {GAME_ID}"))
    (c / "areas.yaml").write_text(AREAS)
    (c / "abilities.yaml").write_text(ABILITIES)
    (c / "connections.yaml").write_text("# One Room, no Doorways.\nconnections: []\n")
    (c / "starting_state.yaml").write_text(STARTING_STATE)
    with (c / "text.yaml").open("a") as f:
        f.write("  msg.levitate: LEVITATE\n")
    room = [prop("room_type", "string", "Horizontal_Scrolling"), prop("entry_x", "int", 24), prop("entry_y", "int", 152)]
    (m / "field.json").write_text(json.dumps(map_doc(field_room(), room), indent=1) + "\n")
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=None, help="the Game_Project directory (default games/levitate_world)")
    a = ap.parse_args()
    write_levitate_world(a.out or ROOT / "games" / GAME_ID)
if __name__ == "__main__":
    main()
