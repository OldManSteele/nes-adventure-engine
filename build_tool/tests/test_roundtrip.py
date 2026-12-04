"""Round-trip properties P1 and P2 (task 6.4; R3.7, R3.8; design 8 P1 and P2, 9.1).

P1: YAML parse, write, parse gives an equal structure (Game_Config files and the Archetypes_File with its boss section).
P2: Tiled read, write, read gives an equal Room_Header and Metatile_Map.
Each Hypothesis test runs 200 examples. The exact text of each Config_Error of R4.2 to R4.5 is tested in test_loaders.py and
test_schemas.py (R4.6 and R4.7 are checked by the validation stages of task 7.2, see the task guide 6.4)."""
import json

from hypothesis import given, settings, strategies as st

from nesbuild.diagnostics import ErrorList
from nesbuild.jsonload import load_json_text
from nesbuild.tiledload import ROOM_TYPES, TiledRoom, read_tiled_map, write_tiled_map
from nesbuild.tools import REPO_ROOT
from nesbuild.yamlload import dump_yaml, load_yaml_text

from pathlib import Path

EXAMPLES = settings(max_examples=200, deadline=None)
FIXTURE = Path(__file__).parent / "fixtures" / "schema" / "valid_game"


# ---------------------------------------------------------------- P1: YAML

def same(a, b):
    """Equal values of equal types. Plain == would accept 1 for True and 1 for 1.0."""
    if isinstance(a, dict):
        return isinstance(b, dict) and list(a) == list(b) and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return isinstance(b, list) and len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return type(a) is type(b) and a == b


def parse(text):
    errors = ErrorList()
    data = load_yaml_text(text, "config/x.yaml", errors)
    assert data is not None and not errors.items, [e.format() for e in errors.items]
    return data


def check_yaml_round_trip(data):
    text = dump_yaml(data)
    first = parse(text)
    assert same(first, data), text
    assert dump_yaml(first) == text          # the writer is deterministic: same structure, same text


TEXT = st.text(alphabet=st.characters(blacklist_categories=("Cs",)), max_size=16)    # any character except lone surrogates
KEY = TEXT
IDENT = st.from_regex(r"[a-z][a-z0-9_]{0,10}", fullmatch=True)
NUMBER = st.one_of(st.integers(-(2 ** 40), 2 ** 40), st.integers(-256_000, 256_000).map(lambda n: n / 256))   # multiples of 1/256
SCALAR = st.one_of(st.none(), st.booleans(), NUMBER, TEXT)
TREE = st.recursive(SCALAR, lambda c: st.lists(c, max_size=4) | st.dictionaries(KEY, c, max_size=4), max_leaves=25)


@EXAMPLES
@given(st.dictionaries(KEY, TREE, max_size=5))
def test_p1_any_mapping_survives_write_and_read(data):
    check_yaml_round_trip(data)


PARAM = st.fixed_dictionaries({"name": IDENT, "type": st.sampled_from(["int", "bool", "fixed"]), "default": st.integers(0, 255),
                               "min": st.integers(0, 10), "max": st.integers(100, 255)})
ARCHETYPE = st.fixed_dictionaries({"name": IDENT, "state_size": st.integers(0, 32), "init": IDENT, "update": IDENT,
                                   "on_hit": IDENT, "params": st.lists(PARAM, max_size=3)})
ARCHETYPES_FILE = st.fixed_dictionaries({"enemy": st.lists(ARCHETYPE, max_size=3), "boss": st.lists(ARCHETYPE, max_size=3)})
GAME_CONFIG = st.fixed_dictionaries({
    "id": IDENT, "config_version": st.just(1), "title": TEXT, "player_sprite": IDENT,
    "physics": st.fixed_dictionaries({"gravity": NUMBER, "jump_speed": NUMBER, "walk_speed": NUMBER}),
    "areas": st.lists(st.fixed_dictionaries({"name": TEXT, "backdrop": st.integers(0, 63),
                                             "background_palettes": st.lists(st.lists(st.integers(0, 63), min_size=3, max_size=3), max_size=3)}),
                      max_size=3),
})


@EXAMPLES
@given(GAME_CONFIG)
def test_p1_game_config_shaped_file_survives_write_and_read(data):
    check_yaml_round_trip(data)


@EXAMPLES
@given(ARCHETYPES_FILE)
def test_p1_archetypes_file_with_boss_section_survives_write_and_read(data):
    check_yaml_round_trip(data)


def test_p1_every_fixture_config_file_survives_write_and_read():
    files = sorted((FIXTURE / "config").glob("*.yaml"))
    assert files
    for f in files:
        errors = ErrorList()
        data = load_yaml_text(f.read_text(encoding="utf-8"), f.name, errors)
        assert data is not None and not errors.items, f
        check_yaml_round_trip(data)


def test_p1_strings_that_look_like_other_types_stay_strings():
    data = {"on": "yes", "n": "1.5", "z": "null", "t": "true", "d": "2024-01-01", "e": "", "m": "<<", "u": "caf\u00e9 \U0001F600", "c": "a: b #c"}
    check_yaml_round_trip(data)


def test_p1_writer_output_for_a_small_file_is_fixed():
    assert dump_yaml({"a": 1, "b": [1, {"c": "x"}], "d": {}}) == "a: 1\nb:\n- 1\n- c: x\nd: {}\n"


# ---------------------------------------------------------------- P2: Tiled

@st.composite
def rooms(draw):
    width = draw(st.integers(1, 24))
    height = draw(st.integers(1, 24))
    first_gid = draw(st.integers(1, 8))
    cells = draw(st.lists(st.integers(0, 255), min_size=width * height, max_size=width * height))
    minimap = draw(st.one_of(st.none(), st.tuples(st.integers(0, 255), st.integers(0, 255))))
    return TiledRoom("maps/r.json", "r", draw(st.sampled_from(ROOM_TYPES)), width, height, first_gid, tuple(cells),
                     draw(st.integers(0, 4095)), draw(st.integers(0, 4095)), minimap)


def read_room(text):
    errors = ErrorList()
    data = load_json_text(text, "maps/r.json", errors)
    assert data is not None and not errors.items, [e.format() for e in errors.items]
    room = read_tiled_map(data, "maps/r.json", "r", errors)
    assert room is not None and not errors.items, [e.format() for e in errors.items]
    return room


@EXAMPLES
@given(rooms())
def test_p2_room_header_and_metatile_map_survive_write_and_read(room):
    text = write_tiled_map(room)
    again = read_room(text)
    assert again == room
    assert write_tiled_map(again) == text      # deterministic text


def test_p2_every_fixture_map_survives_write_and_read():
    files = sorted((FIXTURE / "maps").glob("*.json"))
    assert files
    for f in files:
        first = read_room(f.read_text(encoding="utf-8"))
        text = write_tiled_map(first)
        second = read_room(text)
        # Doorways and placements are not part of the Room_Header and the Metatile_Map, so they are not compared.
        for field in ("room_type", "width", "height", "first_gid", "metatiles", "entry_x", "entry_y", "minimap"):
            assert getattr(second, field) == getattr(first, field), (f.name, field)


def test_p2_written_map_is_valid_json_with_a_filled_layer():
    room = TiledRoom("maps/r.json", "r", "Non_Scrolling", 2, 2, 3, (0, 1, 2, 3), 8, 16, None)
    doc = json.loads(write_tiled_map(room))
    assert doc["layers"][0]["data"] == [3, 4, 5, 6] and doc["tilesets"][0]["firstgid"] == 3
    assert [p["name"] for p in doc["properties"]] == ["room_type", "entry_x", "entry_y"]
