"""Doorway and Door rules, the Fade or Scroll assignment, and the Room blob (task 7.2; R11.1 to R11.3, R11.6 to R11.9,
R11.12 to R11.19, R11.21 to R11.30, R9.9, R9.10, R10.6, R10.9 to R10.11, R5.4; design 2.2 stage 3, 6.2, 6.3).

`world_from_models` gathers what the checks need (the Rooms, the Metatile_Table, the Area of each Room, the Doorway and Door
connections, the Player_Hitbox). `check_world` applies every rule and returns the Fade or Scroll mode of each Doorway; every
problem is a Config_Error or warning that names the Tiled_Map file (or the Room connections file) and the Doorway or Door.
`emit_room_blobs` writes the Room blob of each Room (Room_Header, Doors, Doorways, Metatile_Map) as bytes; task 7.4 packs the
blobs into banks. Nothing here reads a file or writes one, so the output depends only on the checked input (R5.3).

Conventions that the spec leaves open (they are listed in docs/engineering-notes/task-07/7.2-room-blobs.md):
- The Entry_Position of a Doorway or a Door is a position in the DESTINATION Room (R11.15, R11.16, R11.18): where the Player
  stands after using it. It is the Player's position, the top-left corner of the Player's frame, so the standing Player_Hitbox
  covers x + offset_x, y + offset_y, width by height.
- A Doorway trigger region "lies on" the edge of its direction when it reaches into the outermost Metatile strip of the Room
  (R11.14). A region that is not flush with the edge or not 8 pixels deep is a warning (R11.21), not an error."""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

from .diagnostics import ErrorList, LDict
from .metatiles import (ROOM_TYPE_CODE, SCROLL_AXIS, MetatileTable, check_dimensions, check_indices,
                        table_from_models)
from .tiledload import Door, Doorway, TiledRoom

METATILE = 16
DOORWAY_DEPTH = 8                                           # R11.21
DIRECTIONS = ("left", "right", "up", "down")
DIRECTION_CODE = {d: i for i, d in enumerate(DIRECTIONS)}
OPPOSITE = {"left": "right", "right": "left", "up": "down", "down": "up"}
TRANSITION_AXIS = {"left": "horizontal", "right": "horizontal", "up": "vertical", "down": "vertical"}
SCREEN = {"horizontal": 256, "vertical": 192}               # the Transition_Scroll distance (R12.5)
DOOR_SIZES = (16, 32, 48, 64)                               # R11.22
MODE_SCROLL, MODE_FADE = "scroll", "fade"
MODE_CODE = {MODE_SCROLL: 0, MODE_FADE: 1}
DEFAULT_PLAYER_HITBOX = (16, 32, 0, 0)                      # width, height, offset x, offset y when the project has no player sprite yet
NO_GATE = 0xFF
FLAG_ONE_WAY = 0x01

HEADER_SIZE = 38
DOOR_SIZE = 17
DOORWAY_SIZE = 19
GRAPPLE_SIZE = 9                                            # x u16, y u16, landing x u16, landing y u16, Ability index u8 (task 10.6, design 6.2); the landing is computed (engine fix list item 7)
PLACED_ITEM_SIZE = 6                                        # item u8, x u16, y u16, Collected_Flag u8 (task 11.3 part B)
GRAPPLE_REACH_X = 16                                        # engine fix list item 7: the Player_Hitbox centre within 1 Metatile of the point in x (grapple.s GP_REACH_X)
CHECKPOINT_SIZE = 4                                         # x u16, y u16: the Player_Position of the Respawn_Location (task 12.2, design 5.21); at most one per Room
MAX_GRAPPLE_POINTS = 8                                      # per Room (task 10.6 decision 2)
MAX_GRAPPLE_RANGE = 128                                     # the largest utility range in pixels (task 10.6 decision 4)
SECTIONS = ("doors", "doorways", "placements", "items", "gates", "markers", "boss", "map")   # design 6.2, in blob order


@dataclass(frozen=True)
class Link:
    """One record of the Room connections file: a Doorway or a Door and the one it leads to (R11.2, R11.22)."""
    kind: str                   # "doorway" or "door"
    file: str                   # config/connections.yaml
    index: int                  # position in its list, for the field path
    room: str
    name: str
    to_room: str
    to_name: str
    one_way: bool
    line: int
    to_line: int

    @property
    def path(self) -> str:
        return f"{'connections' if self.kind == 'doorway' else 'doors'}[{self.index}]"

    @property
    def to_field(self) -> str:
        return "to_doorway" if self.kind == "doorway" else "to_door"


@dataclass
class World:
    rooms: dict[str, TiledRoom]
    table: MetatileTable | None
    area_of: dict[str, str]                 # Room name -> Area name
    area_index: dict[str, int]              # Area name -> index (file order, then list order)
    links: list[Link]
    hitbox: tuple[int, int, int, int] = DEFAULT_PLAYER_HITBOX      # width, height, offset x, offset y of the standing Player_Hitbox

    declared: tuple[str, ...] = ()          # Room names in the order of declaration in the Game_Config (R5.8)
    special_abilities: dict[str, int] = field(default_factory=dict)     # Ability name -> id of the Abilities a Special_Item names (R39.14)

    def room_order(self) -> list[str]:
        """Room index = position in this list: the Rooms in the order of declaration in the Game_Config (R5.8), which is the order
        of the `rooms` lists of the Areas in `areas.yaml`, Area by Area. A Room that no Area lists (a Config_Error elsewhere) follows
        in sorted order, so the list always holds every Room once."""
        seen: list[str] = []
        for name in self.declared:
            if name in self.rooms and name not in seen:
                seen.append(name)
        return seen + sorted(n for n in self.rooms if n not in seen)


@dataclass(frozen=True)
class DoorwayMode:
    room: str
    doorway: str
    to_room: str
    mode: str                   # "scroll" or "fade"
    reason: str                 # for the Limit_Report (R11.20): why a Fade_Transition was required


@dataclass
class RoomChecks:
    modes: dict[tuple[str, str], DoorwayMode] = field(default_factory=dict)
    ok: bool = True


# ------------------------------------------------------------------------------------------------ gathering the input

def _records(models: dict[str, LDict], stems: dict[str, str], stem: str):
    for name in sorted(models, key=lambda n: (n.split(".", 1)[0], n.count("."), n)):
        if stems.get(name) == stem:
            yield name, models[name]


def player_hitbox(models: dict[str, LDict], stems: dict[str, str]) -> tuple[int, int, int, int]:
    """The standing Player_Hitbox: the hitbox of the Sprite_Definition that `player_sprite` names (R3.9, glossary)."""
    player = None
    for _name, game in _records(models, stems, "game"):
        player = game.get("player_sprite")
    if player is not None:
        for _name, sprites in _records(models, stems, "sprites"):
            for sprite in sprites.get("sprites", ()):
                box = sprite.get("hitbox")
                if sprite.get("name") == player and isinstance(box, dict):
                    return box["width"], box["height"], box.get("offset_x", 0), box.get("offset_y", 0)
    return DEFAULT_PLAYER_HITBOX


def world_from_models(models: dict[str, LDict], stems: dict[str, str], rooms: dict[str, TiledRoom]) -> World:
    area_of: dict[str, str] = {}
    area_index: dict[str, int] = {}
    declared: list[str] = []
    for _name, data in _records(models, stems, "areas"):
        for area in data.get("areas", ()):
            area_index.setdefault(area["name"], len(area_index))
            for room in area.get("rooms", ()):
                area_of.setdefault(room, area["name"])
                declared.append(room)
    links: list[Link] = []
    for name, data in _records(models, stems, "connections"):
        shown = f"config/{name}"
        for section, kind, a, b in (("connections", "doorway", "doorway", "to_doorway"), ("doors", "door", "door", "to_door")):
            for i, rec in enumerate(data.get(section, ())):
                links.append(Link(kind, shown, i, rec["room"], rec[a], rec["to_room"], rec[b], rec.get("one_way", False),
                                  rec.line, rec.key_lines.get(b, rec.line)))
    return World(dict(rooms), table_from_models(models), area_of, area_index, links, player_hitbox(models, stems), tuple(declared),
                 special_abilities_of(models))


# ------------------------------------------------------------------------------------------------ Grapple_Points (task 10.6 part B)
@dataclass(frozen=True)
class GrapplePoint:
    """One Grapple_Point as the Build_Tool keeps it (R39.14). `guards` is the list of Doorway names it guards: it is not in the Room
    blob, it is the input of the reachability analysis (task 10.6 part D, task 16.1). Positions are pixels; the landing is the
    Player's position (top-left of the frame), like an Entry_Position. Since engine fix list item 7 the landing is not a Tiled property: it is
    computed from the point and the standing Player_Hitbox (grapple_landing): the hitbox centre on the point's x, its bottom on the point's y."""
    name: str
    x: int
    y: int
    landing_x: int
    landing_y: int
    ability: int                            # the id of the Ability (its bit in the Ability_Mask), the one byte of the blob
    guards: tuple[str, ...]
    line: int
def special_abilities_of(models: dict[str, LDict]) -> dict[str, int]:
    """Ability name -> id for every Ability that a Special_Item of `weapons.yaml` names (R39.14: the Ability of a Grapple_Point is the
    one the Special_Item uses)."""
    from .sprites import _by_name, _files
    ids = {a["name"]: a["id"] for a in _by_name(models, "abilities", "abilities").values()}
    out: dict[str, int] = {}
    for _file, data in _files(models, "weapons"):
        for item in data.get("special_items", ()):
            if item.get("ability") in ids:
                out[item["ability"]] = ids[item["ability"]]
    return out
def sorted_grapple_placements(room: TiledRoom) -> list:
    """The Grapple_Point placements of a Room in blob order: by x (Horizontal_Scrolling), by y (Vertical_Scrolling) or in Tiled order;
    ties keep the Tiled order, as the Enemy placements do (R29.21)."""
    points = [p for p in room.placements if p.kind == "Grapple_Point"]
    key = {"Horizontal_Scrolling": lambda p: p.x, "Vertical_Scrolling": lambda p: p.y}.get(room.room_type)
    return sorted(points, key=key) if key else points
def _whole(value) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value if isinstance(value, int) else None
def _guard_names(value) -> tuple[str, ...] | None:
    """`guards` is a list or, as Tiled has no list property, a comma separated string."""
    if value is None or value == "":
        return ()
    if isinstance(value, str):
        return tuple(n.strip() for n in value.split(",") if n.strip())
    if isinstance(value, (list, tuple)) and all(isinstance(n, str) for n in value):
        return tuple(n.strip() for n in value if n.strip())
    return None
def grapple_landing(x: int, y: int, hitbox: tuple[int, int, int, int]) -> tuple[int, int]:
    """The Player position (top-left of the frame) that a pull to the point (x, y) ends at: the standing Player_Hitbox (w, h, ox, oy) centred on x
    (the centre is ox + w // 2, as grapple.s computes it) with its last row just above y, so the Player stands on the Metatile under the point."""
    w, h, ox, oy = hitbox
    return x - ox - (w >> 1), y - oy - h
def read_grapple_points(room: TiledRoom, abilities: dict[str, int], hitbox: tuple[int, int, int, int]) -> tuple[list[GrapplePoint], list[tuple[int, str, str, str]]]:
    """The Grapple_Points of a Room in blob order, and the field problems as (line, path, expected, found). A point with a problem
    is left out of the first list. The properties are `ability` (an Ability name, or its id) and the optional `guards`; `landing_x` and `landing_y`
    are refused (engine fix list item 7: the landing is computed, grapple_landing)."""
    points: list[GrapplePoint] = []
    problems: list[tuple[int, str, str, str]] = []
    ids = set(abilities.values())
    for p in sorted_grapple_placements(room):
        label = f"Grapple_Point {p.name}" if p.name else f"Grapple_Point at line {p.line}"
        path = f"placements[{p.name}]" if p.name else "placements[Grapple_Point]"
        bad = len(problems)
        for key in ("landing_x", "landing_y"):
            if key in p.properties:
                problems.append((p.line, f"{path}.{key}", f"no {key} on {label}: the Player lands with the Player_Hitbox centred on the point, standing on the Metatile under it",
                                 f"{key} = {p.properties[key]!r}"))
        ability = None
        if "ability" not in p.properties:
            problems.append((p.line, f"{path}.ability", f"the Ability of the Special_Item that uses {label} (property ability)", "missing"))
        else:
            raw = p.properties["ability"]
            if isinstance(raw, str) and raw in abilities:
                ability = abilities[raw]
            elif _whole(raw) in ids and not isinstance(raw, str):
                ability = _whole(raw)
            else:
                problems.append((p.line, f"{path}.ability", "an Ability that a Special_Item names (" + (", ".join(sorted(abilities)) or "no Special_Item names an Ability") + ")",
                                 repr(raw)))
        guards = _guard_names(p.properties.get("guards"))
        if guards is None:
            problems.append((p.line, f"{path}.guards", "a list of Doorway names (a comma separated string in Tiled)", repr(p.properties["guards"])))
        if len(problems) == bad:
            lx, ly = grapple_landing(p.x, p.y, hitbox)
            points.append(GrapplePoint(p.name, p.x, p.y, lx, ly, ability, guards, p.line))
    return points, problems
def grapple_points_of(room: TiledRoom, abilities: dict[str, int], hitbox: tuple[int, int, int, int]) -> list[GrapplePoint]:
    """The Grapple_Points of a checked Room in blob order, for the reachability analysis (part D): `guards` holds the Doorway names."""
    return read_grapple_points(room, abilities, hitbox)[0]
def emit_grapple_points(room: TiledRoom, abilities: dict[str, int], hitbox: tuple[int, int, int, int]) -> bytes:
    return b"".join(_u16(g.x, g.y, g.landing_x, g.landing_y) + bytes([g.ability]) for g in grapple_points_of(room, abilities, hitbox))
def decode_grapple_points(blob: bytes) -> list[tuple[int, int, int, int, int]]:
    if len(blob) % GRAPPLE_SIZE:
        raise ValueError(f"a Grapple_Point section is a multiple of {GRAPPLE_SIZE} bytes, got {len(blob)}")
    return [struct.unpack_from("<HHHHB", blob, i) for i in range(0, len(blob), GRAPPLE_SIZE)]
def checkpoints_of(room: TiledRoom) -> list:
    """The Checkpoint placements of a Room in Tiled order."""
    return [p for p in room.placements if p.kind == "Checkpoint"]
def emit_checkpoints(room: TiledRoom) -> bytes:
    """The Checkpoint section (task 12.2): 4 bytes a Checkpoint, x u16 and y u16, the Player_Position (as an Entry_Position) where a respawn stands the Player."""
    return b"".join(_u16(p.x, p.y) for p in checkpoints_of(room)[:1])
def decode_checkpoints(blob: bytes) -> list[tuple[int, int]]:
    if len(blob) % CHECKPOINT_SIZE:
        raise ValueError(f"a Checkpoint section is a multiple of {CHECKPOINT_SIZE} bytes, got {len(blob)}")
    return [struct.unpack_from("<HH", blob, i) for i in range(0, len(blob), CHECKPOINT_SIZE)]
# ------------------------------------------------------------------------------------------------ geometry

def _overlap(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> bool:
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def _room_pixels(room: TiledRoom) -> tuple[int, int]:
    return room.width * METATILE, room.height * METATILE


def _cells_under(room: TiledRoom, rect: tuple[int, int, int, int]) -> list[tuple[int, int]]:
    """The (row, column) of every Metatile that `rect` overlaps inside the Room."""
    x, y, w, h = rect
    pw, ph = _room_pixels(room)
    x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, pw), min(y + h, ph)
    if x1 <= x0 or y1 <= y0:
        return []
    return [(r, c) for r in range(y0 // METATILE, (y1 - 1) // METATILE + 1) for c in range((x0) // METATILE, (x1 - 1) // METATILE + 1)]


def _collision_at(room: TiledRoom, table: MetatileTable | None, row: int, col: int) -> str | None:
    if table is None or not room.metatiles:
        return None
    index = room.metatiles[row * room.width + col]
    return table.entries[index].collision if index < len(table) else None


def _first_cell_of(room: TiledRoom, table: MetatileTable | None, rect, kinds: tuple[str, ...]):
    for row, col in _cells_under(room, rect):
        kind = _collision_at(room, table, row, col)
        if kind in kinds:
            return row, col, kind
    return None


def _inside(room: TiledRoom, x: int, y: int) -> bool:
    pw, ph = _room_pixels(room)
    return 0 <= x < pw and 0 <= y < ph


def _ledge_edge_problem(room: TiledRoom, table, x: int, y: int) -> str | None:
    """None when (x, y) is the top corner of the end Metatile of a solid or platform run (engine fix list item 7), else what is wrong. A Metatile outside
    the Room is not solid or platform."""
    if x % 16 or y % 16:
        return "x and y are not both multiples of 16 (a Metatile corner)"
    col, row = x // 16, y // 16
    def stand(c: int) -> bool:
        if not (0 <= c < room.width and 0 <= row < room.height):
            return False
        return _collision_at(room, table, row, c) in ("solid", "platform")
    left, right = stand(col - 1), stand(col)
    if left and right:
        return f"both Metatiles under it (row {row}, columns {col - 1} and {col}) are solid or platform: the point is inside a run, not at its end"
    if not (left or right):
        return f"neither Metatile under it (row {row}, columns {col - 1} and {col}) is solid or platform"
    return None
def _hitbox_rect(world: World, x: int, y: int) -> tuple[int, int, int, int]:
    w, h, ox, oy = world.hitbox
    return x + ox, y + oy, w, h


def _doorway_region(d: Doorway) -> tuple[int, int, int, int]:
    return d.x, d.y, d.width, d.height


def _door_region(d: Door) -> tuple[int, int, int, int]:
    return d.x, d.y, d.width, d.height


def _span(d: Doorway) -> tuple[int, int]:
    """The perpendicular span of a Doorway: the part of the Room edge it covers (R11.18, R11.19)."""
    return (d.y, d.y + d.height) if TRANSITION_AXIS.get(d.direction) == "horizontal" else (d.x, d.x + d.width)


def _position_text(x: int, y: int) -> str:
    return f"({x}, {y})"


# ------------------------------------------------------------------------------------------------ the rules

class _Checker:
    def __init__(self, world: World, errors: ErrorList):
        self.w = world
        self.errors = errors
        self.result = RoomChecks()
        self.bad_rooms: set[str] = set()
        self.by_source = {(l.kind, l.room, l.name): l for l in world.links}

    def error(self, file: str, line: int, path: str, expected: str, found: str) -> None:
        self.errors.add_text(file, line, path, expected, found)
        self.result.ok = False

    def warn(self, file: str, line: int, path: str, expected: str, found: str) -> None:
        self.errors.add_text(file, line, path, expected, found, severity="warning")

    # -- the Room itself
    def check_room(self, room: TiledRoom) -> None:
        errors_before = len(self.errors.errors)
        check_dimensions(room, self.errors)
        if self.w.table is not None:
            check_indices(room, self.w.table, self.errors)
        if room.name not in self.w.area_of:
            self.errors.add_text(room.file, 1, "area", "a Room that is listed under rooms of an Area in config/areas.yaml (R10.2)",
                                 f'Room "{room.name}" in no Area')
        pw, ph = _room_pixels(room)
        if not _inside(room, room.entry_x, room.entry_y):
            self.errors.add_text(room.file, room.lines.get("entry_x", 1), "properties.entry_x, entry_y",
                                 f"an Entry_Position inside the Room (0 to {pw - 1} across, 0 to {ph - 1} down)",
                                 _position_text(room.entry_x, room.entry_y))
        if len(self.errors.errors) != errors_before:
            self.bad_rooms.add(room.name)
            self.result.ok = False

    # -- Doorway
    def check_doorway(self, room: TiledRoom, d: Doorway) -> bool:
        """Direction, edge, region and axis rules of one Doorway (R11.6, R11.13, R11.14, R11.21). True when the Doorway is usable."""
        path = f"doorways[{d.id}]"
        if d.direction not in DIRECTIONS:
            self.error(room.file, d.line, f"{path}.direction", "one of " + ", ".join(DIRECTIONS), f'"{d.direction}"')
            return False
        ok = True
        pw, ph = _room_pixels(room)
        if not (0 <= d.x and 0 <= d.y and d.x + d.width <= pw and d.y + d.height <= ph):
            self.error(room.file, d.line, path, f"a trigger region inside the Room ({pw} by {ph} pixels)",
                       f"x {d.x}, y {d.y}, width {d.width}, height {d.height}")
            return False
        horizontal = TRANSITION_AXIS[d.direction] == "horizontal"
        depth = d.width if horizontal else d.height
        gap = {"left": d.x, "right": pw - (d.x + d.width), "up": d.y, "down": ph - (d.y + d.height)}[d.direction]
        if gap >= METATILE:
            self.error(room.file, d.line, path, f"a trigger region on the {d.direction} edge of the Room (direction {d.direction})",
                       f"a region {gap} pixels from the {d.direction} edge")
            ok = False
        axis = SCROLL_AXIS[room.room_type]
        if axis is not None and TRANSITION_AXIS[d.direction] != axis:
            self.error(room.file, d.line, path,
                       f"a Doorway whose Transition_Axis is {axis} (the Scroll_Axis of {room.room_type} Room {room.name}); "
                       "a Horizontal_Scrolling Room and a Vertical_Scrolling Room connect only through a Non_Scrolling Room",
                       f"direction {d.direction}, Transition_Axis {TRANSITION_AXIS[d.direction]}")
            ok = False
        if ok and (depth != DOORWAY_DEPTH or gap != 0):
            self.warn(room.file, d.line, path,
                      f"a trigger region {DOORWAY_DEPTH} pixels deep and flush with the {d.direction} edge "
                      "(a Room_Transition begins when the Player_Hitbox first overlaps this region)",
                      f"depth {depth} pixels, {gap} pixels from the {d.direction} edge")
        return ok

    # -- Door
    def check_checkpoints(self, room: TiledRoom) -> None:
        """R44.31 and task 12.2: a Checkpoint lies inside the Room, its standing Player_Hitbox overlaps no solid Metatile and no Doorway trigger region, and a Room
        holds at most one (R44.6 and R44.30 name "the Checkpoint of the Room"). The message names the Tiled_Map file and the Checkpoint."""
        points = checkpoints_of(room)
        for i, c in enumerate(points):
            path = f"placements[{c.name}]" if c.name else "placements[Checkpoint]"
            label = f"Checkpoint {c.name}" if c.name else f"the Checkpoint at {_position_text(c.x, c.y)}"
            if i >= 1:
                self.error(room.file, c.line, path, "at most one Checkpoint in a Room (R44.6, R44.30)", f"{label} is the {i + 1}th Checkpoint of Room {room.name}")
                continue
            if not _inside(room, c.x, c.y):
                pw, ph = _room_pixels(room)
                self.error(room.file, c.line, f"{path}.position", f"{label} inside Room {room.name} (0 to {pw - 1} across, 0 to {ph - 1} down)", _position_text(c.x, c.y))
                continue
            rect = _hitbox_rect(self.w, c.x, c.y)
            hit = _first_cell_of(room, self.w.table, rect, ("solid",))
            if hit is not None:
                self.error(room.file, c.line, f"{path}.position", f"{label} where the standing Player_Hitbox overlaps no solid Metatile (R44.31)",
                           f"{_position_text(c.x, c.y)} overlaps the solid Metatile at row {hit[0]}, column {hit[1]}")
            for d in room.doorways:
                if _overlap(rect, _doorway_region(d)):
                    self.error(room.file, c.line, f"{path}.position", f"{label} where the standing Player_Hitbox overlaps no Doorway trigger region (R44.31)",
                               f"{_position_text(c.x, c.y)} overlaps Doorway {d.id}")
    def check_grapple_points(self, room: TiledRoom) -> None:
        """R39.14, R11.22 and task 10.6 decisions 2 and 4: at most 8 per Room, every field present, the landing inside the Room with the
        standing Player_Hitbox on no solid and no ladder Metatile (a one-way platform under it is fine), every `guards` entry a Doorway or Door
        of the Room, an Ability that a Special_Item names. Engine fix list item 7: the point is on the edge of a ledge, the top corner of the end
        Metatile of a solid or platform run (x and y multiples of 16; of the two Metatiles under the point, left and right of x, exactly one is solid
        or platform). A point inside the Action_Safe_Margin is a warning."""
        placed = sorted_grapple_placements(room)
        if not placed:
            return
        if len(placed) > MAX_GRAPPLE_POINTS:
            self.error(room.file, placed[MAX_GRAPPLE_POINTS].line, f"room {room.name} placements",
                       f"at most {MAX_GRAPPLE_POINTS} Grapple_Points in a Room", f"{len(placed)} Grapple_Points in Room {room.name}")
        points, problems = read_grapple_points(room, self.w.special_abilities, self.w.hitbox)
        for line, path, expected, found in problems:
            self.error(room.file, line, path, expected, found)
        doorways = {d.id for d in room.doorways} | {d.id for d in room.doors}      # R39.13: a Grapple_Point may guard a Door as well
        pw, ph = _room_pixels(room)
        for g in points:
            path = f"placements[{g.name}]" if g.name else "placements[Grapple_Point]"
            label = f"Grapple_Point {g.name}" if g.name else "the Grapple_Point"
            edge = _ledge_edge_problem(room, self.w.table, g.x, g.y)
            if edge is not None:
                self.error(room.file, g.line, f"{path}.position",
                           f"{label} on the edge of a ledge: the top corner of the end Metatile of a solid or platform run (x and y multiples of 16, one of the two Metatiles under it solid or platform, the other not)",
                           f"{_position_text(g.x, g.y)}: {edge}")
            rect = _hitbox_rect(self.w, g.landing_x, g.landing_y)
            lx, ly, lw, lh = rect
            if not (0 <= lx and 0 <= ly and lx + lw <= pw and ly + lh <= ph):
                self.error(room.file, g.line, f"{path}.landing",
                           f"a landing position where the standing Player_Hitbox lies inside Room {room.name} ({pw} by {ph} pixels)",
                           f"{_position_text(g.landing_x, g.landing_y)} puts the Player_Hitbox at x {lx} to {lx + lw - 1}, y {ly} to {ly + lh - 1}")
            else:
                hit = _first_cell_of(room, self.w.table, rect, ("solid", "ladder"))
                if hit is not None:
                    self.error(room.file, g.line, f"{path}.landing",
                               f"a landing position where the standing Player_Hitbox overlaps no solid and no ladder Metatile (Room {room.name})",
                               f"{_position_text(g.landing_x, g.landing_y)} overlaps the {hit[2]} Metatile at row {hit[0]}, column {hit[1]}")
            for name in g.guards:
                # Only Doorways can be checked; Placed_Item names have no source until the Items section exists (task 7.4), so none is accepted or refused here.
                if name not in doorways:
                    self.error(room.file, g.line, f"{path}.guards", f"Doorway or Door names of Room {room.name} ({', '.join(sorted(doorways)) or 'the Room has no Doorway or Door'})",
                               f'"{name}" names no Doorway or Door of the Room')
            self.margin_warning(room, (g.x, g.y, 0, 0), path, label, g.line)
    def check_door(self, room: TiledRoom, d: Door) -> None:
        """R11.28 to R11.30: region, grid, size, solid or ladder Metatile, overlaps, and the Action_Safe_Margin warning."""
        path = f"doors[{d.id}]"
        pw, ph = _room_pixels(room)
        found = f"x {d.x}, y {d.y}, width {d.width}, height {d.height}"
        if not (0 <= d.x and 0 <= d.y and d.x + d.width <= pw and d.y + d.height <= ph):
            self.error(room.file, d.line, path, f"a trigger region inside the Room ({pw} by {ph} pixels)", found)
            return
        if d.x % METATILE or d.y % METATILE:
            self.error(room.file, d.line, path, f"a trigger region aligned to the Metatile grid (x and y multiples of {METATILE})", found)
        for side, value in (("width", d.width), ("height", d.height)):
            if value not in DOOR_SIZES:
                self.error(room.file, d.line, f"{path}.{side}", "one of " + ", ".join(str(s) for s in DOOR_SIZES) + " pixels", str(value))
        rect = _door_region(d)
        hit = _first_cell_of(room, self.w.table, rect, ("solid", "ladder"))
        if hit is not None:
            row, col, kind = hit
            self.error(room.file, d.line, path, "a trigger region on no solid and no ladder Metatile (a Door must not be placed on a ladder)",
                       f"a {kind} Metatile at row {row}, column {col}")
        for other in room.doorways:
            if _overlap(rect, _doorway_region(other)):
                self.error(room.file, d.line, path, f"a trigger region that overlaps no Doorway", f"overlaps Doorway {other.id}")
        for other in room.doors:
            if other.id < d.id and _overlap(rect, _door_region(other)):      # report each pair once, at the Door with the larger name
                self.error(room.file, d.line, path, "a trigger region that overlaps no other Door", f"overlaps Door {other.id}")
        self.margin_warning(room, rect, f"doors[{d.id}]", f"Door {d.id}", d.line)

    def margin_warning(self, room: TiledRoom, rect, path: str, label: str, line: int) -> None:
        """R11.30 and R11.22 (Grapple_Point) with the Action_Safe_Margin of R10.22: the sides and bottom of a Non_Scrolling Room, the bottom of a horizontal one."""
        x, y, w, h = rect
        pw, ph = _room_pixels(room)
        parts = []
        if room.room_type == "Non_Scrolling" and (x < 8 or x + w > pw - 8):
            parts.append("the left or right 8 pixels")
        if room.room_type in ("Non_Scrolling", "Horizontal_Scrolling") and y + h > ph - 16:
            parts.append("the bottom 16 pixels")
        if parts:
            what = label.split(" ")[0]
            self.warn(room.file, line, path, f"a {what} outside the Action_Safe_Margin (R10.22)", f"a {what} inside " + " and ".join(parts))

    # -- connections
    def check_links(self) -> None:
        for kind in ("doorway", "door"):
            for room in (self.w.rooms[n] for n in self.w.room_order()):
                for obj in (room.doorways if kind == "doorway" else room.doors):
                    if (kind, room.name, obj.id) not in self.by_source:
                        word = "Doorway" if kind == "doorway" else "Door"
                        self.error(room.file, obj.line, f"{kind}s[{obj.id}]",
                                   f"a {word} that config/connections.yaml connects (R11.2)", f"no connection from {word} {obj.id}")
        for link in self.w.links:
            self.check_link(link)

    def _find(self, link: Link):
        room = self.w.rooms.get(link.room)
        dest = self.w.rooms.get(link.to_room)
        if room is None or dest is None:
            return None
        seq = (lambda r: r.doorways) if link.kind == "doorway" else (lambda r: r.doors)
        src = next((o for o in seq(room) if o.id == link.name), None)
        dst = next((o for o in seq(dest) if o.id == link.to_name), None)
        return (room, dest, src, dst) if src is not None and dst is not None else None

    def check_link(self, link: Link) -> None:
        found = self._find(link)
        if found is None:
            return                          # an unknown Room or Doorway is reported by the reference check of the load stage
        room, dest, src, dst = found
        word = "Doorway" if link.kind == "doorway" else "Door"
        back = self.by_source.get((link.kind, link.to_room, link.to_name))
        reciprocal = back is not None and (back.to_room, back.to_name) == (link.room, link.name)
        if link.kind == "doorway":
            self.check_axis_at_destination(link, dest, src)
        if not link.one_way:
            self.check_reciprocal(link, word, src, dst, reciprocal)
        # the Entry_Position of the source lies in the destination Room
        label = f"{'doorways' if link.kind == 'doorway' else 'doors'}[{src.id}].entry_position"
        if not _inside(dest, src.entry_x, src.entry_y):
            pw, ph = _room_pixels(dest)
            self.error(room.file, src.line, label,
                       f"an Entry_Position inside the destination Room {dest.name} (0 to {pw - 1} across, 0 to {ph - 1} down)",
                       _position_text(src.entry_x, src.entry_y))
            return
        self.check_entry_overlaps(room, dest, src, label, link)
        if link.kind == "doorway":
            self.check_entry_geometry(room, dest, src, dst, label, reciprocal)
            self.assign_mode(link, room, dest)
        else:
            self.result.modes[(link.room, link.name)] = DoorwayMode(link.room, link.name, link.to_room, MODE_FADE, "a Door always fades (R11.22)")

    def check_axis_at_destination(self, link: Link, dest: TiledRoom, src: Doorway) -> None:
        """R11.7: the Transition_Axis of the connection must be the Scroll_Axis of a scrolling destination Room."""
        axis = SCROLL_AXIS[dest.room_type]
        if src.direction in DIRECTIONS and axis is not None and TRANSITION_AXIS[src.direction] != axis:
            self.error(dest.file, next((d.line for d in dest.doorways if d.id == link.to_name), 1), f"doorways[{link.to_name}]",
                       f"a connection whose Transition_Axis is {axis} (the Scroll_Axis of {dest.room_type} Room {dest.name}); "
                       "a Horizontal_Scrolling Room and a Vertical_Scrolling Room connect only through a Non_Scrolling Room",
                       f"Transition_Axis {TRANSITION_AXIS[src.direction]} from Doorway {src.id} of Room {link.room}")

    def check_reciprocal(self, link: Link, word: str, src, dst, reciprocal: bool) -> None:
        """R11.12 and R11.27: a connection without the one-way flag has a reciprocal connection (opposite direction for a Doorway)."""
        problem = None
        if not reciprocal:
            problem = f"no {word} {link.to_name} of Room {link.to_room} that connects back to {word} {link.name} of Room {link.room}"
        elif link.kind == "doorway" and src.direction in DIRECTIONS and dst.direction in DIRECTIONS and dst.direction != OPPOSITE[src.direction]:
            problem = f"Doorway {link.to_name} has direction {dst.direction}, not {OPPOSITE[src.direction]}"
        if problem is not None:
            self.error(link.file, link.to_line, f"{link.path}.{link.to_field}",
                       f"a reciprocal {word} (the {word} {link.to_name} must name Room {link.room} and {word} {link.name}"
                       + (f" with direction {OPPOSITE[src.direction]}" if link.kind == "doorway" and src.direction in DIRECTIONS else "")
                       + "; or set one_way: true)", problem)

    def check_entry_overlaps(self, room: TiledRoom, dest: TiledRoom, src, label: str, link: Link) -> None:
        """R11.16 (Doorway) and R11.29 (Door): the standing Player_Hitbox at the Entry_Position stands free."""
        rect = _hitbox_rect(self.w, src.entry_x, src.entry_y)
        hit = _first_cell_of(dest, self.w.table, rect, ("solid",))
        if hit is not None:
            self.error(room.file, src.line, label, f"an Entry_Position where the standing Player_Hitbox overlaps no solid Metatile (Room {dest.name})",
                       f"{_position_text(src.entry_x, src.entry_y)} overlaps the solid Metatile at row {hit[0]}, column {hit[1]}")
        if link.kind == "doorway":
            for other in dest.doorways:
                if _overlap(rect, _doorway_region(other)):
                    self.error(room.file, src.line, label,
                               f"an Entry_Position where the standing Player_Hitbox overlaps no Doorway trigger region (Room {dest.name})",
                               f"{_position_text(src.entry_x, src.entry_y)} overlaps Doorway {other.id}")

    def check_entry_geometry(self, room: TiledRoom, dest: TiledRoom, src: Doorway, dst: Doorway, label: str, reciprocal: bool) -> None:
        """R11.17 and R11.18 for a Doorway."""
        mode = self.mode_for(link_rooms=(room, dest))
        if mode == MODE_SCROLL and dst.direction in DIRECTIONS and SCROLL_AXIS[dest.room_type] is not None:
            axis = TRANSITION_AXIS[dst.direction]
            pw, ph = _room_pixels(dest)
            if axis == "horizontal":
                lo = 0 if dst.direction == "left" else pw - SCREEN["horizontal"]
                value, name = src.entry_x, "across"
                hi = lo + SCREEN["horizontal"]
            else:
                lo = 0 if dst.direction == "up" else ph - SCREEN["vertical"]
                value, name = src.entry_y, "down"
                hi = lo + SCREEN["vertical"]
            if axis == SCROLL_AXIS[dest.room_type] and not lo <= value < hi:
                self.error(room.file, src.line, label,
                           f"an Entry_Position {name} from {lo} to {hi - 1} (the screen of Room {dest.name} that adjoins Doorway {dst.id})",
                           _position_text(src.entry_x, src.entry_y))
        if reciprocal and dst.direction in DIRECTIONS:
            lo, hi = _span(dst)
            value = src.entry_y if TRANSITION_AXIS[dst.direction] == "horizontal" else src.entry_x
            if not lo <= value < hi:
                self.error(room.file, src.line, label,
                           f"an Entry_Position inside the perpendicular span of the reciprocal Doorway {dst.id} ({lo} to {hi - 1})",
                           _position_text(src.entry_x, src.entry_y))
            mine = _span(src) if src.direction in DIRECTIONS else None
            if mine is not None and mine != (lo, hi) and (room.name, src.id) < (dest.name, dst.id):
                what = ("rows (y and height)", "y", "height") if TRANSITION_AXIS[src.direction] == "horizontal" else ("columns (x and width)", "x", "width")
                self.error(room.file, src.line, f"doorways[{src.id}]",
                           f"reciprocal Doorways whose trigger regions cover exactly the same {what[0]}",
                           f"Doorway {src.id} in {room.file} covers {mine[0]} to {mine[1] - 1} ({what[1]} {mine[0]}, {what[2]} {mine[1] - mine[0]}) "
                           f"and Doorway {dst.id} in {dest.file} covers {lo} to {hi - 1} ({what[1]} {lo}, {what[2]} {hi - lo})")
            self.check_arrival_span(room, dest, src, dst, lo, hi)
    def check_arrival_span(self, room: TiledRoom, dest: TiledRoom, src: Doorway, dst: Doorway, lo: int, hi: int) -> None:
        """A Player arriving anywhere in the span at the Entry_Position column (left or right) or row (up or down) stands free.
        The checked cells are the Player_Hitbox at the Entry_Position along the Transition_Axis and the whole span across it
        (a Player whose hitbox lies inside the trigger region arrives with its hitbox inside the span)."""
        w, h, ox, oy = self.w.hitbox
        if TRANSITION_AXIS[dst.direction] == "horizontal":
            rect = (src.entry_x + ox, lo, w, hi - lo)
        else:
            rect = (lo, src.entry_y + oy, hi - lo, h)
        hit = _first_cell_of(dest, self.w.table, rect, ("solid",))
        if hit is not None:
            self.error(room.file, src.line, f"doorways[{src.id}].entry_position",
                       f"no solid Metatile across the arrival span of Doorway {dst.id} in Room {dest.name} at the Entry_Position "
                       f"{'column' if TRANSITION_AXIS[dst.direction] == 'horizontal' else 'row'} (span {lo} to {hi - 1})",
                       f"a solid Metatile at row {hit[0]}, column {hit[1]}")
    def mode_for(self, link_rooms) -> str:
        room, dest = link_rooms
        return MODE_FADE if self.w.area_of.get(room.name) != self.w.area_of.get(dest.name) else MODE_SCROLL

    def assign_mode(self, link: Link, room: TiledRoom, dest: TiledRoom) -> None:
        """R11.8, R11.9: Fade_Transition when the two Rooms lie in different Areas, otherwise Transition_Scroll."""
        a, b = self.w.area_of.get(room.name), self.w.area_of.get(dest.name)
        if a != b:
            self.result.modes[(link.room, link.name)] = DoorwayMode(link.room, link.name, link.to_room, MODE_FADE,
                                                                    f"Room {link.room} is in Area {a} and Room {link.to_room} is in Area {b}")
        else:
            self.result.modes[(link.room, link.name)] = DoorwayMode(link.room, link.name, link.to_room, MODE_SCROLL, "the two Rooms share Area " + str(a))


def warn_hidden_doors(rooms: dict[str, TiledRoom], errors: ErrorList) -> None:
    """The game ROM (`build --game`): a warning for each Door that the Player cannot see. A Door is a trigger region with no picture of its own, so its place must be painted: at least one cell of the
    region must hold a Metatile that the Room uses nowhere outside its Doors (a door picture). A Door over the sky, a wall or the floor that runs on beside it is invisible."""
    for room in rooms.values():
        if not room.doors or not room.metatiles:
            continue
        def cells(d: Door) -> list[tuple[int, int]]:
            return _cells_under(room, _door_region(d))
        under = {rc for d in room.doors for rc in cells(d)}
        elsewhere = {room.metatiles[i] for i in range(len(room.metatiles)) if divmod(i, room.width) not in under}
        for d in room.doors:
            if all(room.metatiles[r * room.width + c] in elsewhere for r, c in cells(d)):
                errors.add_text(room.file, d.line, f"doors[{d.id}]", "a Door the Player can see: a cell of its region painted with a Metatile that the Room uses only under its Doors (a door picture)",
                                "only Metatiles that the Room also uses elsewhere (the Door looks like its surroundings)", severity="warning")
def check_world(world: World, errors: ErrorList) -> RoomChecks:
    """Apply every Room, Doorway, Door and connection rule of task 7.2. Every problem goes into `errors`; the result says whether
    there was none, and holds the transition mode of each Doorway and Door."""
    checker = _Checker(world, errors)
    for name in world.room_order():
        room = world.rooms[name]
        checker.check_room(room)
        for d in room.doorways:
            if not checker.check_doorway(room, d):
                checker.result.ok = False
        for d in room.doors:
            checker.check_door(room, d)
        checker.check_grapple_points(room)
        checker.check_checkpoints(room)
    checker.check_links()
    if errors.errors:
        checker.result.ok = False
    return checker.result


# ------------------------------------------------------------------------------------------------ the Room blob

def _u16(*values: int) -> bytes:
    return b"".join(struct.pack("<H", v) for v in values)


def emit_room_blob(world: World, name: str, checks: RoomChecks, enemy_index: dict[str, int] | None = None,
                   boss_index: dict[str, int] | None = None, reward: bytes = b"", placed: bytes = b"", gates: list | None = None, twins: dict | None = None,
                   boss_shift: dict | None = None, unlit_twins: dict | None = None) -> bytes:
    """The Room blob of one Room (design 6.2): Room_Header, Doors, Doorways, then the Metatile_Map, then the Grapple_Points.

    Room_Header (38 bytes, little endian): type u8, area u8, width u16, height u16 (Metatiles), entry_x u16, entry_y u16 (pixels),
    reserved_x u8, reserved_y u8 (always 255; the Engine does not read them), counts: doorways u8, doors u8, placements u16,
    items u8, gates u8, hazard markers u8, grapple points u8, Checkpoint-is-not-a-Save_Point u8 (task 15F.4: 1 when the Room's Checkpoint has no `save: true`, else 0; saves.py), checkpoints u8; then the offsets from the blob
    start of the eight sections doors, doorways, placements, items, gates, markers, boss, map (u16 each).
    Door (17 bytes): index u8, x, y, w, h u16, dest Room u8, dest Door u8, entry_x, entry_y u16, flags u8 (bit 0 one-way), gate u8.
    Doorway (19 bytes): index u8, x, y, w, h u16, direction u8 (left 0, right 1, up 2, down 3), dest Room u8, dest Doorway u8,
    entry_x, entry_y u16, mode u8 (scroll 0, fade 1), flags u8, gate u8. Doors and Doorways are sorted by identifier, and an
    index is the position in that order. Enemy placement (5 bytes): Enemy definition index u8 (the row of `enemy_table`), x u16, y u16 in
    pixels; sorted by x (Horizontal_Scrolling), by y (Vertical_Scrolling) or in Tiled order (Non_Scrolling), the index is the position
    (R29.21); the header count is the number of placements (at most 255, 0xFF is reserved for Minions). Boss section (task 11.1): see `bosses.py`, 6 bytes for a Room with a Boss placement, else empty. The sections for items, gates and markers are empty until the tasks
    that define their content (flag indices 7.4, sprites 7.8, Archetypes later) fill them. The Metatile_Map is width by height
    bytes, row-major (R9.10). Grapple_Point (9 bytes, task 10.6): x u16, y u16, landing x u16, landing y u16, Ability index u8; they follow
    the map with no offset of their own, are counted by the header byte "grapple points", and are sorted as the Enemy placements are.
    A Room with none adds no bytes. Checkpoint section (task 12.2, R44.6, R44.30): 4 bytes a Checkpoint, x u16 and y u16 (the Player_Position of the Respawn_Location),
    at most one per Room; the header byte "checkpoints" (byte 21) is the count. The section lies between the Boss section and the Metatile_Map, so the Engine finds it at map offset minus 4;
    a Room with none adds no bytes and its blob is the one it was before (a Boss Room holds none, R32.9, so the map offset minus the Boss offset still measures the Boss section). The `guards` lists are not in the blob (see `grapple_points_of`). Gates section (task 11.4 part A, `abilities.py`): the Ability_Gates of a combat build with Items;
    the gate byte of a Doorway or Door is the index of the gate that guards it, else NO_GATE."""
    room = world.rooms[name]
    order = {n: i for i, n in enumerate(world.room_order())}
    doorways = sorted(room.doorways, key=lambda d: d.id)
    doors = sorted(room.doors, key=lambda d: d.id)
    links = {(l.kind, l.room, l.name): l for l in world.links}

    def target(kind: str, obj_id: str) -> tuple[int, int, bool]:
        link = links[(kind, name, obj_id)]
        dest = world.rooms[link.to_room]
        pool = sorted(d.id for d in (dest.doorways if kind == "doorway" else dest.doors))
        return order[link.to_room], pool.index(link.to_name), link.one_way

    from .abilities import emit_gates, gate_indices, twin_map
    from .unlit import twin_map as unlit_map
    gates = gates or []
    gate_of_doorway, gate_of_door = gate_indices(gates)
    door_bytes = bytearray()
    for i, d in enumerate(doors):
        dest_room, dest_index, one_way = target("door", d.id)
        door_bytes += bytes([i]) + _u16(d.x, d.y, d.width, d.height) + bytes([dest_room, dest_index]) + _u16(d.entry_x, d.entry_y)
        door_bytes += bytes([FLAG_ONE_WAY if one_way else 0, gate_of_door.get(i, NO_GATE)])
    doorway_bytes = bytearray()
    for i, d in enumerate(doorways):
        dest_room, dest_index, one_way = target("doorway", d.id)
        mode = checks.modes[(name, d.id)].mode
        doorway_bytes += bytes([i]) + _u16(d.x, d.y, d.width, d.height) + bytes([DIRECTION_CODE[d.direction], dest_room, dest_index])
        doorway_bytes += _u16(d.entry_x, d.entry_y) + bytes([MODE_CODE[mode], FLAG_ONE_WAY if one_way else 0, gate_of_doorway.get(i, NO_GATE)])
    grapple_bytes = emit_grapple_points(room, world.special_abilities, world.hitbox)     # a trailing section after the map: no offset, the header count says how many (task 10.6)
    start = HEADER_SIZE
    doors_at = start
    doorways_at = doors_at + len(door_bytes)
    from .enemies import emit_enemy_placements
    placement_bytes = emit_enemy_placements(room, enemy_index or {}) if enemy_index is not None else b""
    placements_at = doorways_at + len(doorway_bytes)
    rest_at = placements_at + len(placement_bytes)      # items, gates and markers sections are empty here
    boss_bytes = b""
    if boss_index is not None:       # task 11.1 part A: the Boss section (6 bytes) of a Room with a Boss placement; the Defeated_Flag index counts the Rooms with a Boss in Room index order
        from .bosses import emit_boss_section
        holders = [n for n in world.room_order() if any(p.kind == "Boss" for p in world.rooms[n].placements)]
        if name in holders:
            boss_bytes = emit_boss_section(room, boss_index, holders.index(name), reward, boss_shift)
    items_at = rest_at      # task 11.3 part B: the items section (6 bytes per Placed_Item: item u8, x u16, y u16, Collected_Flag u8), combat builds with Items only
    after_items = items_at + len(placed)
    gate_bytes = emit_gates(gates)       # task 11.4 part A: the gates section follows the items section
    after_gates = after_items + len(gate_bytes)
    checkpoint_bytes = emit_checkpoints(room)       # task 12.2: between the Boss section and the map
    from .saves import checkpoint_saves            # task 15F.4: header byte 20
    offsets = [doors_at, doorways_at, placements_at, items_at, after_items, after_gates, after_gates, after_gates + len(boss_bytes) + len(checkpoint_bytes)]
    header = bytes([ROOM_TYPE_CODE[room.room_type], world.area_index[world.area_of[name]]]) + _u16(room.width, room.height, room.entry_x, room.entry_y)
    header += bytes([255, 255]) + bytes([len(doorways), len(doors)]) + _u16(len(placement_bytes) // 5) + bytes([len(placed) // PLACED_ITEM_SIZE, len(gates), 0, len(grapple_bytes) // GRAPPLE_SIZE, int(bool(checkpoint_bytes) and not checkpoint_saves(checkpoints_of(room)[0])), len(checkpoint_bytes) // CHECKPOINT_SIZE]) + _u16(*offsets)
    assert len(header) == HEADER_SIZE, len(header)
    return header + bytes(door_bytes) + bytes(doorway_bytes) + placement_bytes + placed + gate_bytes + boss_bytes + checkpoint_bytes + (unlit_map(room, unlit_twins) if unlit_twins else twin_map(room, gates, twins) if twins and gates else bytes(room.metatiles)) + grapple_bytes


@dataclass
class RoomData:
    """What the Content_Pipeline stage hands to the bank packer (task 7.4)."""
    metatile_table: bytes
    blobs: dict[str, bytes]                 # Room name -> Room blob
    room_index: dict[str, int]
    modes: dict[tuple[str, str], DoorwayMode]
    drift_tables: tuple[bytes, bytes] | None = None     # task 13B.6: drift_lo and drift_hi, only for a project with a drifting Metatile (-D DRIFT)
    weak_tables: tuple[bytes, bytes] | None = None      # task 29 part C2: weak_by and weak_to, only for a project with a weak region (-D WEAK)

    def fade_doorways(self) -> list[DoorwayMode]:
        """The Doorways and Doors that use a Fade_Transition, in Room-index order, for the Limit_Report (R11.20)."""
        return [m for _k, m in sorted(self.modes.items(), key=lambda kv: (self.room_index[kv[0][0]], kv[0][1])) if m.mode == MODE_FADE]


def build_rooms(models: dict[str, LDict], stems: dict[str, str], rooms: dict[str, TiledRoom], errors: ErrorList, enemy_placements: bool = False, game: bool = False) -> RoomData | None:
    """Check every Room and emit the Metatile_Table and the Room blobs. Returns None when a Config_Error was added. Only with `enemy_placements`
    (the combat build, task 10.4) do the blobs carry the Enemy placements and the placement checks run; the other ROMs stay byte-identical. With `game` (the game ROM) a Boss placement is the
    origin of its Sprite_Definition and the blob holds the top left corner of its hitbox (bosses.py boss_box_offsets), the position the Boss code works with."""
    from .metatiles import emit_metatile_table
    world = world_from_models(models, stems, rooms)
    if world.table is None:
        errors.add_text("config/metatiles.yaml", 1, "metatiles", "a Metatile_Table file (config/metatiles.yaml, R9.11)", "no such file")
        return None
    checks = check_world(world, errors)
    from .drift import check_drift_table, emit_drift_tables, in_use as drift_in_use, warn_solid_above
    check_drift_table(models, errors)               # task 13B.6: a drift only on a solid or platform Metatile (R54.1)
    from .weak import check_weak_table, weak_regions, check_weak_regions, weak_gates, emit_weak_tables
    check_weak_table(models, errors)                # task 29 part C2: a `weak` entry only on a solid Metatile, its `broken_to` and `by` (R63.1, R63.5)
    if not errors.errors:
        warn_solid_above(world, errors)             # R54.5 (a warning)
    from .environment import check_environments, unlit_rooms
    check_environments(models, rooms, errors)      # task 13A.10: the Environments of areas.yaml and the `environment` property of each Room (R10.26)
    from .slide import check_low_passages, check_slide_abilities
    from .levitate import check_levitate_abilities
    check_levitate_abilities(models, errors)        # task 28.8: at most one levitate Ability
    from .mana import check_mana
    check_mana(models, errors)                      # task 28.6: the spells, Items and HUD element that need the `mana` entry of game.yaml (R56)
    from .studies import check_studies
    check_studies(models, rooms, errors)            # task 28.9: the Desks and `studies` of game.yaml (R59.1)
    from .saves import check_saves
    check_saves(models, rooms, errors)              # task 15F.4: a Save_Point in a game whose `saves` is false (R52.12); `saves: true` with no Save_Point is a warning
    slide = check_slide_abilities(models, world.hitbox, errors)     # task 13A.9: the slide Ability's rules and the low passages of every Room
    from .ladder import check_ladder_hitbox
    check_ladder_hitbox(models, world.hitbox, errors)            # task 18.3: the climb keeps the Player_Hitbox inside the 16 pixel ladder column
    if slide is not None:
        check_low_passages(world, slide, errors)
    from .enemies import check_enemy_placements, enemy_names
    has_enemies = enemy_placements and "enemies.yaml" in models
    if has_enemies:
        check_enemy_placements(models, rooms, errors)
    from .bosses import boss_names, check_boss_placements
    if enemy_placements:
        check_boss_placements(models, rooms, errors)        # task 11.1 part A: only the combat build checks or emits Boss placements; the other ROMs stay byte-identical
    from .room_palettes import check_room_palettes
    check_room_palettes(models, rooms, checks.modes, errors)        # task 29.3: the `palette` property of each Room and room_palettes of areas.yaml (R10.32)
    if not checks.ok or errors.errors:
        return None
    enemy_index = {n: i for i, n in enumerate(enemy_names(models))} if has_enemies else None
    boss_index = {n: i for i, n in enumerate(boss_names(models))} if enemy_placements and any(p.kind == "Boss" for r in rooms.values() for p in r.placements) else None
    rewards: dict[str, bytes] = {}
    placed_items: dict[str, bytes] = {}
    room_gates: dict[str, list] = {}
    if enemy_placements:        # task 11.3 part A: the combat build checks Items and Drops, and extends the Boss section by the reward bytes (items.py)
        from .flags import assign_flags
        from .items import check_items, check_room_items, emit_reward_extension, has_items
        if has_items(models):
            check_items(models, errors)
            check_room_items(models, rooms, errors)
            table = assign_flags(rooms, world.room_order(), ErrorList())
            if errors.errors or table is None:
                return None
            from .abilities import check_abilities, check_double_guard, read_gates
            check_abilities(models, errors)
            for n in world.room_order():        # task 11.4 part A: the Ability_Gates of each Room (Config_Errors R39.12, R1.33)
                room_gates[n] = read_gates(models, rooms[n], errors)
                check_double_guard(rooms[n], room_gates[n], errors)
            if errors.errors:
                return None
            from .items import emit_placed_items
            for n in world.room_order():
                placed_items[n] = emit_placed_items(models, rooms[n], table, n)
            for n in world.room_order() if boss_index is not None else ():
                at = [i for i, p in enumerate(rooms[n].placements) if p.kind == "Boss"][:1]
                if at:
                    rewards[n] = emit_reward_extension(models, rooms[n], rooms[n].placements[at[0]].name, table.flag_of(n, at[0], reward=True))
    weak: dict[str, list] = {}
    if enemy_placements and not errors.errors:      # task 29 part C2: the weak regions are gate entries (ability 16 + k) after the Room's own Ability_Gates
        weak = weak_regions(models, rooms, world.room_order())
        check_weak_regions(models, rooms, weak, errors)
        if errors.errors:
            return None
        for n, rs in weak.items():
            room_gates[n] = room_gates.get(n, []) + weak_gates(rs)
    table, twins = world.table, {}
    if any(room_gates.values()):        # task 11.4 part B (R1.34): a twin Metatile_Table entry for every Metatile inside a gate rectangle
        from .abilities import check_gate_table, twin_sources, with_twins
        sources = twin_sources(rooms, room_gates)
        check_gate_table(table, sources, errors, needs_empty_zero=any(g.ability < 16 for gs in room_gates.values() for g in gs))
        if errors.errors:
            return None
        table, twins = with_twins(table, sources)
    unlit = unlit_rooms(models, rooms)      # task 28.4 part A (R58.1): the dim twins of the Metatiles that the unlit Rooms use, after the gate twins
    unlit_twins: dict[int, int] = {}
    if unlit:
        from .unlit import check_unlit_rooms, check_unlit_table, twin_sources as unlit_sources, with_twins as unlit_with_twins
        check_unlit_rooms(rooms, unlit, world.table, errors)
        sources = unlit_sources(rooms, unlit)
        check_unlit_table(table, sources, errors)
        if errors.errors:
            return None
        table, unlit_twins = unlit_with_twins(table, sources)
    shift = None
    if game and boss_index is not None:
        from .bosses import boss_box_offsets
        shift = boss_box_offsets(models)
    blobs = {name: emit_room_blob(world, name, checks, enemy_index, boss_index, rewards.get(name, b""), placed_items.get(name, b""), room_gates.get(name), twins, shift, unlit_twins if name in unlit else None) for name in world.room_order()}
    return RoomData(emit_metatile_table(table), blobs, {n: i for i, n in enumerate(world.room_order())}, checks.modes, emit_drift_tables(table) if drift_in_use(models) else None, emit_weak_tables(models, weak, world.room_order()))


def decode_room_blob(data: bytes) -> dict:
    """Read a Room blob back (the round trip of R5.10): the header fields, the Doors, the Doorways and the Metatile_Map."""
    u16 = lambda at: struct.unpack_from("<H", data, at)[0]
    head = {"type": data[0], "area": data[1], "width": u16(2), "height": u16(4), "entry_x": u16(6), "entry_y": u16(8),
            "reserved_x": data[10], "reserved_y": data[11], "doorways": data[12], "doors": data[13], "placements": u16(14), "items": data[16], "gates": data[17], "grapple_points": data[19], "checkpoints": data[21]}
    offsets = dict(zip(SECTIONS, (u16(22 + 2 * i) for i in range(len(SECTIONS)))))
    doors = []
    for i in range(head["doors"]):
        at = offsets["doors"] + i * DOOR_SIZE
        doors.append({"index": data[at], "region": tuple(u16(at + 1 + 2 * k) for k in range(4)), "dest_room": data[at + 9],
                      "dest_door": data[at + 10], "entry": (u16(at + 11), u16(at + 13)), "flags": data[at + 15], "gate": data[at + 16]})
    doorways = []
    for i in range(head["doorways"]):
        at = offsets["doorways"] + i * DOORWAY_SIZE
        doorways.append({"index": data[at], "region": tuple(u16(at + 1 + 2 * k) for k in range(4)), "direction": DIRECTIONS[data[at + 9]],
                         "dest_room": data[at + 10], "dest_doorway": data[at + 11], "entry": (u16(at + 12), u16(at + 14)),
                         "mode": (MODE_SCROLL, MODE_FADE)[data[at + 16]], "flags": data[at + 17], "gate": data[at + 18]})
    size = head["width"] * head["height"]
    from .enemies import PLACEMENT_SIZE, decode_enemy_placements
    at = offsets["placements"]
    placements = decode_enemy_placements(bytes(data[at: at + head["placements"] * PLACEMENT_SIZE]))
    at = offsets["boss"]
    from .bosses import decode_boss_section
    boss = decode_boss_section(bytes(data[at: offsets["map"] - head["checkpoints"] * CHECKPOINT_SIZE]))
    checkpoints = decode_checkpoints(bytes(data[offsets["map"] - head["checkpoints"] * CHECKPOINT_SIZE: offsets["map"]]))
    from .items import decode_placed_items
    items = decode_placed_items(bytes(data[offsets["items"]: offsets["gates"]]))
    from .abilities import decode_gates
    gates = decode_gates(bytes(data[offsets["gates"]: offsets["markers"]]))
    end = offsets["map"] + size
    grapple = decode_grapple_points(bytes(data[end: end + head["grapple_points"] * GRAPPLE_SIZE]))
    return {"header": head, "offsets": offsets, "doors": doors, "doorways": doorways, "placements": placements, "items": items, "gates": gates, "boss": boss, "checkpoints": checkpoints, "map": bytes(data[offsets["map"]: end]),
            "grapple_points": grapple}
