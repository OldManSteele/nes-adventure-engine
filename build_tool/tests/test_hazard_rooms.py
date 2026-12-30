"""Task 18.2: the per-Room hazard table `hazard_generated.h` (codegen.hazard_rooms, format_hazard_header). hz_rooms is 1 for each Room, in Room index order (areas.yaml), whose static
Metatile_Map holds a Metatile with the Collision_Type hazard; hazard_frame (engine/src/hazard_a.s, the --game ROM) skips its cell scan in the other Rooms. The oracle reads the
metatiles.yaml collisions and the Tiled maps (a Tiled id is the Metatile index plus 1) by itself. Long tests: none."""
from __future__ import annotations
import json
import re
from pathlib import Path
import yaml
from nesbuild.build import build_project
from nesbuild.codegen import format_hazard_header
REPO = Path(__file__).resolve().parents[2]
PROJECT = REPO / "games" / "game_areas"          # the trim of 2026-12 retired games/dust_and_iron: game_areas has four Rooms, a hazard in the hub only
def expected_flags(project: Path) -> list[int]:
    hazards = {i for i, m in enumerate(yaml.safe_load((project / "config" / "metatiles.yaml").read_text())["metatiles"]) if m.get("collision") == "hazard"}
    rooms = [r for a in yaml.safe_load((project / "config" / "areas.yaml").read_text())["areas"] for r in a["rooms"]]
    out = []
    for r in rooms:
        data = json.loads((project / "maps" / f"{r}.json").read_text())["layers"][0]["data"]
        out.append(1 if any(g - 1 in hazards for g in data) else 0)
    return out
def header_flags(text: str) -> list[int]:
    m = re.search(r"hz_rooms\[HZ_ROOMS\] = \{ ([0-9, ]+) \};", text)
    assert m, text
    return [int(v) for v in m.group(1).split(",")]
def test_the_hazard_table_flags_only_the_room_with_a_hazard_metatile(tmp_path):
    assert build_project(PROJECT, tmp_path / "build", game=True) == 0
    flags = header_flags((tmp_path / "build" / "game_areas-game" / "generated" / "hazard_generated.h").read_text())
    assert flags == expected_flags(PROJECT)
    rooms = [r for a in yaml.safe_load((PROJECT / "config" / "areas.yaml").read_text())["areas"] for r in a["rooms"]]
    assert [r for r, f in zip(rooms, flags) if f] == ["hub"] and len(rooms) == 4
def test_the_header_of_a_project_with_no_rooms_has_one_zero_entry():
    text = format_hazard_header([])
    assert "#define HZ_ROOMS 1" in text and header_flags(text) == [0]
    assert header_flags(format_hazard_header([0, 1, 0])) == [0, 1, 0]
