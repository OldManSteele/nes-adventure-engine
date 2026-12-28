"""Task 14.2 part C2b: every Doorway and Door of `games/dust_and_iron` can be walked through (no solid Metatile in its span, on either side, nor in the Player's hitbox at the entry point)."""
from __future__ import annotations
import json
from pathlib import Path
import yaml

PROJECT = Path(__file__).resolve().parents[2] / "games" / "dust_and_iron"
SOLID = {m["name"] for m in yaml.safe_load((PROJECT / "config" / "metatiles.yaml").read_text())["metatiles"] if m.get("collision") in ("solid", "hazard")}
NAMES = [m["name"] for m in yaml.safe_load((PROJECT / "config" / "metatiles.yaml").read_text())["metatiles"]]
HIT_X, HIT_Y, HIT_W, HIT_H = 3, 8, 10, 24             # R48.43 Player hitbox inside its 32-pixel frame


def load(room: str) -> dict:
    d = json.loads((PROJECT / "maps" / f"{room}.json").read_text())
    props = {p["name"]: p["value"] for p in d["properties"]}
    objs = [o for layer in d["layers"] if layer["type"] == "objectgroup" for o in layer["objects"]]
    data = next(layer["data"] for layer in d["layers"] if layer["type"] == "tilelayer")
    return {"w": d["width"], "h": d["height"], "data": data, "props": props, "objs": objs}


def blocked(m: dict, col: int, row: int) -> bool:
    return NAMES[m["data"][row * m["w"] + col] - 1] in SOLID


def cells(m: dict, x0: int, y0: int, w: int, h: int) -> list[tuple[int, int]]:
    return [(c, r) for r in range(y0 // 16, (y0 + h - 1) // 16 + 1) for c in range((x0) // 16, (x0 + w - 1) // 16 + 1)]


def props_of(o: dict) -> dict:
    return {p["name"]: p["value"] for p in o.get("properties", [])}


def test_every_doorway_and_door_span_and_entry_point_is_free_of_solid_metatiles():
    rooms = {p.stem: load(p.stem) for p in (PROJECT / "maps").glob("*.json")}
    cfg = yaml.safe_load((PROJECT / "config" / "connections.yaml").read_text())
    bad = []
    for room, m in rooms.items():
        for o in m["objs"]:
            kind = o.get("class") or o.get("type")
            if kind not in ("Doorway", "Door"):
                continue
            for c, r in cells(m, o["x"], o["y"], o["width"], o["height"]):
                if blocked(m, c, r):
                    bad.append(f"{room}.{o['name']} span cell ({c},{r})")
            p = props_of(o)
            dest = next((x for x in (cfg["connections"] if kind == "Doorway" else cfg["doors"]) if x["room"] == room and x.get("doorway" if kind == "Doorway" else "door") == o["name"]), None)
            assert dest is not None, f"{room}.{o['name']} has no connection"
            to_room = dest["to_room"]
            to_name = dest["to_doorway" if kind == "Doorway" else "to_door"]
            # the Player arrives in `to_room` at the entry point stored on THIS object; the destination's own object span is checked on its own turn
            dm = rooms[to_room]
            ex, ey = p["entry_x"], p["entry_y"]
            for c, r in cells(dm, ex + HIT_X, ey + HIT_Y, HIT_W, HIT_H):
                if blocked(dm, c, r):
                    bad.append(f"{room}.{o['name']} -> {to_room}.{to_name} entry ({ex},{ey}) hitbox cell ({c},{r})")
    assert not bad, bad
