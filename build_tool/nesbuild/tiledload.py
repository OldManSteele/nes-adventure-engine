"""Tiled JSON reader (task 6.2; R3.3, R3.4, R11.1; design 2.4, 2.5).

Reads what the Build_Tool needs from one Room's Tiled_Map: the Room_Type, the dimensions, the Metatile layer, the entity
placements, the Doorways and the entry position. It checks the structure and the types of what it reads and reports every
problem with the file, the line and the field path. The rules that need other files (a Metatile index inside the
Metatile_Table, dimensions for a Room_Type, Doorway edges and reciprocity, trigger depth) belong to the validation
stages (task 7.2) and are not checked here.

The Tiled conventions the reader expects (the "Tiled map conventions" table in docs/engineering-notes/task-06/6.2-yaml-and-tiled-loaders.md):
- Map properties: `room_type`, `entry_x`, `entry_y`, the optional `environment` (task 13A.10: an Environment name of areas.yaml, or `none`) and the optional `palette` (task 29.3: a set of `room_palettes`).
- One tile layer named `metatiles`, 16 by 16 pixel tiles, written as a JSON array (Tiled "CSV" layer format). Every cell holds a
  Metatile, so a cell of 0 (empty) is an error. The Metatile index is the cell value minus the first tileset's `firstgid`.
- Object layers hold the placements. Each object's class (Tiled 1.9 and later) or type (older Tiled) names what it is."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .diagnostics import MISSING, ErrorList, LDict, Reader, display_path
from .jsonload import load_json

ROOM_TYPES = ("Non_Scrolling", "Horizontal_Scrolling", "Vertical_Scrolling")
METATILE_LAYER = "metatiles"
METATILE_PIXELS = 16
# The kind "Miniboss" (between Boss and Item) is reserved: Minibosses were removed. No kind number is stored in a Room blob
# (the blob has no placement-kind byte), so no other kind moved. The kind "Save_Point" (between Item and Checkpoint) is reserved too: Save_Points were removed
# (the Room_Header "save points" byte stays, always 0).
PLACEMENT_KINDS = ("Enemy", "Boss", "Item", "Checkpoint", "Ability_Gate",
                   "Hazard_Marker", "Grapple_Point", "Reward_Marker", "Desk")      # task 28.9: "Desk" is last, so no earlier kind moves
DOORWAY_KIND = "Doorway"
DOOR_KIND = "Door"
OBJECT_KINDS = PLACEMENT_KINDS + (DOORWAY_KIND, DOOR_KIND)
GID_FLAG_LIMIT = 0x10000000         # Tiled stores flip and rotate flags in the top four bits of a cell value
MAX_CELL_ERRORS = 10                # a broken layer is reported with its first cells, not 10,000 lines


@dataclass(frozen=True)
class Doorway:
    """A trigger region on a Room edge (R11.1). Pixels, origin at the top-left corner of the Room."""
    id: str
    x: int
    y: int
    width: int
    height: int
    direction: str          # as written in the map; the validation stage checks left/right/up/down (R11.13)
    entry_x: int            # the Entry_Position for a Player who arrives through this Doorway
    entry_y: int
    line: int


@dataclass(frozen=True)
class Door:
    """An interior Door: a trigger region inside the Room that the Player opens with up (R11.22). Pixels, origin at the top-left
    corner of the Room. The Entry_Position is where a Player arriving through this Door stands."""
    id: str
    x: int
    y: int
    width: int
    height: int
    entry_x: int
    entry_y: int
    line: int


@dataclass(frozen=True)
class Placement:
    """One entity placement: an Enemy, Boss, Item, Checkpoint, Ability_Gate, Hazard_Marker, Grapple_Point or Reward_Marker."""
    kind: str
    name: str
    x: int
    y: int
    width: int
    height: int
    properties: dict        # Tiled custom properties, name to value
    layer: str
    line: int


@dataclass(frozen=True)
class TiledRoom:
    file: str                       # the file name as shown in messages, for example maps/start.json
    name: str                       # the file name without the folder and the extension
    room_type: str
    width: int                      # in Metatiles
    height: int
    first_gid: int
    metatiles: tuple[int, ...]      # row-major, width * height Metatile indices
    entry_x: int                    # the Room_Header default Entry_Position, in pixels
    entry_y: int
    doorways: tuple[Doorway, ...] = ()
    placements: tuple[Placement, ...] = ()
    doors: tuple[Door, ...] = ()
    # Where things were read, for the validation stages (task 7.2). They are not part of what the Room is, so they are
    # left out of the comparison: a Room that was written back to Tiled JSON and read again must equal the original (R3.8).
    cell_lines: tuple[int, ...] = field(default=(), compare=False)      # the line of each Metatile cell
    layer_path: str = field(default="layers[0]", compare=False)         # the path of the `metatiles` layer, for messages
    lines: dict = field(default_factory=dict, compare=False)            # line of width, height, room_type, entry_x, entry_y (and environment)
    environment: str | None = None  # task 13A.10: the map property `environment` (an Environment name or `none`); None when the map has none
    palette: str | None = None      # task 29.3 (R10.32): the map property `palette` (a set of room_palettes in areas.yaml); None when the map has none


def _properties(reader: Reader, owner: LDict, base: str) -> LDict:
    """Turn the Tiled list `[{name, type, value}, ...]` into an LDict name -> value that knows each property's line."""
    out = LDict()
    out.line = owner.key_lines.get("properties", owner.line)
    if "properties" not in owner:
        return out
    prefix = f"{base}." if base else ""
    plist = reader.check(owner["properties"], out.line, f"{prefix}properties", "list")
    if plist is None:
        return out
    for i, item in enumerate(plist):
        path = f"{prefix}properties[{i}]"
        line = plist.item_lines[i]
        if reader.check(item, line, path, "mapping") is None:
            continue
        name = reader.field(item, "name", "str", path, nonempty=True)
        if name is None:
            continue
        if "value" not in item:
            reader.error(line, f"{path}.value", "a value")
        elif name in out:
            reader.error(line, f"{path}.name", "a property name that appears once", name)
        else:
            out[name] = item["value"]
            out.key_lines[name] = item.key_lines["value"]
    return out


def _find_class(reader: Reader, obj: LDict, path: str) -> str | None:
    """The kind of an object: Tiled 1.9 and later write `class`, older versions write `type`."""
    key = "class" if obj.get("class") else ("type" if obj.get("type") else "class")
    value = obj.get(key, MISSING)
    if not isinstance(value, str) or value not in OBJECT_KINDS:
        reader.error(obj.key_lines.get(key, obj.line), f"{path}.{key}", "one of " + ", ".join(OBJECT_KINDS), value)
        return None
    return value


def _read_object(reader: Reader, obj: LDict, path: str, layer_name: str, doorways: list[Doorway], placements: list[Placement],
                 doorway_lines: dict[str, int], doors: list[Door]) -> None:
    kind = _find_class(reader, obj, path)
    is_doorway = kind in (DOORWAY_KIND, DOOR_KIND)
    x = reader.field(obj, "x", "int", path, integral_float=True)
    y = reader.field(obj, "y", "int", path, integral_float=True)
    w = reader.field(obj, "width", "int", path, required=is_doorway, default=0, lo=1 if is_doorway else 0, integral_float=True)
    h = reader.field(obj, "height", "int", path, required=is_doorway, default=0, lo=1 if is_doorway else 0, integral_float=True)
    name = reader.field(obj, "name", "str", path, required=is_doorway, default="", nonempty=is_doorway)
    props = _properties(reader, obj, path)
    pbase = f"{path}.properties"
    if is_doorway:
        direction = reader.field(props, "direction", "str", pbase, nonempty=True) if kind == DOORWAY_KIND else ""
        ex = reader.field(props, "entry_x", "int", pbase, integral_float=True)
        ey = reader.field(props, "entry_y", "int", pbase, integral_float=True)
        if name is not None and name in doorway_lines:
            what = "a Doorway identifier" if kind == DOORWAY_KIND else "a Door identifier"
            reader.error_text(obj.key_lines["name"], f"{path}.name", what + " that appears once in the map" if kind == DOORWAY_KIND
                              else what + " that appears once in the map together with the Doorway identifiers (R11.30)",
                              f'"{name}" again (first at line {doorway_lines[name]})')
            name = None
        elif name is not None:
            doorway_lines[name] = obj.key_lines["name"]
        if None not in (name, x, y, w, h, direction, ex, ey):
            if kind == DOORWAY_KIND:
                doorways.append(Doorway(name, x, y, w, h, direction, ex, ey, obj.line))
            else:
                doors.append(Door(name, x, y, w, h, ex, ey, obj.line))
    elif kind is not None and None not in (name, x, y, w, h):
        placements.append(Placement(kind, name, x, y, w, h, dict(props), layer_name, obj.line))


def read_tiled_map(data: LDict, shown: str, name: str, errors: ErrorList) -> TiledRoom | None:
    """Read an already parsed Tiled map. Returns None if any Config_Error was added for this map."""
    reader = Reader(shown, errors)
    before = len(errors.errors)
    width = reader.field(data, "width", "int", lo=1)
    height = reader.field(data, "height", "int", lo=1)
    for key in ("tilewidth", "tileheight"):
        expected = f"{METATILE_PIXELS} (one Metatile is {METATILE_PIXELS} by {METATILE_PIXELS} pixels)"
        if key not in data:
            reader.error(data.line, key, expected)
        elif data[key] != METATILE_PIXELS or isinstance(data[key], bool):
            reader.error(data.key_lines[key], key, expected, data[key])
    if "orientation" in data and data["orientation"] != "orthogonal":
        reader.error(data.key_lines["orientation"], "orientation", "orthogonal", data["orientation"])
    if data.get("infinite") is True:
        reader.error(data.key_lines["infinite"], "infinite", "false (a Room has a fixed size)", True)

    props = _properties(reader, data, "")
    props_base = "properties"
    room_type = reader.field(props, "room_type", "str", props_base, choices=ROOM_TYPES)
    entry_x = reader.field(props, "entry_x", "int", props_base, integral_float=True)
    entry_y = reader.field(props, "entry_y", "int", props_base, integral_float=True)
    environment = reader.field(props, "environment", "str", props_base, required=False, nonempty=True)
    palette = reader.field(props, "palette", "str", props_base, required=False, nonempty=True)

    first_gid = 1
    if "tilesets" in data:
        tilesets = reader.field(data, "tilesets", "list")
        if tilesets:
            ts = reader.check(tilesets[0], tilesets.item_lines[0], "tilesets[0]", "mapping")
            if ts is not None:
                g = reader.field(ts, "firstgid", "int", "tilesets[0]", lo=1)
                first_gid = g if g is not None else 1

    layers = reader.field(data, "layers", "list")
    metatiles: tuple[int, ...] = ()
    cell_lines: list[int] = []
    layer_path = "layers[0]"
    doorways: list[Doorway] = []
    doors: list[Door] = []
    placements: list[Placement] = []
    doorway_lines: dict[str, int] = {}
    found_layers = 0
    if layers is not None:
        for i, layer in enumerate(layers):
            lpath = f"layers[{i}]"
            lline = layers.item_lines[i]
            if reader.check(layer, lline, lpath, "mapping") is None:
                continue
            ltype = layer.get("type")
            lname = layer.get("name") if isinstance(layer.get("name"), str) else ""
            if ltype == "tilelayer" and lname == METATILE_LAYER:
                found_layers += 1
                if found_layers == 1:
                    metatiles = _read_metatile_layer(reader, layer, lpath, width, height, first_gid, cell_lines)
                    layer_path = lpath
            elif ltype == "objectgroup":
                objs = reader.field(layer, "objects", "list", lpath)
                if objs is None:
                    continue
                for j, obj in enumerate(objs):
                    opath = f"{lpath}.objects[{j}]"
                    if reader.check(obj, objs.item_lines[j], opath, "mapping") is None:
                        continue
                    _read_object(reader, obj, opath, lname, doorways, placements, doorway_lines, doors)
        if found_layers != 1:
            reader.error_text(layers.line, "layers", f'exactly one tile layer named "{METATILE_LAYER}"',
                              f"{found_layers} such layers")

    if len(errors.errors) != before:
        return None
    return TiledRoom(shown, name, room_type, width, height, first_gid, metatiles, entry_x, entry_y,
                     tuple(doorways), tuple(placements), tuple(doors), tuple(cell_lines), layer_path,
                     {"width": data.key_lines.get("width", 1), "height": data.key_lines.get("height", 1),
                      "room_type": props.key_lines.get("room_type", 1), "entry_x": props.key_lines.get("entry_x", 1),
                      "entry_y": props.key_lines.get("entry_y", 1), "environment": props.key_lines.get("environment", 1), "palette": props.key_lines.get("palette", 1)}, environment, palette)


def _read_metatile_layer(reader: Reader, layer: LDict, path: str, width: int | None, height: int | None, first_gid: int,
                         cell_lines: list[int]) -> tuple[int, ...]:
    if width is not None and layer.get("width") not in (None, width):
        reader.error(layer.key_lines["width"], f"{path}.width", f"{width} (the map width)", layer["width"])
    if height is not None and layer.get("height") not in (None, height):
        reader.error(layer.key_lines["height"], f"{path}.height", f"{height} (the map height)", layer["height"])
    if "data" in layer and isinstance(layer["data"], str):
        reader.error_text(layer.key_lines["data"], f"{path}.data", 'a list of cell values (in Tiled set "Tile Layer Format" to CSV)',
                          "a string (base64 or compressed data)")
        return ()
    cells = reader.field(layer, "data", "list", path)
    if cells is None:
        return ()
    if width is not None and height is not None and len(cells) != width * height:
        reader.error_text(layer.key_lines["data"], f"{path}.data", f"{width * height} cells ({width} by {height})", f"{len(cells)} cells")
        return ()
    out: list[int] = []
    bad = 0
    for i, cell in enumerate(cells):
        problem = None
        if isinstance(cell, bool) or not isinstance(cell, int):
            problem = "an integer"
        elif cell >= GID_FLAG_LIMIT:
            problem = "a Metatile without a flip or rotate flag"
        elif cell == 0:
            problem = f"a Metatile ({first_gid} or more); every cell of the layer must be filled"
        elif cell < first_gid:
            problem = f"a cell value of {first_gid} or more (the first Metatile is {first_gid})"
        if problem is None:
            out.append(cell - first_gid)
            continue
        bad += 1
        if bad <= MAX_CELL_ERRORS:
            reader.error(cells.item_lines[i], f"{path}.data[{i}]", problem, cell)
    if bad > MAX_CELL_ERRORS:
        reader.error_text(layer.key_lines["data"], f"{path}.data", "every cell a Metatile", f"{bad - MAX_CELL_ERRORS} more bad cells not listed")
    if bad == 0:
        cell_lines.extend(cells.item_lines)
    return tuple(out) if bad == 0 else ()


def write_tiled_map(room: TiledRoom) -> str:
    """Write the Room_Header and the Metatile_Map of `room` as Tiled JSON: the canonical writer (R3.8, design 2.4).

    The text holds the map size and tile size, the Room properties, one tileset entry that keeps `firstgid`, and the
    `metatiles` layer as a list of cell values. Doorways and placements are not written. The text is deterministic: the
    same Room always gives the same bytes."""
    props = [{"name": "room_type", "type": "string", "value": room.room_type},
             {"name": "entry_x", "type": "int", "value": room.entry_x},
             {"name": "entry_y", "type": "int", "value": room.entry_y}]
    if room.environment is not None:
        props.append({"name": "environment", "type": "string", "value": room.environment})
    if room.palette is not None:
        props.append({"name": "palette", "type": "string", "value": room.palette})
    doc = {
        "type": "map", "orientation": "orthogonal", "infinite": False,
        "width": room.width, "height": room.height, "tilewidth": METATILE_PIXELS, "tileheight": METATILE_PIXELS,
        "properties": props,
        "tilesets": [{"firstgid": room.first_gid, "source": "metatiles.tsx"}],
        "layers": [{"type": "tilelayer", "name": METATILE_LAYER, "width": room.width, "height": room.height,
                    "data": [m + room.first_gid for m in room.metatiles]}],
    }
    return json.dumps(doc, indent=2) + "\n"


def load_tiled_map(path: Path, project: Path, errors: ErrorList) -> TiledRoom | None:
    """Parse and read one Tiled JSON file. Adds every problem to `errors`; returns the Room or None."""
    shown = display_path(path, project)
    data = load_json(path, project, errors)
    if data is None:
        return None
    if not isinstance(data, LDict):
        errors.add(shown, 1, "(top level)", "a mapping", data)
        return None
    return read_tiled_map(data, shown, Path(path).stem, errors)
