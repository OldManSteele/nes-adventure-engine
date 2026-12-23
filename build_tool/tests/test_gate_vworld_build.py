"""Task 15 part B1: the fixture games/gate_vworld (an Ability_Gate in a Vertical_Scrolling Room, `nesbuild build games/gate_vworld --game`). Checks: the ROM builds twice byte-identical (no pin: like
every --game ROM it moves with each Engine change), the gate code of stream.s is linked (the body of gate_patch in code bank 7, _gate_redraw in bank 8), the Room `climb` is Vertical_Scrolling and holds the one gate,
and build_tool/scripts/make_gate_vworld.py writes the files of games/gate_vworld byte for byte. No emulator (test_harness/tests/test_gate_vworld.py runs the ROM). Long tests: none."""
from __future__ import annotations
import io
import json
import subprocess
import sys
import pytest
from nesbuild.build import build_project
from nesbuild.tools import REPO_ROOT
from test_hud_build import sha
PROJECT = REPO_ROOT / "games" / "gate_vworld"
MAKE = REPO_ROOT / "build_tool" / "scripts" / "make_gate_vworld.py"
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("gate_vworld_build")
    for name in ("a", "b"):
        assert build_project(PROJECT, root / name, game=True, out=io.StringIO(), err=io.StringIO()) == 0
    return root / "a" / "gate_vworld-game", root / "b" / "gate_vworld-game"
def test_the_rom_is_the_same_in_two_builds(built):
    a, b = built
    assert sha(a / "gate_vworld-game.nes") == sha(b / "gate_vworld-game.nes")
def test_the_gate_picture_code_is_linked_with_the_patch_in_code_bank_7(built):
    labels = {line.split()[2] for line in (built[0] / "gate_vworld-game.lbl").read_text().splitlines()}
    assert "._gate_redraw" in labels
    mp = (built[0] / "gate_vworld-game.map").read_text()
    stream = mp.split("stream.o:", 1)[1].split(".o:", 1)[0]
    assert "BANK7" in stream and "BANK8" in stream, stream                  # gate_patch's body (task 15 part B1) and _gate_redraw (task 14.2 part B2)
def test_the_climb_room_is_vertical_and_holds_the_one_gate():
    doc = json.loads((PROJECT / "maps" / "climb.json").read_text())
    assert {p["name"]: p["value"] for p in doc["properties"]}["room_type"] == "Vertical_Scrolling" and (doc["width"], doc["height"]) == (16, 40)
    gates = [o for layer in doc["layers"] if layer["type"] == "objectgroup" for o in layer["objects"] if o["class"] == "Ability_Gate"]
    assert [(g["x"], g["y"], g["width"], g["height"]) for g in gates] == [(192, 416, 32, 32)]
    data = doc["layers"][0]["data"]
    assert [data[r * 16 + c] for r in (26, 27) for c in (12, 13)] == [3, 3, 3, 3]          # brick under the gate (the Tiled value of Metatile 2)
def test_make_gate_vworld_writes_the_files_of_the_game_project(tmp_path):
    subprocess.run([sys.executable, str(MAKE), "--out", str(tmp_path / "g")], check=True, capture_output=True)
    names = sorted(p.relative_to(PROJECT) for p in PROJECT.rglob("*") if p.is_file())
    assert names == sorted(p.relative_to(tmp_path / "g") for p in (tmp_path / "g").rglob("*") if p.is_file())
    for n in names:
        assert (PROJECT / n).read_bytes() == (tmp_path / "g" / n).read_bytes(), n
