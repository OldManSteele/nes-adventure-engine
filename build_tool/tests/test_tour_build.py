"""Task 9.6, part 1: the Game_Project `games/tour`, the Area name table, the Transition_Speed constant and the tour build (`nesbuild build games/tour --tour`).
The Engine side (the tour loop, the recorded session) is tested in test_harness/tests (parts 2 to 4). Here:
  - the tour project is made by `make_template.py --tour`, the template is only read, and a second run gives the same files;
  - six Rooms in two Areas (indexes 0 to 2 and 3 to 5), their types, sizes and connections (R10.25, R11.6 to R11.9, R11.16 to R11.18, R11.22 to R11.31);
  - the build prints no warning but the known ones (the three songs have no measurement yet);
  - the Build_Tool emits `area_names.c` from `areas` of config/text.yaml (capitals, digits and spaces, at most 28 characters) and config_generated.h names the Transition_Speed;
  - the tour ROM is the same in two builds, its tour loop is in code bank 4, and the template, spike, demo, view-only and PLAYTEST ROMs are the bytes they were."""
import hashlib
import io
import re
import shutil
import subprocess
import sys
from pathlib import Path
import pytest
import yaml
from nesbuild.build import STAGES, BuildContext, build_project, hash_tree, stage_load, stage_prepare
from nesbuild.cli import main as nesbuild_main
from nesbuild.codegen import AREA_NAME_MAX, area_names, generate
from nesbuild.diagnostics import ErrorList
from nesbuild.rooms import build_rooms, decode_room_blob
from nesbuild.schema import load_schemas
from nesbuild.spike import ENGINE
from nesbuild.build import config_stem
REPO = Path(__file__).resolve().parents[2]
TEMPLATE = REPO / "games" / "template"
TOUR = REPO / "games" / "tour"
MAKE_TEMPLATE = REPO / "build_tool" / "scripts" / "make_template.py"
# The template's view-only and PLAYTEST ROMs (tasks 7.9 and 8.7), as recorded in the 9.2 and 9.3 guides; the tour must not change them.
# Changed on purpose by the darker sky ($11) and the HUD's own black, red and white palette from hud.yaml (was 36f50e50... and 5ea233f7..., 9.6 guide),
# then by the IN_TRANSITION to AIRBORNE move allowed in ph_trans of physics.s (task 9 clean-up; was d5b3ad4d... and d86af19b...),
# then by the 8-pixel Doorway regions of the template maps (R11.21; was e80ed1de... and ebc76500...),
# then (PLAYTEST only) by the hazard test for Rooms of any size, col_hazard_box in collide.s (task 9.7; was 13083647...).
TEMPLATE_SHA256 = "7fc3cb0e852b48fce4f34c30c612d69f12c974a555d581accc9841adbd2d01fc"      # task 30 (the 48-pixel HUD_Band, 12-row Rooms) and its follow-up Engine fixes of 2026-12 (the Room load turns the NMI on at a vblank, slot 0 of the vertical ring, flow_rows in data bank 1, the shared Attribute byte of a vertical Transition_Scroll, a shorter Physics_Step): the Engine change forces a new pin; before: ce491c78fe1577ba7135aba2daf8077e789b897e46d6cc3682cbeba2d5096b5e; the HUD fix (hud.png and hud.yaml of the hud_demo layout: weapon icon, PLAYER label, Health bar Tile 60): was 10ccaadb; task 14.1 (the template became the game: the death Animation, the Items, the sound events, the Ability, the Enemy, the animated torch Tiles and max_health 20 in the Game_Project): was 9396b5da; task 13A.13 (area_chr_table 4 bytes per Area, the Tile_Animation tick): was 3e2a94ec; task 13A.4 (iNES header: battery bit and 8 KB PRG-RAM, nothing else changed): was e7040332, now 3e2a94ec; task 13A.2 (the Player aims forward or up only: weapon.s, proj.s, enemy_a.s, the projectile_table): was a6d121f0, now e7040332; task 13.8 part C (set_area_banks in rload.c): was bb05fe66, now a6d121f0; part B (area_chr_table in the fixed bank, nothing else changed): was 24b655a2, now bb05fe66; saves removed: no battery, no PRG-RAM: was b679a384f77586e13ee53da2bca865d3c87fd173a89f23d5f4fd0da415947bdd, now 24b655a2; task 10.6 part C1 (GRAPPLING) changed it on purpose; was 0aa9b223...; crawl and water removed: was 08296de4333348df..., now b679a384f77586e1...
PLAYTEST_SHA256 = "d332a8b28a23265682143204b14d2510c863713c2aba07644278ca84a59a3dd1"      # task 30 (the 48-pixel HUD_Band, 12-row Rooms) and its follow-up Engine fixes of 2026-12 (the Room load turns the NMI on at a vblank, slot 0 of the vertical ring, flow_rows in data bank 1, the shared Attribute byte of a vertical Transition_Scroll, a shorter Physics_Step): the Engine change forces a new pin; before: b3930d67ae5b591c1bab13cc24ac002497bfdb676f23ebd3ba8fc3d29bc3535d; the HUD fix (hud.png and hud.yaml of the hud_demo layout): was be4480e4; task 14.1 (the template became the game: the death Animation, the Items, the sound events, the Ability, the Enemy, the animated torch Tiles and max_health 20 in the Game_Project): was a493bbf3; task 13A.13 (area_chr_table 4 bytes per Area, the Tile_Animation tick): was 861ae784; task 13A.4 (iNES header: battery bit and 8 KB PRG-RAM, nothing else changed): was b7d9b540, now 861ae784; task 13A.2 (the Player aims forward or up only: weapon.s, proj.s, enemy_a.s, the projectile_table): was 70d17ded, now b7d9b540; task 13.8 part C (set_area_banks in rload.c): was 89039857, now 70d17ded; part B (area_chr_table in the fixed bank, nothing else changed): was b2e174cd, now 89039857; saves removed: no battery, no PRG-RAM: was 848cd068ba4df3c67c3c9bb7323b0e41ba43c70fd4ee91f56184ded2c6b8411e, now b2e174cd; task 10.6 part C1 (GRAPPLING, its HUD name) changed it on purpose; was 6c2b5691...; crawl and water removed: was f5005ae9a23b352634..., now 848cd068ba4df3c67c...
ROOMS = ["start", "climb", "hub", "arrival", "corridor", "vault"]
TYPES = {"start": "Horizontal_Scrolling", "climb": "Vertical_Scrolling", "hub": "Non_Scrolling",
         "arrival": "Non_Scrolling", "corridor": "Horizontal_Scrolling", "vault": "Non_Scrolling"}


def sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def front(project: Path = TOUR):
    """The load stage and the Room checks of `project`: the context and the RoomData (None when a Config_Error was found)."""
    ctx = BuildContext(project=project, out_dir=Path("unused"))
    stage_prepare(ctx)
    stage_load(ctx)
    errors = ErrorList()
    stems = {n: config_stem(n, load_schemas()) for n in ctx.models}
    return ctx, build_rooms(ctx.models, stems, ctx.rooms, errors), errors


@pytest.fixture(scope="module")
def tour_front():
    return front()


@pytest.fixture(scope="module")
def tour_build(tmp_path_factory):
    """One tour build: the documented command, the text it printed and the output directory."""
    root = tmp_path_factory.mktemp("tour")
    out, err = io.StringIO(), io.StringIO()
    assert build_project(TOUR, root / "build", out=out, err=err, tour=True) == 0, err.getvalue()
    return root / "build" / "tour-tour", out.getvalue(), err.getvalue()


# ---------------------------------------------------------------------------------------------------------------- the project
def test_the_generator_rewrites_games_tour_byte_for_byte_and_does_not_touch_the_template(tmp_path):
    before = hash_tree(TEMPLATE)
    out = tmp_path / "tour"
    subprocess.run([sys.executable, str(MAKE_TEMPLATE), "--tour", "--out", str(out)], check=True, capture_output=True, timeout=60)
    assert hash_tree(out) == hash_tree(TOUR)
    assert hash_tree(TEMPLATE) == before


def test_the_generator_rewrites_games_template_byte_for_byte(tmp_path):
    """Task 9.7: make_template.py rewrites the files it makes in the committed template (the pictures and the three maps; the config files are written by hand) with
    the same bytes on any machine (write_png). It runs over a copy, so the hand-written files are there too."""
    out = tmp_path / "template"
    shutil.copytree(TEMPLATE, out)
    subprocess.run([sys.executable, str(MAKE_TEMPLATE), "--maps", "--out", str(out)], check=True, capture_output=True, timeout=60)
    assert hash_tree(out) == hash_tree(TEMPLATE)


def test_there_are_six_rooms_in_two_areas_with_the_room_indexes_0_to_2_and_3_to_5(tour_front):
    ctx, data, errors = tour_front
    assert data is not None and not errors.errors
    areas = ctx.models["areas.yaml"]["areas"]
    assert [a["name"] for a in areas] == ["Meadow", "Canyon"]
    assert [list(a["rooms"]) for a in areas] == [["start", "climb", "hub"], ["arrival", "corridor", "vault"]]
    assert data.room_index == {n: i for i, n in enumerate(ROOMS)}
    for name in ROOMS:
        assert decode_room_blob(data.blobs[name])["header"]["area"] == (0 if data.room_index[name] < 3 else 1)


def test_each_room_has_its_type_and_a_legal_size(tour_front):
    ctx, _data, _errors = tour_front
    for name, room_type in TYPES.items():
        r = ctx.rooms[name]
        assert r.room_type == room_type
        if room_type == "Horizontal_Scrolling":
            assert r.height == 12 and r.width % 2 == 0 and r.width > 16             # R10.25, wider than one screen
        elif room_type == "Vertical_Scrolling":
            assert r.width == 16 and 26 <= r.height <= 240
        else:
            assert (r.width, r.height) == (16, 12)                                  # one nametable on both axes (the 9.2 TX_BAD_PHASE limit)
    assert (ctx.rooms["start"].width, ctx.rooms["corridor"].width, ctx.rooms["climb"].height) == (48, 64, 31)


def test_the_connections_work_both_ways_and_use_the_right_kind_of_transition(tour_front):
    ctx, data, _errors = tour_front
    scroll = [("start", "east"), ("hub", "west"), ("hub", "up"), ("climb", "down"), ("arrival", "east"), ("corridor", "west")]
    fade = [("climb", "up"), ("arrival", "down"), ("corridor", "gate"), ("vault", "gate")]
    assert {k for k, m in data.modes.items() if m.mode == "scroll"} == set(scroll)
    assert {k for k, m in data.modes.items() if m.mode == "fade"} == set(fade)
    assert [(m.room, m.doorway) for m in data.fade_doorways()] == [("climb", "up"), ("arrival", "down"), ("corridor", "gate"), ("vault", "gate")]
    pairs = {("start", "east"): ("hub", "west"), ("hub", "up"): ("climb", "down"), ("climb", "up"): ("arrival", "down"),
             ("arrival", "east"): ("corridor", "west"), ("corridor", "gate"): ("vault", "gate")}
    links = yaml.safe_load((TOUR / "config" / "connections.yaml").read_text())
    got = {(c["room"], c["doorway"]): (c["to_room"], c["to_doorway"]) for c in links["connections"]}
    got.update({(c["room"], c["door"]): (c["to_room"], c["to_door"]) for c in links["doors"]})
    for a, b in pairs.items():
        assert got[a] == b and got[b] == a
    assert len(got) == 10
    directions = {(n, d.id): d.direction for n, r in ctx.rooms.items() for d in r.doorways}
    assert directions == {("start", "east"): "right", ("hub", "west"): "left", ("hub", "up"): "up", ("climb", "down"): "down", ("climb", "up"): "up",
                          ("arrival", "down"): "down", ("arrival", "east"): "right", ("corridor", "west"): "left"}
    assert {(n, d.id, d.width, d.height) for n, r in ctx.rooms.items() for d in r.doors} == {("corridor", "gate", 16, 32), ("vault", "gate", 16, 32)}


def test_the_climb_is_a_column_of_planks_with_no_ladder_and_each_ledge_is_inside_the_full_jump(tour_front):
    ctx, _data, _errors = tour_front
    table = yaml.safe_load((TOUR / "config" / "metatiles.yaml").read_text())
    kinds = {i: m.get("collision", "empty") for i, m in enumerate(table["metatiles"])}
    climb = ctx.rooms["climb"]
    cells = [[kinds[climb.metatiles[r * climb.width + c]] for c in range(climb.width)] for r in range(climb.height)]
    assert not any("ladder" in row for row in cells)
    rows = [r for r in range(climb.height) if "platform" in cells[r]]
    assert rows[0] == 3 and rows[-1] == climb.height - 2 and len(rows) == 14
    assert all(b - a == 2 for a, b in zip(rows, rows[1:]))                      # a rise of 32 pixels, under the Full_Jump of 38.25 and over the Tap_Jump of 20.25
    for a, b in zip(rows, rows[1:]):
        assert {c for c in range(climb.width) if cells[a][c] == "platform"} & {c for c in range(climb.width) if cells[b][c] == "platform"}


def test_the_hub_has_a_plank_chain_up_to_the_up_doorway_and_the_arrival_room_has_spikes_left_of_its_entry(tour_front):
    """Part 4: with no ladder movement yet (task 18.3) the hub's up Doorway is reached on foot by plank D (row 2, columns 7 to 10 (row 3 before task 30), one rise of 32 above plank C), and the Canyon has a
    hazard (a death with SELECT needs one) on the floor at column 4, left of the entry (112) and out of the way of the Doorway east."""
    ctx, _data, _errors = tour_front
    table = yaml.safe_load((TOUR / "config" / "metatiles.yaml").read_text())
    kinds = {i: m.get("collision", "empty") for i, m in enumerate(table["metatiles"])}
    def cell(room, r, c):
        return kinds[ctx.rooms[room].metatiles[r * ctx.rooms[room].width + c]]
    hub = ctx.rooms["hub"]
    assert [cell("hub", 2, c) for c in range(6, 12)] == ["empty", "platform", "platform", "platform", "platform", "empty"]
    assert [cell("hub", 4, c) for c in (10, 11)] == ["platform", "platform"] and [cell("hub", 6, c) for c in (8, 9, 10)] == ["platform"] * 3
    assert [(r, c) for r in range(hub.height) for c in range(hub.width) if cell("hub", r, c) == "hazard"] == [(9, 9)]
    assert [(r, c) for r in range(12) for c in range(16) if cell("arrival", r, c) == "hazard"] == [(9, 4)]
    assert not any(kinds[m] == "hazard" for room in ("start", "climb", "corridor", "vault") for m in ctx.rooms[room].metatiles)


# ---------------------------------------------------------------------------------------------------------------- warnings
def test_the_tour_build_prints_no_warning_but_the_three_unmeasured_songs(tour_build):
    _out_dir, _out, err = tour_build
    warnings = [l for l in err.splitlines() if l.strip()]
    assert len(warnings) == 3
    for line, track in zip(warnings, ("meadow", "canyon", "intro")):
        assert f"tracks[{track}]" in line and "expected a measurement of the worst famistudio_update tick" in line
def test_the_room_checks_give_the_tour_no_warning(tour_front):
    _ctx, data, errors = tour_front
    assert data is not None and errors.errors == [] and errors.warnings == []
def damaged_tour(tmp_path, edit):
    """A copy of games/tour with one map changed by `edit(name, json)`; the front end of the build run on it: (errors, warnings) as text."""
    import json
    game = tmp_path / "tour_copy"
    shutil.copytree(TOUR, game)
    for name in ("hub", "start"):
        path = game / "maps" / f"{name}.json"
        data = json.loads(path.read_text())
        edit(name, data)
        path.write_text(json.dumps(data))
    _ctx, _data, errors = front(game)
    return [str(e) for e in errors.errors], [str(e) for e in errors.warnings]


def test_the_tour_with_misaligned_reciprocal_doorways_is_a_config_error_naming_both_doorways_and_spans(tmp_path):
    """Task 9.7 (R11.19): hub.west is made 48 pixels high while start.east stays 32 (rows y 128 to 159); the Build_Tool stops with the error."""
    def edit(name, data):
        if name == "hub":
            west = next(o for l in data["layers"] if l["type"] == "objectgroup" for o in l["objects"] if o["name"] == "west")
            west["height"] = 48
    errors, _ = damaged_tour(tmp_path, edit)
    [e] = [m for m in errors if "exactly the same rows" in m]
    assert "Doorway east in maps/start.json covers 128 to 159 (y 128, height 32)" in e and "Doorway west in maps/hub.json covers 128 to 175 (y 128, height 48)" in e, e


def test_the_tour_with_a_solid_metatile_across_an_arrival_span_is_a_config_error_naming_the_room_and_the_cell(tmp_path):
    """Task 9.7 (R11.19): a brick (Metatile 3) at row 9, column 1 of the hub. That cell lies in the arrival span of the hub's west Doorway (rows y 128 to 159, the column of
    the Entry_Position x 16 that start.east gives), so the Build_Tool stops with the error."""
    def edit(name, data):
        if name == "hub":
            layer = next(l for l in data["layers"] if l["type"] == "tilelayer")
            layer["data"][9 * data["width"] + 1] = 3
    errors, _ = damaged_tour(tmp_path, edit)
    [e] = [m for m in errors if "no solid Metatile across the arrival span" in m]
    assert "Room hub" in e and "row 9, column 1" in e, e


# ---------------------------------------------------------------------------------------------------------------- Area names and the Transition_Speed
def test_the_area_names_come_from_text_yaml_in_the_order_of_the_areas():
    models = {n: yaml.safe_load((TOUR / "config" / n).read_text()) for n in ("areas.yaml", "text.yaml")}
    assert area_names(models) == ["MEADOW", "CANYON"]
    text = generate(models, {})["area_names.c"]
    assert 'case 0: return (const unsigned char *)"MEADOW";' in text and 'case 1: return (const unsigned char *)"CANYON";' in text
    assert "const unsigned char *area_name(unsigned char area)" in text and "switch (area)" in text
    assert '#pragma code-name(push, "BANK2")' in text and "\r" not in text
    assert generate(models, {}) == generate(models, {})


def test_an_area_without_a_text_entry_uses_its_name_and_a_project_with_no_areas_still_gets_a_function():
    models = {"areas.yaml": {"areas": [{"name": "SKY"}]}, "text.yaml": {}}
    assert area_names(models) == ["SKY"]
    assert "default: return" in generate({}, {})["area_names.c"] and "case 0" not in generate({}, {})["area_names.c"]


@pytest.mark.parametrize("text", ["Meadow", "MEADOW!", "A" * (AREA_NAME_MAX + 1)])
def test_an_area_name_that_the_font_cannot_show_is_a_config_error(text):
    errors = ErrorList()
    area_names({"areas.yaml": {"areas": [{"name": "Meadow"}]}, "text.yaml": {"areas": {"Meadow": text}}}, errors)
    assert len(errors.errors) == 1 and "areas[Meadow]" in errors.errors[0].format() and "capital letters" in errors.errors[0].format()
    assert area_names({"areas.yaml": {"areas": [{"name": "Meadow"}]}, "text.yaml": {"areas": {"Meadow": "A" * AREA_NAME_MAX}}}, ErrorList()) == ["A" * AREA_NAME_MAX]


def test_the_build_stops_at_the_pipeline_stage_for_an_area_name_in_lower_case(tmp_path):
    game = tmp_path / "game"
    shutil.copytree(TOUR, game)
    text = game / "config" / "text.yaml"
    text.write_text(text.read_text().replace("Canyon: CANYON", "Canyon: Canyon"))
    err = io.StringIO()
    assert build_project(game, tmp_path / "build", stages=STAGES[:3], out=io.StringIO(), err=err) == 1
    assert "areas[Canyon]" in err.getvalue()


def test_config_generated_h_names_the_transition_speed_and_a_project_can_change_it(tmp_path):
    header = lambda root: (root / "build" / "tour" / "generated" / "config_generated.h").read_text()
    assert build_project(TOUR, tmp_path / "a" / "build", stages=STAGES[:3], out=io.StringIO(), err=io.StringIO()) == 0
    assert re.search(r"#define CFG_TRANSITION_SPEED\s+4\b", (tmp_path / "a" / "build" / "tour" / "generated" / "config_generated.h").read_text())
    game = tmp_path / "game"
    shutil.copytree(TOUR, game)
    physics = game / "config" / "physics.yaml"
    physics.write_text(physics.read_text() + "transition_speed: 2\n")
    assert build_project(game, tmp_path / "b" / "build", stages=STAGES[:3], out=io.StringIO(), err=io.StringIO()) == 0
    assert re.search(r"#define CFG_TRANSITION_SPEED\s+2\b", (tmp_path / "b" / "build" / "game" / "generated" / "config_generated.h").read_text())


# ---------------------------------------------------------------------------------------------------------------- the ROM
def segment_sizes(map_file: Path) -> dict:
    text = map_file.read_text()
    return {m.group(1): int(m.group(4), 16) for m in re.finditer(r"^(\w+)\s+([0-9A-F]{6})\s+([0-9A-F]{6})\s+([0-9A-F]{6})\s+\d+$", text, re.M)}


def test_the_tour_rom_is_written_where_the_task_says_and_its_loop_is_in_code_bank_4(tour_build):
    out_dir, out, _err = tour_build
    rom = out_dir / "tour-tour.nes"
    assert rom.is_file() and rom.read_bytes()[:4] == b"NES\x1a" and "tour-tour.nes" in out
    sizes = segment_sizes(out_dir / "tour-tour.map")
    assert 0 < sizes["BANK4"] <= 8192 and 0 < sizes["BANK2"] <= 8192 and sizes["BANK0"] <= 8192
    label = re.search(r"^al ([0-9A-F]{6}) \._tour_run$", (out_dir / "tour-tour.lbl").read_text(), re.M)
    assert label is not None and 0x8000 <= int(label.group(1), 16) < 0xA000
    assert sizes["CODE"] + sizes["TESTCODE"] + sizes["TESTRODATA"] < 0x1100            # the plan keeps 5,376 bytes of the fixed bank for code; the tour uses less than the WORLD test ROM


def test_the_tour_rom_is_the_same_in_two_builds_from_two_directories_and_the_engine_is_not_touched(tmp_path):
    engine_before, project_before = hash_tree(ENGINE), hash_tree(TOUR)
    a, b = tmp_path / "a" / "tour", tmp_path / "b" / "deeper" / "other_name"
    shutil.copytree(TOUR, a)
    shutil.copytree(TOUR, b)
    assert nesbuild_main(["build", str(a), "--tour", "--build-root", str(tmp_path / "build-a")]) == 0              # the documented command
    assert build_project(b, tmp_path / "build-b", tour=True, out=io.StringIO(), err=io.StringIO()) == 0
    rom_a = tmp_path / "build-a" / "tour-tour" / "tour-tour.nes"
    rom_b = tmp_path / "build-b" / "other_name-tour" / "tour-tour.nes"
    assert sha(rom_a) == sha(rom_b)
    assert hash_tree(ENGINE) == engine_before and hash_tree(TOUR) == project_before
    assert not (tmp_path / "build-a" / "tour").exists()                         # the view-only ROM's directory is not used


def test_the_template_view_only_and_playtest_roms_are_the_bytes_they_were_before_the_tour(tmp_path):
    assert build_project(TEMPLATE, tmp_path / "build", out=io.StringIO(), err=io.StringIO()) == 0
    assert build_project(TEMPLATE, tmp_path / "build", playtest=True, out=io.StringIO(), err=io.StringIO()) == 0
    assert sha(tmp_path / "build" / "template" / "template.nes") == TEMPLATE_SHA256
    assert sha(tmp_path / "build" / "template-playtest" / "template-playtest.nes") == PLAYTEST_SHA256
# ---------------------------------------------------------------------------------------------------------------- audio (part 3)
from nesbuild.audio import AudioError, enabled_features, merge_exports, tracks_of


def test_the_three_track_files_are_mars_and_two_songs_of_spike_sample_in_famitracker_tempo():
    mars = REPO / "test_harness/fixtures/audio/third_party/sketchylogic-nes-shooter/mars-2a03-nodpcm.txt"
    assert (TOUR / "audio/meadow.txt").read_bytes() == mars.read_bytes()                  # Mars, byte for byte
    for name, song, speed in (("canyon", "Theme", 10), ("intro", "Blip", 2)):
        text = (TOUR / "audio" / f"{name}.txt").read_text()
        assert 'TempoMode="FamiTracker"' in text and f'Song Name="{song}"' in text and f'FamiTrackerSpeed="{speed}"' in text and text.count("\tSong ") == 1
    source = (TOUR / "audio/SOURCE.md").read_text()
    for needed in ("SketchyLogic", "CC0 1.0", "https://opengameart.org/content/nes-shooter-music-5-tracks-3-jingles", "strip_expansion", "Blip", "13.4"):
        assert needed in source


def test_the_merged_project_has_one_song_per_track_in_the_order_of_audio_yaml(tmp_path):
    ctx, _rooms, _errors = front()
    tracks = tracks_of(ctx.models)
    assert [t["name"] for t in tracks] == ["meadow", "canyon", "intro"]
    merged = merge_exports([TOUR / t["file"] for t in tracks])
    assert re.findall(r'^\tSong Name="([^"]+)"', merged, re.M) == ["New song", "Theme", "Blip"] and merged.startswith("Project Version=")
    assert 'TempoMode="FamiTracker"' in merged.splitlines()[0]


def test_tracks_in_two_tempo_modes_or_with_clashing_names_cannot_be_merged(tmp_path):
    sample = REPO / "test_harness/fixtures/audio/spike_sample.txt"            # FamiStudio tempo, two songs
    with pytest.raises(AudioError, match="tempo mode FamiStudio but FamiTracker"):
        merge_exports([TOUR / "audio/meadow.txt", sample])
    other = tmp_path / "other.txt"
    other.write_text((TOUR / "audio/canyon.txt").read_text().replace('Envelope Type="Volume" Length="1" Loop="0" Values="15"', 'Envelope Type="Volume" Length="1" Loop="0" Values="14"', 1))
    with pytest.raises(AudioError, match="defined differently"):
        merge_exports([TOUR / "audio/canyon.txt", other])
    copy = tmp_path / "copy.txt"
    copy.write_text((TOUR / "audio/canyon.txt").read_text())
    with pytest.raises(AudioError, match="song name 'Theme' is used by two tracks"):
        merge_exports([TOUR / "audio/canyon.txt", copy])
    with pytest.raises(AudioError, match="exactly one song"):
        merge_exports([sample])


def test_the_optional_features_that_mars_needs_are_on_in_the_tour_build_only():
    text = (ENGINE / "src" / "audio.s").read_text()
    assert "FAMISTUDIO_USE_FAMITRACKER_TEMPO" not in enabled_features(text) and "FAMISTUDIO_USE_VOLUME_TRACK" not in enabled_features(text)
    assert {"FAMISTUDIO_USE_FAMITRACKER_TEMPO", "FAMISTUDIO_USE_VOLUME_TRACK"} <= enabled_features(text, ["TOUR"])
    assert enabled_features(text, ["TOUR"]) - enabled_features(text) == {"FAMISTUDIO_USE_FAMITRACKER_TEMPO", "FAMISTUDIO_USE_VOLUME_TRACK"}
    assert enabled_features(".ifdef A\nX = 1\n.ifndef B\nFAMISTUDIO_Y = 1\n.endif\n.endif\nFAMISTUDIO_Z = 1\n", ["A"]) == {"FAMISTUDIO_Y", "FAMISTUDIO_Z"}


def test_tour_music_h_gives_the_song_of_each_area_and_the_jingle(tour_build):
    header = (tour_build[0] / "generated" / "tour_music.h").read_text()
    assert "#define TOUR_SONG_INTRO 2" in header and "case 0: return 0;" in header and "case 1: return 1;" in header


def test_the_tour_rom_holds_the_converted_songs_in_the_music_bank_and_the_other_roms_have_no_tour_audio(tour_build, tmp_path):
    out_dir = tour_build[0]
    labels = (out_dir / "tour-tour.lbl").read_text()
    rom = (out_dir / "tour-tour.nes").read_bytes()
    music = int(re.search(r"^al ([0-9A-F]{6}) \.music_data$", labels, re.M).group(1), 16)
    assert 0xA000 <= music < 0xC000 and rom[16 + 5 * 8192] == 0xA5                    # music bank 5, signature byte first
    assert rom[16 + 5 * 8192 + (music - 0xA000)] == 3                                  # the song count: Mars, Theme, Blip
    assert re.search(r"^al [0-9A-F]{6} \._famistudio_music_stop$", labels, re.M)
    sizes = segment_sizes(out_dir / "tour-tour.map")
    assert sizes["STARTUP"] + sizes["LOWCODE"] + sizes["AUDIO"] <= 8186                # the $E000 bank
