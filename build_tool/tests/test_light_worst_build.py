"""Task 28.5 part 2B-2: the Build_Tool side of the worst-case Light project games/light_worst (generator build_tool/scripts/make_light_worst.py; R58.8). The generator writes its files byte for byte; the
fixture (and the playable demo games/light_demo, make_light_demo.py) has the content of the worst-case frame (three Light slots, the light spell, a projectile weapon with light_radius 2, the Enemy_Pool of 2, Enemies placed in the Horizontal and the Vertical Room);
two builds give the same ROM; its ROM has the light code and the quiet frames (the A argument of light_frame); a game without Lights still has no light symbol. No emulator (test_harness/tests/
test_light_worst.py runs the ROM). Long tests: none."""
from __future__ import annotations
import io
import json
import subprocess
import sys
import yaml
from nesbuild.build import build_project
from nesbuild.tools import REPO_ROOT
PROJECT = REPO_ROOT / "games" / "light_worst"
MAKE = REPO_ROOT / "build_tool" / "scripts" / "make_light_worst.py"
DEMO = REPO_ROOT / "games" / "light_demo"
MAKE_DEMO = REPO_ROOT / "build_tool" / "scripts" / "make_light_demo.py"
def run(project, root, **kw):
    err = io.StringIO()
    code = build_project(project, root, out=io.StringIO(), err=err, **kw)
    return code, [ln for ln in err.getvalue().splitlines() if "theme.txt" not in ln]
def same_files(project, make, out):
    subprocess.run([sys.executable, str(make), "--out", str(out)], check=True, capture_output=True)
    names = sorted(p.relative_to(project) for p in project.rglob("*") if p.is_file())
    assert names == sorted(p.relative_to(out) for p in out.rglob("*") if p.is_file())
    for n in names:
        assert (project / n).read_bytes() == (out / n).read_bytes(), n
def test_the_generator_writes_the_fixture_byte_for_byte(tmp_path):
    same_files(PROJECT, MAKE, tmp_path / "g")
def test_the_demo_generator_writes_the_demo_byte_for_byte(tmp_path):
    """games/light_demo: light_worst with its own id and title, 2 bytes a frame and the start at the top of `climb` (the playable ROM of task 28.5)."""
    same_files(DEMO, MAKE_DEMO, tmp_path / "d")
    assert yaml.safe_load((DEMO / "config" / "game.yaml").read_text())["lights"]["max_bytes_per_frame"] == 2
    s = yaml.safe_load((DEMO / "config" / "starting_state.yaml").read_text())
    assert (s["room"], s["entry_x"], s["entry_y"]) == ("climb", 40, 24)
def test_the_fixture_has_the_content_of_the_worst_case_frame():
    c = PROJECT / "config"
    game = yaml.safe_load((c / "game.yaml").read_text())
    assert game["lights"] == {"max": 3, "max_bytes_per_frame": 1, "player_radius": 1}
    assert game["mana"]["max"] == 50
    w = yaml.safe_load((c / "weapons.yaml").read_text())
    items = {s["name"]: s for s in w["special_items"]}
    assert items["torch"]["utility"] == {"archetype": "light"} and items["torch"]["light_frames"] == 90
    assert items["fireball"]["weapon"]["light_radius"] == 2 and items["fireball"]["weapon"]["max_projectiles"] == 2
    assert items["pistol"]["weapon"]["max_projectiles"] == 1 and "light_radius" not in items["pistol"]["weapon"]
    assert yaml.safe_load((c / "physics.yaml").read_text())["max_active_enemies"] == 2
    archetypes = {e["name"]: e["archetype"] for e in yaml.safe_load((c / "enemies.yaml").read_text())["enemies"]}
    assert archetypes == {"walker": "Patrol", "wave": "Sine_Flyer"}
    for room, rtype, n in (("start", "Horizontal_Scrolling", 8), ("climb", "Vertical_Scrolling", 5)):
        doc = json.loads((PROJECT / "maps" / f"{room}.json").read_text())
        props = {p["name"]: p["value"] for p in doc["properties"]}
        assert props["room_type"] == rtype and props["environment"] == "cellar"
        enemies = [o for layer in doc["layers"] if layer.get("type") == "objectgroup" for o in layer["objects"] if o.get("class") == "Enemy"]
        assert len(enemies) == n, room
    assert yaml.safe_load((c / "starting_state.yaml").read_text())["abilities"] == ["Pistol", "Torch", "Fireball"]
def test_the_fixture_builds_twice_to_the_same_bytes_with_the_light_code(tmp_path):
    roms = []
    for name in ("a", "b"):
        code, lines = run(PROJECT, tmp_path / name, game=True)
        assert code == 0, lines
        out = tmp_path / name / "light_worst-game"
        roms.append((out / "light_worst-game.nes").read_bytes())
    assert roms[0] == roms[1]
    labels = (out / "light_worst-game.lbl").read_text()
    assert "._light_frame" in labels and ".lt_proj" in labels and "._wpn_mana" in labels
def test_a_game_without_lights_still_has_no_light_symbol(tmp_path):
    """games/mana_world (no Lights): the quiet argument of game.c is under LIGHTS, so no light symbol is in its ROM."""
    code, lines = run(REPO_ROOT / "games" / "mana_world", tmp_path / "out", game=True)
    assert code == 0, lines
    labels = (tmp_path / "out" / "mana_world-game" / "mana_world-game.lbl").read_text()
    assert "light_" not in labels and ".lt_" not in labels
