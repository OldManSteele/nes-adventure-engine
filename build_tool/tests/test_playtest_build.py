"""Task 8.7: the build of the playable stand-in demo (`nesbuild build <project> --playtest`) and the template data that it needs (R3.9, R10.22, R10.23, R19.2, R19.4; design 5.2, 5.15).
The Engine side (the frame loop, the Player, the HUD line, the recorded session) is tested in test_harness/tests/test_playtest.py. Here:
  - the Build_Tool puts the Player_Hitbox of the Player's Sprite_Definition into `sprite_table`, and config_generated.h names the entry (PLAYER_SPRITE);
  - the hub Room of the template has what the demo needs (floor, walls, three plank heights, Drop_Through, ceiling block, a one Metatile gap, spikes) and no way out below;
  - `invincibility_frames` is set in the template and is at least the Knockback duration (R19.4);
  - the PLAYTEST ROM is the same in two builds, the Engine directory is not touched, and the spike, demo and view-only ROMs are the bytes they were before this task;
  - the jump height of the template physics is 38.25 pixels, not the 57.75 of the task text (that figure belongs to an Initial_Jump_Velocity of 5.5)."""
import hashlib
import io
import json
import re
import shutil
import sys
from pathlib import Path
import pytest
import yaml
from nesbuild.build import STAGES, build_project, hash_tree
from nesbuild.cli import main as nesbuild_main
from nesbuild.physics import physics_report, resolve_physics
from nesbuild.spike import ENGINE, build_spike
from nesbuild.sprites import decode_sprite_table

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rom_project import write_rom_project          # noqa: E402

REPO = Path(__file__).resolve().parents[2]
TEMPLATE = REPO / "games" / "template"
# The ROMs that task 8.7 must not change. The spike and demo ROMs are pinned for good; the view-only ROM is the one of the fixture game (rom_project.py), which has no
# data of its own that task 8.7 changes. A later task that changes the Engine on purpose changes the view-only hash, and this value with it (task 8.5 rule for a Knockback of 0: ec96b36b... to ef909b51...; task 9.1 NMI fix in every build, +6 bytes in the $E000 bank: spike c6d7b9c0... to f726ceb1..., demo 1856687f... to 9931acd9..., view-only fixture ef909b51... to b805d6f1...; task 9 clean-up, IN_TRANSITION to AIRBORNE allowed in ph_trans of physics.s, one table word: view-only fixture b805d6f1... to b1d61ab1...).
SPIKE_SHA256 = "89fcdf6d0797d14c2211f340f10da1e305407fd9c6a82434cffd58949441590f"      # task 30 (the 48-pixel HUD_Band, 12-row Rooms) and its follow-up Engine fixes of 2026-12 (the Room load turns the NMI on at a vblank, slot 0 of the vertical ring, flow_rows in data bank 1): the Engine change forces a new pin; before: 6fff4bc23d8045b7d943bdb120070ddb017fbd0499ab3320ae22db9de7a7ea0b; task 13A.4 (iNES header: battery bit and 8 KB PRG-RAM, nothing else changed): was 7c4851c3, now 6fff4bc2; task 13A.1 (vroom.c: the spike Camera starts with the Player on line 104): was 987d48dc802c83289e1d1783742ea626061a05912b6a763bb8a20c48b6cf3416, now 7c4851c33bf8fddd5a3b3a6b3018a64d80bab6d5bedb0c4cdff1d81924d1dea1; # saves removed: no battery, no PRG-RAM: was f726ceb12da4f0a20585927df3ce4f53f66df3376071571c9a449c4551ce8377, now 987d48dc
DEMO_SHA256 = "8bf4693453e157567e8db14ef523fcfb42b980b900bfe636d83f760f19061614"      # task 30 (the 48-pixel HUD_Band, 12-row Rooms) and its follow-up Engine fixes of 2026-12 (the Room load turns the NMI on at a vblank, slot 0 of the vertical ring, flow_rows in data bank 1): the Engine change forces a new pin; before: b3b63f58603593d91ae13ad685a1e1e86658d082b2c2d2c8ce030ea6c89194dd; task 13A.4 (iNES header: battery bit and 8 KB PRG-RAM, nothing else changed): was 2bb04763, now b3b63f58; task 13A.1 (vroom.c: the spike Camera starts with the Player on line 104): was 37410f21baa8c1fe4f8c8ec34ddbd047c80e090f99fa920eaed07765b6a7966d, now 2bb04763cd53e838c33ef7163e8d2596652e46d7cb229a0e6ef9989e4a9813e4; # saves removed: no battery, no PRG-RAM: was 9931acd9749fb8c7208561bc93700eaeadc078b6787a6f65bb8b814a97228490, now 37410f21
VIEWER_FIXTURE_SHA256 = "4c4b1a9cf45dbfc92618e1ba55ea6c55930a2fb5bacd5746dca435428e0cab44"      # task 30 (the 48-pixel HUD_Band, 12-row Rooms) and its follow-up Engine fixes of 2026-12 (the Room load turns the NMI on at a vblank, slot 0 of the vertical ring, flow_rows in data bank 1, the shared Attribute byte of a vertical Transition_Scroll, a shorter Physics_Step): the Engine change forces a new pin; before: b8db3a055a52054d7f0e9d171e12750ac79748ff96f05df051a16f89118cb488; task 13A.13 (area_chr_table 4 bytes per Area, the Tile_Animation tick): was 838c3567; task 13A.4 (iNES header: battery bit and 8 KB PRG-RAM, nothing else changed): was b3c23d60, now 838c3567; task 13.8 part C (set_area_banks in rload.c): was 6c5e8a9e, now b3c23d60; part B (area_chr_table in the fixed bank, nothing else changed): was 6d33a727, now 6c5e8a9e; saves removed: no battery, no PRG-RAM: was 48729088af758e12e9217c866f317df4cd19fbafd54af91cd17c43df91af7744, now 6d33a727; crawl and water removed: was 4e120f31bc3caef78b87145e5e3e2d24187052eb3b8bf9b0bab1feda49d16563, now this value; the Minimap element left the valid_game hud.yaml (the HUD table lost a row); was 3adf3414...; task 10.6 part C1 (GRAPPLING in physics.s) changed it on purpose; was b1d61ab1...; the spike and demo have no physics.s and stay


def sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def models():
    return {p.name: yaml.safe_load(p.read_text()) for p in (TEMPLATE / "config").glob("*.yaml")}


@pytest.fixture(scope="module")
def front_end(tmp_path_factory):
    """The first three stages of the template build (prepare, load, pipeline): the tables and the generated header, without compiling anything."""
    root = tmp_path_factory.mktemp("front")
    assert build_project(TEMPLATE, root / "build", stages=STAGES[:3]) == 0
    return root / "build" / "template"


# ---------------------------------------------------------------------------------------------------------------- the hitbox in the sprite_table
def test_the_sprite_table_entry_named_by_player_sprite_holds_the_hitbox_of_the_players_sprite_definition(front_end):
    m = models()
    player = m["game.yaml"]["player_sprite"]
    names = sorted(d["name"] for d in m["sprites.yaml"]["sprites"])
    header = (front_end / "generated" / "config_generated.h").read_text()
    index = int(re.search(r"#define PLAYER_SPRITE\s+(\d+)", header).group(1))
    assert names[index] == player
    hb = next(d for d in m["sprites.yaml"]["sprites"] if d["name"] == player)["hitbox"]
    got = decode_sprite_table((front_end / "data" / "sprite_table.bin").read_bytes())[index].hitbox
    assert (got.offset_x, got.offset_y, got.width, got.height) == (hb["offset_x"], hb["offset_y"], hb["width"], hb["height"]) == (3, 2, 10, 22)
    assert int(re.search(r"#define START_MAX_HEALTH\s+(\d+)", header).group(1)) == m["starting_state.yaml"]["max_health"] == 20      # task 14.1: the template's approved scale


def test_the_hitbox_comes_from_the_player_and_not_from_the_first_sprite_in_the_file(tmp_path):
    """Another Player sprite name and another hitbox: the header names the entry of that sprite, and its table entry has that hitbox."""
    game = tmp_path / "game"
    shutil.copytree(TEMPLATE, game)
    sprites = yaml.safe_load((game / "config" / "sprites.yaml").read_text())
    sprites["sprites"][0]["name"] = "zeta"                      # sorts after `spark`: the Player is now the second entry
    sprites["sprites"][0]["hitbox"] = {"width": 12, "height": 20, "offset_x": 2, "offset_y": 4}
    (game / "config" / "sprites.yaml").write_text(yaml.safe_dump(sprites))
    g = yaml.safe_load((game / "config" / "game.yaml").read_text())
    g["player_sprite"] = "zeta"
    (game / "config" / "game.yaml").write_text(yaml.safe_dump(g))
    assert build_project(game, tmp_path / "build", stages=STAGES[:3]) == 0
    out = tmp_path / "build" / "game"
    index = int(re.search(r"#define PLAYER_SPRITE\s+(\d+)", (out / "generated" / "config_generated.h").read_text()).group(1))
    assert index == 1
    hb = decode_sprite_table((out / "data" / "sprite_table.bin").read_bytes())[index].hitbox
    assert (hb.offset_x, hb.offset_y, hb.width, hb.height) == (2, 4, 12, 20)


# ---------------------------------------------------------------------------------------------------------------- the hub Room
def hub_cells():
    doc = json.loads((TEMPLATE / "maps" / "hub.json").read_text())
    names = [m["name"] for m in models()["metatiles.yaml"]["metatiles"]]
    kinds = {m["name"]: m.get("collision", "empty") for m in models()["metatiles.yaml"]["metatiles"]}
    data = next(l for l in doc["layers"] if l["type"] == "tilelayer")["data"]
    assert (doc["width"], doc["height"]) == (16, 12)      # task 30: 12 rows, the top row of the 13-row Room is gone
    grid = [[kinds[names[data[r * 16 + c] - 1]] for c in range(16)] for r in range(12)]
    return grid, [[names[data[r * 16 + c] - 1] for c in range(16)] for r in range(12)]


def test_the_template_has_a_hazard_metatile_and_the_hub_room_places_it_on_the_floor():
    kinds, names = hub_cells()
    assert "hazard" in {m.get("collision") for m in models()["metatiles.yaml"]["metatiles"]}
    cells = [(r, c) for r in range(12) for c in range(16) if kinds[r][c] == "hazard"]
    assert cells == [(9, 9)] and kinds[10][9] == "solid"          # one spikes cell, standing on the ground


def test_the_hub_room_has_a_floor_walls_planks_at_three_heights_a_ceiling_block_and_a_one_metatile_gap():
    kinds, _ = hub_cells()
    assert all(kinds[r][c] == "solid" for r in (10, 11) for c in range(16))                      # the floor: no pit, so a Player never falls out of the Room (the Y position wraps after about 2,055 steps)
    assert all(kinds[r][15] == "solid" for r in range(10))                      # the right wall
    assert all(kinds[r][0] == "solid" for r in range(8)) and kinds[8][0] == kinds[9][0] == "empty"     # the left wall, except the Doorway opening (rows 8 and 9, the Room edge stops the Player)
    planks = {r: [c for c in range(16) if kinds[r][c] == "platform"] for r in range(12)}
    heights = {r: cs for r, cs in planks.items() if cs}
    assert heights == {8: [3, 4, 5], 6: [8, 9, 10], 4: [10, 11, 13, 14]}      # A, B and C; C has the gap at column 12
    assert kinds[4][12] == "empty" and 12 not in heights[4]                    # one Metatile wide: columns 11 and 13 are plank
    blocks = [(r, c) for r in range(0, 10) for c in range(1, 15) if kinds[r][c] == "solid"]
    assert blocks == [(7, 11), (7, 12)]                                         # the ceiling block, nothing else solid inside the Room


def test_each_plank_is_as_high_as_the_jump_allows_and_no_higher():
    """Floor top y = 160 (task 30: 176 before). A Player jumps 38.25 pixels (Full_Jump) or 20.25 (Tap_Jump): plank A (top y 128, 32 up) needs a Full_Jump, plank B (96, 64 up) is out of reach from the
    floor and is 32 up from A, plank C (64) is 32 up from B and 64 up from A. The ceiling block's bottom edge (y 128) is 10 pixels above the head of a standing Player."""
    report = physics_report({"walking_speed": 1.5, "terminal_fall_velocity": 4.0, "gravity": 0.25, "initial_jump_velocity": 4.5})
    full, tap = report.full_jump_px, report.tap_jump_px
    floor, a, b, c = 160, 128, 96, 64
    assert tap < floor - a <= full and floor - b > full and a - b <= full and a - b > tap and b - c <= full and a - c > full
    head = 160 - 22                                                            # the top of the standing hitbox (hitbox height 22)
    assert head - 128 < tap


def test_the_entry_position_of_the_hub_room_is_free_and_stands_on_the_floor():
    kinds, _ = hub_cells()
    doc = json.loads((TEMPLATE / "maps" / "hub.json").read_text())
    props = {p["name"]: p["value"] for p in doc["properties"]}
    x, y = props["entry_x"], props["entry_y"]
    left, top, right, bottom = x + 3, y + 2, x + 3 + 9, y + 2 + 21
    cells = {(py // 16, px // 16) for px in (left, right) for py in (top, bottom)}
    assert all(kinds[r][c] == "empty" for r, c in cells) and kinds[(bottom + 1) // 16][left // 16] == "solid"


# ---------------------------------------------------------------------------------------------------------------- the jump height
def test_the_jump_height_of_the_template_physics_is_38_25_pixels_and_57_75_belongs_to_an_initial_jump_velocity_of_5_5():
    physics = yaml.safe_load((TEMPLATE / "config" / "physics.yaml").read_text())
    assert physics["initial_jump_velocity"] == 4.5 and physics["gravity"] == 0.25
    r = physics_report(physics)
    assert (r.full_jump_px, r.tap_jump_px) == (38.25, 20.25)
    assert physics_report({**physics, "initial_jump_velocity": 5.5}).full_jump_px == 57.75


# ---------------------------------------------------------------------------------------------------------------- invincibility_frames
def test_invincibility_frames_is_set_in_the_template_and_is_at_least_the_knockback_duration():
    physics = yaml.safe_load((TEMPLATE / "config" / "physics.yaml").read_text())
    assert isinstance(physics["invincibility_frames"], int) and not isinstance(physics["invincibility_frames"], bool)
    knockback = resolve_physics(physics)["knockback_frames"]                   # the file does not set it: the default of physics.py (12)
    assert knockback == 12 and "knockback_frames" not in physics
    assert physics["invincibility_frames"] >= knockback                        # R19.4
    assert physics["invincibility_frames"] == 60 <= 255                        # the largest Knockback duration the Schema accepts; one byte in the Engine (phys_cfg.c)


# ---------------------------------------------------------------------------------------------------------------- the ROMs
def test_the_playtest_rom_is_the_same_in_two_builds_from_two_directories_and_the_engine_is_not_touched(tmp_path):
    engine_before = hash_tree(ENGINE)
    a, b = tmp_path / "a" / "template", tmp_path / "b" / "deeper" / "another_name"
    shutil.copytree(TEMPLATE, a)
    shutil.copytree(TEMPLATE, b)
    assert nesbuild_main(["build", str(a), "--playtest", "--build-root", str(tmp_path / "build-a")]) == 0          # the documented command
    assert build_project(b, tmp_path / "build-b", playtest=True) == 0
    rom_a = tmp_path / "build-a" / "template-playtest" / "template-playtest.nes"
    rom_b = tmp_path / "build-b" / "another_name-playtest" / "template-playtest.nes"
    assert sha(rom_a) == sha(rom_b)
    assert hash_tree(ENGINE) == engine_before
    assert not (tmp_path / "build-a" / "template").exists()                    # the view-only ROM's directory is not used
    assert b"NES\x1a" == rom_a.read_bytes()[:4] and rom_a.read_bytes()[4] in (8, 16)


def test_the_view_only_rom_and_the_playtest_rom_are_two_different_files_from_the_same_project(tmp_path):
    assert build_project(TEMPLATE, tmp_path / "build") == 0
    assert build_project(TEMPLATE, tmp_path / "build", playtest=True) == 0
    assert sha(tmp_path / "build" / "template" / "template.nes") != sha(tmp_path / "build" / "template-playtest" / "template-playtest.nes")


def test_the_spike_demo_and_view_only_roms_are_the_bytes_they_were_before_task_8_7(tmp_path):
    spike = build_spike(tmp_path / "spike")
    demo = build_spike(tmp_path / "demo", demo=True)
    assert sha(spike.rom) == SPIKE_SHA256
    assert sha(demo.rom) == DEMO_SHA256
    project = write_rom_project(tmp_path / "fixture" / "game")
    assert build_project(project, tmp_path / "fixture" / "build") == 0
    assert sha(tmp_path / "fixture" / "build" / "game" / "sample_game.nes") == VIEWER_FIXTURE_SHA256


def test_a_project_without_sprite_sheets_has_no_playtest_rom_and_the_build_says_why(tmp_path):
    project = write_rom_project(tmp_path / "game")
    out, err = io.StringIO(), io.StringIO()
    assert build_project(project, tmp_path / "build", out=out, err=err, playtest=True) == 1
    assert "build failed at stage 'pipeline': the playtest ROM needs the Player's Sprite_Definition" in err.getvalue()
    assert not list((tmp_path / "build").rglob("*.nes"))


def segment_sizes(map_file: Path) -> dict:
    sizes = {}
    for line in map_file.read_text().splitlines():
        m = re.match(r"^(\w+)\s+([0-9A-F]{6})\s+([0-9A-F]{6})\s+([0-9A-F]{6})\s+[0-9A-F]+$", line)
        if m:
            sizes[m.group(1)] = int(m.group(4), 16)
    return sizes


def test_the_demo_adds_no_engine_ram_and_no_initialised_data_its_variables_are_test_segments(tmp_path):
    """ram-budget.md counts BSS and DATA (the Engine; task 30: BSS is 0x1BB, one byte less than the 0x1BC before); the demo's own variables are TESTBSS, its code TESTCODE and its constants TESTRODATA, as for the view-only ROM."""
    assert build_project(TEMPLATE, tmp_path / "build") == 0
    assert build_project(TEMPLATE, tmp_path / "build", playtest=True) == 0
    view = segment_sizes(tmp_path / "build" / "template" / "template.map")
    play = segment_sizes(tmp_path / "build" / "template-playtest" / "template-playtest.map")
    assert play["BSS"] == view["BSS"] == 0x1BB and play["DATA"] == view["DATA"] == 4 and play["ZEROPAGE"] == view["ZEROPAGE"]
    assert play["TESTBSS"] > 0 and play["TESTCODE"] > 0
