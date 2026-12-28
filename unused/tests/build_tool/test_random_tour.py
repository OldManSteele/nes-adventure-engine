"""Random tours (`build_tool/scripts/make_random_tour.py`): seeds 1, 2 and 3 make `games/tour_r1` to `games/tour_r3`, each 10 Rooms in 2 Areas.
Checked here: the generator is deterministic per seed and the committed projects are what it writes; the rules of the 9.6 guide hold (`check_project`);
the conservative movement model rejects a blocked Room; each tour builds with no error, to the same ROM bytes twice; games/template and games/tour are untouched."""
import hashlib
import io
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from nesbuild.build import build_project, hash_tree

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "build_tool" / "scripts" / "make_random_tour.py"
sys.path.insert(0, str(SCRIPT.parent))
import make_random_tour as mrt  # noqa: E402

SEEDS = (1, 2, 3)
def project(seed: int) -> Path:
    return REPO / "games" / f"tour_r{seed}"


def generate(seed: int, out: Path) -> None:
    subprocess.run([sys.executable, str(SCRIPT), "--seed", str(seed), "--out", str(out)], check=True, capture_output=True, timeout=120)


@pytest.mark.parametrize("seed", SEEDS)
def test_the_same_seed_gives_the_same_files_and_they_are_the_committed_project(seed, tmp_path):
    generate(seed, tmp_path / "a")
    generate(seed, tmp_path / "b")
    assert hash_tree(tmp_path / "a") == hash_tree(tmp_path / "b") == hash_tree(project(seed))


def test_different_seeds_give_different_tours(tmp_path):
    assert len({hash_tree(project(s)) for s in SEEDS}) == 3


@pytest.mark.parametrize("seed", SEEDS)
def test_ten_rooms_in_two_areas_follow_the_rules(seed):
    p = project(seed)
    areas = yaml.safe_load((p / "config" / "areas.yaml").read_text())["areas"]
    assert len(areas) == 2 and all(len(a["rooms"]) >= 3 for a in areas) and sum(len(a["rooms"]) for a in areas) == 10
    assert areas[0]["name"] != areas[1]["name"]
    assert mrt.check_project(p) == []
    text = yaml.safe_load((p / "config" / "text.yaml").read_text())["areas"]
    assert set(text) == {a["name"] for a in areas} and all(len(v) <= 28 and v.upper() == v for v in text.values())
    kinds = {mrt._prop(json.loads(f.read_text()), "room_type") for f in (p / "maps").glob("*.json")}
    assert kinds == {"Horizontal_Scrolling", "Vertical_Scrolling", "Non_Scrolling"}
    assert yaml.safe_load((p / "config" / "starting_state.yaml").read_text())["room"] == areas[0]["rooms"][0]
    assert "Mars" in (p / "audio" / "SOURCE.md").read_text() and not (p / "audio" / "meadow.txt").exists()


@pytest.mark.parametrize("seed", SEEDS)
def test_every_doorway_and_door_is_reachable_from_every_entry_position(seed):
    p = project(seed)
    areas = yaml.safe_load((p / "config" / "areas.yaml").read_text())["areas"]
    for room in (r for a in areas for r in a["rooms"]):
        doc = json.loads((p / "maps" / f"{room}.json").read_text())
        assert doc["layers"][1]["objects"], room
    assert mrt.check_project(p) == []


def test_the_movement_model_rejects_a_wall_that_cannot_be_crossed_and_a_plank_that_cannot_be_reached():
    doc = json.loads((project(1) / "maps" / "h0.json").read_text())
    w = doc["width"]
    clean = json.loads(json.dumps(doc))
    assert mrt.check_room(clean, [(32, 152)]) == []
    for c in range(19, 22):                                         # a wall three Metatiles wide and 11 high across the Room
        for r in range(0, 11):
            doc["layers"][0]["data"][r * w + c] = mrt.BRICK + 1
    assert any("not reachable" in p for p in mrt.check_room(doc, [(32, 152)]))
    doc = json.loads(json.dumps(clean))
    doc["layers"][0]["data"][1 * w + 25] = mrt.PLANK + 1             # a plank high in the air that no jump reaches
    assert any("out of reach" in p for p in mrt.check_room(doc, [(32, 152)]))


def test_an_entry_position_that_is_not_a_standing_cell_is_reported():
    doc = json.loads((project(1) / "maps" / "h0.json").read_text())
    assert any("not a standing cell" in p for p in mrt.check_room(doc, [(32, 120)]))


@pytest.mark.parametrize("seed", SEEDS)
def test_each_tour_builds_with_no_error_and_the_same_rom_twice(seed, tmp_path):
    roms = []
    for k in range(2):
        out, err = io.StringIO(), io.StringIO()
        assert build_project(project(seed), tmp_path / f"b{k}", out=out, err=err, tour=True) == 0, err.getvalue()
        assert "error" not in err.getvalue().lower()
        others = [l for l in err.getvalue().splitlines() if l.strip()]
        assert len(others) == 2 and all(f"tracks[{t}]" in l and "expected a measurement of the worst famistudio_update tick" in l for l, t in zip(others, ("theme", "intro"))), others
        roms.append((tmp_path / f"b{k}" / f"tour_r{seed}-tour" / f"tour_r{seed}-tour.nes").read_bytes())
    assert roms[0] == roms[1] and roms[0][:4] == b"NES\x1a"
    print(seed, hashlib.sha256(roms[0]).hexdigest())


def test_the_generator_leaves_the_template_and_the_tour_alone_and_they_regenerate_the_same(tmp_path):
    before = (hash_tree(REPO / "games" / "template"), hash_tree(REPO / "games" / "tour"))
    generate(1, tmp_path / "t")
    assert (hash_tree(REPO / "games" / "template"), hash_tree(REPO / "games" / "tour")) == before
    subprocess.run([sys.executable, str(REPO / "build_tool" / "scripts" / "make_template.py"), "--tour", "--out", str(tmp_path / "tour")], check=True, capture_output=True, timeout=120)
    assert hash_tree(tmp_path / "tour") == before[1]
