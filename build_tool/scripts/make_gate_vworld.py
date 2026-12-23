"""Write the Game_Project `games/gate_vworld` (task 15 part B1): the fixture of an Ability_Gate in a Vertical_Scrolling Room, for the row path of stream.s gate_patch (test_harness/tests/test_gate_vworld.py).
It is games/game_env (the template's three Rooms in the game ROM, `nesbuild build games/gate_vworld --game`) without the desert Environment, with:
  - the Player starting in `climb` (Vertical_Scrolling, 16 x 40 Metatiles) at its floor;
  - the Ability_Gate `v_gate` (Ability Canteen, guards the Doorway `down`) over Room columns 12 and 13, rows 26 and 27: a 32 x 32 pixel rectangle at (192, 416). The four cells hold brick
    (palette 1) in the map, so the closed gate is brick and the open gate is sky (Metatile 0, palette 0); rows 26 and 27 sit in ring slots 26 and 27 of a Direct_Load (page B, the second
    nametable), where slot 26 shares its Attribute byte with slot 25 and slot 27 stands alone.
    .venv/bin/python build_tool/scripts/make_gate_vworld.py [--out DIR]       # default: games/gate_vworld
It reads games/game_env and writes only the output directory."""
from __future__ import annotations
import argparse
import json
import shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "games" / "game_env"
GAME_ID = "gate_vworld"
BRICK = 3                                                   # the Tiled cell value of Metatile brick (index 2 plus 1)
GATE_COLS, GATE_ROWS = (12, 13), (26, 27)
GATE = {"id": 90, "class": "Ability_Gate", "name": "v_gate", "x": 16 * GATE_COLS[0], "y": 16 * GATE_ROWS[0], "width": 32, "height": 32, "visible": True,
        "properties": [{"name": "ability", "type": "string", "value": "Canteen"}, {"name": "guards", "type": "string", "value": "down"}]}
STARTING_STATE = "room: climb\nentry_x: 48\nentry_y: 584\nmax_health: 50\nmain_weapon: short_blade\n"
def write_gate_vworld(out: Path, base: Path = BASE) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(base, out)
    c = out / "config"
    game = (c / "game.yaml").read_text()
    (c / "game.yaml").write_text(game.replace("id: game_env", f"id: {GAME_ID}"))
    areas = (c / "areas.yaml").read_text().splitlines(keepends=True)
    keep = []
    for line in areas:                                      # the drain Environment of game_env is left out
        if line.startswith("# The Environment of the game ROM test") or line.startswith("environments:") or line.startswith("  - {name: desert, kind: drain") or "environment: desert" in line:
            continue
        keep.append(line)
    (c / "areas.yaml").write_text("".join(keep))
    (c / "starting_state.yaml").write_text(STARTING_STATE)
    p = out / "maps" / "climb.json"
    text = p.read_text()
    doc = json.loads(text)
    data = next(layer for layer in doc["layers"] if layer["type"] == "tilelayer")["data"]
    for r in GATE_ROWS:
        for col in GATE_COLS:
            data[r * doc["width"] + col] = BRICK
    next(layer for layer in doc["layers"] if layer["type"] == "objectgroup")["objects"].append(GATE)
    p.write_text(json.dumps(doc, indent=1) + ("\n" if text.endswith("\n") else ""))     # the base file's own ending
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=None, help="the Game_Project directory (default games/gate_vworld)")
    a = ap.parse_args()
    write_gate_vworld(a.out or ROOT / "games" / GAME_ID)
if __name__ == "__main__":
    main()
