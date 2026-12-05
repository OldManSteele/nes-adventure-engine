"""The YAML and Tiled JSON loaders (task 6.2; R3.1, R3.3, R3.4, R4.2, R4.3, R4.10, R4.11, R4.12; design 2.5).

One test per syntax error type and per schema error type checks the file, the line and the field text of the message.
A build with five errors in five files reports all five, and no .nes file exists after any error."""
import copy
import json
import shutil

import pytest

from nesbuild.build import STAGES, BuildContext, build_project, stage_load
from nesbuild.cli import main
from nesbuild.diagnostics import ConfigErrors, ErrorList, Reader
from nesbuild.jsonload import load_json_text
from nesbuild.spike import BuildError
from nesbuild.tiledload import load_tiled_map, read_tiled_map
from nesbuild.tools import REPO_ROOT
from nesbuild.yamlload import load_yaml, load_yaml_text

TEMPLATE = REPO_ROOT / "games" / "template"


def messages(errors):
    return [e.format() for e in errors.items]


def line_of(text, needle, nth=1):
    """The 1-based line of the nth line that contains `needle`."""
    hits = [i for i, ln in enumerate(text.splitlines(), 1) if needle in ln]
    return hits[nth - 1]


# ---------------------------------------------------------------- YAML

def test_yaml_valid_file_has_line_marks():
    errors = ErrorList()
    text = "name: demo\nphysics:\n  gravity: 3\nlist:\n  - a\n  - b\n"
    data = load_yaml_text(text, "config/game.yaml", errors)
    assert not errors.items
    assert data == {"name": "demo", "physics": {"gravity": 3}, "list": ["a", "b"]}
    assert data.key_lines == {"name": 1, "physics": 2, "list": 4}
    assert data["physics"].key_lines == {"gravity": 3}
    assert data["list"].item_lines == [5, 6]


def test_yaml_syntax_error_names_file_and_line():
    errors = ErrorList()
    assert load_yaml_text("a: 1\nb: [1, 2\nc: 3\n", "config/game.yaml", errors) is None
    [msg] = messages(errors)
    assert msg.startswith("config/game.yaml:3: syntax: expected valid YAML, found ")


def test_yaml_tab_indent_is_a_syntax_error_with_its_line():
    errors = ErrorList()
    assert load_yaml_text("a:\n\tb: 1\n", "config/game.yaml", errors) is None
    assert messages(errors)[0].startswith("config/game.yaml:2: syntax: expected valid YAML, found ")


def test_yaml_second_document_is_a_syntax_error():
    errors = ErrorList()
    assert load_yaml_text("a: 1\n---\nb: 2\n", "config/game.yaml", errors) is None
    assert messages(errors)[0].startswith("config/game.yaml:2: syntax: expected valid YAML, found ")   # the line of the second `---`


def test_yaml_unsafe_tag_is_refused():
    errors = ErrorList()
    assert load_yaml_text("a: !!python/object:os.system {}\n", "config/game.yaml", errors) is None
    assert messages(errors)[0].startswith("config/game.yaml:1: syntax: expected valid YAML")


def test_yaml_not_utf8_names_the_line(tmp_path):
    (tmp_path / "config").mkdir()
    f = tmp_path / "config" / "game.yaml"
    f.write_bytes(b"a: 1\nb: \xff\n")
    errors = ErrorList()
    assert load_yaml(f, tmp_path, errors) is None
    assert messages(errors) == ["config/game.yaml:2: syntax: expected UTF-8 text, found byte 0xff that is not valid UTF-8"]


def test_yaml_missing_file_is_a_config_error(tmp_path):
    errors = ErrorList()
    assert load_yaml(tmp_path / "config" / "none.yaml", tmp_path, errors) is None
    assert messages(errors) == ["config/none.yaml:1: file: expected a readable file, found No such file or directory"]


def test_yaml_duplicate_key_names_the_field_and_both_lines():
    errors = ErrorList()
    text = "physics:\n  gravity: 3\n  gravity: 4\n"
    assert load_yaml_text(text, "config/physics.yaml", errors) is None
    assert messages(errors) == ["config/physics.yaml:3: physics.gravity: expected a key that appears once, found the key again (first at line 2)"]


def test_yaml_key_that_yaml_reads_as_a_boolean_is_refused():
    errors = ErrorList()
    assert load_yaml_text("on: 1\n", "config/game.yaml", errors) is None
    [msg] = messages(errors)
    assert msg.startswith("config/game.yaml:1: (top level): expected a string key, found 'on'")
    assert "bool" in msg and "put it in quotes" in msg


def test_yaml_top_level_list_is_refused():
    errors = ErrorList()
    assert load_yaml_text("- a\n- b\n", "config/game.yaml", errors) is None
    assert messages(errors) == ["config/game.yaml:1: (top level): expected a mapping, found a list"]


def test_yaml_empty_file_is_refused():
    errors = ErrorList()
    assert load_yaml_text("", "config/game.yaml", errors) is None
    assert messages(errors) == ["config/game.yaml:1: (top level): expected a mapping, found an empty file"]


def test_yaml_one_file_with_two_problems_reports_both():
    errors = ErrorList()
    load_yaml_text("a: 1\na: 2\nb:\n  c: 1\n  c: 2\n", "config/x.yaml", errors)
    assert len(errors.items) == 2


# ---------------------------------------------------------------- schema checks (Reader)

def parsed(text):
    errors = ErrorList()
    data = load_yaml_text(text, "config/physics.yaml", errors)
    assert data is not None and not errors.items
    return data, Reader("config/physics.yaml", errors), errors


def test_schema_missing_field():
    data, reader, errors = parsed("physics:\n  a: 1\n")
    assert reader.field(data["physics"], "gravity", "int", "physics") is None
    assert messages(errors) == ["config/physics.yaml:2: physics.gravity: expected an integer, found missing"]


def test_schema_wrong_type():
    data, reader, errors = parsed("gravity: fast\n")
    assert reader.field(data, "gravity", "int") is None
    assert messages(errors) == ['config/physics.yaml:1: gravity: expected an integer, found "fast"']


def test_schema_bool_is_not_an_integer():
    data, reader, errors = parsed("gravity: true\n")
    assert reader.field(data, "gravity", "int") is None
    assert messages(errors) == ["config/physics.yaml:1: gravity: expected an integer, found true"]


def test_schema_out_of_range_names_the_range_and_the_value():
    data, reader, errors = parsed("a: 1\nspeed: 9\n")
    assert reader.field(data, "speed", "int", lo=1, hi=8) is None
    assert messages(errors) == ["config/physics.yaml:2: speed: expected an integer from 1 to 8, found 9"]


def test_schema_range_boundaries_pass():
    data, reader, errors = parsed("lo: 1\nhi: 8\n")
    assert reader.field(data, "lo", "int", lo=1, hi=8) == 1
    assert reader.field(data, "hi", "int", lo=1, hi=8) == 8
    assert not errors.items


def test_schema_not_one_of_the_choices():
    data, reader, errors = parsed("dir: north\n")
    assert reader.field(data, "dir", "str", choices=("left", "right")) is None
    assert messages(errors) == ['config/physics.yaml:1: dir: expected one of left, right, found "north"']


def test_schema_empty_string_where_a_name_is_needed():
    data, reader, errors = parsed("name: ''\n")
    assert reader.field(data, "name", "str", nonempty=True) is None
    assert messages(errors) == ['config/physics.yaml:1: name: expected a non-empty string, found ""']


def test_schema_optional_missing_field_gives_the_default():
    data, reader, errors = parsed("a: 1\n")
    assert reader.field(data, "b", "int", required=False, default=7) == 7
    assert not errors.items


def test_schema_null_value_is_reported_as_null():
    data, reader, errors = parsed("a:\n")
    assert reader.field(data, "a", "mapping") is None
    assert messages(errors) == ["config/physics.yaml:1: a: expected a mapping, found null"]


def test_warning_has_the_warning_prefix_and_is_not_an_error():
    errors = ErrorList()
    errors.add("maps/a.json", 4, "doorways.left", "one Metatile deep", 2, severity="warning")
    assert messages(errors) == ["warning: maps/a.json:4: doorways.left: expected one Metatile deep, found 2"]
    assert errors.errors == [] and len(errors.warnings) == 1


# ---------------------------------------------------------------- JSON syntax

@pytest.mark.parametrize("text, line, expected, found", [
    ('{\n  "a": 1\n  "b": 2\n}\n', 3, "',' or '}'", "'\"'"),
    ('{\n  "a": [1, 2\n}\n', 3, "',' or ']'", "'}'"),
    ("{\n  a: 1\n}\n", 2, "a quoted key (JSON keys need double quotes)", "'a'"),
    ('{\n  "a" 1\n}\n', 2, "':' after the key", "'1'"),
    ('{"a": "text\n}\n', 1, "a closing quote before the end of the line", "a line break"),
    ('{"a": 1}\nextra\n', 2, "end of file after the value", "'e'"),
    ('{"a": tru}\n', 1, "a JSON value", "'t'"),
    ('{"a": "\\q"}\n', 1, "a valid escape (\\n, \\t, \\\", \\\\, \\/, \\b, \\f, \\r or \\uXXXX)", "'\\\\q'"),
    ('{"a": 1,}\n', 1, "a quoted key (JSON keys need double quotes)", "'}'"),
    ("", 1, "a JSON value", "end of file"),
    ('{"a": 01}\n', 1, "',' or '}'", "'1'"),
])
def test_json_syntax_error_names_file_line_expected_and_found(text, line, expected, found):
    errors = ErrorList()
    assert load_json_text(text, "maps/a.json", errors) is None
    assert messages(errors) == [f"maps/a.json:{line}: syntax: expected {expected}, found {found}"]


def test_json_duplicate_key_names_the_field_and_both_lines():
    errors = ErrorList()
    assert load_json_text('{\n  "a": {\n    "b": 1,\n    "b": 2\n  }\n}\n', "maps/a.json", errors) is None
    assert messages(errors) == ["maps/a.json:4: a.b: expected a key that appears once, found the key again (first at line 3)"]


def test_json_values_and_lines():
    errors = ErrorList()
    data = load_json_text('{\n "s": "a\\u00e9\\n\\ud83d\\ude00",\n "n": [1, -2.5, 1e2],\n "t": true, "z": null\n}', "m.json", errors)
    assert not errors.items
    assert data == {"s": "a\u00e9\n\U0001F600", "n": [1, -2.5, 100.0], "t": True, "z": None}
    assert data.key_lines == {"s": 2, "n": 3, "t": 4, "z": 4} and data["n"].item_lines == [3, 3, 3]
    assert isinstance(data["n"][0], int) and isinstance(data["n"][2], float)


def test_json_too_deep_is_a_syntax_error_not_a_crash():
    errors = ErrorList()
    assert load_json_text("[" * 500 + "]" * 500, "m.json", errors) is None
    assert "nesting" in messages(errors)[0]


def test_json_not_utf8(tmp_path):
    (tmp_path / "maps").mkdir()
    f = tmp_path / "maps" / "a.json"
    f.write_bytes(b'{"a": "\xe9"}')
    errors = ErrorList()
    assert load_tiled_map(f, tmp_path, errors) is None
    assert messages(errors) == ["maps/a.json:1: syntax: expected UTF-8 text, found byte 0xe9 that is not valid UTF-8"]


# ---------------------------------------------------------------- Tiled maps

def valid_map(width=4, height=3):
    return {
        "type": "map", "orientation": "orthogonal", "infinite": False,
        "width": width, "height": height, "tilewidth": 16, "tileheight": 16,
        "properties": [
            {"name": "room_type", "type": "string", "value": "Horizontal_Scrolling"},
            {"name": "entry_x", "type": "int", "value": 24},
            {"name": "entry_y", "type": "int", "value": 40},
            {"name": "minimap_x", "type": "int", "value": 3},
            {"name": "minimap_y", "type": "int", "value": 5},
        ],
        "tilesets": [{"firstgid": 1, "source": "metatiles.tsx"}],
        "layers": [
            {"type": "tilelayer", "name": "metatiles", "width": width, "height": height,
             "data": [1] * (width * height - 1) + [3]},
            {"type": "objectgroup", "name": "things", "objects": [
                {"id": 1, "class": "Enemy", "name": "walker", "x": 32.0, "y": 16, "width": 16, "height": 16,
                 "properties": [{"name": "enemy", "type": "string", "value": "crawler"}]},
                {"id": 2, "class": "Checkpoint", "name": "", "x": 8, "y": 8},
                {"id": 3, "class": "Doorway", "name": "west", "x": 0, "y": 16, "width": 16, "height": 32,
                 "properties": [{"name": "direction", "type": "string", "value": "left"},
                                {"name": "entry_x", "type": "int", "value": 8},
                                {"name": "entry_y", "type": "int", "value": 32}]},
            ]},
        ],
    }


def dump(m):
    return json.dumps(m, indent=2)


def read_text_map(text, name="start"):
    errors = ErrorList()
    data = load_json_text(text, f"maps/{name}.json", errors)
    assert data is not None and not errors.items, messages(errors)
    return read_tiled_map(data, f"maps/{name}.json", name, errors), errors


def test_valid_tiled_map_is_read():
    room, errors = read_text_map(dump(valid_map()))
    assert not errors.items
    assert (room.file, room.name, room.room_type, room.width, room.height) == ("maps/start.json", "start", "Horizontal_Scrolling", 4, 3)
    assert room.metatiles == (0,) * 11 + (2,)                       # cell value minus firstgid
    assert (room.entry_x, room.entry_y, room.minimap) == (24, 40, (3, 5))
    [d] = room.doorways
    assert (d.id, d.x, d.y, d.width, d.height, d.direction, d.entry_x, d.entry_y) == ("west", 0, 16, 16, 32, "left", 8, 32)
    kinds = [(p.kind, p.name, p.x, p.y, p.width, p.height, p.layer) for p in room.placements]
    assert kinds == [("Enemy", "walker", 32, 16, 16, 16, "things"), ("Checkpoint", "", 8, 8, 0, 0, "things")]
    assert room.placements[0].properties == {"enemy": "crawler"}


def test_older_tiled_writes_type_instead_of_class():
    m = valid_map()
    obj = m["layers"][1]["objects"][1]
    obj["type"] = obj.pop("class")
    room, errors = read_text_map(dump(m))
    assert not errors.items and room.placements[1].kind == "Checkpoint"


def test_firstgid_is_subtracted():
    m = valid_map()
    m["tilesets"][0]["firstgid"] = 5
    m["layers"][0]["data"] = [5] * 11 + [9]
    room, _ = read_text_map(dump(m))
    assert room.metatiles == (0,) * 11 + (4,)


def test_every_placement_kind_is_accepted():
    m = valid_map()
    kinds = ["Enemy", "Boss", "Miniboss", "Item", "Save_Point", "Checkpoint", "Ability_Gate", "Hazard_Marker", "Grapple_Point", "Reward_Marker"]
    m["layers"][1]["objects"] = [{"id": i, "class": k, "x": 0, "y": 0} for i, k in enumerate(kinds)]
    room, errors = read_text_map(dump(m))
    assert not errors.items and [p.kind for p in room.placements] == kinds


def tiled_errors(mutate, name="start"):
    m = valid_map()
    mutate(m)
    text = dump(m)
    errors = ErrorList()
    data = load_json_text(text, f"maps/{name}.json", errors)
    assert data is not None and not errors.items
    assert read_tiled_map(data, f"maps/{name}.json", name, errors) is None
    return text, messages(errors)


def set_prop(m, name, value):
    for p in m["properties"]:
        if p["name"] == name:
            p["value"] = value


def test_tiled_bad_room_type():
    text, msgs = tiled_errors(lambda m: set_prop(m, "room_type", "Wide"))
    line = line_of(text, '"Wide"')
    assert msgs == [f'maps/start.json:{line}: properties.room_type: expected one of Non_Scrolling, Horizontal_Scrolling, Vertical_Scrolling, found "Wide"']


def test_tiled_missing_room_type_property():
    def mutate(m):
        m["properties"] = [p for p in m["properties"] if p["name"] != "room_type"]
    text, msgs = tiled_errors(mutate)
    line = line_of(text, '"properties"')
    assert msgs == [f"maps/start.json:{line}: properties.room_type: expected one of Non_Scrolling, Horizontal_Scrolling, Vertical_Scrolling, found missing"]


def test_tiled_no_properties_at_all_reports_the_three_required_ones():
    def mutate(m):
        del m["properties"]
    _, msgs = tiled_errors(mutate)
    assert [x.split(": ")[1] for x in msgs] == ["properties.room_type", "properties.entry_x", "properties.entry_y"]


def test_tiled_entry_position_wrong_type():
    text, msgs = tiled_errors(lambda m: set_prop(m, "entry_x", "left"))
    assert msgs == [f'maps/start.json:{line_of(text, chr(34) + "left" + chr(34))}: properties.entry_x: expected an integer, found "left"']


def test_tiled_minimap_needs_both_coordinates():
    def mutate(m):
        m["properties"] = [p for p in m["properties"] if p["name"] != "minimap_y"]
    text, msgs = tiled_errors(mutate)
    assert len(msgs) == 1 and "properties.minimap_y: expected an integer (a Minimap position needs both" in msgs[0]


def test_tiled_dimensions_must_be_positive():
    text, msgs = tiled_errors(lambda m: m.update(width=0))
    assert msgs[0] == f"maps/start.json:{line_of(text, chr(34) + 'width' + chr(34))}: width: expected an integer of 1 or more, found 0"


def test_tiled_tile_size_must_be_one_metatile():
    text, msgs = tiled_errors(lambda m: m.update(tilewidth=8))
    assert msgs == [f"maps/start.json:{line_of(text, 'tilewidth')}: tilewidth: expected 16 (one Metatile is 16 by 16 pixels), found 8"]


def test_tiled_infinite_map_is_refused():
    text, msgs = tiled_errors(lambda m: m.update(infinite=True))
    assert msgs == [f"maps/start.json:{line_of(text, 'infinite')}: infinite: expected false (a Room has a fixed size), found true"]


def test_tiled_isometric_map_is_refused():
    text, msgs = tiled_errors(lambda m: m.update(orientation="isometric"))
    assert msgs == [f'maps/start.json:{line_of(text, "orientation")}: orientation: expected orthogonal, found "isometric"']


def test_tiled_encoded_layer_data_is_refused_with_advice():
    def mutate(m):
        m["layers"][0]["data"] = "AQAAAA=="
        m["layers"][0]["encoding"] = "base64"
    text, msgs = tiled_errors(mutate)
    assert msgs == [f'maps/start.json:{line_of(text, chr(34) + "data" + chr(34))}: layers[0].data: expected a list of cell values (in Tiled set "Tile Layer Format" to CSV), found a string (base64 or compressed data)']


def test_tiled_wrong_cell_count():
    text, msgs = tiled_errors(lambda m: m["layers"][0].update(data=[1, 1, 1]))
    assert msgs == [f"maps/start.json:{line_of(text, chr(34) + 'data' + chr(34))}: layers[0].data: expected 12 cells (4 by 3), found 3 cells"]


def test_tiled_empty_cell_is_refused_with_its_line():
    def mutate(m):
        m["layers"][0]["data"][5] = 0
    text, msgs = tiled_errors(mutate)
    first = line_of(text, '"data"')
    assert msgs == [f"maps/start.json:{first + 6}: layers[0].data[5]: expected a Metatile (1 or more); every cell of the layer must be filled, found 0"]


def test_tiled_flipped_cell_is_refused():
    def mutate(m):
        m["layers"][0]["data"][0] = 0x80000001
    _, msgs = tiled_errors(mutate)
    assert "layers[0].data[0]: expected a Metatile without a flip or rotate flag, found 2147483649" in msgs[0]


def test_tiled_non_integer_cell():
    def mutate(m):
        m["layers"][0]["data"][2] = "x"
    _, msgs = tiled_errors(mutate)
    assert msgs[0].endswith('layers[0].data[2]: expected an integer, found "x"')


def test_tiled_many_bad_cells_are_capped():
    _, msgs = tiled_errors(lambda m: m["layers"][0].update(data=[0] * 12))
    assert len(msgs) == 11 and msgs[-1].endswith("expected every cell a Metatile, found 2 more bad cells not listed")


def test_tiled_layer_size_must_match_the_map():
    text, msgs = tiled_errors(lambda m: m["layers"][0].update(width=5))
    assert msgs == [f"maps/start.json:{line_of(text, chr(34) + 'width' + chr(34), 2)}: layers[0].width: expected 4 (the map width), found 5"]


def test_tiled_no_metatile_layer():
    def mutate(m):
        m["layers"][0]["name"] = "ground"
    text, msgs = tiled_errors(mutate)
    assert msgs == [f'maps/start.json:{line_of(text, chr(34) + "layers" + chr(34))}: layers: expected exactly one tile layer named "metatiles", found 0 such layers']


def test_tiled_two_metatile_layers():
    def mutate(m):
        m["layers"].append(copy.deepcopy(m["layers"][0]))
    _, msgs = tiled_errors(mutate)
    assert msgs[0].endswith('found 2 such layers')


def test_tiled_unknown_object_class():
    def mutate(m):
        m["layers"][1]["objects"][0]["class"] = "Monster"
    text, msgs = tiled_errors(mutate)
    assert msgs[0].startswith(f"maps/start.json:{line_of(text, 'Monster')}: layers[1].objects[0].class: expected one of Enemy, Boss, Miniboss, Item, ")
    assert msgs[0].endswith('Doorway, Door, found "Monster"')


def test_tiled_object_without_class():
    def mutate(m):
        del m["layers"][1]["objects"][1]["class"]
    _, msgs = tiled_errors(mutate)
    assert msgs[0].endswith("layers[1].objects[1].class: expected one of Enemy, Boss, Miniboss, Item, Save_Point, Checkpoint, Ability_Gate, Hazard_Marker, Grapple_Point, Reward_Marker, Doorway, Door, found missing")


def test_tiled_object_position_must_be_whole_pixels():
    def mutate(m):
        m["layers"][1]["objects"][0]["x"] = 32.5
    text, msgs = tiled_errors(mutate)
    assert msgs == [f"maps/start.json:{line_of(text, '32.5')}: layers[1].objects[0].x: expected an integer, found 32.5"]


def test_tiled_doorway_without_identifier():
    def mutate(m):
        m["layers"][1]["objects"][2]["name"] = ""
    text, msgs = tiled_errors(mutate)
    assert msgs[0].endswith('layers[1].objects[2].name: expected a non-empty string, found ""')


def test_tiled_doorway_without_direction():
    def mutate(m):
        m["layers"][1]["objects"][2]["properties"].pop(0)
    text, msgs = tiled_errors(mutate)
    assert len(msgs) == 1 and msgs[0].endswith("layers[1].objects[2].properties.direction: expected a non-empty string, found missing")


def test_tiled_doorway_entry_position_missing():
    def mutate(m):
        m["layers"][1]["objects"][2]["properties"] = [m["layers"][1]["objects"][2]["properties"][0]]
    _, msgs = tiled_errors(mutate)
    assert [x.split(": ")[1] for x in msgs] == ["layers[1].objects[2].properties.entry_x", "layers[1].objects[2].properties.entry_y"]


def test_tiled_doorway_needs_a_size():
    def mutate(m):
        del m["layers"][1]["objects"][2]["width"]
        m["layers"][1]["objects"][2]["height"] = 0
    _, msgs = tiled_errors(mutate)
    assert msgs[0].endswith("layers[1].objects[2].width: expected an integer of 1 or more, found missing")
    assert msgs[1].endswith("layers[1].objects[2].height: expected an integer of 1 or more, found 0")


def test_tiled_two_doorways_with_one_identifier():
    def mutate(m):
        m["layers"][1]["objects"].append(copy.deepcopy(m["layers"][1]["objects"][2]))
    text, msgs = tiled_errors(mutate)
    first = line_of(text, '"west"', 1)
    second = line_of(text, '"west"', 2)
    assert msgs == [f"maps/start.json:{second}: layers[1].objects[3].name: expected a Doorway identifier that appears once in the map, found \"west\" again (first at line {first})"]


def test_tiled_property_listed_twice():
    def mutate(m):
        m["properties"].append({"name": "entry_x", "type": "int", "value": 1})
    _, msgs = tiled_errors(mutate)
    assert msgs[0].endswith("properties[5].name: expected a property name that appears once, found \"entry_x\"")


def test_tiled_top_level_must_be_a_mapping(tmp_path):
    (tmp_path / "maps").mkdir()
    f = tmp_path / "maps" / "a.json"
    f.write_text("[1, 2]")
    errors = ErrorList()
    assert load_tiled_map(f, tmp_path, errors) is None
    assert messages(errors) == ["maps/a.json:1: (top level): expected a mapping, found a list"]


def test_tiled_several_problems_in_one_map_are_all_reported():
    def mutate(m):
        set_prop(m, "room_type", "Wide")
        m["layers"][0]["data"][0] = 0
        m["layers"][1]["objects"][0]["class"] = "Monster"
    _, msgs = tiled_errors(mutate)
    assert len(msgs) == 3


# ---------------------------------------------------------------- the load stage and the build

def make_game(tmp_path):
    """A bare Game_Project: the five directories and nothing in them (games/template is a complete game since task 7.9, part B)."""
    game = tmp_path / "game"
    for d in ("config", "maps", "graphics", "audio", "hooks"):
        (game / d).mkdir(parents=True)
    return game


def write(game, rel, text):
    path = game / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


# A game.yaml and a sprites.yaml that pass their Schemas (task 6.3), for tests that need a good config file.
GOOD_GAME = "id: demo\nconfig_version: 1\ntitle: Demo\nplayer_sprite: hero\n"
GOOD_SPRITES = ("sprites:\n  - name: hero\n    sheet: graphics/hero.png\n    frame_width: 1\n    frame_height: 2\n    frames: 1\n    origin_x: 0\n"
                "    origin_y: 0\n    palette: 0\n    placement: shared\n    hitbox: {width: 8, height: 16, offset_x: 0, offset_y: 0}\n"
                "    animations:\n      - name: idle\n        steps:\n          - {frame: 0, duration: 1}\n")


def no_rom(root):
    return not list(root.rglob("*.nes"))


def test_load_stage_reads_good_files_into_the_context(tmp_path):
    game = make_game(tmp_path)
    write(game, "config/game.yaml", GOOD_GAME)
    write(game, "config/sprites.yaml", GOOD_SPRITES)
    write(game, "maps/start.json", dump(valid_map()))
    ctx = BuildContext(project=game.resolve(), out_dir=tmp_path / "out")
    stage_load(ctx)
    assert list(ctx.config) == ["game.yaml", "sprites.yaml"] and ctx.config["game.yaml"]["title"] == "Demo"
    assert list(ctx.rooms) == ["start"] and ctx.rooms["start"].room_type == "Horizontal_Scrolling"


def test_good_project_builds_and_names_no_errors(tmp_path, capsys):
    game = make_game(tmp_path)
    write(game, "config/game.yaml", GOOD_GAME)
    write(game, "config/sprites.yaml", GOOD_SPRITES)
    write(game, "maps/start.json", dump(valid_map()))
    assert build_project(game, tmp_path / "b", STAGES[:2]) == 0         # the load stage; this map is too small for the pipeline stage
    assert capsys.readouterr().err == ""


def test_five_errors_in_five_files_are_all_reported(tmp_path, capsys):
    game = make_game(tmp_path)
    write(game, "config/game.yaml", "title: [Demo\n")                                     # YAML syntax
    write(game, "config/physics.yaml", "gravity: 1\ngravity: 2\n")                         # YAML duplicate key
    write(game, "maps/a.json", '{"width": 4,\n "height": }\n')                              # JSON syntax
    bad = valid_map()
    set_prop(bad, "room_type", "Wide")
    write(game, "maps/b.json", dump(bad))                                                  # Tiled schema
    bad2 = valid_map()
    bad2["layers"][0]["data"][0] = 0
    write(game, "maps/c.json", dump(bad2))                                                 # Tiled schema
    write(game, "maps/ok.json", dump(valid_map()))                                         # this file is fine
    build = tmp_path / "b"
    assert main(["build", str(game), "--build-root", str(build)]) == 1
    err = capsys.readouterr().err
    assert err.startswith("build failed at stage 'load': 5 Config_Errors\n")
    lines = err.splitlines()[1:]
    assert [ln.split(":")[0] for ln in lines] == ["config/game.yaml", "config/physics.yaml", "maps/a.json", "maps/b.json", "maps/c.json"]
    assert no_rom(tmp_path) and not (build / "game" / "stages.txt").exists()


def test_load_stage_raises_every_error_in_one_exception(tmp_path):
    game = make_game(tmp_path)
    write(game, "config/a.yaml", "x: [\n")
    write(game, "config/b.yaml", "- 1\n")
    ctx = BuildContext(project=game.resolve(), out_dir=tmp_path / "out")
    with pytest.raises(ConfigErrors) as info:
        stage_load(ctx)
    assert [e.file for e in info.value.errors] == ["config/a.yaml", "config/b.yaml"]
    assert isinstance(info.value, BuildError) and ctx.config == {} and ctx.rooms == {}


@pytest.mark.parametrize("rel, text", [
    ("config/game.yaml", "a: [1\n"),
    ("config/game.yaml", "a: 1\na: 2\n"),
    ("config/game.yaml", "- list\n"),
    ("maps/a.json", "{"),
    ("maps/a.json", '{"a": 1, "a": 2}'),
    ("maps/a.json", "[]"),
    ("maps/a.json", "{}"),
])
def test_no_nes_file_exists_after_any_error(tmp_path, rel, text):
    game = make_game(tmp_path)
    write(game, rel, text)
    build = tmp_path / "b"
    assert build_project(game, build) == 1
    assert no_rom(tmp_path) and not (build / "game" / "stages.txt").exists()


def test_error_text_is_the_same_on_every_run_and_has_no_host_path(tmp_path, capsys):
    game = make_game(tmp_path)
    write(game, "config/game.yaml", "a: [\n")
    write(game, "maps/a.json", "{")
    outputs = []
    for i in range(2):
        build_project(game, tmp_path / f"b{i}")
        outputs.append(capsys.readouterr().err)
    assert outputs[0] == outputs[1]
    assert str(tmp_path) not in outputs[0]


def test_files_are_read_in_sorted_order(tmp_path):
    game = make_game(tmp_path)
    for name in ("c", "a", "b"):
        write(game, f"config/{name}.yaml", "x: [\n")
    ctx = BuildContext(project=game.resolve(), out_dir=tmp_path / "o")
    with pytest.raises(ConfigErrors) as info:
        stage_load(ctx)
    assert [e.file for e in info.value.errors] == ["config/a.yaml", "config/b.yaml", "config/c.yaml"]


def test_a_bare_project_with_one_map_loads_with_no_config_files(tmp_path):
    game = make_game(tmp_path)
    write(game, "maps/start.json", dump(valid_map()))
    ctx = BuildContext(project=game, out_dir=tmp_path / "out")
    stage_load(ctx)
    assert ctx.config == {} and ctx.models == {} and list(ctx.rooms) == ["start"]
