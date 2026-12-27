"""Task 28.9 part 1: the fixture games/study_world builds (`nesbuild build games/study_world --game`; four one-screen Studies in two Areas, `saves: true`, `mana`, a Desk in each Room, no other
Save_Point). Checks two equal builds, the RAM of the game ROM, the Room count and order, the Fade_Transition between the Areas, and that the Rooms hold no Desk bytes (the Desk is not in the Room
blob: the four Rooms have the same size as Rooms of the same shape without a Desk). No emulator. Long tests: none."""
from __future__ import annotations
import io
import json
import shutil
import pytest
from nesbuild.build import build_project
from nesbuild.tools import REPO_ROOT
from test_hud_build import RAM_LIMIT, segment_sizes, sha
PROJECT = REPO_ROOT / "games" / "study_world"
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("study_world_fixture")
    outs = []
    for name in ("a", "b"):
        out, err = io.StringIO(), io.StringIO()
        assert build_project(PROJECT, root / name, game=True, out=out, err=err) == 0, err.getvalue()
        assert "Save_Point" not in err.getvalue()
        outs.append(out.getvalue())
    return root / "a" / "study_world-game", root / "b" / "study_world-game", outs[0]
def test_the_rom_is_the_same_in_two_builds(built):
    a, b, _ = built
    assert sha(a / "study_world-game.nes") == sha(b / "study_world-game.nes")
def test_the_ram_fits(built):
    s = segment_sizes(built[0] / "study_world-game.map")
    assert s["DATA"] + s["BSS"] + s["TESTBSS"] <= RAM_LIMIT
def test_the_rooms_and_the_area_crossing(built):
    report = built[2]
    for room in ("study_a", "study_b", "study_c", "study_d"):
        assert f"  {room}:" in report
    assert "study_b.east to study_c (Room study_b is in Area Meadow and Room study_c is in Area Cave" in report
def test_the_desk_is_not_in_the_room_blob(built, tmp_path):
    """A copy without the Desks and without `studies` has Room blobs of the same size (no Room header or section change)."""
    proj = tmp_path / "study_world"
    shutil.copytree(PROJECT, proj)
    for room in ("study_a", "study_b", "study_c", "study_d"):
        p = proj / "maps" / f"{room}.json"
        doc = json.loads(p.read_text())
        for layer in doc["layers"]:
            if layer["type"] == "objectgroup":
                layer["objects"] = [o for o in layer["objects"] if o["class"] != "Desk"]
        p.write_text(json.dumps(doc, indent=1) + "\n")
    g = proj / "config" / "game.yaml"
    g.write_text(g.read_text().split("studies:\n")[0])
    assert build_project(proj, tmp_path / "out", game=True, out=io.StringIO(), err=io.StringIO()) == 0
    a = (built[0] / "tables.map").read_text()
    b = (tmp_path / "out" / "study_world-game" / "tables.map").read_text()
    rooms = lambda text: [ln for ln in text.splitlines() if ln.startswith("table room.")]          # noqa: E731
    assert rooms(a) == rooms(b) and rooms(a), (rooms(a), rooms(b))
