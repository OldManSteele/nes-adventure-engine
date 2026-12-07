"""Host side of the random tour walks (task 9, part B): reads a tour project (games/tour_rN), finds the route that uses every Doorway, every Door and the Area join in both
directions (a depth-first walk of the Doorway tree, with each Door taken there and back where it is first reached), and finds the path of each leg with the generator's
reachability model (build_tool/scripts/make_random_tour.py, `Model`). `lua_plan` writes the plan as a Lua table for test_harness/lua/random_tour_record.lua, which turns each path into
controller input. Nothing here touches the ROM."""
from __future__ import annotations
import heapq
import json
import sys
from pathlib import Path
import yaml
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "build_tool" / "scripts"))
import make_random_tour as gen                  # noqa: E402
from make_random_tour import PLANK, SKY, Model, _prop      # noqa: E402
class Room:
    def __init__(self, index, name, area, doc):
        self.index, self.name, self.area, self.doc = index, name, area, doc
        self.model = Model(doc)
        self.objs = {o["name"]: o for o in doc["layers"][1]["objects"]}
        self.w, self.h = doc["width"], doc["height"]
        self.type = _prop(doc, "room_type")
        self.start = (_prop(doc, "entry_x"), _prop(doc, "entry_y"))       # the Room's own entry (Room 0: the start of the game)
class Tour:
    def __init__(self, project: Path):
        self.project = Path(project)
        areas = yaml.safe_load((self.project / "config" / "areas.yaml").read_text())["areas"]
        self.area_names = [a["name"] for a in areas]
        self.rooms: list[Room] = []
        for k, a in enumerate(areas):
            for n in a["rooms"]:
                doc = json.loads((self.project / "maps" / f"{n}.json").read_text())
                self.rooms.append(Room(len(self.rooms), n, k, doc))
        self.by_name = {r.name: r for r in self.rooms}
        conn = yaml.safe_load((self.project / "config" / "connections.yaml").read_text())
        self.link = {(c["room"], c["doorway"]): (c["to_room"], c["to_doorway"]) for c in conn["connections"]}
        self.dlink = {(c["room"], c["door"]): (c["to_room"], c["to_door"]) for c in conn.get("doors", [])}
    # ---------------------------------------------------------------------------------------------------------- path finding
    def targets(self, room: Room, obj: dict, seen) -> list[tuple[int, int]]:
        m = room.model
        if obj["class"] == "Door":
            return [(obj["y"] // 16 + 1, obj["x"] // 16)] if (obj["y"] // 16 + 1, obj["x"] // 16) in seen else []
        d, k = _prop(obj, "direction"), obj["x"] // 16
        rows = range(obj["y"] // 16, (obj["y"] + obj["height"] - 1) // 16 + 1)
        if d == "left":
            return [(r, 0) for r in range(m.h) if (r, 0) in seen and (r in rows or r - 1 in rows)]
        if d == "right":
            return [(r, m.w - 1) for r in range(m.h) if (r, m.w - 1) in seen and (r in rows or r - 1 in rows)]
        if d == "up":
            return [(rr, c) for (rr, c) in seen if rr <= gen.STAND_MAX_UP_ROW and c == k and all(m.free(q, k) for q in range(0, rr))]
        return [(rr, c) for (rr, c) in seen if c == k and m.kind(rr + 1, k) == PLANK and rr + 1 == m.h - 2 and m.kind(m.h - 1, k) == SKY]
    def classify(self, m: Model, src, dst) -> str:
        (r, c), (r2, c2) = src, dst
        if c2 == c and r2 > r:
            return "drop"
        if r2 < r:
            return "rise"
        return "walk" if abs(c2 - c) == 1 else "jump"
    def path(self, room: Room, start: tuple[int, int], obj: dict):
        """Shortest list of cells from `start` to a target cell of `obj`: [(kind, r, c, r2, c2), ...] and the final cell."""
        m = room.model
        seen = m.reach(*start)
        tg = set(self.targets(room, obj, seen))
        if not tg:
            raise AssertionError(f"{room.name}: {obj['name']} is not reachable from {start}")
        cost = {"walk": 1, "drop": 6, "jump": 12, "rise": 12}           # walking is preferred; a jump only where the model needs one
        dist, prev, heap = {start: 0}, {start: None}, [(0, start)]
        end = None
        while heap:
            d, cur = heapq.heappop(heap)
            if d > dist[cur]:
                continue
            if cur in tg:
                end = cur
                break
            for t in m.moves(*cur):
                nd = d + cost[self.classify(m, cur, t)] * (abs(t[1] - cur[1]) if self.classify(m, cur, t) == "walk" else 1)
                if nd < dist.get(t, 1 << 30):
                    dist[t], prev[t] = nd, cur
                    heapq.heappush(heap, (nd, t))
        cells = []
        c = end
        while c is not None:
            cells.append(c)
            c = prev[c]
        cells.reverse()
        moves = []
        for a, b in zip(cells, cells[1:]):
            k = self.classify(m, a, b)
            if k == "walk" and moves and moves[-1][0] == "walk" and moves[-1][3] == moves[-1][1] == a[0] == b[0] and (moves[-1][4] - moves[-1][2]) * (b[1] - a[1]) > 0:
                moves[-1] = ("walk", a[0], moves[-1][2], b[0], b[1])         # a run of steps along one row is one walk
            else:
                moves.append((k,) + a + b)
        return moves, end
    # ---------------------------------------------------------------------------------------------------------- the route
    def route(self) -> list[dict]:
        """The legs, in order. A leg: room, exit (object name), kind (doorway or door), its path from `start` (the standing cell), the final cell, the destination and its Entry_Position."""
        legs: list[dict] = []
        doors_done: set = set()
        def cell_of(x, y):
            return gen.cell_of_entry(x, y)
        def leg(room: Room, start_xy, exit_name, arrived_by):
            o = room.objs[exit_name]
            moves, end = self.path(room, cell_of(*start_xy), o)
            if o["class"] == "Door":
                to, to_name = self.dlink[(room.name, exit_name)]
                kind, direction = "door", "door"
                entry = (_prop(o, "entry_x"), _prop(o, "entry_y"))
            else:
                to, to_name = self.link[(room.name, exit_name)]
                kind, direction = "doorway", _prop(o, "direction")
                entry = (_prop(o, "entry_x"), _prop(o, "entry_y"))
            dest = self.by_name[to]
            legs.append({"n": len(legs), "room": room.index, "room_name": room.name, "exit": exit_name, "kind": kind, "direction": direction, "arrived_by": arrived_by,
                         "start": start_xy, "moves": moves, "end": end, "to": dest.index, "to_name": to_name, "entry": entry, "area_change": dest.area != room.area,
                         "to_area": dest.area})
            return dest, entry, to_name
        def visit(room: Room, pos, arrived_by, parent_exit):
            # a Door first, there and back (both directions), then every Doorway except the one that leads back to the parent, then the parent
            for name, o in room.objs.items():
                if o["class"] == "Door" and (room.name, name) not in doors_done:
                    doors_done.update({(room.name, name), self.dlink[(room.name, name)][0:1] + (self.dlink[(room.name, name)][1],)})
                    dest, entry, door_in = leg(room, pos, name, arrived_by)
                    back_dest, back_entry, _ = leg(dest, entry, door_in, (door_in, "door"))
                    assert back_dest is room
                    pos = back_entry
                    arrived_by = (name, "door")
            for name, o in room.objs.items():
                if o["class"] != "Doorway" or name == parent_exit:
                    continue
                dest, entry, to_name = leg(room, pos, name, arrived_by)
                pos = visit_child(dest, entry, to_name, name, room)
                arrived_by = (name, dest.name)
            return pos, arrived_by
        def visit_child(dest: Room, entry, to_name, from_exit, from_room):
            # in `dest`, arrived through its doorway `to_name`: do its own exits, then go back through `to_name`
            pos, by = visit(dest, entry, (to_name, from_room.name), to_name)
            back, back_entry, back_name = leg(dest, pos, to_name, by)
            assert back is from_room and back_name == from_exit
            return back_entry
        start = self.rooms[0]
        visit(start, start.start, ("start", ""), None)
        return legs
def lua_plan(legs: list[dict]) -> str:
    out = ["PLAN = {"]
    for l in legs:
        mv = ",".join("{'%s',%d,%d,%d,%d}" % m for m in l["moves"])
        out.append("  {n=%d, room=%d, name='%s_%s', dir='%s', start={%d,%d}, end_cell={%d,%d}, moves={%s}}," % (
            l["n"], l["room"], l["room_name"], l["exit"], l["direction"], l["start"][0], l["start"][1], l["end"][0], l["end"][1], mv))
    out.append("}")
    return "\n".join(out) + "\n"
