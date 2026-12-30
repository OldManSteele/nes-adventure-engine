"""The hall of games/mage (2026-12): Room 3, between start and hub, in the room_shade_a look. Its columns are `behind: true` Metatiles: while the Player's hitbox (x + 3 to x + 12) overlaps the first
column (the Metatile at x 112 to 127), the mage's Sprites have the behind-background bit ($20 of the attribute byte), and only then. The test builds a copy of games/mage that starts in the hall;
lua/mage_hall.lua. Also checks the build: props bit 6 on the three column Metatiles only.
Long tests: none (about 30 seconds: one build, one run)."""
from __future__ import annotations
import re
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
MAGE = HARNESS_DIR.parent / "games" / "mage"
pytestmark = pytest.mark.emulator
HALL = 3
BEHIND_XS = (104, 112, 124)                   # the hitbox overlaps x 112 to 127
FRONT_XS = (60, 88, 96, 128, 140, 236)        # 96: the hitbox ends at 108; 128: it starts at 131
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_hall")
    project = root / "mage"
    shutil.copytree(MAGE, project)
    state = project / "config" / "starting_state.yaml"
    text, n = re.subn(r"^room: start$", "room: hall", state.read_text(), flags=re.M)
    assert n == 1
    state.write_text(text)
    assert build_project(project, root / "build", game=True) == 0
    return root / "build" / "mage-game"
@pytest.fixture(scope="module")
def info(built):
    script = (HARNESS_DIR / "lua" / "mage_hall.lua").read_text()
    result = run_rom(built / "mage-game.nes", load_symbols(built / "mage-game.lbl"), script, save_ram=bytes(8192), timeout_s=250, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result.info
def attrs(info, x):
    return [int(v, 16) for v in info[f"attr_{x}"].split(",")]
def test_the_game_starts_in_the_hall(info):
    assert int(info["room"]) == HALL, info
def test_the_mage_is_behind_the_background_while_his_hitbox_overlaps_a_column(info):
    for x in BEHIND_XS:
        assert all(a & 0x20 for a in attrs(info, x)), (x, info[f"attr_{x}"])
def test_the_mage_is_in_front_everywhere_else(info):
    for x in FRONT_XS:
        assert not any(a & 0x20 for a in attrs(info, x)), (x, info[f"attr_{x}"])
def test_only_the_three_hall_columns_have_props_bit_6(built):
    import yaml
    names = [m["name"] for m in yaml.safe_load((MAGE / "config" / "metatiles.yaml").read_text())["metatiles"]]
    data = (built / "data" / "metatile_table.bin").read_bytes()
    props = data[4 * 256:5 * 256]
    flagged = [names[i] for i in range(len(names)) if props[i] & 0x40]
    assert flagged == ["hall_column_capital", "hall_column_shaft", "hall_column_base"], flagged
