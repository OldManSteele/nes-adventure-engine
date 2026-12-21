"""Drifting Metatiles for the Build_Tool (task 13B.6; R54.1 to R54.6, design 3 "Drifting Metatiles", docs/spec-proposals/drift-tiles.md).
A Metatile of `metatiles.yaml` whose `collision` is solid or platform may carry `drift: {direction: left|right, speed: <pixels a frame>}` (the Schema checks the direction and the
speed, 1/256 to 2.0 in steps of 1/256: R54.1). An entity that stands on it is carried sideways by the Engine (physics.s for the Player, enemy_a.s for a grounded Enemy).
A project with at least one drifting Metatile builds with -D DRIFT (`in_use`) and its ROM gets two ROM_Data_Tables in the fixed bank, `drift_lo` and `drift_hi`: for each entry of
the Metatile_Table the low and the high byte of its drift velocity (Fixed_Point_8_8, two's complement, negative = left, 0 = no drift). Every other project keeps its bytes.
Checks: a drift on a collision type other than solid or platform, or at or above the walking speed of physics.yaml, is a Config_Error (R54.1); a warning names each Room that holds a drifting Metatile with a solid Metatile directly
above it (R54.5): the water of a stream is the bottom of the empty Metatile above the floor (design 3), so a solid Metatile there leaves no room for it.
"""
from __future__ import annotations
from typing import Any, Mapping
from .diagnostics import ErrorList

DRIFT_COLLISIONS = ("solid", "platform")
FILE = "config/metatiles.yaml"
SOLID = "solid"


def in_use(models: Mapping[str, Any]) -> bool:
    """True when a Metatile of the project has a `drift` (the switch -D DRIFT)."""
    data = models.get("metatiles.yaml")
    return bool(data) and any(m.get("drift") for m in data.get("metatiles", ()))


def check_drift_table(models: Mapping[str, Any], errors: ErrorList) -> None:
    """R54.1: a drift is set only on a solid or platform Metatile, and its speed is below the Player's walking speed (so the Player can always walk against it, and a jump against it still goes forward).
    The direction and the speed range are the Schema's checks."""
    data = models.get("metatiles.yaml")
    if not data:
        return
    walking = (models.get("physics.yaml") or {}).get("walking_speed")
    for m in data.get("metatiles", ()):
        d = m.get("drift")
        if d and isinstance(walking, (int, float)) and d["speed"] >= walking:
            line = getattr(m, "key_lines", {}).get("drift", getattr(m, "line", 1))
            errors.add_text(FILE, line, f"metatiles[{m['name']}].drift.speed", f"a speed below the Player's walking speed ({walking:g} pixels a frame, config/physics.yaml, R54.1)", f"{d['speed']:g}")
        if m.get("drift") and m.get("collision", "empty") not in DRIFT_COLLISIONS:
            line = getattr(m, "key_lines", {}).get("drift", getattr(m, "line", 1))
            errors.add_text(FILE, line, f"metatiles[{m['name']}].drift", "a Metatile whose collision is solid or platform (R54.1)", f"collision {m.get('collision', 'empty')}")


def emit_drift_tables(table: Any) -> tuple[bytes, bytes]:
    """`drift_lo` and `drift_hi`: one byte per entry of the Metatile_Table (the twin entries of Ability_Gates included), the drift velocity as a 16 bit two's complement value."""
    lo = bytearray()
    hi = bytearray()
    for e in table.entries:
        v = e.drift & 0xFFFF
        lo.append(v & 0xFF)
        hi.append(v >> 8)
    return bytes(lo), bytes(hi)


def solid_above(room: Any, table: Any) -> list[tuple[int, int]]:
    """The (row, column) of every drifting Metatile of the Room with a solid Metatile directly above it (R54.5)."""
    out = []
    w = room.width
    for i, m in enumerate(room.metatiles):
        if m >= len(table.entries) or not table.entries[m].drift or i < w:
            continue
        above = room.metatiles[i - w]
        if above < len(table.entries) and table.entries[above].collision == SOLID:
            out.append(divmod(i, w))
    return out


def warn_solid_above(world: Any, errors: ErrorList) -> None:
    """R54.5: one warning for each Room that holds a drifting Metatile with a solid Metatile above it (the first cell and the count are named). A cell in a passage that the Player
    cannot stand up in is the exception of R54.5: a solid Metatile directly above leaves no cell for the Player at all, so the exception never has a cell to excuse."""
    table = world.table
    if table is None or not any(e.drift for e in table.entries):
        return
    for name in world.room_order():
        room = world.rooms[name]
        cells = solid_above(room, table)
        if cells:
            row, col = cells[0]
            index = row * room.width + col
            line = room.cell_lines[index] if index < len(room.cell_lines) else 1
            errors.add_text(room.file, line, f"{room.layer_path}.data[{index}]",
                            f"an empty Metatile above each drifting Metatile, for the water of a stream (Room {name}, R54.5)",
                            f"a solid Metatile above the drifting Metatile at row {row}, column {col}" + (f" and {len(cells) - 1} more" if len(cells) > 1 else ""),
                            severity="warning")


def report_lines(models: Mapping[str, Any]) -> list[str]:
    """The Build_Report lines of the drifting Metatiles: one per Metatile with its direction and speed."""
    data = models.get("metatiles.yaml")
    out = []
    for m in (data or {}).get("metatiles", ()):
        d = m.get("drift")
        if d:
            out.append(f"  Drift of Metatile {m['name']}: {d['direction']} at {d['speed']:g} pixels a frame")
    return out
