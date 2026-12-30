"""Sprite_Definitions, sprite CHR placement, `sprite_table` and `projectile_table` (task 7.8; R3.9 to R3.13, R3.15, R5.12 to R5.14,
R23.24, R23.35, R30.24; design 6.1, 6.6).

What the Schema checks already (task 6.3): every field and range of a Sprite_Definition and of its Animations, the `idle` Animation, a
step that names a frame the sprite does not have (R3.10), every sprite reference (R3.12) and the Player_Hitbox ranges (R3.9). This
module adds what needs the PNG files and the other files together:

1. the sprite sheet PNG (R3.13): its size, and every pixel's color index 0 to 3;
2. the CHR placement (R5.13): `shared` Tiles in the Shared_Sprite_Bank (64 Tiles, tile numbers 0 to 63 of the sprite pattern table),
   `area` Tiles in the Area windows (192 Tiles, tile numbers 64 to 255) of every Area that can show the Sprite_Definition; identical
   Tiles are stored once per bank; a Tile has the same tile number in every Area that shows it, so one `sprite_table` serves all Areas;
3. the `sprite_table` (R5.12) and the `projectile_table` (R23.24, R23.35), with a decoder for each (the round trip of R5.14);
4. the Sprite count (R30.24) and the Sprite_Budget checks that follow from it, and the worst-case Sprite count per scanline of a Room.

Order. Sprite_Definitions and projectile definitions are numbered in the order of their NAMES, not of their position in the file, so
that listing the entries of `sprites.yaml` in another order gives the same bytes (task 7.8 verify line). A Tile is placed in the order
of the first Sprite_Definition (by name), frame, row and column that uses it.

Binary layouts (little-endian, signed bytes are two's complement):

`sprite_table`: u8 count N, N x u16 offset of each entry from the start of the table, then the entries. One entry:
    u8 Sprite count, u8 frame width (Tiles), u8 frame height, u8 frame count, u8 Sprite_Palette, u8 Animation count,
    u8 hitbox width, u8 hitbox height, s8 hitbox x offset, s8 hitbox y offset,
    per frame, per Sprite in row-major order: u8 tile number, s8 x offset, s8 y offset (the origin offset already subtracted, R5.12),
    per Animation: u8 Animation id, u8 loop flag, u8 step count, per step u8 frame, u8 duration.
`projectile_table`: u8 count N, N x u16 offset, then the entries. One entry:
    u8 motion (0 straight, 1 arc, 2 reserved, 3 custom), u8 speed (1/16 px/frame), u8 sprite index, u8 lifetime, u8 gravity, u8 lift,
    u8 reserved (always 0; was the homing turn rate), u8 fuse (0 none), u8 radius (0 none, 255 screen), u8 pattern count P, then per pattern: u8 shot count C and, for each
    of the 2 Aim_Directions (forward, up; task 13A.2: the diagonal rows are gone, R4.8, R4.21) and each of the C shots, s8 vx, s8 vy in 1/16 px/frame (for a
    right-facing shot; the Engine mirrors vx when the Player faces left)."""
from __future__ import annotations

import math
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from .banks import Table
from .chrconv import BYTES_PER_TILE, TILE, convert_indices, first_bad_pixel, read_indexed_png
from .diagnostics import ErrorList, display_path
from .limits import DEFAULT_MAX_ACTIVE_ENEMIES
from .tiledload import TiledRoom

SHARED_TILES = 64
AREA_TILES = 192
AREA_TILE_BASE = SHARED_TILES           # the first Area tile number in the sprite pattern table
# Task 14.1 part C (the game ROM, `build --game`): the OAM builder draws Tiles without a Sprite_Definition (the knife's three are below): $5B the solid colour 2 (the Swing), $5C the thin Swing, $5D the Grapple_Point ring, $5E the grapple rope knot
# (engine/src/chr.s, the same bytes). The Engine's CHR bank used to be R3 (Tiles 64 to 127); the Area's sprite window is R3 to R5 now, so every Area's window carries these four Tiles at their numbers (slots 27 to 30).
ENGINE_SPRITE_TILES = {
    0x5B: bytes([0x00] * 8 + [0xFF] * 8),
    0x5C: bytes([0x00] * 8 + [0xFF, 0xFF, 0xFF, 0xFF, 0x00, 0x00, 0x00, 0x00]),
    0x5D: bytes([0x3C, 0x42, 0x81, 0x99, 0x99, 0x81, 0x42, 0x3C, 0x3C, 0x42, 0x81, 0x81, 0x81, 0x81, 0x42, 0x3C]),
    0x5E: bytes([0x00, 0x00, 0x18, 0x3C, 0x3C, 0x18, 0x00, 0x00] * 2),
    # The knife of the Swing (oam_build.s swing_knife, facing right, mirrored to the left): $5F the grip and crossguard, $60 the blade, $61 the point (slots 31 to 33; chr.s has the same bytes)
    0x5F: bytes([0x00, 0x03, 0x01, 0xFD, 0xA9, 0x01, 0x03, 0x00, 0x00, 0x00, 0x02, 0x02, 0x56, 0x02, 0x00, 0x00]),
    0x60: bytes([0x00, 0x00, 0xFF, 0xFF, 0xFF, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0xFF, 0xFF, 0xFF, 0x00, 0x00]),
    0x61: bytes([0x00, 0x00, 0xFC, 0xFF, 0xE2, 0x10, 0x00, 0x00, 0x00, 0x00, 0x00, 0xFC, 0xFC, 0xE0, 0x00, 0x00]),
}
MAX_SPRITE_DEFS = 256                   # a sprite index is one byte
SPRITES_FILE = "config/sprites.yaml"
AREAS_FILE = "config/areas.yaml"
PLAYFIELD_TOP = 48                      # the HUD_Band height (R30.22, task 30): Playfield scanlines are 48 to 239
PLAYFIELD_WIDTH, PLAYFIELD_HEIGHT = 256, 192
METATILE = 16
TOTAL_BUDGET = 64                       # R30.2
ENEMY_PROJECTILE_SLOTS = 4              # R27.2: at most 4 Enemy projectiles are live at once (proj.h: PROJ_SLOTS 8 minus the 4 Player slots)

# Animation ids: the names the Engine itself selects (R3.11, R3.12, design 6.6), then every other name in sorted order.
BUILT_IN_ANIMATIONS = ("idle", "walk", "jump", "fall", "land", "climb", "hurt", "death", "swing", "attack", "telegraph", "slide")     # task 13A.9: slide is id 11 (oam_build.s pstate_anim)
MOTIONS = {"straight": 0, "arc": 1, "burst": 2}      # motion id 2 is burst (task 29.2 spell 4, R64; it was reserved for the homing motion, which was removed); 3 is custom
CUSTOM_MOTION = 3
RADIUS_SCREEN = 255
# The two Aim_Directions as a heading in half steps of the 64-step circle (128 half steps = a full turn, 0 = forward, positive = up). Task 13A.2: no diagonal, no downward (R4.8, R4.21).
# Enemies share the table: an Enemy shot (eproj_spawn) uses the same two entries (the engine fires Enemy shots forward, aim 0).
AIM_HEADINGS = (0, 32)
AIM_NAMES = ("forward", "up")
STRAIGHT_DOWN = 96                      # the heading of straight down, in half steps


# ------------------------------------------------------------------------------------------------ reading the definitions

@dataclass(frozen=True)
class Hitbox:
    width: int
    height: int
    offset_x: int
    offset_y: int


@dataclass(frozen=True)
class Animation:
    name: str
    loop: bool
    steps: tuple[tuple[int, int], ...]          # (frame, duration)


@dataclass(frozen=True)
class SpriteDef:
    name: str
    file: str
    line: int
    sheet: str
    frame_width: int
    frame_height: int
    frames: int
    origin_x: int
    origin_y: int
    palette: int
    placement: str
    hitbox: Hitbox
    animations: tuple[Animation, ...]
    placement_line: int = 1

    @property
    def sprite_count(self) -> int:              # R30.24
        return self.frame_width * self.frame_height

    @property
    def tile_count(self) -> int:                # Tiles in the sheet, before identical Tiles are merged
        return self.sprite_count * self.frames


def _files(models: Mapping[str, Any], stem: str):
    """(file name, data) of `<stem>.yaml` and every split file `<stem>.<name>.yaml`, in sorted order."""
    for file in sorted(models):
        if file.split(".", 1)[0] == stem and isinstance(models[file], dict):
            yield file, models[file]


def read_sprite_defs(models: Mapping[str, Any]) -> list[SpriteDef]:
    """Every Sprite_Definition of the checked files, sorted by name (the sprite index order)."""
    out = []
    for file, data in _files(models, "sprites"):
        for rec in data.get("sprites", ()):
            box = rec["hitbox"]
            anims = tuple(Animation(a["name"], bool(a.get("loop", True)), tuple((s["frame"], s["duration"]) for s in a["steps"]))
                          for a in rec["animations"])
            out.append(SpriteDef(rec["name"], f"config/{file}", getattr(rec, "line", 1), rec["sheet"], rec["frame_width"], rec["frame_height"],
                                 rec["frames"], rec["origin_x"], rec["origin_y"], rec["palette"], rec["placement"],
                                 Hitbox(box["width"], box["height"], box["offset_x"], box["offset_y"]), anims,
                                 getattr(rec, "key_lines", {}).get("placement", getattr(rec, "line", 1))))
    return sorted(out, key=lambda d: d.name)


def animation_ids(defs: Sequence[SpriteDef]) -> dict[str, int]:
    """Animation name to id: the built-in names first, then every other name used by any Sprite_Definition in sorted order."""
    ids = {n: i for i, n in enumerate(BUILT_IN_ANIMATIONS)}
    extra = sorted({a.name for d in defs for a in d.animations} - set(ids))
    ids.update({n: len(BUILT_IN_ANIMATIONS) + i for i, n in enumerate(extra)})
    return ids


# ------------------------------------------------------------------------------------------------ sprite sheets (R3.13)

def sheet_path(d: SpriteDef, project: Path, errors: ErrorList) -> Path | None:
    p = (project / d.sheet).resolve()
    root = project.resolve()
    if root != p and root not in p.parents:
        errors.add_text(d.file, d.line, f"sprites[{d.name}].sheet", "a path inside the Game_Project", d.sheet)
        return None
    return p


def sheet_tiles(d: SpriteDef, project: Path, errors: ErrorList) -> list[list[list[bytes]]] | None:
    """The 16-byte Tiles of a sprite sheet as tiles[frame][row][column], or None after Config_Errors that name the PNG, the
    Sprite_Definition and (for a bad pixel) the frame, Tile column and Tile row of the first offending Tile."""
    path = sheet_path(d, project, errors)
    if path is None:
        return None
    shown = display_path(path, project)
    tmp = ErrorList()
    img = read_indexed_png(path, project, tmp)
    if img is None:
        for e in tmp.items:
            errors.add_text(e.file, e.line, f"sprites[{d.name}].{e.field}", e.expected, e.found)
        return None
    want_w, want_h = d.frame_width * TILE * d.frames, d.frame_height * TILE
    if (img.width, img.height) != (want_w, want_h):
        errors.add_text(shown, 1, f"sprites[{d.name}].size",
                        f"{want_w} x {want_h} pixels (frame width {d.frame_width} x 8 x {d.frames} frames, frame height {d.frame_height} x 8)",
                        f"{img.width} x {img.height} pixels")
        return None
    for f in range(d.frames):
        for r in range(d.frame_height):
            for c in range(d.frame_width):
                hit = first_bad_pixel(img, f * d.frame_width + c, r)
                if hit is not None:
                    errors.add_text(shown, 1, f"sprites[{d.name}].frame[{f}].tile[column {c}, row {r}]", "pixel color indices 0 to 3",
                                    f"color index {hit[2]} at pixel ({hit[0]}, {hit[1]})")
                    return None
    data = convert_indices(img, shown, ErrorList())
    cols = d.frame_width * d.frames
    assert data is not None
    return [[[data[((r * cols) + f * d.frame_width + c) * BYTES_PER_TILE:((r * cols) + f * d.frame_width + c + 1) * BYTES_PER_TILE]
              for c in range(d.frame_width)] for r in range(d.frame_height)] for f in range(d.frames)]


# ------------------------------------------------------------------------------------------------ which Areas show which sprite

def _by_name(models: Mapping[str, Any], stem: str, key: str) -> dict[str, Any]:
    return {r["name"]: r for _f, data in _files(models, stem) for r in data.get(key, ())}


def _projectile_refs(node: Any, out: set[str], minions: set[str]) -> None:
    """Every projectile (key `projectile` holding a name) and Summoner minion (key `minion`) in a Boss definition."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "projectile" and isinstance(v, str):
                out.add(v)
            elif k == "minion" and isinstance(v, str):
                minions.add(v)
            else:
                _projectile_refs(v, out, minions)
    elif isinstance(node, (list, tuple)):
        for v in node:
            _projectile_refs(v, out, minions)


def sprites_of_definition(models: Mapping[str, Any], kind: str, name: str) -> set[str]:
    """The Sprite_Definitions that one placed Enemy, Boss or Item can show: its own, its projectiles, its drop and reward
    Items and (Summoner) its minions (R5.13)."""
    enemies, bosses = _by_name(models, "enemies", "enemies"), _by_name(models, "bosses", "bosses")
    items, projectiles = _by_name(models, "items", "items"), _by_name(models, "projectiles", "projectiles")
    out: set[str] = set()
    todo_enemies: list[str] = []
    todo_projectiles: set[str] = set()
    todo_items: list[str] = []
    if kind == "Item":
        todo_items.append(name)
    elif kind == "Enemy":
        todo_enemies.append(name)
    elif kind == "Boss" and name in bosses:
        b = bosses[name]
        out.add(b["sprite"])
        todo_items.append(b.get("reward", {}).get("item", ""))
        minions: set[str] = set()
        _projectile_refs(b, todo_projectiles, minions)
        todo_enemies += sorted(minions)
    seen: set[str] = set()
    while todo_enemies:
        e = enemies.get(todo_enemies.pop())
        if e is None or e["name"] in seen:
            continue
        seen.add(e["name"])
        out.add(e["sprite"])
        weapon = e.get("weapon") or {}
        if weapon.get("projectile"):
            todo_projectiles.add(weapon["projectile"])
        if (e.get("drop") or {}).get("item"):
            todo_items.append(e["drop"]["item"])
    for p in todo_projectiles:
        if p in projectiles:
            out.add(projectiles[p]["sprite"])
    for i in todo_items:
        if i in items:
            out.add(items[i]["sprite"])
    return out


def weapon_records(models: Mapping[str, Any]):
    """(file, field path, record, weapon-fields mapping) of every Weapon, including the Weapon of a weapon-action Special_Item."""
    for file, data in _files(models, "weapons"):
        for section in ("main_weapons", "temporary_weapons"):
            for i, w in enumerate(data.get(section, ())):
                yield f"config/{file}", f"{section}[{w['name']}]", w, w
        for s in data.get("special_items", ()):
            if s.get("action", "weapon") == "weapon" and isinstance(s.get("weapon"), dict):
                yield f"config/{file}", f"special_items[{s['name']}].weapon", s, s["weapon"]


def player_shared_sprites(models: Mapping[str, Any]) -> dict[str, str]:
    """Sprite name to the reason it must be `shared` (R5.13): the Player's sprite, and every sprite a Weapon references."""
    need: dict[str, str] = {}
    for _f, data in _files(models, "game"):
        if data.get("player_sprite"):
            need.setdefault(data["player_sprite"], "the Player (game.yaml player_sprite)")
    projectiles = _by_name(models, "projectiles", "projectiles")
    for _file, path, _rec, w in weapon_records(models):
        refs = []
        if w.get("projectile"):
            refs.append(w["projectile"])
        if isinstance(w.get("swing_projectile"), dict):
            refs.append(w["swing_projectile"]["projectile"])
        for p in refs:
            if p in projectiles:
                need.setdefault(projectiles[p]["sprite"], f"the Weapon {path}")
        if w.get("swing_sprite"):
            need.setdefault(w["swing_sprite"], f"the Weapon {path}")
    for _f, data in _files(models, "weapons"):
        for s in data.get("special_items", ()):
            util = s.get("utility")
            if isinstance(util, dict) and util.get("sprite"):
                need.setdefault(util["sprite"], f"the Special_Item {s['name']}")
    return need


def sprites_by_area(models: Mapping[str, Any], rooms: Mapping[str, TiledRoom]) -> list[tuple[str, int, set[str]]]:
    """For each Area in declaration order: (name, line, the Sprite_Definitions its Rooms can show). A Room shows what its placements
    reference (R5.13). Rooms that no Area lists are in no Area."""
    out = []
    cache: dict[tuple[str, str], set[str]] = {}
    for _f, data in _files(models, "areas"):
        for area in data.get("areas", ()):
            shown: set[str] = set()
            for r in area.get("rooms", ()):
                for p in getattr(rooms.get(r), "placements", ()):
                    if p.kind in ("Enemy", "Boss", "Item"):
                        key = (p.kind, p.name)
                        if key not in cache:
                            cache[key] = sprites_of_definition(models, p.kind, p.name)
                        shown |= cache[key]
            out.append((area["name"], getattr(area, "line", 1), shown))
    return out


# ------------------------------------------------------------------------------------------------ CHR placement (R5.13)

@dataclass
class Placement:
    shared_chr: bytes = b""                                            # SHARED_TILES x 16 bytes
    area_chr: list[bytes] = field(default_factory=list)                # per Area (declaration order), AREA_TILES x 16 bytes each
    tile_numbers: dict[str, list[list[list[int]]]] = field(default_factory=dict)     # name -> [frame][row][column] -> tile number
    shared_used: int = 0
    area_used: list[tuple[str, int]] = field(default_factory=list)     # per Area: name, unique Tiles


def _largest(defs: Sequence[SpriteDef]) -> str:
    top = sorted(defs, key=lambda d: (-d.tile_count, d.name))[:3]
    return ", ".join(f"{d.name} ({d.tile_count} Tiles)" for d in top)


def _flat(tiles: list[list[list[bytes]]]):
    for fr in tiles:
        for row in fr:
            yield from row


def place_tiles(defs: Sequence[SpriteDef], tiles: Mapping[str, list[list[list[bytes]]]],
                areas: Sequence[tuple[str, int, set[str]]], errors: ErrorList,
                must_share: Mapping[str, str] | None = None, engine_tiles: Mapping[int, bytes] | None = None) -> Placement | None:
    """Put every Tile in its bank and give every Sprite_Definition its tile numbers. Returns None after Config_Errors. `engine_tiles` (tile number -> 16 bytes, the game ROM) are put at the same place of every Area window
    and are not available to the Sprite_Definitions."""
    reserved = {n - AREA_TILE_BASE for n in (engine_tiles or {})}
    before = len(errors.errors)
    by_name = {d.name: d for d in defs}
    for name, why in sorted((must_share or {}).items()):
        d = by_name.get(name)
        if d is not None and d.placement != "shared":
            errors.add_text(d.file, d.placement_line, f"sprites[{name}].placement", f"shared (the {why} uses this Sprite_Definition, R5.13)", d.placement)
    ordered = sorted(defs, key=lambda d: d.name)
    result = Placement()
    numbers: dict[str, list[list[list[int]]]] = {
        d.name: [[[0] * d.frame_width for _ in range(d.frame_height)] for _ in range(d.frames)] for d in ordered}
    # the Shared_Sprite_Bank
    shared_defs = [d for d in ordered if d.placement == "shared"]
    slots: dict[bytes, int] = {}
    for d in shared_defs:
        for t in _flat(tiles[d.name]):
            slots.setdefault(t, len(slots))
    if len(slots) > SHARED_TILES:
        errors.add_text(SPRITES_FILE, 1, "Shared_Sprite_Bank", f"at most {SHARED_TILES} Tiles", f"{len(slots)} Tiles. Largest Sprite_Definitions: {_largest(shared_defs)}")
    for d in shared_defs:
        for f, fr in enumerate(tiles[d.name]):
            for r, row in enumerate(fr):
                for c, t in enumerate(row):
                    numbers[d.name][f][r][c] = slots[t]
    shared = bytearray(SHARED_TILES * BYTES_PER_TILE)
    for t, i in slots.items():
        if i < SHARED_TILES:
            shared[i * BYTES_PER_TILE:(i + 1) * BYTES_PER_TILE] = t
    result.shared_chr, result.shared_used = bytes(shared), len(slots)
    # the Area windows
    need: dict[bytes, set[int]] = {}
    order: list[bytes] = []
    per_area: list[set[bytes]] = [set() for _ in areas]
    shown_anywhere: set[str] = set()
    for ai, (_n, _l, names) in enumerate(areas):
        for d in ordered:
            if d.placement == "area" and d.name in names:
                shown_anywhere.add(d.name)
    for d in ordered:
        if d.placement != "area":
            continue
        if d.name not in shown_anywhere:
            errors.add_text(d.file, d.line, f"sprites[{d.name}]", "a Sprite_Definition that an Area can show (its Tiles are placed in no Area)",
                            "no Room placement reaches it", severity="warning")
            continue
        for t in _flat(tiles[d.name]):
            if t not in need:
                need[t] = set()
                order.append(t)
            for ai, (_n, _l, names) in enumerate(areas):
                if d.name in names:
                    need[t].add(ai)
                    per_area[ai].add(t)
    for ai, (name, line, names) in enumerate(areas):
        result.area_used.append((name, len(per_area[ai])))
        if len(per_area[ai]) > AREA_TILES - len(reserved):
            shown = [d for d in ordered if d.placement == "area" and d.name in names]
            errors.add_text(AREAS_FILE, line, f"areas[{name}]", f"at most {AREA_TILES - len(reserved)} Tiles in the Area windows" + (f" ({len(reserved)} of the {AREA_TILES} are the Engine's)" if reserved else ""),
                            f"{len(per_area[ai])} Tiles. Largest Sprite_Definitions: {_largest(shown)}")
    if len(errors.errors) > before:
        return None
    occupied: list[set[int]] = [set(reserved) for _ in areas]
    slot_of: dict[bytes, int] = {}
    chrs = [bytearray(AREA_TILES * BYTES_PER_TILE) for _ in areas]
    for n, data in (engine_tiles or {}).items():
        for c in chrs:
            c[(n - AREA_TILE_BASE) * BYTES_PER_TILE:(n - AREA_TILE_BASE + 1) * BYTES_PER_TILE] = data
    for t in order:
        s = next((s for s in range(AREA_TILES) if all(s not in occupied[a] for a in need[t])), None)
        if s is None:
            names = ", ".join(areas[a][0] for a in sorted(need[t]))
            errors.add_text(AREAS_FILE, 1, "Area windows", f"a free tile number below {AREA_TILES} in every Area that shows a Tile",
                            f"none free in the Areas {names} (a Tile has one tile number in every Area that shows it)")
            return None
        slot_of[t] = s
        for a in need[t]:
            occupied[a].add(s)
            chrs[a][s * BYTES_PER_TILE:(s + 1) * BYTES_PER_TILE] = t
    for d in ordered:
        if d.placement == "area" and d.name in shown_anywhere:
            for f, fr in enumerate(tiles[d.name]):
                for r, row in enumerate(fr):
                    for c, t in enumerate(row):
                        numbers[d.name][f][r][c] = AREA_TILE_BASE + slot_of[t]
    result.area_chr = [bytes(c) for c in chrs]
    result.tile_numbers = numbers
    return result


# ------------------------------------------------------------------------------------------------ the sprite_table (R5.12)

def _s8(v: int) -> int:
    return v & 0xFF


def emit_sprite_table(defs: Sequence[SpriteDef], numbers: Mapping[str, list[list[list[int]]]]) -> bytes:
    """The `sprite_table` of the layout at the top of this file. Entry i is the i-th definition by name."""
    ids = animation_ids(defs)
    entries = []
    for d in sorted(defs, key=lambda d: d.name):
        e = bytearray([d.sprite_count, d.frame_width, d.frame_height, d.frames, d.palette, len(d.animations), d.hitbox.width, d.hitbox.height,
                       _s8(d.hitbox.offset_x), _s8(d.hitbox.offset_y)])
        for f in range(d.frames):
            for r in range(d.frame_height):
                for c in range(d.frame_width):
                    e += bytes([numbers[d.name][f][r][c], _s8(c * TILE - d.origin_x), _s8(r * TILE - d.origin_y)])
        for a in d.animations:
            e += bytes([ids[a.name], 1 if a.loop else 0, len(a.steps)])
            for frame, duration in a.steps:
                e += bytes([frame, duration])
        entries.append(bytes(e))
    return _with_directory(entries)


def _with_directory(entries: Sequence[bytes]) -> bytes:
    head = 1 + 2 * len(entries)
    offsets, at = [], head
    for e in entries:
        offsets.append(at)
        at += len(e)
    return bytes([len(entries)]) + b"".join(struct.pack("<H", o) for o in offsets) + b"".join(entries)


def _entries(blob: bytes) -> list[bytes]:
    n = blob[0]
    offs = [struct.unpack_from("<H", blob, 1 + 2 * i)[0] for i in range(n)] + [len(blob)]
    return [blob[offs[i]:offs[i + 1]] for i in range(n)]


@dataclass(frozen=True)
class DecodedSprite:
    sprite_count: int
    frame_width: int
    frame_height: int
    palette: int
    hitbox: Hitbox
    frames: tuple[tuple[tuple[int, int, int], ...], ...]        # per frame, per Sprite: (tile number, x offset, y offset)
    animations: tuple[tuple[int, bool, tuple[tuple[int, int], ...]], ...]       # (Animation id, loop, steps)


def _signed(b: int) -> int:
    return b - 256 if b > 127 else b


def decode_sprite_table(blob: bytes) -> list[DecodedSprite]:
    out = []
    for e in _entries(blob):
        count, fw, fh, frames, palette, n_anim, hw, hh, hx, hy = e[:10]
        at = 10
        fr = []
        for _ in range(frames):
            sprites = []
            for _ in range(count):
                sprites.append((e[at], _signed(e[at + 1]), _signed(e[at + 2])))
                at += 3
            fr.append(tuple(sprites))
        anims = []
        for _ in range(n_anim):
            aid, loop, n = e[at], e[at + 1], e[at + 2]
            at += 3
            anims.append((aid, bool(loop), tuple((e[at + 2 * i], e[at + 2 * i + 1]) for i in range(n))))
            at += 2 * n
        out.append(DecodedSprite(count, fw, fh, palette, Hitbox(hw, hh, _signed(hx), _signed(hy)), tuple(fr), tuple(anims)))
    return out


def decode_frame_pixels(entry: DecodedSprite, frame: int, chr_bank: Mapping[int, bytes]) -> list[list[int]]:
    """The pixels (rows of color indices) of one frame from the CHR Tiles (`chr_bank` maps tile number to 16 bytes), laid out by the
    Sprite offsets with the lowest offset at the top-left. Used by the round-trip tests."""
    px: dict[tuple[int, int], int] = {}
    for tile, x, y in entry.frames[frame]:
        data = chr_bank[tile]
        for r in range(TILE):
            for c in range(TILE):
                px[(x + c, y + r)] = ((data[r] >> (7 - c)) & 1) | (((data[r + TILE] >> (7 - c)) & 1) << 1)
    xs, ys = sorted({k[0] for k in px}), sorted({k[1] for k in px})
    return [[px[(x, y)] for x in range(xs[0], xs[-1] + 1)] for y in range(ys[0], ys[-1] + 1)]


def chr_bank_for_area(placement: Placement, area_index: int | None) -> dict[int, bytes]:
    """tile number to 16 bytes, for the Shared_Sprite_Bank and (when `area_index` is given) that Area's windows."""
    bank = {i: placement.shared_chr[i * BYTES_PER_TILE:(i + 1) * BYTES_PER_TILE] for i in range(SHARED_TILES)}
    if area_index is not None:
        data = placement.area_chr[area_index]
        bank.update({AREA_TILE_BASE + i: data[i * BYTES_PER_TILE:(i + 1) * BYTES_PER_TILE] for i in range(AREA_TILES)})
    return bank


# ------------------------------------------------------------------------------------------------ the projectile_table (R23.24, R23.35)

def shot_velocities(speed: int, count: int, step: int) -> list[list[tuple[int, int]]]:
    """For each Aim_Direction, the (vx, vy) of each shot of a pattern of `count` shots `step` steps apart, in 1/16 px/frame. Shots fan
    symmetrically around the Aim_Direction (R23.35). Components are rounded to the nearest 1/16, so the speed along the direction is
    within 1/16 px/frame of `speed`; a rounded vx of 0 with a downward vy is moved to +-1 (R23.21)."""
    out = []
    for base in AIM_HEADINGS:
        row = []
        for i in range(count):
            heading = base + (2 * i - (count - 1)) * step            # half steps of the 64-step circle
            ang = heading * 2 * math.pi / 128
            vx, vy = round(speed * math.cos(ang)), -round(speed * math.sin(ang))
            if vx == 0 and vy > 0:
                vx = -1 if math.cos(ang) < 0 else 1
            row.append((vx, vy))
        out.append(row)
    return out


def shot_headings(count: int, step: int) -> list[list[int]]:
    return [[base + (2 * i - (count - 1)) * step for i in range(count)] for base in AIM_HEADINGS]


def weapon_shots(models: Mapping[str, Any]):
    """(file, field path, line, projectile name, count, step, max_projectiles or None, record) of every shot pattern use of a Weapon."""
    for file, path, rec, w in weapon_records(models):
        pat = w.get("shot_pattern") or {}
        if w.get("projectile"):
            yield (file, f"{path}.shot_pattern", getattr(pat, "line", getattr(w, "line", 1)), w["projectile"], pat.get("count", 1),
                   pat.get("angle_step", 2), w.get("max_projectiles"), rec)
        sw = w.get("swing_projectile")
        if isinstance(sw, dict):
            sp = sw.get("shot_pattern") or {}
            yield (file, f"{path}.swing_projectile.shot_pattern", getattr(sp, "line", getattr(sw, "line", 1)), sw["projectile"],
                   sp.get("count", 1), sp.get("angle_step", 2), None, rec)


def projectile_patterns(models: Mapping[str, Any]) -> dict[str, list[tuple[int, int]]]:
    """Per projectile name, the shot patterns that the Weapons use, as (count, angle step). Pattern 0 is always a single shot (step 0);
    the others follow in sorted order, without repeats. A Weapon's pattern index (the weapon_table of a later task) is its position here."""
    out: dict[str, set[tuple[int, int]]] = {}
    for *_a, name, count, step, _mx, _rec in weapon_shots(models):
        if count > 1:
            out.setdefault(name, set()).add((count, step))
    return {n: [(1, 0)] + sorted(s) for n, s in out.items()}


def check_projectiles(models: Mapping[str, Any], errors: ErrorList) -> None:
    """R23.35: a shot pattern may not produce a projectile heading straight down."""
    for file, path, line, name, count, step, _mx, _rec in weapon_shots(models):
        for aim, headings in zip(AIM_NAMES, shot_headings(count, step)):
            if any(h % 128 == STRAIGHT_DOWN for h in headings):
                errors.add_text(file, line, path, "a shot pattern with no projectile heading straight down (R23.35)",
                                f"count {count}, angle_step {step}: a shot heads straight down when aiming {aim}")
                break


HURTS_PLAYER_BIT = 0x80   # task 30 part B1 (R62): bit 7 of the box row's motion byte (the motions are 0 to 3); byte 13 (was reserved 0) is splash_damage (0: the Weapon's damage)
def splash_in_use(models: Mapping[str, Any]) -> bool:
    return any(d.get("splash_damage") is not None or d.get("hurts_player") for _n, p in _by_name(models, "projectiles", "projectiles").items() for d in [p.get("detonation") or {}])
def emit_projectile_box_table(models: Mapping[str, Any], defs: Sequence[SpriteDef]) -> bytes:
    """Task 10.1 parts C and E: one fixed 16 byte row per projectile, in the order of `projectile_table` (sorted names), after a u8 count N. The combat code reads a row with one shift of the
    kind and no directory walk. Bytes: 0 to 3 the hitbox of the projectile's Sprite_Definition (R23.25) in pixels: x before the center (w >> 1), x after it (w - 1 - (w >> 1)), y before
    (h >> 1), y after; the hitbox is centered on the projectile's position, its first pixel is center - before and its last center + after. 4 to 7 the low bytes of the same four numbers in
    1/16 pixel (x16 mod 256: the solid Metatile test finds out from the low byte of an edge whether the edge entered another Metatile). 8 to 15 the fields of the projectile_table entry that
    the update reads: motion (0 straight, 1 arc, 2 reserved, 3 custom), speed (1/16 px/frame), sprite index, lifetime, gravity, splash_damage (R62; 0 = the Weapon's damage; was reserved 0), fuse (0 none), radius (0 none, 255 screen); bit 7 of the motion byte is hurts_player (R62). The
    sprite_table is in a switched data bank and the projectile_table layout is pinned by the existing ROMs, so the combat build carries this table in the fixed bank."""
    by = {d.name: d for d in defs}
    index = {d.name: i for i, d in enumerate(defs)}
    rows = []
    for _n, p in sorted(_by_name(models, "projectiles", "projectiles").items()):
        h = by[p["sprite"]].hitbox
        det = p.get("detonation") or {}
        radius = 0 if not det else (RADIUS_SCREEN if det.get("radius") == "screen" else int(det.get("radius", 2)))
        box = (h.width >> 1, h.width - 1 - (h.width >> 1), h.height >> 1, h.height - 1 - (h.height >> 1))
        rows.append(bytes(box) + bytes((v * 16) & 255 for v in box)
                    + bytes([MOTIONS.get(p["motion"], CUSTOM_MOTION) | (HURTS_PLAYER_BIT if det.get("hurts_player") else 0), p.get("speed", 32), index[p["sprite"]], p.get("lifetime", 120), p.get("gravity", 0),
                             det.get("splash_damage", 0), det.get("fuse", 60) if det else 0, radius]))
    return bytes([len(rows)]) + b"".join(rows)
def emit_projectile_table(models: Mapping[str, Any], sprite_index: Mapping[str, int]) -> bytes:
    patterns = projectile_patterns(models)
    entries = []
    for name, p in sorted(_by_name(models, "projectiles", "projectiles").items()):
        det = p.get("detonation") or {}
        radius = 0 if not det else (RADIUS_SCREEN if det.get("radius") == "screen" else int(det.get("radius", 2)))
        e = bytearray([MOTIONS.get(p["motion"], CUSTOM_MOTION), p.get("speed", 32), sprite_index[p["sprite"]], p.get("lifetime", 120),
                       p.get("gravity", 0), p.get("lift", 0), 0, det.get("fuse", 60) if det else 0, radius])
        pats = patterns.get(name, [(1, 0)])
        e.append(len(pats))
        for count, step in pats:
            e.append(count)
            for row in shot_velocities(p.get("speed", 32), count, step):
                for vx, vy in row:
                    e += bytes([_s8(vx), _s8(vy)])
        entries.append(bytes(e))
    return _with_directory(entries)


@dataclass(frozen=True)
class DecodedProjectile:
    motion: int
    speed: int
    sprite: int
    lifetime: int
    gravity: int
    lift: int
    turn_rate: int
    fuse: int
    radius: int
    patterns: tuple[tuple[int, tuple[tuple[tuple[int, int], ...], ...]], ...]    # (count, per Aim_Direction a tuple of (vx, vy))


def decode_projectile_table(blob: bytes) -> list[DecodedProjectile]:
    out = []
    for e in _entries(blob):
        at = 10
        pats = []
        for _ in range(e[9]):
            count = e[at]
            at += 1
            aims = []
            for _a in range(len(AIM_HEADINGS)):
                aims.append(tuple((_signed(e[at + 2 * i]), _signed(e[at + 2 * i + 1])) for i in range(count)))
                at += 2 * count
            pats.append((count, tuple(aims)))
        out.append(DecodedProjectile(*e[:9], tuple(pats)))
    return out


# ------------------------------------------------------------------------------------------------ Sprite_Budget (R30.2, R30.4, R30.5, R23.35, R32.14, R41.5)

def budget_values(models: Mapping[str, Any]) -> dict[str, int]:
    from .codegen import sprite_budget
    return dict(sprite_budget(models.get("physics.yaml")))


def check_sprite_budget(models: Mapping[str, Any], defs: Sequence[SpriteDef], errors: ErrorList) -> None:
    """The Sprite_Budget checks that use the Sprite count (R30.24)."""
    by = {d.name: d for d in defs}
    budget = budget_values(models)
    physics = models.get("physics.yaml") or {}
    max_active = int(physics.get("max_active_enemies", DEFAULT_MAX_ACTIVE_ENEMIES))
    total = sum(budget.values())
    if total > TOTAL_BUDGET:
        errors.add_text("config/physics.yaml", getattr(physics.get("sprite_budget"), "line", 1), "sprite_budget",
                        f"category values that add up to at most {TOTAL_BUDGET} (R30.2)", f"{total}")
    for _f, data in _files(models, "game"):
        p = by.get(data.get("player_sprite"))
        if p is not None and p.sprite_count > budget["player"]:
            errors.add_text("config/physics.yaml", 1, "sprite_budget.player", f"at least the Sprite count of the Player metasprite {p.name} ({p.sprite_count}) (R30.4)",
                            str(budget["player"]))
    for file, data in _files(models, "enemies"):
        for e in data.get("enemies", ()):
            d = by.get(e["sprite"])
            if d is not None and d.sprite_count * max_active > budget["enemies"]:
                errors.add_text(f"config/{file}", getattr(e, "key_lines", {}).get("sprite", 1), f"enemies[{e['name']}].sprite",
                                f"a Sprite count times max_active_enemies ({max_active}) of at most sprite_budget.enemies ({budget['enemies']}) (R30.5)",
                                f"{d.name}: {d.sprite_count} x {max_active} = {d.sprite_count * max_active}")
    for file, data in _files(models, "bosses"):
        for b in data.get("bosses", ()):
            d = by.get(b["sprite"])
            if d is None:
                continue
            seg = b.get("archetype") == "Segmented"
            parts = (b.get("params") or {}).get("part_count", 4) if seg else 1
            if d.sprite_count * parts > budget["bosses"]:
                field_name = f"bosses[{b['name']}]." + ("params.part_count" if seg else "sprite")
                errors.add_text(f"config/{file}", getattr(b, "key_lines", {}).get("sprite", 1), field_name,
                                f"a Sprite count (times the part count) of at most sprite_budget.bosses ({budget['bosses']}) (R32.14)",
                                f"{d.name}: {d.sprite_count} x {parts} = {d.sprite_count * parts}")
    for file, data in _files(models, "items"):
        for it in data.get("items", ()):
            d = by.get(it["sprite"])
            if d is not None and d.sprite_count > budget["drops_items"]:
                errors.add_text(f"config/{file}", getattr(it, "key_lines", {}).get("sprite", 1), f"items[{it['name']}].sprite",
                                f"a Sprite count of at most sprite_budget.drops_items ({budget['drops_items']}) (R41.5)", f"{d.name}: {d.sprite_count}")
    projectiles = _by_name(models, "projectiles", "projectiles")
    for file, data in _files(models, "enemies"):        # R27.2, R30.1: every Enemy projectile slot may be live, each with the Sprite count of the projectile
        for e in data.get("enemies", ()):
            shot = (e.get("weapon") or {}).get("projectile")
            d = by.get(projectiles[shot]["sprite"]) if shot in projectiles else None
            if d is not None and d.sprite_count * ENEMY_PROJECTILE_SLOTS > budget["enemy_projectiles"]:
                errors.add_text(f"config/{file}", getattr(e, "key_lines", {}).get("weapon", 1), f"enemies[{e['name']}].weapon.projectile",
                                f"a projectile Sprite count times the {ENEMY_PROJECTILE_SLOTS} Enemy projectile slots of at most sprite_budget.enemy_projectiles ({budget['enemy_projectiles']}) (R27.2)",
                                f"{shot}: {d.sprite_count} x {ENEMY_PROJECTILE_SLOTS} = {d.sprite_count * ENEMY_PROJECTILE_SLOTS}")
    for file, path, line, name, _c, _s, mx, _rec in weapon_shots(models):
        if mx is None or name not in projectiles:
            continue
        d = by.get(projectiles[name]["sprite"])
        if d is not None and mx * d.sprite_count > budget["player_projectiles"]:
            errors.add_text(file, line, path.rsplit(".shot_pattern", 1)[0] + ".max_projectiles",
                            f"max_projectiles times the Sprite count of the projectile at most sprite_budget.player_projectiles ({budget['player_projectiles']}) (R23.35)",
                            f"{mx} x {d.sprite_count} = {mx * d.sprite_count}")


# ------------------------------------------------------------------------------------------------ Sprites per scanline (R30.18, R6.8, R6.11)

@dataclass(frozen=True)
class ScanlineFigure:
    count: int
    scanline: int           # screen scanline, 48 to 239 (the HUD_Band is 0 to 47)
    camera: int             # Camera position along the Scroll_Axis, in pixels


def room_scanlines(room: TiledRoom, models: Mapping[str, Any], by: Mapping[str, SpriteDef]) -> ScanlineFigure | None:
    """The worst-case Sprite count per scanline of a Room (R30.18), or None when the Player's Sprite_Definition is unknown.

    Reading used (the spec leaves details open): the Player at its worst position adds its frame width on any scanline it covers;
    Enemy placements whose frame lies in the Camera_View expanded by the Spawn_Margin count up to Max_Active_Enemies of them per
    scanline (the widest first); a Boss placement counts its frame width times its part count (all Bosses on a scanline together at most the Bosses category); the Player's projectiles
    (the largest max_projectiles times frame width of any Weapon) and the projectiles of the Room's ranged Enemies (up to Max_Active_Enemies
    of the widest) are added on every scanline, each capped by its Sprite_Budget category. Items and drops are not counted. The Camera is
    tried at every position where the set of placements in the window, or the clipping of one at the screen edge, changes."""
    player = None
    for _f, data in _files(models, "game"):
        player = by.get(data.get("player_sprite"))
    if player is None:
        return None
    physics = models.get("physics.yaml") or {}
    max_active = int(physics.get("max_active_enemies", DEFAULT_MAX_ACTIVE_ENEMIES))
    margin = int(physics.get("spawn_margin", 2)) * METATILE
    budget = budget_values(models)
    enemies, bosses = _by_name(models, "enemies", "enemies"), _by_name(models, "bosses", "bosses")
    projectiles = _by_name(models, "projectiles", "projectiles")
    objs = []       # (category, x0, x1, y0, y1, width in Sprites)
    enemy_shot_widths = []
    for p in room.placements:
        if p.kind == "Enemy" and p.name in enemies and enemies[p.name]["sprite"] in by:
            d = by[enemies[p.name]["sprite"]]
            objs.append(("enemy", p.x - d.origin_x, p.x - d.origin_x + d.frame_width * TILE, p.y - d.origin_y, p.y - d.origin_y + d.frame_height * TILE, d.frame_width))
            shot = (enemies[p.name].get("weapon") or {}).get("projectile")
            if shot in projectiles and projectiles[shot]["sprite"] in by:
                enemy_shot_widths.append(by[projectiles[shot]["sprite"]].frame_width)
        elif p.kind == "Boss" and p.name in bosses and bosses[p.name]["sprite"] in by:
            b = bosses[p.name]
            d = by[b["sprite"]]
            parts = (b.get("params") or {}).get("part_count", 4) if b.get("archetype") == "Segmented" else 1
            objs.append(("boss", p.x - d.origin_x, p.x - d.origin_x + d.frame_width * TILE, p.y - d.origin_y, p.y - d.origin_y + d.frame_height * TILE,
                         min(budget["bosses"], d.frame_width * parts)))
    mine = [mx * by[projectiles[n]["sprite"]].frame_width for _f, _p, _l, n, _c, _s, mx, _r in weapon_shots(models)
            if mx is not None and n in projectiles and projectiles[n]["sprite"] in by]
    constant = player.frame_width + min(budget["player_projectiles"], max(mine, default=0))
    constant += min(budget["enemy_projectiles"], sum(sorted(enemy_shot_widths, reverse=True)[:max_active]))
    scroll = {"Horizontal_Scrolling": 0, "Vertical_Scrolling": 1}.get(room.room_type)
    size = (room.width * METATILE, room.height * METATILE)
    view = (PLAYFIELD_WIDTH, PLAYFIELD_HEIGHT)
    last = 0 if scroll is None else max(0, size[scroll] - view[scroll])
    cams = {0, last}
    for _c, x0, x1, y0, y1, _w in objs:
        if scroll is not None:
            a0, a1 = (x0, x1) if scroll == 0 else (y0, y1)
            cams.update({a0 - view[scroll] - margin + 1, a1 + margin, a0, a1 - view[scroll]})
    best = ScanlineFigure(-1, PLAYFIELD_TOP, 0)
    for cam in sorted(c for c in cams if 0 <= c <= last):
        lo, hi = cam - margin, cam + (view[scroll] if scroll is not None else 0) + margin
        rows_enemy = [[] for _ in range(PLAYFIELD_HEIGHT)]
        rows_boss = [0] * PLAYFIELD_HEIGHT
        for category, x0, x1, y0, y1, w in objs:
            if scroll is not None and not ((x0 if scroll == 0 else y0) < hi and (x1 if scroll == 0 else y1) > lo):
                continue
            shift = cam if scroll == 1 else 0
            for y in range(max(y0 - shift, 0), min(y1 - shift, PLAYFIELD_HEIGHT)):
                (rows_enemy[y].append(w) if category == "enemy" else rows_boss.__setitem__(y, rows_boss[y] + w))
        for y in range(PLAYFIELD_HEIGHT):
            total = constant + min(budget["bosses"], rows_boss[y]) + sum(sorted(rows_enemy[y], reverse=True)[:max_active])
            if total > best.count:
                best = ScanlineFigure(total, PLAYFIELD_TOP + y, cam)
    return best


# ------------------------------------------------------------------------------------------------ the whole stage

@dataclass
class SpriteBuild:
    defs: list[SpriteDef]
    sprite_index: dict[str, int]
    placement: Placement
    sprite_table: bytes
    projectile_table: bytes
    area_names: list[str]
    weapon_table: bytes = b""            # task 10.1 part A: generated, not packed into the existing builds (see combat_tables)
    temp_weapon_table: bytes = b""
    enemy_table: bytes = b""             # task 10.2 part A: u8 count, then 24 bytes an Enemy (nesbuild/enemies.py); combat builds only
    projectile_box_table: bytes = b""    # task 10.1 parts C and E: u8 count, then 16 bytes a projectile: hitbox in pixels and in 1/16 pixel (low bytes) and the update fields (emit_projectile_box_table); combat builds only

    enemy_param_table: bytes = b""       # task 10.3 part A: u8 count, then 8 bytes an Enemy, same order as enemy_table (nesbuild/enemies.py); combat builds only
    sine_table: bytes = b""              # task 10.3 part A: 64 bytes, the first quarter wave; combat builds only
    enemy_grace_table: bytes = b""       # task 10.8a item 15: one byte an Enemy, the Spawn_Grace in frames, same order as enemy_table (nesbuild/enemies.py); combat builds only
    boss_table: bytes = b""              # task 11.1 part A: u8 count, then 16 bytes a Boss (nesbuild/bosses.py); empty without a Boss; combat builds only
    boss_phase_table: bytes = b""        # task 11.2 part A: 4 bytes a Phase_Runner phase (nesbuild/bosses.py); empty without one; combat builds only
    boss_param_pool: bytes = b""         # task 11.2 part A: the building-block parameters of the phases; combat builds only
    boss_block_table: bytes = b""        # task 11.2 part C: u8 count, then the block Enemy definition of each phase (nesbuild/bosses.py emit_boss_blocks); combat builds with a Boss only
    item_table: bytes = b""             # task 11.3 part A: u8 count, then 6 bytes an Item (nesbuild/items.py); empty without items.yaml; combat builds only
    enemy_drop_table: bytes = b""       # task 11.3 part A: 2 bytes an Enemy (Item id, probability), same order as enemy_table (nesbuild/items.py); empty without a drop; combat builds only
    ability_table: bytes = b""          # task 11.4 part A: u8 count, then 3 bytes an Ability (nesbuild/abilities.py); empty without Items; combat builds only
    def combat_tables(self) -> list[Table]:
        """The weapon and Temporary_Weapon tables for the fixed bank. Only a combat build (task 10.1 part B) adds them to the packer;
        `tables()` leaves them out so that every existing ROM stays byte-identical."""
        return [Table("weapon_table", self.weapon_table, "fixed", "config/weapons.yaml"),
                Table("temp_weapon_table", self.temp_weapon_table, "fixed", "config/weapons.yaml"),
                Table("projectile_box_table", self.projectile_box_table, "fixed", "config/projectiles.yaml"),
                Table("enemy_table", self.enemy_table, "fixed", "config/enemies.yaml"),
                Table("enemy_param_table", self.enemy_param_table, "fixed", "config/enemies.yaml"),
                Table("sine_table", self.sine_table, "fixed", "config/enemies.yaml"),
                Table("enemy_grace_table", self.enemy_grace_table, "fixed", "config/enemies.yaml")] \
            + ([Table("boss_table", self.boss_table, "fixed", "config/bosses.yaml")] if self.boss_table else []) \
            + ([Table("boss_phase_table", self.boss_phase_table, "fixed", "config/bosses.yaml")] if self.boss_table else []) \
            + ([Table("boss_param_pool", self.boss_param_pool, "fixed", "config/bosses.yaml")] if self.boss_table else []) \
            + ([Table("boss_block_table", self.boss_block_table, "fixed", "config/bosses.yaml")] if self.boss_table else []) \
            + self.item_tables()
    def item_tables(self) -> list[Table]:
        """`item_table` and `enemy_drop_table` (task 11.3 part A): only with Items (and a drop for the second), so the ROMs of a project without Items keep their bytes."""
        return ([Table("item_table", self.item_table, "fixed", "config/items.yaml")] if self.item_table else []) \
            + ([Table("enemy_drop_table", self.enemy_drop_table, "fixed", "config/enemies.yaml")] if self.enemy_drop_table else []) \
            + ([Table("ability_table", self.ability_table, "data", "config/abilities.yaml")] if self.ability_table else [])

    def tables(self) -> list[Table]:
        """The tables for the bank packer: the Sprite_Definition table (graphics bank), the projectile table (fixed bank) and the sprite
        CHR of the Shared_Sprite_Bank and of each Area."""
        out = [Table("sprite_table", self.sprite_table, "data", SPRITES_FILE), Table("projectile_table", self.projectile_table, "fixed", "config/projectiles.yaml"),
               Table("shared_sprite_chr", self.placement.shared_chr, "chr", SPRITES_FILE)]
        out += [Table(f"area{i}_sprite_chr", c, "chr", AREAS_FILE) for i, c in enumerate(self.placement.area_chr)]
        return out


def sheets_present(models: Mapping[str, Any], project: Path) -> bool:
    return all((project / d.sheet).is_file() for d in read_sprite_defs(models))


def build_sprites(project: Path, models: Mapping[str, Any], rooms: Mapping[str, TiledRoom], errors: ErrorList, message: bool = False, game: bool = False) -> SpriteBuild | None:
    """Convert every Sprite_Definition, place the Tiles and write the two tables. Adds every Config_Error found; returns None if any."""
    project = Path(project).resolve()
    defs = read_sprite_defs(models)
    before = len(errors.errors)
    if len(defs) > MAX_SPRITE_DEFS:
        errors.add_text(SPRITES_FILE, 1, "sprites", f"at most {MAX_SPRITE_DEFS} Sprite_Definitions (a sprite index is one byte)", str(len(defs)))
    tiles = {}
    for d in defs:
        t = sheet_tiles(d, project, errors)
        if t is not None:
            tiles[d.name] = t
    check_projectiles(models, errors)
    check_sprite_budget(models, defs, errors)
    if len(errors.errors) > before:
        return None
    areas = sprites_by_area(models, rooms)
    placement = place_tiles(defs, tiles, areas, errors, player_shared_sprites(models), ENGINE_SPRITE_TILES if game else None)
    if placement is None:
        return None
    index = {d.name: i for i, d in enumerate(defs)}
    from .enemies import emit_enemy_grace_table, emit_enemy_param_table, emit_enemy_table, sine_table
    from .bosses import emit_boss_blocks, emit_boss_phases, emit_boss_table
    from .abilities import emit_ability_table
    from .items import emit_enemy_drop_table, emit_item_table
    from .weapons import emit_temp_weapon_table, emit_weapon_table
    # task 11.2 part C: the Boss block rows follow the Enemy rows in enemy_table (whose count stays the Enemies': enemy_spawn refuses a block number) and in enemy_param_table (whose count
    # includes them: eproj_hit finds the damage of a Boss shot there, after every Enemy's)
    block_rows, block_params, block_table = emit_boss_blocks(models)
    param_table = emit_enemy_param_table(models)
    if block_params:
        param_table = bytes([param_table[0] + len(block_params) // 8]) + param_table[1:] + block_params
    return SpriteBuild(defs, index, placement, emit_sprite_table(defs, placement.tile_numbers), emit_projectile_table(models, index),
                       [a[0] for a in areas], emit_weapon_table(models, index), emit_temp_weapon_table(models, index),
                       emit_enemy_table(models) + block_rows, emit_projectile_box_table(models, defs), param_table, sine_table(), emit_enemy_grace_table(models), emit_boss_table(models),
                       *emit_boss_phases(models), block_table,
                       emit_item_table(models, index), emit_enemy_drop_table(models), emit_ability_table(models, file_order=message) if emit_item_table(models, index) else b"")
