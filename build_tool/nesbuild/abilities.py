"""Abilities and Ability_Gates for the Build_Tool (task 11.4 part A; R39.1, R39.3, R39.12, R1.33, R11.11, R11.25; design 5.3, 5.8).
Only a combat build whose project has `items.yaml` loads these (as the Items of 11.3 do), so every other ROM keeps its bytes.
`ability_table`: u8 count N, then N rows of 3 bytes in the order of `abilities.yaml` sorted by Ability_ID: id u8 (0 to 15), effect u8 (weapon_unlock 0, extra_jump 1, slide 2, key 3, levitate 4 (task 28.8), a custom
    Ability_Effect_Archetype 0xFF), message id u8 (the position of the `message` key among the sorted keys of `text.yaml` `strings`; 0xFF none).
Ability_Gate placement (Tiled properties): `ability` (an Ability name or its Ability_ID), `guards` (a list, or a comma separated string: Doorway, Door and Placed_Item names of the Room,
    at least one) and the optional `message` (a key of `text.yaml` `strings`: the message the Engine shows when a locked gate is touched; checked, not stored in the blob).
    A Placed_Item is named by its Item name; every Placed_Item of that name in the Room is guarded.
Room `gates` section (design 6.2), gates in Tiled order, the gate index is the position (0 to 3, R1.33): `ability u8, x u16, y u16, w u16, h u16` (the rectangle in pixels), `guard count u8`,
    then each guard as 2 bytes: kind u8 (Doorway 0, Door 1, Placed_Item 2), index u8 (the index of the Doorway or Door as in the Room blob, or of the Placed_Item in the items section).
    The Doorway and Door records carry the gate index in their last byte (0xFF none). A Doorway or Door that two gates guard is a Config_Error: the byte holds one index."""
from __future__ import annotations
import struct
from dataclasses import dataclass
from typing import Any, Mapping
from .diagnostics import ErrorList
from .limits import MAX_OVERRIDES_PER_ROOM, OVERRIDE_KINDS
from .sprites import _by_name, _files
NONE = 0xFF
ROW = 3
MAX_ABILITY_ID = 15
GATE_KIND = "Ability_Gate"
EFFECTS = ("weapon_unlock", "extra_jump", "slide", "key", "levitate")     # task 13A.9: slide is effect 2; task 13A.10: key (a key item, R39.15) is effect 3
GUARD_DOORWAY, GUARD_DOOR, GUARD_ITEM = 0, 1, 2
GATE_HEAD = 10      # ability u8, x, y, w, h u16, guard count u8
@dataclass(frozen=True)
class Gate:
    ability: int
    x: int
    y: int
    width: int
    height: int
    guards: tuple[tuple[int, int], ...]     # (kind, index)
    line: int = 0
def _line(rec: Any, key: str) -> int:
    return getattr(rec, "key_lines", {}).get(key, getattr(rec, "line", 1))
def ability_ids(models: Mapping[str, Any]) -> dict[str, int]:
    return {a["name"]: a["id"] for a in _by_name(models, "abilities", "abilities").values()}
def message_keys(models: Mapping[str, Any], file_order: bool = False) -> list[str]:
    """The `strings` keys whose position is the message id: sorted (the rule of 11.4, every existing ROM) or, with `file_order`, the file order (task 13.5 decision 6, the `--message` output only)."""
    keys = list(((models.get("text.yaml") or {}).get("strings") or {}))
    return keys if file_order else sorted(keys)
def check_abilities(models: Mapping[str, Any], errors: ErrorList) -> None:
    """Every Ability_ID is an integer from 0 to 15 and no two Abilities share one (R39.1; the Ability_Mask has 16 bits)."""
    seen: dict[int, str] = {}
    for file, data in _files(models, "abilities"):
        for a in data.get("abilities", ()):
            i = a.get("id")
            if not (isinstance(i, int) and not isinstance(i, bool) and 0 <= i <= MAX_ABILITY_ID):
                errors.add_text(f"config/{file}", _line(a, "id"), f"abilities[{a.get('name')}].id", f"an Ability_ID from 0 to {MAX_ABILITY_ID} (a bit of the Ability_Mask, R39.1)", repr(i))
            elif i in seen:
                errors.add_text(f"config/{file}", _line(a, "id"), f"abilities[{a.get('name')}].id", f"an Ability_ID used once ({seen[i]} has {i})", str(i))
            else:
                seen[i] = a.get("name")
def has_abilities(models: Mapping[str, Any]) -> bool:
    return bool(_by_name(models, "abilities", "abilities"))
def emit_ability_table(models: Mapping[str, Any], file_order: bool = False) -> bytes:
    abilities = _by_name(models, "abilities", "abilities")
    if not abilities:
        return b""
    keys = {k: i for i, k in enumerate(message_keys(models, file_order))}
    rows = [bytes([a["id"], EFFECTS.index(a["effect"]) if a["effect"] in EFFECTS else NONE, keys.get(a.get("message"), NONE)]) for a in sorted(abilities.values(), key=lambda a: a["id"])]
    return bytes([len(rows)]) + b"".join(rows)
def decode_ability_table(blob: bytes) -> list[tuple[int, int, int]]:
    if not blob:
        return []
    if len(blob) != 1 + blob[0] * ROW:
        raise ValueError(f"an ability table of {blob[0]} rows of {ROW} bytes is {1 + blob[0] * ROW} bytes long, not {len(blob)}")
    return [tuple(blob[1 + i * ROW: 1 + (i + 1) * ROW]) for i in range(blob[0])]
def gate_placements(room: Any) -> list:
    return [p for p in room.placements if p.kind == GATE_KIND]
def read_gates(models: Mapping[str, Any], room: Any, errors: ErrorList | None = None) -> list[Gate]:
    """The Ability_Gates of `room` in Tiled order with every guard resolved to a Doorway, Door or Placed_Item of the room. Each problem is a Config_Error naming the Tiled_Map file and the
    Ability_Gate field (R39.12); a gate with a problem is left out. More than Max_Overrides_Per_Room override regions is one Config_Error naming the Room and the count (R1.33)."""
    from .rooms import _guard_names, _whole
    errors = errors if errors is not None else ErrorList()
    placed = gate_placements(room)
    regions = sum(p.kind in OVERRIDE_KINDS for p in room.placements)
    if regions > MAX_OVERRIDES_PER_ROOM:
        errors.add_text(room.file, next((p.line for p in placed), 1), f"room {room.name} placements", f"at most {MAX_OVERRIDES_PER_ROOM} override regions (Ability_Gates and Hazard_Markers) in a Room (R1.33)",
                        f"{regions} override regions in Room {room.name}")
        return []
    ids = ability_ids(models)
    texts = set(message_keys(models))
    doorways = {d.id: i for i, d in enumerate(sorted(room.doorways, key=lambda d: d.id))}
    doors = {d.id: i for i, d in enumerate(sorted(room.doors, key=lambda d: d.id))}
    items = [(i, p.name) for i, p in enumerate(q for q in room.placements if q.kind == "Item")]
    out: list[Gate] = []
    for p in placed:
        path = f"placements[{p.name}]" if p.name else f"placements[{GATE_KIND}]"
        bad = False
        raw = p.properties.get("ability")
        ability = None
        if raw is None:
            errors.add_text(room.file, p.line, f"{path}.ability", "the Ability_ID or the name of the Ability the Ability_Gate requires", "missing")
            bad = True
        elif isinstance(raw, str) and raw in ids:
            ability = ids[raw]
        elif not isinstance(raw, str) and _whole(raw) in ids.values():
            ability = _whole(raw)
        else:
            errors.add_text(room.file, p.line, f"{path}.ability", "an Ability of abilities.yaml (" + (", ".join(sorted(ids)) or "none defined") + ")", repr(raw))
            bad = True
        names = _guard_names(p.properties.get("guards"))
        if names is None:
            errors.add_text(room.file, p.line, f"{path}.guards", "a list of Doorway, Door and Placed_Item names (a comma separated string in Tiled)", repr(p.properties["guards"]))
            bad = True
            names = ()
        elif not names:
            errors.add_text(room.file, p.line, f"{path}.guards", f"at least one Doorway, Door or Placed_Item of Room {room.name} that the Ability_Gate guards (R39.12)", "an empty guards list")
            bad = True
        message = p.properties.get("message")
        if message is not None and message not in texts:
            errors.add_text(room.file, p.line, f"{path}.message", "a key of the strings in text.yaml", repr(message))
            bad = True
        guards: list[tuple[int, int]] = []
        for n in names:
            found = [(GUARD_DOORWAY, doorways[n])] if n in doorways else []
            found += [(GUARD_DOOR, doors[n])] if n in doors else []
            found += [(GUARD_ITEM, i) for i, name in items if name == n]
            if not found:
                have = sorted(set(doorways) | set(doors) | {name for _i, name in items})
                errors.add_text(room.file, p.line, f"{path}.guards", f"Doorway, Door or Placed_Item names of Room {room.name} ({', '.join(have) or 'the Room has none'}) (R39.12)",
                                f'"{n}" names none of them')
                bad = True
            guards += found
        if not bad:
            out.append(Gate(ability, p.x, p.y, p.width, p.height, tuple(guards), p.line))
    return out
def gate_indices(gates: list[Gate], room: Any = None, errors: ErrorList | None = None) -> tuple[dict[int, int], dict[int, int]]:
    """(Doorway index -> gate index, Door index -> gate index). A Doorway or Door guarded by two gates keeps the first; the Config_Error is `check_gate_overlap`."""
    doorway: dict[int, int] = {}
    door: dict[int, int] = {}
    for g, gate in enumerate(gates):
        for kind, index in gate.guards:
            if kind == GUARD_DOORWAY:
                doorway.setdefault(index, g)
            elif kind == GUARD_DOOR:
                door.setdefault(index, g)
    return doorway, door
def check_double_guard(room: Any, gates: list[Gate], errors: ErrorList) -> None:
    seen: dict[tuple[int, int], int] = {}
    for g in gates:
        for guard in g.guards:
            if guard[0] != GUARD_ITEM and guard in seen and seen[guard] != id(g):
                errors.add_text(room.file, g.line, "placements[Ability_Gate].guards", "a Doorway or Door that one Ability_Gate guards (the gate byte holds one gate index)",
                                f"{'Doorway' if guard[0] == GUARD_DOORWAY else 'Door'} {guard[1]} of Room {room.name} is guarded by two Ability_Gates")
            seen.setdefault(guard, id(g))
def emit_gates(gates: list[Gate]) -> bytes:
    out = b""
    for g in gates:
        out += struct.pack("<BHHHHB", g.ability, g.x, g.y, g.width, g.height, len(g.guards)) + b"".join(bytes(guard) for guard in g.guards)
    return out
def decode_gates(blob: bytes) -> list[dict]:
    out, at = [], 0
    while at < len(blob):
        ability, x, y, w, h, n = struct.unpack_from("<BHHHHB", blob, at)
        at += GATE_HEAD
        out.append({"ability": ability, "region": (x, y, w, h), "guards": [(blob[at + 2 * i], blob[at + 2 * i + 1]) for i in range(n)]})
        at += 2 * n
    return out

def gate_cells(gate: Gate, room: Any) -> list[tuple[int, int]]:
    """(row, column) of every Metatile of the Room that the rectangle of `gate` covers (pixels to cells, clipped to the Room)."""
    c0, c1 = gate.x // 16, (gate.x + gate.width - 1) // 16
    r0, r1 = gate.y // 16, (gate.y + gate.height - 1) // 16
    return [(r, c) for r in range(max(r0, 0), min(r1, room.height - 1) + 1) for c in range(max(c0, 0), min(c1, room.width - 1) + 1)]
def twin_sources(rooms: Mapping[str, Any], room_gates: Mapping[str, list]) -> list[int]:
    """The Metatile indices that lie in some gate rectangle, sorted: each gets one twin entry shared by every Room (R1.34)."""
    found: set[int] = set()
    for name, gates in room_gates.items():
        room = rooms[name]
        for g in gates:
            found.update(room.metatiles[r * room.width + c] for r, c in gate_cells(g, room))
    return sorted(found)
def with_twins(table: Any, sources: list[int]) -> tuple[Any, dict[int, int]]:
    """The Metatile_Table plus one twin entry per source index (same name suffix `#gate`, tiles, palette and collision) with the dynamic bit; and source index -> twin index."""
    import dataclasses
    n = len(table.entries)
    twins = {s: n + k for k, s in enumerate(sources)}
    entries = table.entries + tuple(dataclasses.replace(table.entries[s], name=table.entries[s].name + "#gate") for s in sources)
    return dataclasses.replace(table, entries=entries, dynamic=frozenset(twins.values())), twins
def twin_map(room: Any, gates: list[Gate], twins: Mapping[int, int]) -> bytes:
    """The Metatile_Map of `room` with the Metatiles inside a gate rectangle replaced by their twins."""
    out = bytearray(room.metatiles)
    for g in gates:
        for r, c in gate_cells(g, room):
            out[r * room.width + c] = twins[out[r * room.width + c]] if out[r * room.width + c] in twins else out[r * room.width + c]
    return bytes(out)
def check_gate_table(table: Any, sources: list[int], errors: ErrorList, needs_empty_zero: bool = True) -> None:
    """The replacement of an opened gate is Metatile 0 (the Engine's override entry names it), so Metatile 0 must be empty; the twins must fit the 256 entries (R1.34)."""
    from .limits import MAX_METATILES
    if not sources:
        return
    if needs_empty_zero and table.entries[0].collision != "empty":
        errors.add_text(table.file, 1, "metatiles[0].collision", "an empty Metatile 0 (it replaces the Metatiles of an opened Ability_Gate, R39.5)", table.entries[0].collision)
    if len(table.entries) + len(sources) > MAX_METATILES:
        errors.add_text(table.file, 1, "metatiles", f"at most {MAX_METATILES} Metatile_Table entries including the {len(sources)} dynamic twins of the Ability_Gates (R1.34, R9.13)", f"{len(table.entries) + len(sources)}")
