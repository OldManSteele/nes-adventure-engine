"""Unlit Rooms for the Build_Tool (task 28.4 part A; R58.1, R58.2, R58.7; decision D10 of docs/spec-proposals/mage-game-engine-features.md; modelled on the gate twins of abilities.py).
An Environment of kind `unlit` darkens a Room with no Engine change: every Metatile that an unlit Room uses (Metatile 0 too: it may carry a background pattern) gets a dim twin, a Metatile_Table entry with the same
Tiles, collision and props but background palette 2 (the Dim_Palette), the name suffix `#unlit` and no dynamic bit. The Metatile_Map of an unlit Room in the Room blob holds the twins, so the Engine's stream
builders draw the Room with palette 2 everywhere. The twins come after the gate twins (abilities.with_twins) in the table and count against its 256 entries (R1.34, R9.13).
A project with no unlit Room has no twins and keeps its bytes."""
from __future__ import annotations
import dataclasses
from typing import Any, Mapping
from .diagnostics import ErrorList

SUFFIX = "#unlit"
DIM_PALETTE = 2
KEPT_PALETTES = (2, 3)      # the palettes an unlit Room may not use in its map: 2 is the Dim_Palette, 3 belongs to the HUD
GATE_KIND = "Ability_Gate"


def twin_sources(rooms: Mapping[str, Any], unlit: set[str]) -> list[int]:
    """The Metatile indices that the unlit Rooms use, sorted, Metatile 0 included: each gets one twin entry shared by every unlit Room."""
    found: set[int] = set()
    for name in unlit:
        if name in rooms:
            found.update(rooms[name].metatiles)
    return sorted(found)


def with_twins(table: Any, sources: list[int]) -> tuple[Any, dict[int, int]]:
    """The Metatile_Table plus one `#unlit` twin per source index (palette 2, the same Tiles, collision and drift, no dynamic bit); and source index -> twin index. The dynamic set is kept."""
    n = len(table.entries)
    twins = {s: n + k for k, s in enumerate(sources)}
    entries = table.entries + tuple(dataclasses.replace(table.entries[s], name=table.entries[s].name + SUFFIX, palette=DIM_PALETTE) for s in sources)
    return dataclasses.replace(table, entries=entries), twins


def twin_map(room: Any, twins: Mapping[int, int]) -> bytes:
    """The Metatile_Map of an unlit Room with every index replaced by its twin."""
    return bytes(twins.get(m, m) for m in room.metatiles)


def check_unlit_rooms(rooms: Mapping[str, Any], unlit: set[str], table: Any, errors: ErrorList) -> None:
    """The Config_Errors of an unlit Room: a Metatile of palette 2 or 3 in its map (R58.2) and an Ability_Gate (the gate twins have no dim version, so a gate in a dark Room would show lit)."""
    for name in sorted(unlit):
        room = rooms.get(name)
        if room is None:
            continue
        for p in room.placements:
            if p.kind == GATE_KIND:
                errors.add_text(room.file, p.line, f"placements[{p.name}]" if p.name else f"placements[{GATE_KIND}]", "no Ability_Gate in an unlit Room",
                                f"Room {name}: an unlit Room cannot hold an Ability_Gate (the gate twins have no dim version, so a gate in a dark Room would show lit)")
        seen: set[int] = set()
        for i, m in enumerate(room.metatiles):
            if m in seen or m >= len(table.entries):
                continue
            seen.add(m)
            entry = table.entries[m]
            if entry.palette in KEPT_PALETTES:
                line = room.cell_lines[i] if i < len(room.cell_lines) else 1
                errors.add_text(room.file, line, f"{room.layer_path}.data[{i}]", "a Metatile of palette 0 or 1 in an unlit Room",
                                f"Room {name}: Metatile {entry.name} uses palette {entry.palette}, which an unlit Room keeps for the Dim_Palette (R58.2)")


def check_unlit_table(table: Any, sources: list[int], errors: ErrorList) -> None:
    """The table (with its gate twins) plus the unlit twins must fit the 256 entries (R1.34)."""
    from .limits import MAX_METATILES
    if sources and len(table.entries) + len(sources) > MAX_METATILES:
        errors.add_text(table.file, 1, "metatiles", f"at most {MAX_METATILES} Metatile_Table entries including the {len(sources)} dim twins of the unlit Rooms (R1.34, R58.7)",
                        f"{len(table.entries) + len(sources)}")
