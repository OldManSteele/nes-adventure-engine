"""Write the Game_Project `games/light_world` (task 28.5 part 1): the fixture of the Lights (R58.1 to R58.6) for test_harness/tests/test_light_world.py.
It is games/unlit_world (the template's assets, the plain game ROM `nesbuild build games/light_world --game`) with one Room of the Area Meadow, `dark` (Horizontal_Scrolling, 64 x 13 Metatiles), whose map property
`environment` names the Environment `cellar` (kind unlit), and a `lights` entry in game.yaml (max 3, max_bytes_per_frame 1, player_radius 1). The Player starts on its ground; ground is palette 0, bricks and the
wall pattern palette 1, so a cell inside a Light shows palette 0 or 1 and every other cell palette 2. No gates, no Items placed. Part 2 adds a lit Room and a Vertical_Scrolling Room.
    .venv/bin/python build_tool/scripts/make_light_world.py [--out DIR]       # default: games/light_world
It reads games/unlit_world and writes only the output directory."""
from __future__ import annotations
import argparse
import json
import shutil
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_unlit_world as base_world
from make_unlit_world import H, UNLIT_W, map_doc, prop, unlit_room
ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "games" / "unlit_world"
GAME_ID = "light_world"
LIGHTS = "lights: {max: 3, max_bytes_per_frame: 1, player_radius: 1}\n"
def write_light_world(out: Path, base: Path = BASE) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(base, out)
    c, m = out / "config", out / "maps"
    for name in ("lit", "unlit"):
        (m / f"{name}.json").unlink()
    text = (c / "game.yaml").read_text().replace("id: unlit_world", f"id: {GAME_ID}")
    (c / "game.yaml").write_text(text.rstrip("\n") + "\n" + LIGHTS)
    areas = (c / "areas.yaml").read_text().replace("rooms: [lit, unlit]", "rooms: [dark]").replace("with two Rooms (task 28.4 part B). The order of `rooms` is the Room index: lit is Room 0, unlit is Room 1.", "with one unlit Room (task 28.5 part 1).")
    (c / "areas.yaml").write_text(areas)
    (c / "connections.yaml").write_text("connections: []\n")
    (c / "starting_state.yaml").write_text("room: dark\nentry_x: 24\nentry_y: 152\nmax_health: 50\nmain_weapon: short_blade\n")
    room = [prop("room_type", "string", "Horizontal_Scrolling"), prop("entry_x", "int", 24), prop("entry_y", "int", 152), prop("environment", "string", "cellar")]
    data = unlit_room()
    w = UNLIT_W
    for r in (9, 10):                      # no Doorway in this Room: close the openings of the side walls
        data[r * w] = data[r * w + w - 1] = 3
    (m / "dark.json").write_text(json.dumps(map_doc(w, data, room, []), indent=1) + "\n")
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=None, help="the Game_Project directory (default games/light_world)")
    a = ap.parse_args()
    write_light_world(a.out or ROOT / "games" / GAME_ID)
if __name__ == "__main__":
    main()
