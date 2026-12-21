"""Write a randomly generated tour: a Game_Project of 10 Rooms in 2 Areas, made from a seed (`make_random_tour.py --seed N --out games/tour_rN`).

The same seed gives byte-identical files. It reuses the helpers of make_template.py (Grid, tiled_map, the Metatiles, the pictures, the songs) and never writes
games/template or games/tour. The Rooms follow the rules of the 9.6 guide (see docs/engineering-notes/task-09/9.6-tour.md). Every Room is checked by a host-side
conservative grid model of the Player's movement (`check_room`): from every Entry_Position of the Room, every Doorway and Door of the Room can be reached.
A Room whose layout fails the check is made again with the next sub-seed, so the result stays deterministic.
"""
from __future__ import annotations

import argparse
import json
import random
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_template as mt                                                  # noqa: E402
from make_template import BRICK, DOOR_BOTTOM, DOOR_TOP, GROUND, PLANK, SKY, SPIKES, WALL, Grid, tiled_map   # noqa: E402

ROOT = mt.ROOT
H, V, N = "H", "V", "N"
TYPE_NAME = {H: "Horizontal_Scrolling", V: "Vertical_Scrolling", N: "Non_Scrolling"}
PORTS = {H: ("left", "right"), V: ("up", "down"), N: ("left", "right", "up", "down")}
OPP = {"left": "right", "right": "left", "up": "down", "down": "up"}
DOORWAY_NAME = {"left": "west", "right": "east", "up": "up", "down": "down"}
H_WIDTHS = (32, 48, 64)           # multiples of 16: a Non_Scrolling Room entered sideways keeps origin 0, 15 or 16 (9.2 decision, no TX_BAD_PHASE on the same axis)
V_HEIGHTS = (27, 31)              # odd (ledges every 2 rows end at row 3), at least 26 (R10.26); heights 27 and 31 as in the 9.2 shaft limit analysis are not guaranteed phase-safe
ROOMS_PER_TOUR = 10
# (backdrop, three background palettes): readable NES colours; the HUD palette comes from hud.yaml, unchanged
THEMES = {
    "Meadow": (17, [[26, 23, 7], [22, 39, 6], [55, 23, 7]]),
    "Canyon": (23, [[39, 23, 8], [6, 22, 7], [55, 39, 23]]),
    "Cave": (1, [[44, 28, 12], [22, 39, 6], [48, 16, 0]]),
    "Dusk": (19, [[26, 10, 7], [38, 22, 6], [56, 40, 24]]),
}
SPRITE_PALETTES = "      - [22, 39, 48]              # palette 0: the Player\n      - [39, 55, 48]              # palette 1: shots and sparks\n      - [26, 42, 48]\n      - [18, 33, 48]\n"
# ----------------------------------------------------------------------------------------------------------- the conservative movement model
SOLID_KINDS = (GROUND, BRICK)
STAND_MAX_UP_ROW = 2              # a Full_Jump (38.25 px) from a standing row <= 2 puts the head into the 8-pixel region of an up Doorway
JUMP_DC = {0: 3, 1: 2, 2: 1}      # columns a jump may cross for a rise of 0, 1, 2 Metatiles (the Full_Jump covers 54 px level, 42 px at 16 px up, 39 px at 32 px up; 16 px margin kept)


class Model:
    def __init__(self, doc: dict):
        self.w, self.h = doc["width"], doc["height"]
        data = doc["layers"][0]["data"]
        self.cells = [[data[r * self.w + c] - 1 for c in range(self.w)] for r in range(self.h)]

    def kind(self, r: int, c: int) -> int:
        if c < 0 or c >= self.w or r >= self.h:
            return GROUND
        return SKY if r < 0 else self.cells[r][c]

    def free(self, r: int, c: int) -> bool:                         # a body cell: not solid, not a hazard
        return self.kind(r, c) not in SOLID_KINDS and self.kind(r, c) != SPIKES

    def body_free(self, r: int, c: int) -> bool:                    # the 24-pixel Player needs two Metatile rows (conservative)
        return self.free(r, c) and self.free(r - 1, c)

    def supported(self, r: int, c: int) -> bool:
        return self.kind(r + 1, c) in SOLID_KINDS + (PLANK,)

    def standing(self, r: int, c: int) -> bool:
        return 0 <= c < self.w and 0 <= r < self.h and self.body_free(r, c) and self.supported(r, c)

    def land(self, r: int, c: int, start: int) -> tuple[int, int] | None:      # fall in column c from body row `start` to the first support
        rr = start
        while True:
            if not self.body_free(rr, c):
                return None
            if self.supported(rr, c):
                return (rr, c)
            rr += 1

    def moves(self, r: int, c: int) -> list[tuple[int, int]]:
        out = []
        for d in (-1, 1):                                           # walk, or walk off an edge and fall
            if 0 <= c + d < self.w and self.body_free(r, c + d):
                t = self.land(r, c + d, r)
                if t:
                    out.append(t)
        if self.kind(r + 1, c) == PLANK:                            # Drop_Through
            t = self.land(r + 1, c, r + 1)
            if t:
                out.append(t)
        for d in (-1, 1):
            for dc in range(2, 4):                                  # a level jump across a gap or a one-Metatile obstacle, then the fall
                c2 = c + d * dc
                if 0 <= c2 < self.w and self.body_free(r, c2) and all(self.free(rr, x) for x in range(c + d, c2, d) for rr in (r - 2, r - 1)):
                    t = self.land(r, c2, r)
                    if t:
                        out.append(t)
            for rise in (1, 2):                                     # a jump up onto a surface 16 or 32 px higher
                r2 = r - rise
                for dc in range(0, JUMP_DC[rise] + 1):
                    c2 = c + d * dc
                    if not (0 <= c2 < self.w and self.standing(r2, c2)):
                        continue
                    if not all(self.free(rr, c) for rr in range(r2 - 1, r + 1)):
                        continue
                    if all(self.free(rr, x) for x in range(c + d, c2, d) for rr in range(r2 - 1, r2 + 1)):
                        out.append((r2, c2))
        return out

    def reach(self, r: int, c: int) -> set[tuple[int, int]]:
        seen, todo = {(r, c)}, [(r, c)]
        while todo:
            for t in self.moves(*todo.pop()):
                if t not in seen:
                    seen.add(t)
                    todo.append(t)
        return seen


def _prop(o: dict, name: str):
    return next(p["value"] for p in o["properties"] if p["name"] == name)


def cell_of_entry(x: int, y: int) -> tuple[int, int]:
    """The standing cell (row of the feet minus one, column) of an Entry_Position: the 16 by 24 frame is Metatile aligned."""
    assert x % 16 == 0 and (y + 24) % 16 == 0, f"entry ({x}, {y}) is not grid aligned"
    return ((y + 24) // 16 - 1, x // 16)


def check_room(doc: dict, entries: list[tuple[int, int]], every_ledge: bool = True) -> list[str]:
    """Problems of one Room: an Entry_Position that is not a standing cell, a Doorway or Door that an entry cannot reach, a plank ledge that is out of reach."""
    m, problems = Model(doc), []
    things = doc["layers"][1]["objects"]
    for ex, ey in entries:
        try:
            r0, c0 = cell_of_entry(ex, ey)
        except AssertionError as e:
            problems.append(str(e))
            continue
        if not m.standing(r0, c0):
            problems.append(f"entry ({ex}, {ey}) is not a standing cell")
            continue
        seen = m.reach(r0, c0)
        for o in things:
            k = o["x"] // 16
            if o["class"] == "Door":
                ok = (o["y"] // 16 + 1, k) in seen
            else:
                d = _prop(o, "direction")
                rows = range(o["y"] // 16, (o["y"] + o["height"] - 1) // 16 + 1)
                if d == "left":
                    ok = any((r, 0) in seen and (r in rows or r - 1 in rows) for r in range(m.h))
                elif d == "right":
                    ok = any((r, m.w - 1) in seen and (r in rows or r - 1 in rows) for r in range(m.h))
                elif d == "up":
                    ok = any(rr <= STAND_MAX_UP_ROW and c == k and all(m.free(q, k) for q in range(0, rr)) for (rr, c) in seen)
                else:
                    ok = any(c == k and m.kind(rr + 1, k) == PLANK and rr + 1 == m.h - 2 and m.kind(m.h - 1, k) == SKY for (rr, c) in seen)
            if not ok:
                problems.append(f"entry ({ex}, {ey}): {o['name']} is not reachable")
        if every_ledge:
            for r in range(m.h):
                for c in range(m.w):
                    if m.kind(r + 1, c) == PLANK and m.standing(r, c) and (r, c) not in seen:
                        problems.append(f"entry ({ex}, {ey}): the plank at row {r + 1}, column {c} is out of reach")
                        break
    return problems


# ----------------------------------------------------------------------------------------------------------- the topology
def make_topology(rng: random.Random) -> dict | None:
    """Ten Rooms as a tree whose edges are Doorway pairs; each Room's ports decide what it may meet (a Horizontal Room has only left and right, a Vertical only up and down)."""
    types = [rng.choice((H, N))]
    edges: list[tuple[int, str, int, str]] = []                    # (room, port, other room, other port)
    used = {0: set()}
    while len(types) < ROOMS_PER_TOUR:
        open_ports = [(i, p) for i, t in enumerate(types) for p in PORTS[t] if p not in used[i]]
        i, p = rng.choice(open_ports)
        t = rng.choice([t for t in (H, V, N) if OPP[p] in PORTS[t]])
        j = len(types)
        types.append(t)
        used[j] = {OPP[p]}
        used[i].add(p)
        edges.append((i, p, j, OPP[p]))
    if not (H in types and V in types and 3 <= types.count(N) <= 5):
        return None
    adj = {i: [] for i in range(len(types))}
    for a, _p, b, _q in edges:
        adj[a].append(b)
        adj[b].append(a)

    def side(cut: tuple[int, int], start: int) -> list[int]:       # the Rooms on `start`'s side of the cut edge, in breadth-first order
        order, seen = [start], {start}
        k = 0
        while k < len(order):
            for n in adj[order[k]]:
                if n not in seen and {order[k], n} != set(cut):
                    seen.add(n)
                    order.append(n)
            k += 1
        return order

    cuts = []
    for a, p, b, q in edges:
        sa = side((a, b), 0)
        if 3 <= len(sa) <= ROOMS_PER_TOUR - 3:
            cuts.append((a, p, b, q, sa))
    if not cuts:
        return None
    a, p, b, q, sa = rng.choice(cuts)
    inside = set(sa)
    first = sa
    rest_start = b if a in inside else a
    second = side((a, b), rest_start)
    area_of = {i: 0 for i in first}
    area_of.update({i: 1 for i in second})
    order = first + second                                          # Room index k is order[k]; Room 0 is first[0] == 0
    assert order[0] == 0
    index = {old: new for new, old in enumerate(order)}
    return {"types": [types[o] for o in order], "area": [area_of[o] for o in order],
            "edges": [(index[a1], p1, index[b1], q1) for a1, p1, b1, q1 in edges], "join": (index[a], index[b])}


def add_doors(rng: random.Random, topo: dict) -> bool:
    """One or two interior Door pairs, each inside one Area, between Rooms that have a floor and no stair (no up Doorway)."""
    ports = {i: set() for i in range(ROOMS_PER_TOUR)}
    for a, p, b, q in topo["edges"]:
        ports[a].add(p)
        ports[b].add(q)
    cand = [i for i, t in enumerate(topo["types"]) if t in (H, N) and "up" not in ports[i]]
    doors, taken = [], set()
    for _ in range(rng.choice((1, 2))):
        pairs = [(a, b) for a in cand for b in cand if a < b and topo["area"][a] == topo["area"][b] and a not in taken and b not in taken]
        if not pairs:
            break
        a, b = rng.choice(pairs)
        doors.append((a, b))
        taken |= {a, b}
    topo["doors"] = doors
    return bool(doors)


def make_specs(seed: int) -> tuple[list[dict], dict]:
    for n in range(1000):
        rng = random.Random(f"{seed}:topology:{n}")
        topo = make_topology(rng)
        if topo and add_doors(rng, topo):
            break
    else:
        raise RuntimeError("no topology found")
    specs = []
    for i, t in enumerate(topo["types"]):
        s = {"i": i, "type": t, "area": topo["area"][i], "ports": {}, "door": None, "name": f"{t.lower()}{i}",
             "w": rng.choice(H_WIDTHS) if t == H else 16, "h": 13 if t != V else rng.choice(V_HEIGHTS), "holes": {}, "door_col": None}
        specs.append(s)
    for a, p, b, q in topo["edges"]:
        specs[a]["ports"][p] = (b, q)
        specs[b]["ports"][q] = (a, p)
    for _attempt in range(100):                                     # one hole column per up/down pair: both Rooms' holes line up in x
        for s in specs:
            s["holes"] = {}
        for a, p, b, q in topo["edges"]:
            if p not in ("up", "down"):
                continue
            ok = [c for c in range(3, 13) if all(specs[i]["type"] != N or abs(c - specs[i]["holes"].get(OPP[port], -9)) >= 3
                                                 for i, port in ((a, p), (b, q)))]
            if not ok:
                break
            specs[a]["holes"][p] = specs[b]["holes"][q] = rng.choice(ok)
        else:
            break
    else:
        raise RuntimeError("no hole columns found")
    for a, b in topo["doors"]:
        specs[a]["door"], specs[b]["door"] = b, a
        for s in (specs[a], specs[b]):
            lo, hi = (8, s["w"] - 9) if s["type"] == H else (4, 11)
            while True:
                dc = rng.randint(lo, hi)
                if s["type"] == H or "down" not in s["holes"] or abs(dc - s["holes"]["down"]) >= 3:
                    break
            s["door_col"] = dc
    return specs, topo


def arrival(spec: dict, port: str) -> tuple[int, int]:
    """Where the Player stands after arriving in `spec` through its `port` Doorway (flush against the Doorway, on the floor or on the plank)."""
    if port == "left":
        return (16, 152)
    if port == "right":
        return (16 * spec["w"] - 32, 152)
    if port == "up":
        return (16 * spec["holes"]["up"], 24)
    return (16 * spec["holes"]["down"], 16 * (spec["h"] - 2) - 24)


def room_entries(spec: dict, specs: list[dict]) -> list[tuple[int, int]]:
    e = [arrival(spec, p) for p in spec["ports"]]
    if spec["door"] is not None:
        e.append((16 * spec["door_col"], 152))
    return e


# ----------------------------------------------------------------------------------------------------------- the Rooms
def chain(rng: random.Random, g: Grid, rows: list[int], lo: int, hi: int, top_cover: int | None = None, avoid: range | None = None) -> None:
    """Plank ledges on `rows` (listed from the lowest up), each overlapping the one below by at least one column, inside columns lo..hi. With `top_cover` the
    topmost ledge includes that column (built from the top down)."""
    spans: list[tuple[int, int]] = []
    for k, _row in enumerate(reversed(rows)):
        length = rng.randint(3, 5)
        if k == 0:
            s = rng.randint(max(lo, top_cover - length + 1), min(top_cover, hi - length + 1)) if top_cover is not None else rng.randint(lo, hi - length + 1)
        else:
            ps, pl = spans[-1]
            s = rng.randint(max(lo, ps - length + 1), min(ps + pl - 1, hi - length + 1))
        spans.append((s, length))
    for row, (s, length) in zip(reversed(rows), spans):
        g.hline(row, s, s + length - 1, PLANK)


def layout_h(rng: random.Random, spec: dict) -> Grid:
    w = spec["w"]
    g = Grid(w, 13)
    for c in range(rng.randint(2, 5), w - 4, rng.choice((6, 8, 10))):
        for r in range(1, rng.randint(2, 4) + 1):
            g.put(r, c, WALL)
            g.put(r, c + 1, WALL)
    g.hline(11, 0, w - 1, GROUND)
    g.hline(12, 0, w - 1, GROUND)
    g.vline(0, 0, 8 if "left" in spec["ports"] else 10, BRICK)
    g.vline(w - 1, 0, 8 if "right" in spec["ports"] else 10, BRICK)
    dc = spec["door_col"]
    reserved = set(range(dc - 3, dc + 4)) if dc is not None else set()
    c = 5
    while c < w - 9:
        kind = rng.choice(("gap", "spike", "step", "ledges", "ledges"))
        if kind == "gap":
            c += rng.randint(2, 4)
        elif kind == "spike" and not reserved & set(range(c - 3, c + 4)):
            g.put(10, c, SPIKES)
            c += 5
        elif kind == "step" and not reserved & set(range(c - 1, c + 4)):
            for r in range(11 - rng.choice((1, 2)), 11):
                g.hline(r, c, c + 1, BRICK)
            c += 6
        elif kind == "ledges":
            n = rng.randint(1, 3)
            lo, hi = c, min(c + 9, w - 6)
            if reserved & set(range(lo - 1, hi + 2)):
                c += 1
                continue
            chain(rng, g, [9, 7, 5][:n], lo, hi)
            c = hi + 4
        else:
            c += 1
    if dc is not None:
        g.put(9, dc, DOOR_TOP)
        g.put(10, dc, DOOR_BOTTOM)
    return g


def layout_n(rng: random.Random, spec: dict) -> Grid:
    g = Grid(16, 13)
    for r, c0, c1 in ((rng.randint(1, 3), 2, rng.randint(3, 6)), (rng.randint(1, 3), rng.randint(8, 10), 13)):
        g.hline(r, c0, c1, WALL)
    g.hline(11, 0, 15, GROUND)
    g.hline(12, 0, 15, GROUND)
    g.vline(0, 0, 8 if "left" in spec["ports"] else 10, BRICK)
    g.vline(15, 0, 8 if "right" in spec["ports"] else 10, BRICK)
    g.hline(0, 1, 14, BRICK)
    holes = spec["holes"]
    dc = spec["door_col"]
    avoid = set(range(dc - 2, dc + 3)) if dc is not None else set()
    if "down" in holes:
        g.put(12, holes["down"], SKY)
        g.put(11, holes["down"], PLANK)
        avoid |= set(range(holes["down"] - 2, holes["down"] + 3))
    if "up" in holes:
        g.put(0, holes["up"], SKY)
        chain(rng, g, [9, 7, 5, 3], 3, 12, top_cover=holes["up"])
    elif rng.random() < 0.7:
        chain(rng, g, [9, 7, 5][:rng.randint(1, 3)], 3, 12)
    planks = {c for r in range(13) for c in range(16) if g.cells[r][c] == PLANK and r < 11}
    if rng.random() < 0.6:
        s = rng.randint(3, 12)
        if s not in avoid and not any(abs(s - p) <= 2 for p in planks):
            g.put(10, s, SPIKES)
    if dc is not None:
        g.put(9, dc, DOOR_TOP)
        g.put(10, dc, DOOR_BOTTOM)
    return g


def layout_v(rng: random.Random, spec: dict) -> Grid:
    h = spec["h"]
    g = Grid(16, h)
    for r in range(3, h - 3, 6):
        for c in (2, 4, 10, 12):
            g.put(r, c, WALL)
    g.vline(0, 0, h - 1, BRICK)
    g.vline(15, 0, h - 1, BRICK)
    g.hline(0, 0, 15, BRICK)
    for row in (h - 1, h - 2):
        g.hline(row, 1, 14, GROUND)
    holes = spec["holes"]
    if "up" in holes:
        g.put(0, holes["up"], SKY)
    if "down" in holes:
        g.put(h - 1, holes["down"], SKY)
        g.put(h - 2, holes["down"], PLANK)
    chain(rng, g, list(range(h - 4, 2, -2)), 1, 14, top_cover=holes.get("up"))
    if rng.random() < 0.5:
        s = rng.randint(3, 12)
        if abs(s - holes.get("down", -9)) >= 3 and not any(g.cells[h - 4][c] == PLANK for c in range(max(0, s - 2), min(16, s + 3))):
            g.put(h - 3, s, SPIKES)
    return g


def room_doc(spec: dict, specs: list[dict], g: Grid) -> dict:
    w, h = spec["w"], spec["h"]
    doorways = []
    for port, (j, q) in spec["ports"].items():
        x, y, dw, dh = {"left": (0, 144, 8, 32), "right": (16 * w - 8, 144, 8, 32),
                        "up": (16 * spec["holes"].get("up", 0), 0, 16, 8), "down": (16 * spec["holes"].get("down", 0), 16 * h - 8, 16, 8)}[port]
        doorways.append({"name": DOORWAY_NAME[port], "x": x, "y": y, "w": dw, "h": dh, "direction": port, "entry": arrival(specs[j], q)})
    if spec["type"] == V:
        start = arrival(spec, "down") if "down" in spec["holes"] else arrival(spec, "up")
    else:
        start = (32, 152)
    doc = tiled_map(TYPE_NAME[spec["type"]], g, start, doorways)
    if spec["door"] is not None:
        partner = specs[spec["door"]]
        doc["layers"][1]["objects"].append(
            {"id": len(doorways) + 1, "class": "Door", "name": "gate", "x": 16 * spec["door_col"], "y": 144, "width": 16, "height": 32, "visible": True,
             "properties": [{"name": "entry_x", "type": "int", "value": 16 * partner["door_col"]}, {"name": "entry_y", "type": "int", "value": 152}]})
    return doc


def make_rooms(seed: int) -> tuple[list[dict], dict, dict[str, dict], dict[str, int]]:
    specs, topo = make_specs(seed)
    rooms, tries = {}, {}
    layout = {H: layout_h, N: layout_n, V: layout_v}
    for spec in specs:
        for attempt in range(200):
            rng = random.Random(f"{seed}:room{spec['i']}:{attempt}")
            doc = room_doc(spec, specs, layout[spec["type"]](rng, spec))
            if not check_room(doc, room_entries(spec, specs) + ([(32, 152)] if spec["i"] == 0 else [])):
                break
        else:
            raise RuntimeError(f"no layout passed for Room {spec['i']}")
        rooms[spec["name"]] = doc
        tries[spec["name"]] = attempt + 1
    return specs, topo, rooms, tries


# ----------------------------------------------------------------------------------------------------------- the project files
def areas_yaml(names: list[str], specs: list[dict]) -> str:
    out = [f"# Two Areas, ten Rooms (random tour). The order of `rooms` is the Room index.\n# NES colours are numbers 0 to 63. Background palette 3 belongs to the HUD, so only palettes 0 to 2 are listed.\nareas:\n"]
    for a, name in enumerate(names):
        backdrop, pals = THEMES[name]
        out.append(f"  - name: {name}\n    tileset: graphics/tiles.png\n    backdrop: {backdrop}\n    background_palettes:\n")
        out += [f"      - {p}\n" for p in pals]
        out.append("    sprite_palettes:\n" + SPRITE_PALETTES + "    music: theme\n")
        out.append(f"    rooms: [{', '.join(s['name'] for s in specs if s['area'] == a)}]\n")
    return "".join(out)


def connections_yaml(specs: list[dict]) -> str:
    out = ["# Which Doorway or Door leads to which, both ways (R11.12, R11.27). Made by make_random_tour.py.\nconnections:\n"]
    for s in specs:
        for port, (j, q) in s["ports"].items():
            out.append(f"  - {{room: {s['name']}, doorway: {DOORWAY_NAME[port]}, to_room: {specs[j]['name']}, to_doorway: {DOORWAY_NAME[q]}}}\n")
    doors = [s for s in specs if s["door"] is not None]
    if doors:
        out.append("doors:\n")
        out += [f"  - {{room: {s['name']}, door: gate, to_room: {specs[s['door']]['name']}, to_door: gate}}\n" for s in doors]
    return "".join(out)


AUDIO_YAML = """# Two tracks: `theme` is the Area music of both Areas (the project's own Theme in FamiTracker tempo), `intro` is the Area_Intro jingle (Blip).
tracks:
  - {name: theme, file: audio/theme.txt}
  - {name: intro, file: audio/intro.txt}
title_music: theme
ready_jingle: theme
game_over_jingle: theme
area_intro_jingle: intro
"""
AUDIO_SOURCE = """# Audio of this random tour
The Mars licence lift of the user covers `games/tour` only, so this tour uses the project's own songs: both Areas play `theme`, the Area_Intro jingle is `intro`.
| File | Used for | What it is |
|---|---|---|
| `theme.txt` | the music of both Areas (song 0) | the `Theme` song of the project's own `test_harness/fixtures/audio/spike_sample.txt` (original test data, CC0), in FamiTracker tempo |
| `intro.txt` | the Area_Intro jingle (song 1) | the `Blip` song of the same file, in FamiTracker tempo |
Both were written by `build_tool/scripts/make_template.py` (`derive_spike_songs`), the same timing in frames as the original.
"""


def write_tour(out: Path, seed: int) -> dict:
    template = ROOT / "build_tool" / "scripts" / "template_base"     # task 14.1: the frozen template of task 13B.6 (games/template became a real game)
    specs, topo, rooms, tries = make_rooms(seed)
    rng = random.Random(f"{seed}:areas")
    names = rng.sample(sorted(THEMES), 2)
    for sub in ("config", "graphics"):
        shutil.copytree(template / sub, out / sub, dirs_exist_ok=True)
    for sub in ("audio", "hooks", "maps"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    (out / "hooks" / ".gitkeep").write_text("")                                         # git does not keep an empty directory, and the loader needs hooks/
    c = out / "config"
    mt.tileset_png(out / "graphics" / "tiles.png", mt.TOUR_TILES_DOWN)
    mt.metatiles_preview(out / "maps" / "metatiles.png", out / "maps" / "metatiles.tsx", mt.TOUR_METATILES)
    (c / "metatiles.yaml").write_text((template / "config" / "metatiles.yaml").read_text()
                                      + "  - {name: door_top, tiles: [16, 17, 18, 19], palette: 1}                  # the Door's picture, not solid\n"
                                      + "  - {name: door_bottom, tiles: [18, 19, 18, 19], palette: 1}\n")
    (c / "areas.yaml").write_text(areas_yaml(names, specs))
    (c / "connections.yaml").write_text(connections_yaml(specs))
    (c / "audio.yaml").write_text(AUDIO_YAML)
    theme, intro = mt.derive_spike_songs()
    (out / "audio" / "theme.txt").write_text(theme)
    (out / "audio" / "intro.txt").write_text(intro)
    (out / "audio" / "SOURCE.md").write_text(AUDIO_SOURCE)
    (c / "game.yaml").write_text(f"# A random tour (seed {seed}). `id` names the ROM file (`nesbuild build games/tour_r{seed} --tour`).\nid: tour_r{seed}\nconfig_version: 1\n"
                                 f"title: Tour R{seed}\nplayer_sprite: hero\n")
    text = (template / "config" / "text.yaml").read_text().replace("TEMPLATE GAME", f"TOUR R{seed}")
    (c / "text.yaml").write_text(text.split("areas:")[0] + "areas:\n" + "".join(f"  {n}: {n.upper()}\n" for n in names))
    (c / "starting_state.yaml").write_text(f"room: {specs[0]['name']}\nentry_x: 32\nentry_y: 152\nmax_health: 50\nmain_weapon: short_blade\n")
    for name, doc in rooms.items():
        (out / "maps" / f"{name}.json").write_text(json.dumps(doc, indent=1) + "\n")
    problems = check_project(out)
    if problems:
        raise RuntimeError("the generated tour breaks its own rules: " + "; ".join(problems))
    return {"specs": specs, "topo": topo, "names": names, "tries": tries}


# ----------------------------------------------------------------------------------------------------------- the rules, checked on the files
def check_project(project: Path) -> list[str]:
    """Check a written random tour against the rules: 10 Rooms in 2 Areas (3 or more each), sizes, Doorway directions, reciprocal connections, one Area-joining pair,
    a connected graph, an interior Door pair, and the reachability of every Doorway and Door from every Entry_Position."""
    import yaml
    problems: list[str] = []
    areas = yaml.safe_load((project / "config" / "areas.yaml").read_text())["areas"]
    links = yaml.safe_load((project / "config" / "connections.yaml").read_text())
    order = [r for a in areas for r in a["rooms"]]
    area_of = {r: k for k, a in enumerate(areas) for r in a["rooms"]}
    docs = {r: json.loads((project / "maps" / f"{r}.json").read_text()) for r in order}
    if len(areas) != 2 or len(order) != ROOMS_PER_TOUR or any(len(a["rooms"]) < 3 for a in areas):
        problems.append("not 10 Rooms in 2 Areas of at least 3 Rooms")
    kind = {r: _prop(d, "room_type") for r, d in docs.items()}
    if {"Horizontal_Scrolling", "Vertical_Scrolling", "Non_Scrolling"} - set(kind.values()):
        problems.append("not a mix of the three Room types")
    by = {r: {o["name"]: o for o in d["layers"][1]["objects"]} for r, d in docs.items()}
    allowed = {"Horizontal_Scrolling": ("left", "right"), "Vertical_Scrolling": ("up", "down"), "Non_Scrolling": ("left", "right", "up", "down")}
    for r, d in docs.items():
        if kind[r] == "Horizontal_Scrolling" and (d["height"] != 13 or d["width"] % 2 or d["width"] <= 16):
            problems.append(f"{r}: Horizontal size {d['width']} x {d['height']}")
        if kind[r] == "Vertical_Scrolling" and d["width"] != 16:
            problems.append(f"{r}: Vertical width")
        if kind[r] == "Non_Scrolling" and (d["width"], d["height"]) != (16, 13):
            problems.append(f"{r}: Non_Scrolling size")
        for o in by[r].values():
            if o["class"] == "Doorway" and _prop(o, "direction") not in allowed[kind[r]]:
                problems.append(f"{r}.{o['name']}: direction not allowed in a {kind[r]} Room")
            if o["class"] == "Door" and (o["width"], o["height"]) != (16, 32):
                problems.append(f"{r}.{o['name']}: Door size")
    pairs = {(c["room"], c["doorway"]): (c["to_room"], c["to_doorway"]) for c in links["connections"]}
    dpairs = {(c["room"], c["door"]): (c["to_room"], c["to_door"]) for c in links.get("doors", [])}
    entries: dict[str, list[tuple[int, int]]] = {r: [] for r in order}
    for (r, n), (r2, n2) in {**pairs, **dpairs}.items():
        back = {**pairs, **dpairs}.get((r2, n2))
        if back != (r, n):
            problems.append(f"{r}.{n}: not reciprocal")
        o = by[r][n]
        entries[r2].append((_prop(o, "entry_x"), _prop(o, "entry_y")))
    player = yaml.safe_load((project / "config" / "game.yaml").read_text())["player_sprite"]
    box = next(x["hitbox"] for x in yaml.safe_load((project / "config" / "sprites.yaml").read_text())["sprites"] if x["name"] == player)
    for (r, n), (r2, n2) in pairs.items():                          # reciprocal Doorways line up; the arrival span is free of solid Metatiles
        o, o2 = by[r][n], by[r2][n2]
        if r2 not in docs or (r2, n2) not in pairs:
            continue
        across = ("y", "height") if _prop(o, "direction") in ("left", "right") else ("x", "width")
        if (o[across[0]], o[across[1]]) != (o2[across[0]], o2[across[1]]):
            problems.append(f"{r}.{n} and {r2}.{n2}: trigger regions not aligned in {across[0]}")
        ex, ey = _prop(o, "entry_x"), _prop(o, "entry_y")
        if across[0] == "y":
            cols = range((ex + box["offset_x"]) // 16, (ex + box["offset_x"] + box["width"] - 1) // 16 + 1)
            rows = range(o2["y"] // 16, (o2["y"] + o2["height"] - 1) // 16 + 1)
        else:
            cols = range(o2["x"] // 16, (o2["x"] + o2["width"] - 1) // 16 + 1)
            rows = range((ey + box["offset_y"]) // 16, (ey + box["offset_y"] + box["height"] - 1) // 16 + 1)
        m = Model(docs[r2])
        if any(m.kind(rr, cc) in SOLID_KINDS for rr in rows for cc in cols):
            problems.append(f"{r}.{n}: a solid Metatile in the arrival span of {r2}.{n2}")
    joins = [(r, n) for (r, n), (r2, _n2) in pairs.items() if area_of[r] != area_of[r2]]
    if len(joins) != 2:
        problems.append(f"{len(joins)} Doorways join the Areas, expected one pair")
    if not dpairs or any(area_of[r] != area_of[r2] for (r, _n), (r2, _n2) in dpairs.items()):
        problems.append("no interior Door pair, or a Door pair across Areas")
    for (r, n), (r2, n2) in pairs.items():                          # a Horizontal Room never meets a Vertical Room
        if {kind[r], kind[r2]} == {"Horizontal_Scrolling", "Vertical_Scrolling"}:
            problems.append(f"{r}.{n} joins a Horizontal and a Vertical Room")
    seen, todo = {order[0]}, [order[0]]
    while todo:
        x = todo.pop()
        for (r, _n), (r2, _n2) in list(pairs.items()) + list(dpairs.items()):
            if r == x and r2 not in seen:
                seen.add(r2)
                todo.append(r2)
    if seen != set(order):
        problems.append("the Room graph is not connected")
    start = yaml.safe_load((project / "config" / "starting_state.yaml").read_text())
    if start["room"] != order[0]:
        problems.append("Room 0 is not the start")
    entries[order[0]].append((start["entry_x"], start["entry_y"]))
    for r in order:
        problems += [f"{r}: {p}" for p in check_room(docs[r], entries[r])]
    return problems


def scroll_refusal_candidates(project: Path) -> list[str]:
    """Non_Scrolling Rooms entered by a Transition_Scroll along one axis and left by one along the other (the 9.2 TX_BAD_PHASE limit; the Engine then falls back to a fade)."""
    import yaml
    areas = yaml.safe_load((project / "config" / "areas.yaml").read_text())["areas"]
    area_of = {r: k for k, a in enumerate(areas) for r in a["rooms"]}
    links = yaml.safe_load((project / "config" / "connections.yaml").read_text())["connections"]
    axis = {"west": "x", "east": "x", "up": "y", "down": "y"}
    out = []
    for r in area_of:
        ins = [(c["to_doorway"], c["room"]) for c in links if c["to_room"] == r and area_of[c["room"]] == area_of[r]]
        outs = [c["doorway"] for c in links if c["room"] == r and area_of[c["to_room"]] == area_of[r]]
        kinds = _prop(json.loads((project / "maps" / f"{r}.json").read_text()), "room_type")
        if kinds != "Non_Scrolling":
            continue
        for d, src in ins:
            for o in outs:
                if axis[d] != axis[o]:
                    out.append(f"{r}: in by {d} from {src}, out by {o}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--out", type=Path, required=True, help="the Game_Project directory to write, for example games/tour_r1")
    a = ap.parse_args()
    info = write_tour(a.out, a.seed)
    print(f"wrote {a.out}: Areas {info['names']}, layout tries {info['tries']}")


if __name__ == "__main__":
    main()
