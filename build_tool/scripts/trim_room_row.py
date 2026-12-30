"""Task 30.7 (D1 of docs/spec-proposals/taller-hud-band.md): remove one Metatile row from the 13-row Rooms of a Game_Project.

Since task 30 the HUD_Band is 48 pixels tall and a Non_Scrolling or Horizontal_Scrolling Room is 12 Metatiles tall (R10.9, R10.10). This one-time tool
removes the top row (row 0, usually sky or ceiling) of every 13-row Room of a project and moves everything in it up by 16 pixels:
- the Metatile layer loses its first `width` cells;
- every object of the Room moves up 16 pixels; a region that reaches into row 0 is cut at the new top edge (a Doorway with direction `up` stays at y 0);
- the Room's `entry_y` moves up 16;
- the `entry_y` of every Doorway and Door whose destination Room was trimmed moves up 16 (the destination comes from config/connections.yaml);
- the `entry_y` of config/starting_state.yaml moves up 16 when its Room was trimmed.
Vertical_Scrolling Rooms are already at least 24 rows tall and are left as they are, apart from the `entry_y` of their exits into trimmed Rooms.
A point object (an Enemy, an Item, a Checkpoint and so on) inside row 0 has nowhere to go: the tool names it and changes nothing in that project.

Usage: python build_tool/scripts/trim_room_row.py games/<project> [...]   (add --check to only report)
"""
from __future__ import annotations
import json
import sys
from pathlib import Path
import yaml

ROW = 16
OLD_H, NEW_H = 13, 12


def _prop(obj, name):
    for p in obj.get("properties") or []:
        if p["name"] == name:
            return p
    return None


def _rooms(project: Path) -> dict[str, Path]:
    areas = yaml.safe_load((project / "config/areas.yaml").read_text()) or {}
    out = {}
    for a in areas.get("areas") or []:
        for r in a.get("rooms") or []:
            out[r] = project / "maps" / f"{r}.json"
    return out


def _destinations(project: Path) -> dict[tuple[str, str, str], str]:
    path = project / "config/connections.yaml"
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text()) or {}
    out = {}
    for c in data.get("connections") or []:
        out[(c["room"], "Doorway", c["doorway"])] = c["to_room"]
    for c in data.get("doors") or []:
        out[(c["room"], "Door", c["door"])] = c["to_room"]
    return out


def _room_type(d) -> str:
    p = _prop(d, "room_type")
    return p["value"] if p else ""


def trim_project(project: Path, check: bool = False) -> list[str]:
    rooms = _rooms(project)
    maps = {}
    for name, path in rooms.items():
        if path.exists():
            maps[name] = json.loads(path.read_text())
    trimmed = {n for n, d in maps.items() if _room_type(d) != "Vertical_Scrolling" and d["height"] == OLD_H}
    dests = _destinations(project)
    problems: list[str] = []
    for name, d in maps.items():
        cut = name in trimmed
        for layer in d["layers"]:
            if layer["type"] == "tilelayer" and cut:
                if layer["height"] != OLD_H:
                    problems.append(f"{name}: layer {layer.get('name')} is {layer['height']} rows")
                    continue
                layer["data"] = layer["data"][d["width"]:]
                layer["height"] = NEW_H
            if layer["type"] != "objectgroup":
                continue
            for o in layer["objects"]:
                cls = o.get("class") or o.get("type")
                if cut:
                    y, h = o["y"], o.get("height", 0)
                    direction = _prop(o, "direction")
                    if cls == "Doorway" and direction and direction["value"] == "up":
                        pass                                    # stays on the top edge
                    elif y - ROW >= 0:
                        o["y"] = y - ROW
                    elif h and y + h - ROW > 0:
                        o["height"] = y + h - ROW              # cut at the new top edge
                        o["y"] = 0
                    else:
                        problems.append(f"{name}: {cls} {o.get('name')} at y {y} is inside the removed row")
                ey = _prop(o, "entry_y")
                if ey is not None and cls in ("Doorway", "Door"):
                    dest = dests.get((name, cls, o.get("name")))
                    if dest is None:
                        problems.append(f"{name}: {cls} {o.get('name')} has no connection")
                    elif dest in trimmed:
                        ey["value"] = max(0, ey["value"] - ROW)  # an entry on the top edge (through an `up` Doorway) stays on it
        if cut:
            d["height"] = NEW_H
            ey = _prop(d, "entry_y")
            if ey is not None:
                if ey["value"] - ROW < 0:
                    problems.append(f"{name}: entry_y {ey['value']} is inside the removed row")
                else:
                    ey["value"] -= ROW
    state_path = project / "config/starting_state.yaml"
    state_text = None
    if state_path.exists():
        state = yaml.safe_load(state_path.read_text()) or {}
        if state.get("room") in trimmed and "entry_y" in state:
            lines = state_path.read_text().splitlines(keepends=True)
            for i, line in enumerate(lines):
                if line.startswith("entry_y:"):
                    lines[i] = f"entry_y: {max(0, state['entry_y'] - ROW)}" + line[len(f"entry_y: {state['entry_y']}"):]
            state_text = "".join(lines)
    if problems or check:
        return problems
    for name, d in maps.items():
        rooms[name].write_text(json.dumps(d, indent=1) + "\n")
    if state_text is not None:
        state_path.write_text(state_text)
    return []


def main(argv: list[str]) -> int:
    check = "--check" in argv
    status = 0
    for arg in [a for a in argv if not a.startswith("--")]:
        problems = trim_project(Path(arg), check)
        for p in problems:
            print(f"{arg}: {p}")
        status |= bool(problems)
        if not problems and not check:
            print(f"{arg}: trimmed")
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
