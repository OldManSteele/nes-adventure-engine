"""Write the Game_Project `games/mage_budget` (task 28.10 part B1): ONE `--game` ROM with every task-28 feature on, so that its RAM, its bank figures and its worst-case frames can be measured.
It is games/game_env (the template's assets, `nesbuild build games/mage_budget --game`) with eight Rooms in one Area, joined by Doorways so that one route walks all of them:
    study_a, study_b, study_c, study_d   (Non_Scrolling, 16 x 13 Metatiles, a Desk each; make_study_world.py)  ->  field (Horizontal_Scrolling, 64 x 13 = 4 screens, a Patrol and a Sine_Flyer)
    ->  cellar (Horizontal_Scrolling, 64 x 13, the Environment `cellar` of kind unlit; make_unlit_world.py)  ->  hub (the template's Non_Scrolling Room)  ->  climb (Vertical_Scrolling, 16 x 40, a Patrol and a Sine_Flyer)
Features: `mana` (max 50, start 30) with the eight spells (make_spell_world.py: weapons, Abilities, hud with weapon_icon, health_bar and mana_bar), the Levitate Ability, `studies` (four Studies),
`saves: true` with every Save_Point off except the Desks. The Starting_State is Room study_a with the Main_Weapon arcane_blast (melee) and all nine Abilities. Exactly one Patrol and one Sine_Flyer per scrolling
Room (no Shooters: two Shooters lag the engine, docs/engineering-notes/task-28/28.5-lights.md).
    .venv/bin/python build_tool/scripts/make_mage_budget.py [--out DIR]       # default: games/mage_budget
It reads games/game_env and the constants of the other generators and writes only the output directory."""
from __future__ import annotations
import argparse
import json
import shutil
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_mana_world as mana_world        # noqa: E402
import make_spell_world as spell_world      # noqa: E402
import make_study_world as study_world      # noqa: E402
import make_unlit_world as unlit_world      # noqa: E402
import trim_room_row                        # noqa: E402
ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "games" / "game_env"
GAME_ID = "mage_budget"
SKY, GROUND, BRICK = 1, 2, 3
FIELD_W, CELLAR_W = 64, 64
ROOMS = ("study_a", "study_b", "study_c", "study_d", "field", "cellar", "hub", "climb")
AREAS = """# One Area Meadow with the eight Rooms (task 28.10 part B1). Palette 2 is the Dim_Palette of the unlit Room `cellar`; palette 3 belongs to the HUD. No save_on_enter: the Desks are the Save_Points.
environments:
  - {name: cellar, kind: unlit}
areas:
  - name: Meadow
    tileset: graphics/tiles.png
    backdrop: 17                  # blue sky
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
    rooms: [%s]
""" % ", ".join(ROOMS)
LINKS = (("study_a", "study_b"), ("study_b", "study_c"), ("study_c", "study_d"), ("study_d", "field"), ("field", "cellar"), ("cellar", "hub"))
ENEMIES = """# One Patrol and one Sine_Flyer (no Shooters), with the spark Sprite (task 28.10 part B1).
enemies:
  - {name: walker, archetype: Patrol, health: 2, contact_damage: 1, speed: 12, sprite: spark}
  - {name: wave, archetype: Sine_Flyer, health: 2, contact_damage: 1, speed: 20, sprite: spark, params: {amplitude: 24, period: 100}}
"""
FLOOR_Y = 176 - 8                                        # a ground Enemy of the 8 px spark stands on the floor of a 13 row Room (top y 176)
CLIMB_FLOOR_Y = 608 - 8                                  # the floor of `climb` (row 38)
def prop(name, kind, value):
    return {"name": name, "type": kind, "value": value}
def enemy(oid, name, x, y):
    return {"id": oid, "class": "Enemy", "name": name, "x": x, "y": y, "width": 0, "height": 0, "visible": True}
def objects_of(doc):
    return next(layer for layer in doc["layers"] if layer["type"] == "objectgroup")["objects"]
def connections() -> str:
    rows = []
    for a, b in LINKS:
        rows.append(f"  - {{room: {a}, doorway: east, to_room: {b}, to_doorway: west}}")
        rows.append(f"  - {{room: {b}, doorway: west, to_room: {a}, to_doorway: east}}")
    rows += ["  - {room: hub, doorway: up, to_room: climb, to_doorway: down}", "  - {room: climb, doorway: down, to_room: hub, to_doorway: up}"]
    return "# The east Doorway of a Room leads to the west Doorway of the next one, and back; hub leads up to climb.\nconnections:\n" + "\n".join(rows) + "\n"
def field_cells() -> list[int]:
    g = unlit_world.grid(FIELD_W, SKY)
    for c0, r in ((6, 8), (18, 6), (30, 8), (42, 6), (52, 8)):
        for c in range(c0, c0 + 4):
            g[r][c] = BRICK
    return [v for row in g for v in row]
def cellar_cells() -> list[int]:
    g = unlit_world.grid(CELLAR_W, unlit_world.ROCK)
    for r in range(0, 11):
        g[r][CELLAR_W - 1] = BRICK
    for r in (9, 10):
        g[r][0] = g[r][CELLAR_W - 1] = SKY                   # both ends open: the west and the east Doorway
    for c0, r in ((5, 8), (14, 6), (23, 8), (31, 6), (40, 8), (49, 6), (56, 8)):
        for c in range(c0, c0 + 4):
            g[r][c] = BRICK
    return [v for row in g for v in row]
def write_mage_budget(out: Path, base: Path = BASE) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(base, out)
    c, m = out / "config", out / "maps"
    (m / "start.json").unlink()
    for i, name in enumerate(study_world.ROOMS):
        doc = study_world.map_doc(i)
        if name == "study_d":                                # study_d leads on to the field
            objects_of(doc).append(study_world.doorway(4, "east", False))
        (m / f"{name}.json").write_text(json.dumps(doc, indent=1) + "\n")
    room = [prop("room_type", "string", "Horizontal_Scrolling"), prop("entry_x", "int", 24), prop("entry_y", "int", 152)]
    field = unlit_world.map_doc(FIELD_W, field_cells(), room, [unlit_world.doorway(1, "west", 0, "left", 224), unlit_world.doorway(2, "east", 16 * FIELD_W - 8, "right", 16),
                                                              enemy(3, "walker", 400, FLOOR_Y), enemy(4, "wave", 640, 100)])
    cellar = unlit_world.map_doc(CELLAR_W, cellar_cells(), room + [prop("environment", "string", "cellar")],
                                 [unlit_world.doorway(1, "west", 0, "left", 16 * FIELD_W - 24), unlit_world.doorway(2, "east", 16 * CELLAR_W - 8, "right", 16)])
    for pr in objects_of(cellar)[-1]["properties"]:          # task 30: the cellar's east Doorway leads into the hub of games/game_env, which is 12 rows already (trim_project below leaves it)
        if pr["name"] == "entry_y":
            pr["value"] = 136
    for name, d in (("field", field), ("cellar", cellar)):
        (m / f"{name}.json").write_text(json.dumps(d, indent=1) + "\n")
    p = m / "hub.json"                                       # the template's hub: its west Doorway now leads to the east end of the cellar
    doc = json.loads(p.read_text())
    for o in objects_of(doc):
        if o["name"] == "west":
            for pr in o["properties"]:
                if pr["name"] == "entry_x":
                    pr["value"] = 16 * CELLAR_W - 24
                if pr["name"] == "entry_y":
                    pr["value"] = 152                        # task 30: in the 13-row cellar's pixels; trim_project below moves it up 16
    p.write_text(json.dumps(doc, indent=1) + "\n")
    p = m / "climb.json"
    doc = json.loads(p.read_text())
    objects_of(doc).extend([enemy(10, "walker", 192, CLIMB_FLOOR_Y), enemy(11, "wave", 160, 520)])
    p.write_text(json.dumps(doc, indent=1) + "\n")
    game = (c / "game.yaml").read_text().replace("id: game_env", f"id: {GAME_ID}")
    studies = "studies:\n" + "".join(f"  - {{room: {r}, name: {n}}}\n" for r, n in study_world.STUDIES)
    (c / "game.yaml").write_text(game.rstrip("\n") + "\n" + mana_world.MANA + studies)
    (c / "areas.yaml").write_text(AREAS)
    (c / "connections.yaml").write_text(connections())
    (c / "abilities.yaml").write_text(spell_world.ABILITIES)
    (c / "weapons.yaml").write_text(spell_world.WEAPONS)
    (c / "items.yaml").write_text(mana_world.ITEMS)
    (c / "projectiles.yaml").write_text(mana_world.PROJECTILES)
    (c / "enemies.yaml").write_text(ENEMIES)
    (c / "starting_state.yaml").write_text(spell_world.STARTING_STATE.replace("room: start\nentry_x: 24\nentry_y: 168", "room: study_a\nentry_x: 24\nentry_y: 152"))
    hud = (c / "hud.yaml").read_text()
    (c / "hud.yaml").write_text(hud[:hud.index("elements:")] + spell_world.HUD_ELEMENTS)
    with (c / "metatiles.yaml").open("a") as f:
        f.write("# The back wall of the unlit Room (cell value 9): the lower ground Tiles, palette 1, no collision.\n  - {name: rock, tiles: [9, 9, 9, 9], palette: 1}\n")
    with (c / "text.yaml").open("a") as f:
        f.write("  msg.levitate: LEVITATE\n" + "\n".join(spell_world.TEXT) + "\n")
    problems = trim_room_row.trim_project(out)               # task 30: the generators above write 13-row Rooms; the 48-pixel HUD_Band needs 12 (the top row goes, everything moves up 16)
    assert not problems, problems
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=None, help="the Game_Project directory (default games/mage_budget)")
    a = ap.parse_args()
    write_mage_budget(a.out or ROOT / "games" / GAME_ID)
if __name__ == "__main__":
    main()
