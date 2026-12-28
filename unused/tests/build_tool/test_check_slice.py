"""Task 14.2 part C1: build_tool/scripts/check_slice.py checks R50.3 (8 Rooms, 1 Area, 2 Abilities, 3 built-in Enemy_Archetypes, 1 Boss, the HUD, music, sound
effects). The slice passes (with the real `--game` build); a copy with one thing removed fails with that row named. Long tests: none."""
from __future__ import annotations
import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path
import pytest
import yaml
REPO = Path(__file__).resolve().parents[2]
SLICE = REPO / "games" / "dust_and_iron"
SCRIPT = REPO / "build_tool" / "scripts" / "check_slice.py"
spec = importlib.util.spec_from_file_location("check_slice", SCRIPT)
check_slice = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_slice)


def misses(project: Path) -> list[str]:
    """The failed rows. A removal can also leave dangling references, which is a miss of the row "Project loads with no Config_Error" as well."""
    rows, _lines, _problems = check_slice.check(project, build=False)
    return [r[0] for r in rows if not r[3] and r[0] != "Project loads with no Config_Error"]


def edit(project: Path, name: str, fn) -> None:
    p = project / "config" / name
    data = yaml.safe_load(p.read_text())
    fn(data)
    p.write_text(yaml.safe_dump(data, sort_keys=False))


@pytest.fixture
def copy(tmp_path):
    out = tmp_path / "slice"
    shutil.copytree(SLICE, out)
    return out


def test_the_slice_passes_from_the_command_line_with_the_game_build_and_prints_the_table():
    r = subprocess.run([sys.executable, str(SCRIPT), str(SLICE)], capture_output=True, text=True, timeout=240)
    assert r.returncode == 0, r.stdout + r.stderr
    for text in ("Rooms", "Built-in Enemy_Archetypes in use", "Music data size", "RAM total", "Unallocated reserve", "PRG bank", "Zero page", "PASS"):
        assert text in r.stdout, text
    assert "MISS" not in r.stdout


def test_the_slice_has_no_miss_without_the_build(copy):
    assert misses(copy) == []


def test_too_few_rooms_is_a_miss_of_the_rooms_row(copy):
    def drop(d):
        d["areas"][0]["rooms"] = d["areas"][0]["rooms"][:7]
    edit(copy, "areas.yaml", drop)
    for name in ("powder", "lockbox", "boss", "cache", "desert"):       # the Limit_Report counts the Tiled maps
        (copy / "maps" / f"{name}.json").unlink()
    assert misses(copy) == ["Rooms"]


def test_one_built_in_archetype_less_is_a_miss_of_the_archetype_row(copy):
    edit(copy, "enemies.yaml", lambda d: d.update(enemies=[e for e in d["enemies"] if e["archetype"] != "Sine_Flyer"]))
    assert misses(copy) == ["Built-in Enemy_Archetypes in use"]


def test_no_boss_is_a_miss_of_the_bosses_row(copy):
    edit(copy, "bosses.yaml", lambda d: d.update(bosses=[]))
    assert misses(copy) == ["Bosses"]


def test_no_music_is_a_miss_of_the_music_row(copy):
    edit(copy, "audio.yaml", lambda d: d.update(tracks=[]))
    assert misses(copy) == ["Music tracks"]


def test_no_sound_effects_is_a_miss_of_the_sound_row(copy):
    edit(copy, "audio.yaml", lambda d: d.update(sounds=[]))
    assert misses(copy) == ["Sound effects"]


def test_one_ability_is_a_miss_of_the_abilities_row(copy):
    edit(copy, "abilities.yaml", lambda d: d.update(abilities=d["abilities"][:1]))
    assert misses(copy) == ["Abilities"]


def test_no_area_is_a_miss_of_the_areas_row(copy):
    edit(copy, "areas.yaml", lambda d: d.update(areas=[]))
    assert "Areas" in misses(copy)


def test_no_hud_elements_is_a_miss_of_the_hud_row(copy):
    edit(copy, "hud.yaml", lambda d: d.update(elements={}, icons=[]))   # the Limit_Report counts the key item icons as HUD elements too
    assert misses(copy) == ["HUD elements (and a HUD picture bank)"]


def test_the_command_line_exits_non_zero_and_names_the_row(copy):
    edit(copy, "bosses.yaml", lambda d: d.update(bosses=[]))
    r = subprocess.run([sys.executable, str(SCRIPT), str(copy), "--no-build"], capture_output=True, text=True, timeout=120)
    assert r.returncode == 1 and "FAIL: Bosses" in r.stdout
