"""Graded Lights, experiment (docs/maintainer-notes/task-28/28.5-fade-experiment.md): the half-lit twin Tiles.
With `lights: {fade: true}` every Metatile that an unlit Room uses has, after its dim twin (unlit.py), a half-lit twin (unlit.with_half_twins): the same collision and palette as its source, and Tiles of its own
whose colour indices are one step darker (3 -> 2, 2 -> 1, 1 stays 1, 0 stays 0). The Engine (light_a.s under LIGHTS_FADE) draws the half twin of dim twin t, which is t + LIGHTS_TWINS, in the edge cells of a Light.
The darker Tiles are appended to the tileset CHR of every Area that holds an unlit Room, from the same Tile index in each (the Metatile_Table is shared by the Areas). Without `fade` nothing here runs."""
from __future__ import annotations
from typing import Any, Sequence
from .diagnostics import ErrorList
TILE_BYTES = 16
MAX_TILES = 256             # the background pattern tables of an Area (2 banks)
def darken_tile(tile: bytes) -> bytes:
    """The 16 CHR bytes of a Tile with colour 3 -> 2 and 2 -> 1 (1 and 0 stay). Plane 0 is bytes 0 to 7 and plane 1 bytes 8 to 15: new plane 0 = p0 xor p1, new plane 1 = p0 and p1."""
    if len(tile) != TILE_BYTES:
        raise ValueError("a Tile is 16 bytes")
    return bytes(tile[i] ^ tile[i + 8] for i in range(8)) + bytes(tile[i] & tile[i + 8] for i in range(8))
def apply_fade(data: Any, models: Any, rooms: Any, area_chr: list, errors: ErrorList) -> int:
    """Gives every half-lit twin its own darker Tiles: appends them to the CHR of each Area with an unlit Room (area_chr is changed in place) and rewrites the Tile bytes of the twins in data.metatile_table.
    Returns the number of Tiles added to each such Area (0 after a Config_Error)."""
    from .environment import unlit_rooms
    half_first, n = data.fade
    table = bytearray(data.metatile_table)
    used = sorted({table[c * 256 + half_first + k] for k in range(n) for c in range(4)})
    unlit = unlit_rooms(models, rooms)
    areas = models["areas.yaml"]["areas"]
    targets = [i for i, a in enumerate(areas) if unlit & set(a.get("rooms") or ())]
    for i in targets:
        if areas[i].get("tile_animation"):
            errors.add_text("config/areas.yaml", getattr(areas[i], "line", 1), f"areas[{areas[i].get('name', i)}].tile_animation", "no tile_animation in an Area with an unlit Room when lights.fade is on (the half-lit Tiles sit after the tileset)", "tile_animation")
    if errors.errors or not targets or any(area_chr[i] is None for i in targets):
        return 0
    base = max(len(area_chr[i]) // TILE_BYTES for i in targets)
    base = max(base, max(used) + 1)
    if base + len(used) > MAX_TILES:
        errors.add_text("config/areas.yaml", 1, "areas.tileset", f"at most {MAX_TILES - len(used)} Tiles in an Area with an unlit Room when lights.fade is on ({len(used)} half-lit Tiles are added)", f"{base} Tiles")
        return 0
    alloc = {t: base + k for k, t in enumerate(used)}
    for i in targets:
        chr_bytes = bytes(area_chr[i]).ljust(base * TILE_BYTES, b"\0")
        area_chr[i] = chr_bytes + b"".join(darken_tile(chr_bytes[t * TILE_BYTES:(t + 1) * TILE_BYTES]) for t in used)
    for c in range(4):
        for k in range(n):
            table[c * 256 + half_first + k] = alloc[table[c * 256 + half_first + k]]
    data.metatile_table = bytes(table)
    return len(used)
