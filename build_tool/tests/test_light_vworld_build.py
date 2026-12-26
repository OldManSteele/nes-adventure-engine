"""Task 28.5 part 2B-1: the Build_Tool side of the Lights in a Vertical_Scrolling Room (R58.5, R58.7). The fixture games/light_vworld (generator build_tool/scripts/make_light_vworld.py: the generator writes
its files byte for byte, two builds give the same ROM, every Room is unlit and in light_generated.h, the Vertical_Scrolling Room `climb` holds dim twins only); the row path and light_exit are code of
light_a.s under LIGHTS, so a game without Lights keeps its bytes (no light symbol in the ROM; the call of rules.c is under LIGHTS). Part 2B-1 adds no Config_Error (a Vertical_Scrolling Room may be unlit,
as task 28.4 allowed). No emulator (test_harness/tests/test_light_vworld.py runs the ROM). Long tests: none."""
from __future__ import annotations
import io
import json
import re
import shutil
import subprocess
import sys
from nesbuild.build import build_project
from nesbuild.tools import REPO_ROOT
PROJECT = REPO_ROOT / "games" / "light_vworld"
MAKE = REPO_ROOT / "build_tool" / "scripts" / "make_light_vworld.py"
def run(project, root, **kw):
    err = io.StringIO()
    code = build_project(project, root, out=io.StringIO(), err=err, **kw)
    return code, [ln for ln in err.getvalue().splitlines() if "theme.txt" not in ln]
def test_the_generator_writes_the_fixture_byte_for_byte(tmp_path):
    subprocess.run([sys.executable, str(MAKE), "--out", str(tmp_path / "g")], check=True, capture_output=True)
    names = sorted(p.relative_to(PROJECT) for p in PROJECT.rglob("*") if p.is_file())
    assert names == sorted(p.relative_to(tmp_path / "g") for p in (tmp_path / "g").rglob("*") if p.is_file())
    for n in names:
        assert (PROJECT / n).read_bytes() == (tmp_path / "g" / n).read_bytes(), n
def test_the_fixture_has_three_unlit_rooms_one_of_each_room_type():
    types = {}
    for name in ("start", "hub", "climb"):
        doc = json.loads((PROJECT / "maps" / f"{name}.json").read_text())
        props = {p["name"]: p["value"] for p in doc["properties"]}
        assert props["environment"] == "cellar", name
        types[name] = (props["room_type"], doc["width"], doc["height"])
    assert types == {"start": ("Horizontal_Scrolling", 48, 13), "hub": ("Non_Scrolling", 16, 13), "climb": ("Vertical_Scrolling", 16, 40)}
def test_the_fixture_builds_twice_to_the_same_bytes_and_marks_every_room_unlit(tmp_path):
    roms = []
    for name in ("a", "b"):
        code, lines = run(PROJECT, tmp_path / name, game=True)
        assert code == 0, lines
        out = tmp_path / name / "light_vworld-game"
        roms.append((out / "light_vworld-game.nes").read_bytes())
    assert roms[0] == roms[1]
    header = (out / "generated" / "light_generated.h").read_text()
    rooms = re.search(r"lt_rooms\[\w*\]\s*=\s*\{([^}]*)\}", header)
    assert rooms and [int(v) for v in rooms.group(1).replace(" ", "").split(",") if v] == [1, 1, 1], header[:800]
    labels = (out / "light_vworld-game.lbl").read_text()
    assert "._light_exit" in labels and ".lt_v0" in labels
def test_a_game_without_lights_has_no_light_exit(tmp_path):
    """games/gate_vworld (a Vertical_Scrolling Room, no Lights): no light symbol, so the rules.c call and the row path are not in its ROM."""
    code, lines = run(REPO_ROOT / "games" / "gate_vworld", tmp_path / "out", game=True)
    assert code == 0, lines
    labels = (tmp_path / "out" / "gate_vworld-game" / "gate_vworld-game.lbl").read_text()
    assert "light_" not in labels and "lt_" not in labels
