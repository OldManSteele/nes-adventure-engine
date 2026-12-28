"""Weak walls for the Build_Tool (task 29 part C2; R63, docs/maintainer-notes/task-29/29.2-weak-walls-plan.md option (a)).
A solid Metatile of `metatiles.yaml` may carry `weak: {broken_to: <Metatile>, by: <Weapon>}`. The Build_Tool finds the weak cells of each Room map, groups them into rectangles (a weak region breaks
as a whole) and makes every rectangle an override region like an Ability_Gate: closed = the twin of the weak Metatile (solid already), open = `broken_to`.
Regions: maximal horizontal runs of one weak Metatile, merged with the run of the row above when both have the same x extent and the same Metatile. Adjacent cells of two different weak Metatiles are two regions.
Index: weak index k counts the regions in Room order (`world.room_order()`), then row, then column. The Ability id of region k is 16 + k, so its bit in the Ability_Mask is bit 16 + k (at most MAX_WEAK = 16: the
mask is then 4 bytes). The region is a gate entry of the Room's `gates` section after the Room's own Ability_Gates (same layout as abilities.emit_gates, no guards).
Two ROM_Data_Tables in the fixed bank, only in a project with a weak region: `weak_by` (one byte per k: the Weapon id that breaks it, the row of weapon_table (Main_Weapons sorted by name, then the
Special_Items in file order), a Temporary_Weapon is count of weapon_table + its row (sorted by name)) and `weak_to` (one byte per k: the Metatile_Table index of `broken_to`). A project without a weak region
gets neither table and a gate blob that is byte for byte the old one. -D WEAK (build.weak_in_use) only in the --game ROM of a project with at least one region."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Mapping, Sequence
from .abilities import Gate
from .diagnostics import ErrorList
from .limits import MAX_OVERRIDES_PER_ROOM, OVERRIDE_KINDS
FILE = "config/metatiles.yaml"
WEAK_ID_BASE = 16
MAX_WEAK = 16
@dataclass(frozen=True)
class WeakRegion:
    room: str
    metatile: int           # index of the weak Metatile in the Metatile_Table (no twin)
    col: int                # in Metatiles
    row: int
    width: int
    height: int
    index: int = 0          # the global weak index k; the Ability id is WEAK_ID_BASE + k
    @property
    def ability(self) -> int:
        return WEAK_ID_BASE + self.index
def _line(rec: Any, key: str) -> int:
    return getattr(rec, "key_lines", {}).get(key, getattr(rec, "line", 1))
def weak_entries(models: Mapping[str, Any]) -> dict[str, dict]:
    """Metatile name -> its `weak` mapping, in file order."""
    data = models.get("metatiles.yaml") or {}
    return {m["name"]: m["weak"] for m in data.get("metatiles", ()) if m.get("weak")}
def in_use(models: Mapping[str, Any]) -> bool:
    """True when a Metatile of the project has a `weak` entry and the project has Items (the Ability_Mask lives with them)."""
    return "items.yaml" in models and bool(weak_entries(models))
def weapon_ids(models: Mapping[str, Any]) -> dict[str, int]:
    """Weapon name -> Weapon id (proj_owner): the row of weapon_table (Main_Weapons sorted, Special_Items in file order), then the Temporary_Weapons sorted by name. A utility Special_Item is left out."""
    from .weapons import _sections
    mains, specials, temps = _sections(models)
    out: dict[str, int] = {}
    for i, (_f, w) in enumerate(mains):
        out[w["name"]] = i
    for i, (_f, s) in enumerate(specials):
        if s.get("action", "weapon") == "weapon":
            out[s["name"]] = len(mains) + i
    for i, (_f, w) in enumerate(temps):
        out[w["name"]] = len(mains) + len(specials) + i
    return out
def check_weak_table(models: Mapping[str, Any], errors: ErrorList) -> None:
    """R63.1, R63.5: `weak` only on a solid Metatile; `broken_to` names a Metatile that is not itself weak; `by` names a Weapon that detonates (not a utility Special_Item)."""
    data = models.get("metatiles.yaml")
    if not data:
        return
    names = {m["name"] for m in data.get("metatiles", ())}
    weak = weak_entries(models)
    ids = weapon_ids(models)
    for m in data.get("metatiles", ()):
        w = m.get("weak")
        if not w:
            continue
        path = f"metatiles[{m['name']}].weak"
        if m.get("collision", "empty") != "solid":
            errors.add_text(FILE, _line(m, "weak"), path, "a Metatile whose collision is solid (R63.1)", f"collision {m.get('collision', 'empty')}")
        target = w.get("broken_to")
        if target not in names:
            errors.add_text(FILE, _line(w, "broken_to"), f"{path}.broken_to", "the name of a Metatile of this file (R63.5)", repr(target))
        elif target in weak:
            errors.add_text(FILE, _line(w, "broken_to"), f"{path}.broken_to", "a Metatile that is not itself weak (a broken wall cannot break again)", repr(target))
        if w.get("by") not in ids:
            errors.add_text(FILE, _line(w, "by"), f"{path}.by", "the name of a Main_Weapon, Temporary_Weapon or Special_Item weapon of weapons.yaml that detonates (R63.5)", repr(w.get("by")))
def group_cells(width: int, height: int, cells: Sequence[int], weak: set[int]) -> list[tuple[int, int, int, int, int]]:
    """(metatile, col, row, w, h) of the rectangles that cover the weak cells, sorted by row then column of the top left cell."""
    done: list[list[int]] = []
    open_: dict[tuple[int, int, int], list[int]] = {}       # (metatile, c0, c1) -> rectangle [metatile, c0, r0, w, h] that ends at the row above
    for r in range(height):
        runs = []
        c = 0
        while c < width:
            m = cells[r * width + c]
            if m in weak:
                c1 = c
                while c1 + 1 < width and cells[r * width + c1 + 1] == m:
                    c1 += 1
                runs.append((m, c, c1))
                c = c1 + 1
            else:
                c += 1
        nxt: dict[tuple[int, int, int], list[int]] = {}
        for m, c0, c1 in runs:
            rect = open_.pop((m, c0, c1), None)
            if rect is None:
                rect = [m, c0, r, c1 - c0 + 1, 0]
                done.append(rect)
            rect[4] += 1
            nxt[(m, c0, c1)] = rect
        open_ = nxt
    return sorted((tuple(r) for r in done), key=lambda t: (t[2], t[1]))
def weak_regions(models: Mapping[str, Any], rooms: Mapping[str, Any], order: Sequence[str] | None = None) -> dict[str, list[WeakRegion]]:
    """Room name -> its weak regions (global index k in `order`, then row, then column). Empty dict when the project has no weak Metatile."""
    data = models.get("metatiles.yaml") or {}
    weak = {i for i, m in enumerate(data.get("metatiles", ())) if m.get("weak")}
    if not weak or "items.yaml" not in models:
        return {}
    k = 0
    out: dict[str, list[WeakRegion]] = {}
    for name in (order if order is not None else sorted(rooms)):
        room = rooms[name]
        regions = []
        for m, c, r, w, h in group_cells(room.width, room.height, room.metatiles, weak):
            regions.append(WeakRegion(name, m, c, r, w, h, k))
            k += 1
        if regions:
            out[name] = regions
    return out
def weak_count(models: Mapping[str, Any], rooms: Mapping[str, Any]) -> int:
    return sum(len(v) for v in weak_regions(models, rooms).values())
def check_weak_regions(models: Mapping[str, Any], rooms: Mapping[str, Any], regions: Mapping[str, Sequence[WeakRegion]], errors: ErrorList) -> None:
    """R63.5: at most MAX_OVERRIDES_PER_ROOM override regions in a Room (Ability_Gates, Hazard_Markers and weak regions), at most MAX_WEAK weak regions in the game."""
    total = sum(len(v) for v in regions.values())
    if total > MAX_WEAK:
        errors.add_text(FILE, 1, "metatiles[].weak", f"at most {MAX_WEAK} weak regions in the game (the Ability_Mask holds the Ability ids 0 to 15 and {MAX_WEAK} weak flags, R63.5)", f"{total} weak regions")
    for name, rs in regions.items():
        room = rooms[name]
        own = sum(p.kind in OVERRIDE_KINDS for p in room.placements)
        if own + len(rs) > MAX_OVERRIDES_PER_ROOM:
            errors.add_text(room.file, rs[0].row + 1, f"room {name} metatiles", f"at most {MAX_OVERRIDES_PER_ROOM} override regions (Ability_Gates, Hazard_Markers and weak wall regions) in a Room (R1.33, R63.5)",
                            f"{own + len(rs)} override regions in Room {name} ({own} placed, {len(rs)} weak)")
def weak_gates(regions: Sequence[WeakRegion]) -> list[Gate]:
    """The gate entries of a Room's weak regions: ability 16 + k, the rectangle in pixels, no guards."""
    return [Gate(r.ability, r.col * 16, r.row * 16, r.width * 16, r.height * 16, (), r.row + 1) for r in regions]
def emit_weak_tables(models: Mapping[str, Any], regions: Mapping[str, Sequence[WeakRegion]], order: Sequence[str]) -> tuple[bytes, bytes] | None:
    """(weak_by, weak_to), or None without a weak region."""
    flat = [r for n in order for r in regions.get(n, ())]
    if not flat:
        return None
    data = models["metatiles.yaml"]["metatiles"]
    ids = weapon_ids(models)
    index = {m["name"]: i for i, m in enumerate(data)}
    by = bytes(ids[data[r.metatile]["weak"]["by"]] for r in flat)
    to = bytes(index[data[r.metatile]["weak"]["broken_to"]] for r in flat)
    return by, to
