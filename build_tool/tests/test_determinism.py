"""Task 7.7, P5 (R2.4, R5.3): two builds of unchanged inputs give byte-identical tables and (task 7.9) a byte-identical ROM. The compared
outputs are what the stages write: the ROM and its symbol file, the Metatile_Table, the Room blobs, the Area palette table, the Area CHR, the room
directory, the map file with its flag lines, the symbol file, the three generated C files and the Physics_Report (`pipeline_probe.py`).

What the generated fixture projects change between the two builds, without changing what the project says:
  * the order in which the files are created and their modification times (build time);
  * the key order of every YAML mapping and of every JSON object, and the JSON indentation;
  * the order of the Doorway and Door objects of a Tiled map (they are sorted by name; the order of the placements is the order of
    the Flag_Index values, R6.14, so it is part of the input and is not shuffled);
  * the directory the project is in and the working directory of the build;
  * in separate processes: TZ, PYTHONHASHSEED, LC_ALL and SOURCE_DATE_EPOCH.
Fast; no emulator."""
from __future__ import annotations

import json
import os
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml
from hypothesis import given, settings, strategies as st
from PIL import Image

from pipeline_probe import pipeline_outputs

TESTS = Path(__file__).parent
VALID = TESTS / "fixtures" / "schema" / "valid_game"
PROBE = TESTS / "pipeline_probe.py"
EXAMPLES = settings(max_examples=200, deadline=None)
OVERLAY = ("maps/start.json", "maps/hall.json", "config/connections.yaml", "config/areas.yaml", "graphics/town.png")


# ------------------------------------------------------------------------------------------------ the logical project

def tiled_json(room_type, width, cells, unordered, placements, entry=(16, 160), minimap=None):
    """A Tiled map as a dict. `unordered` are the Doorway and Door objects, `placements` the objects whose order is meaningful."""
    props = [{"name": "room_type", "type": "string", "value": room_type},
             {"name": "entry_x", "type": "int", "value": entry[0]}, {"name": "entry_y", "type": "int", "value": entry[1]}]
    if minimap:
        props += [{"name": "minimap_x", "type": "int", "value": minimap[0]}, {"name": "minimap_y", "type": "int", "value": minimap[1]}]
    return {"type": "map", "orientation": "orthogonal", "infinite": False, "width": width, "height": 13, "tilewidth": 16, "tileheight": 16,
            "properties": props, "tilesets": [{"firstgid": 1, "source": "metatiles.tsx"}],
            "layers": [{"type": "tilelayer", "name": "metatiles", "width": width, "height": 13, "data": cells},
                       {"type": "objectgroup", "name": "doors", "objects": unordered},
                       {"type": "objectgroup", "name": "placements", "objects": placements}]}


def tiled_object(kind, name, x, y, w, h, entry=None, direction=None, ident=1):
    props = []
    if entry:
        props += [{"name": "entry_x", "type": "int", "value": entry[0]}, {"name": "entry_y", "type": "int", "value": entry[1]}]
    if direction:
        props.append({"name": "direction", "type": "string", "value": direction})
    o = {"id": ident, "class": kind, "name": name, "x": x, "y": y, "width": w, "height": h}
    if props:
        o["properties"] = props
    return o


@st.composite
def logical_project(draw):
    """Two Rooms (a Horizontal_Scrolling `start`, a Non_Scrolling `hall`) joined by a Doorway pair and a Door pair, with random
    Metatiles, Items, Enemies, an optional Boss, random Area graphics and a random Area palette."""
    width = draw(st.integers(32, 40))
    sky = st.integers(1, 4)           # Metatile index + 1; the Doors and Doorways stand in rows 10 and 11, which stay sky
    start_cells = draw(st.lists(sky, min_size=width * 6, max_size=width * 6))
    hall_cells = draw(st.lists(sky, min_size=16 * 6, max_size=16 * 6))
    return {"width": width, "start_cells": start_cells, "hall_cells": hall_cells,
            "start_items": draw(st.lists(st.sampled_from(["heart", "gem"]), max_size=3)), "enemies": draw(st.integers(0, 2)),
            "hall_items": draw(st.lists(st.sampled_from(["heart", "gem"]), max_size=2)), "boss": draw(st.booleans()),
            "minimap": draw(st.none() | st.tuples(st.integers(0, 20), st.integers(0, 20))),
            "tiles": draw(st.binary(min_size=64, max_size=64 * 6).map(lambda b: b[:len(b) // 64 * 64])),
            "backdrop": draw(st.integers(0, 63)), "color": draw(st.integers(0, 63))}


def floor(cells, width):
    """Rows 0 to 2 sky, rows 3 to 8 as drawn, rows 9 to 11 sky, row 12 brick."""
    return [1] * (width * 3) + cells + [1] * (width * 3) + [2] * width


def project_files(spec) -> dict[str, object]:
    """relative path -> a dict (YAML or JSON document to be written in some key order) or bytes (written as they are)."""
    w = spec["width"]
    doors_start = [tiled_object("Doorway", "east", 16 * w - 16, 160, 16, 32, (16, 160), "right", 1), tiled_object("Door", "in", 96, 160, 16, 32, (128, 160), None, 2)]
    doors_hall = [tiled_object("Doorway", "west", 0, 160, 16, 32, (16 * w - 48, 160), "left", 1), tiled_object("Door", "out", 96, 160, 16, 32, (128, 160), None, 2)]
    start_place = [tiled_object("Item", n, 32 + 32 * i, 16, 16, 16, ident=10 + i) for i, n in enumerate(spec["start_items"])]
    start_place += [tiled_object("Enemy", "bat", 200 + 32 * i, 16, 16, 16, ident=20 + i) for i in range(spec["enemies"])]
    hall_place = [tiled_object("Item", n, 32 + 32 * i, 16, 16, 16, ident=30 + i) for i, n in enumerate(spec["hall_items"])]
    if spec["boss"]:
        hall_place.append(tiled_object("Boss", "stone_giant", 160, 16, 16, 16, ident=40))
    areas = yaml.safe_load((VALID / "config" / "areas.yaml").read_text())
    areas["areas"][0]["backdrop"] = spec["backdrop"]
    areas["areas"][0]["background_palettes"][0][0] = spec["color"]
    count = len(spec["tiles"]) // 64            # the picture is one Tile high and `count` Tiles wide; each Tile is 64 pixel values
    pixels = [0] * (64 * count)
    for t in range(count):
        for r in range(8):
            for c in range(8):
                pixels[r * 8 * count + t * 8 + c] = spec["tiles"][t * 64 + r * 8 + c] & 3
    img = Image.new("P", (8 * count, 8))
    img.putdata(pixels)
    img.putpalette([0, 0, 0, 85, 85, 85, 170, 170, 170, 255, 255, 255])
    png_path = Path(tempfile.mkstemp(suffix=".png")[1])
    try:
        img.save(png_path)
        png = png_path.read_bytes()
    finally:
        png_path.unlink()
    return {"maps/start.json": tiled_json("Horizontal_Scrolling", w, floor(spec["start_cells"], w), doors_start, start_place, minimap=spec["minimap"]),
            "maps/hall.json": tiled_json("Non_Scrolling", 16, floor(spec["hall_cells"], 16), doors_hall, hall_place),
            "config/connections.yaml": {"connections": [{"room": "start", "doorway": "east", "to_room": "hall", "to_doorway": "west"},
                                                        {"room": "hall", "doorway": "west", "to_room": "start", "to_doorway": "east"}],
                                        "doors": [{"room": "start", "door": "in", "to_room": "hall", "to_door": "out"},
                                                  {"room": "hall", "door": "out", "to_room": "start", "to_door": "in"}]},
            "config/areas.yaml": areas, "graphics/town.png": png}


# ------------------------------------------------------------------------------------------------ writing a project in one of many ways

def shuffled(value, rng: random.Random, shuffle_lists: tuple[str, ...] = ()):
    """The same document with every mapping in a random key order. Lists keep their order, except lists of Doorway and Door objects."""
    if isinstance(value, dict):
        keys = list(value)
        rng.shuffle(keys)
        return {k: shuffled(value[k], rng, shuffle_lists) for k in keys}
    if isinstance(value, list):
        return [shuffled(v, rng, shuffle_lists) for v in value]
    return value


class NoAliasDumper(yaml.SafeDumper):
    def ignore_aliases(self, data):
        return True


def write_project(root: Path, spec, seed: int, scramble: bool) -> Path:
    """Write the fixture game plus the logical project under `root`. `scramble` changes everything that must not matter."""
    rng = random.Random(seed)
    files: dict[str, bytes] = {}
    for p in sorted(VALID.rglob("*")):
        rel = p.relative_to(VALID).as_posix()
        if p.is_file() and rel not in OVERLAY:
            files[rel] = p.read_bytes()
    for rel, doc in project_files(spec).items():
        if isinstance(doc, bytes):
            files[rel] = doc
        elif rel.endswith(".json"):
            if scramble:
                doc = json.loads(json.dumps(doc))
                for layer in doc["layers"]:
                    if layer["name"] == "doors":
                        rng.shuffle(layer["objects"])
                doc = shuffled(doc, rng)
            files[rel] = json.dumps(doc, indent=rng.choice([None, 0, 1, 4]) if scramble else 1).encode()
        else:
            files[rel] = yaml.dump(doc, Dumper=NoAliasDumper, sort_keys=not scramble, default_flow_style=bool(scramble and rng.random() < 0.5)).encode()
    if scramble:                                       # every other YAML file: same content, other key order and style
        for rel in list(files):
            if rel.endswith(".yaml") and rel not in OVERLAY:
                files[rel] = yaml.dump(shuffled(yaml.safe_load(files[rel]), rng), Dumper=NoAliasDumper, sort_keys=False).encode()
    names = list(files)
    if scramble:
        rng.shuffle(names)
    for d in ("config", "maps", "graphics", "audio", "hooks"):
        (root / d).mkdir(parents=True, exist_ok=True)
    for rel in names:
        (root / rel).write_bytes(files[rel])
        stamp = rng.randrange(10**9, 2 * 10**9) if scramble else 1_700_000_000
        os.utime(root / rel, (stamp, stamp))
    return root


# ------------------------------------------------------------------------------------------------ the property

@EXAMPLES
@given(logical_project(), st.integers(0, 2**32), st.integers(0, 2**32))
def test_p5_two_builds_of_unchanged_inputs_are_byte_identical(spec, seed_a, seed_b):
    with tempfile.TemporaryDirectory() as ta, tempfile.TemporaryDirectory() as tb, tempfile.TemporaryDirectory() as elsewhere:
        a = pipeline_outputs(write_project(Path(ta) / "a", spec, seed_a, scramble=False))
        here = os.getcwd()
        os.chdir(elsewhere)                                  # another working directory for the second build
        try:
            b = pipeline_outputs(write_project(Path(tb) / "a_much_longer_project_directory_name", spec, seed_b, scramble=True))
        finally:
            os.chdir(here)
    assert a.keys() == b.keys()
    for name in a:
        assert a[name] == b[name], name
    assert {"metatile_table.bin", "area_table.bin", "room.start.bin", "room.hall.bin", "game.map", "game.lbl", "room_dir.bin"} <= a.keys()
    assert "area0_chr.bin" in a and len(a["area0_chr.bin"]) == 16 * len(spec["tiles"]) // 64      # the CHR was made, not skipped
    assert sum(n.endswith(".c") or n.endswith(".h") for n in a) == 4                          # the four generated files (task 9.6 added area_names.c to the three of task 7.6)


# ------------------------------------------------------------------------------------------------ other processes and environments

FIXED = {"width": 34, "start_cells": [1 + (i * 7) % 4 for i in range(34 * 6)], "hall_cells": [1 + (i * 5) % 4 for i in range(16 * 6)],
         "start_items": ["heart", "gem"], "enemies": 2, "hall_items": ["gem"], "boss": True, "minimap": (3, 5),
         "tiles": bytes((i * 11) & 3 for i in range(64 * 3)), "backdrop": 15, "color": 1}
ENVIRONMENTS = [
    {"TZ": "UTC", "PYTHONHASHSEED": "0", "LC_ALL": "C", "SOURCE_DATE_EPOCH": "0"},
    {"TZ": "Pacific/Auckland", "PYTHONHASHSEED": "1", "LC_ALL": "en_US.UTF-8", "SOURCE_DATE_EPOCH": "1700000000"},
    {"TZ": "America/Los_Angeles", "PYTHONHASHSEED": "987654321", "LC_ALL": "C"},
    {"TZ": "Asia/Kolkata", "PYTHONHASHSEED": "random"},
]


def run_probe(project: Path, out: Path, cwd: Path, env_extra: dict[str, str]) -> dict[str, bytes]:
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": str(TESTS.parent), "HOME": os.environ.get("HOME", ""), **env_extra}
    done = subprocess.run([sys.executable, str(PROBE), str(project), str(out)], cwd=cwd, env=env, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr
    return {p.name: p.read_bytes() for p in sorted(out.iterdir())}


def test_p5_other_processes_with_other_time_zone_hash_seed_locale_and_directory_give_the_same_bytes():
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        baseline = pipeline_outputs(write_project(t / "base", FIXED, 0, scramble=False))
        for n, env in enumerate(ENVIRONMENTS):
            project = write_project(t / f"p{n}" / ("deep" * n) / "game", FIXED, 100 + n, scramble=True)
            cwd = t / f"cwd{n}"
            cwd.mkdir()
            got = run_probe(project, t / f"out{n}", cwd, env)
            assert got == baseline, (env, [k for k in baseline if got.get(k) != baseline[k]])


def test_p5_no_output_holds_a_host_path_a_date_or_a_carriage_return():
    with tempfile.TemporaryDirectory() as t:
        project = write_project(Path(t) / "game", FIXED, 7, scramble=True)
        for name, data in pipeline_outputs(project).items():
            if name.endswith((".c", ".h", ".map", ".lbl", ".txt")):
                text = data.decode()
                assert str(t) not in text and str(TESTS.parents[1]) not in text, name
                assert "\r" not in text and not re.search(r"\b20\d\d-\d\d-\d\d\b", text), name


def test_p5_a_changed_input_changes_the_outputs():
    """The comparison is not blind: another Metatile or another palette color gives other bytes."""
    with tempfile.TemporaryDirectory() as t:
        base = pipeline_outputs(write_project(Path(t) / "a", FIXED, 0, scramble=False))
        other = pipeline_outputs(write_project(Path(t) / "b", {**FIXED, "color": 2, "start_cells": [4] * (34 * 6)}, 0, scramble=False))
    assert base["area_table.bin"] != other["area_table.bin"] and base["room.start.bin"] != other["room.start.bin"]
