"""Task 28.9 part 1: study rooms, the Desk save and the teleport in the Build_Tool (build_tool/nesbuild/studies.py; R59.1, R59.5; design 5.25; D12 to D16 of docs/spec-proposals/mage-game-engine-features.md).
Covers the exact Config_Errors of R59.1 (a Study without a Desk, a Desk that is no Study, a Desk with `saves: false`, 17 Studies, an unknown Room, a Room listed twice, two Desks in a Room, a name
that is too long or has an unsupported character, Bosses plus Studies above 32), the generated constants and tables (studies_generated.h), the Saved flags in the Flag_Bitfield of the Save_Record, the
Message_Popup texts, the Save_Point rules of a Desk-only game, the -D STUDIES switch (a project without studies has no study data and no extra pop texts, and the pinned ROMs keep their bytes) and
the generator of games/study_world. No emulator. Long tests: none."""
from __future__ import annotations
import io
import json
import re
import shutil
import subprocess
import sys
from types import SimpleNamespace
import pytest
from nesbuild.build import build_project
from nesbuild.diagnostics import ErrorList
from nesbuild.save import SaveLayout
from nesbuild.studies import check_studies
from nesbuild.tools import REPO_ROOT
from test_hud_build import sha
from test_slide_build import SLIDE_DEMO_SHA256_PREFIX
from test_sprites_build import SPRITES_SHA256_PREFIX
PROJECT = REPO_ROOT / "games" / "study_world"
MAKE = REPO_ROOT / "build_tool" / "scripts" / "make_study_world.py"
def run(project, root, **kw):
    err = io.StringIO()
    code = build_project(project, root, out=io.StringIO(), err=err, game=True, **kw)
    return code, err.getvalue()
def edit(proj, name, old, new):
    p = proj / "config" / name
    text = p.read_text()
    assert old in text, old
    p.write_text(text.replace(old, new, 1))
def objects(proj, room, fn):
    p = proj / "maps" / f"{room}.json"
    doc = json.loads(p.read_text())
    things = next(layer for layer in doc["layers"] if layer["type"] == "objectgroup")["objects"]
    fn(things)
    p.write_text(json.dumps(doc, indent=1) + "\n")
@pytest.fixture
def project(tmp_path):
    proj = tmp_path / "study_world"
    shutil.copytree(PROJECT, proj)
    return proj
def fails(project, tmp_path):
    code, err = run(project, tmp_path / "out")
    assert code != 0, "the build should fail"
    return err
# ------------------------------------------------------------------------------------------------ the Config_Errors (R59.1)
def test_the_fixture_builds_with_no_error_and_no_warning(project, tmp_path):
    code, err = run(project, tmp_path / "out")
    assert code == 0 and "Save_Point" not in err and "error" not in err.lower(), err
def test_a_study_room_without_a_desk_names_the_room(project, tmp_path):
    objects(project, "study_b", lambda things: things.__setitem__(slice(None), [t for t in things if t["class"] != "Desk"]))
    err = fails(project, tmp_path)
    assert "config/game.yaml" in err and "studies[study_b].room" in err and "a `Desk` placement in the Room study_b" in err and "no desk in the Room study_b" in err, err
def test_a_desk_in_a_room_that_is_not_a_study_names_the_room(project, tmp_path):
    edit(project, "game.yaml", "  - {room: study_d, name: CAVE DEEP}\n", "")
    err = fails(project, tmp_path)
    assert "maps/study_d.json" in err and "placements[desk]" in err and "the Room study_d listed in `studies`" in err and "which is not a Study" in err, err
def test_a_desk_with_saves_false_names_the_room(project, tmp_path):
    edit(project, "game.yaml", "saves: true\n", "saves: false\n")
    err = fails(project, tmp_path)
    assert "`saves: true` in config/game.yaml" in err and "the Desk in the Room study_a" in err and "saves is false or absent" in err, err
    assert err.count("saves is false or absent") == 4          # one for each Desk
def test_a_desk_with_no_saves_key_is_the_same_error(project, tmp_path):
    edit(project, "game.yaml", "saves: true\n", "")
    assert "saves is false or absent" in fails(project, tmp_path)
def test_17_studies_are_a_config_error_and_16_are_not(project, tmp_path):
    rooms = ["study_a", "study_b", "study_c", "study_d"]
    edit(project, "game.yaml", "studies:\n", "studies:\n" + "".join(f"  - {{room: {rooms[i % 4]}, name: S{i}}}\n" for i in range(13)))       # 17 entries
    err = fails(project, tmp_path)
    assert "config/game.yaml" in err and "studies: expected a list of at most 16 entries, found 17 entries" in err, err
def test_16_studies_pass_the_count_check(project, tmp_path):
    edit(project, "game.yaml", "studies:\n", "studies:\n" + "".join(f"  - {{room: study_a, name: S{i}}}\n" for i in range(12)))             # 16 entries: only the repeated Room fails
    err = fails(project, tmp_path)
    assert "listed twice" in err and "at most 16" not in err, err
def test_an_unknown_room_is_a_config_error(project, tmp_path):
    edit(project, "game.yaml", "room: study_d,", "room: nowhere,")
    err = fails(project, tmp_path)
    assert "config/game.yaml" in err and "studies[nowhere].room: expected the name of a Room" in err and 'found "nowhere"' in err, err
def test_a_room_listed_twice_names_the_second_entry(project, tmp_path):
    edit(project, "game.yaml", "  - {room: study_d, name: CAVE DEEP}\n", "  - {room: study_c, name: CAVE AGAIN}\n")
    err = fails(project, tmp_path)
    assert "studies[study_c].room" in err and '"study_c" listed twice' in err, err
def test_two_desks_in_a_room_name_the_second(project, tmp_path):
    objects(project, "study_c", lambda things: things.append({"id": 9, "class": "Desk", "name": "desk2", "x": 64, "y": 152, "width": 0, "height": 0, "visible": True}))
    err = fails(project, tmp_path)
    assert "maps/study_c.json" in err and "placements[desk2]" in err and "at most one Desk in the Room study_c" in err, err
@pytest.mark.parametrize("name, ok", [("A" * 20, True), ("A" * 21, False), ("A", True), ("MEADOW 2", True), ("meadow", False), ("GATE!", False)])
def test_a_name_is_at_most_20_characters_of_the_font(project, tmp_path, name, ok):
    edit(project, "game.yaml", "name: MEADOW GATE", f"name: '{name}'")
    code, err = run(project, tmp_path / "out")
    assert (code == 0) == ok, err
    if not ok:
        assert "config/game.yaml" in err and "studies[study_a].name" in err, err
        if len(name) > 20:
            assert "at most 20 characters" in err, err
def test_a_name_with_an_unsupported_character_names_the_character(project, tmp_path):
    edit(project, "game.yaml", "name: MEADOW GATE", "name: GATE!")
    err = fails(project, tmp_path)
    assert "studies[study_a].name" in err and "'!'" in err, err
def room(*kinds):
    return SimpleNamespace(name="r", file="maps/r.json", placements=tuple(SimpleNamespace(kind=k, name="", line=1) for k in kinds))
def test_bosses_plus_studies_above_32_is_a_config_error():
    rooms = {f"b{i}": room("Boss") for i in range(30)}
    rooms["s"] = room("Desk")
    rooms["s"].name = "s"
    models = {"game.yaml": {"saves": True, "studies": [{"room": "s", "name": "A"}] * 1 + [{"room": "s", "name": "B"}, {"room": "s", "name": "C"}, {"room": "s", "name": "D"}]}}
    errors = ErrorList()
    check_studies(models, rooms, errors)
    assert any("Bosses plus Studies at most 32" in e.expected and "30 Bosses and 4 Studies" in e.found for e in errors.errors), [e.format() for e in errors.errors]
# ------------------------------------------------------------------------------------------------ constants, tables, flags, texts
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("study_world_build")
    assert build_project(PROJECT, root, game=True, out=io.StringIO(), err=io.StringIO()) == 0
    return root / "study_world-game"
def test_the_constants_and_the_tables(built):
    header = (built / "generated" / "config_generated.h").read_text()
    for line in ("STUDY_COUNT                      4", "STUDY_FLAG_BASE                  0", "STUDY_TEXT_SAVE                  4", "STUDY_TEXT_TELEPORT              5", "STUDY_TEXT_FIRST                 6"):
        assert f"#define {line}" in header, header
    inc = (built / "generated" / "config_generated.inc").read_text()
    assert "STUDY_COUNT = 4" in inc and "STUDY_TEXT_FIRST = 6" in inc
    tables = (built / "generated" / "studies_generated.h").read_text()
    assert "study_room[STUDY_COUNT] = { 0, 1, 2, 3 }" in tables and "study_x[STUDY_COUNT] = { 128, 128, 128, 128 }" in tables
    assert "study_y[STUDY_COUNT] = { 152, 152, 152, 152 }" in tables and "study_flag[STUDY_COUNT] = { 0, 1, 2, 3 }" in tables
def test_the_saved_flags_follow_the_defeated_flags_in_the_flags_field(built):
    rec = (built / "generated" / "save_record.h").read_text()
    assert re.search(r"SAVE_SIZE_FLAGS\s+1 ", rec) and re.search(r"SAVE_COLLECTED_BYTES\s+0 ", rec), rec          # four Saved flags: one byte, no Item, no Boss
    assert SaveLayout(0, 4, 0, 0).sizes["flags"] == 1 and SaveLayout(0, 9, 0, 0).sizes["flags"] == 2 and SaveLayout(3, 8 + 16, 0, 0).sizes["flags"] == 1 + 3
    assert SaveLayout(5, 2, 0, 0).sizes["flags"] == 1 + 1       # 5 Item flags, then 2 Defeated_Flags or Saved flags: the same two bytes as before
def test_the_study_texts_are_pop_texts_of_two_lines_after_the_strings(built):
    s = (built / "generated" / "message_text.s").read_text()
    assert "pop_text_count: .byte 10" in s            # 4 `strings` (msg.canteen and the three spells) and 2 + 4 texts
    body = s.split('pop_text_ptr:')[1]
    texts = {int(m.group(1)): m.group(2) for m in re.finditer(r"^pop_text_(\d+):[^\n]*\n((?:    \.byte[^\n]*\n?)+)", body, re.M)}
    assert sorted(texts) == list(range(10))
    for i in range(4, 10):
        lines = [ln.split(".byte")[1].strip() for ln in texts[i].strip().splitlines()]
        assert lines[0] == "2", (i, lines)           # two lines: the same band height in every state
    assert texts[4].splitlines()[1].split(".byte")[1].split(",")[1].strip() == "30"      # "> SAVE": the cursor Tile 30 first
    assert texts[5].splitlines()[2].split(".byte")[1].split(",")[1].strip() == "30"      # "> TELEPORT" on line 2
    last = texts[6].splitlines()[2].split(".byte")[1].replace(" ", "").split(",")
    assert last[1] == "28" and last[-1] == "30" and int(last[0]) == 15       # "< MEADOW GATE >"
def test_the_game_rom_links_the_popup_and_the_arrow_tiles_are_in_the_font(built):
    assert "pop_text_count" in (built / "study_world-game.lbl").read_text()
    chr_ = (built / "data" / "hud_chr.bin").read_bytes()
    assert any(chr_[28 * 16:28 * 16 + 8]) and any(chr_[30 * 16:30 * 16 + 8])
# ------------------------------------------------------------------------------------------------ Save_Points of a Desk-only game (R59.5)
def test_a_desk_only_game_turns_the_other_save_points_off(built):
    header = (built / "generated" / "config_generated.h").read_text()
    assert re.search(r"#define SAVE_AREA_OFF\s+3 ", header)             # both Areas: no save_on_enter (the Engine's save_request drops Area-entry requests)
    assert "SAVE_CHECKPOINT_OFF" not in header and "SAVE_BOSS_OFF" not in header and "SAVE_ITEM" not in header     # no Checkpoint, Boss or Item exists
def test_a_checkpoint_without_save_in_a_desk_game_is_off(project, tmp_path):
    objects(project, "study_b", lambda things: things.append({"id": 9, "class": "Checkpoint", "name": "cp", "x": 64, "y": 152, "width": 0, "height": 0, "visible": True}))
    code, err = run(project, tmp_path / "out")
    assert code == 0, err
    assert "#define SAVE_CHECKPOINT_OFF" in (tmp_path / "out" / "study_world-game" / "generated" / "config_generated.h").read_text()
# ------------------------------------------------------------------------------------------------ no studies: no study data, the same bytes
def test_a_project_without_studies_has_no_study_data(project, tmp_path):
    edit(project, "game.yaml", "".join(f"  - {{room: {r}, name: {n}}}\n" for r, n in (("study_a", "MEADOW GATE"), ("study_b", "MEADOW HALL"), ("study_c", "CAVE MOUTH"), ("study_d", "CAVE DEEP"))), "")
    edit(project, "game.yaml", "studies:\n", "")
    for room in ("study_a", "study_b", "study_c", "study_d"):
        objects(project, room, lambda things: things.__setitem__(slice(None), [t for t in things if t["class"] != "Desk"]))
    code, err = run(project, tmp_path / "out")
    assert code == 0, err
    gen = tmp_path / "out" / "study_world-game" / "generated"
    assert not (gen / "studies_generated.h").exists() and "STUDY" not in (gen / "config_generated.h").read_text()
    assert "pop_text_count: .byte 4" in (gen / "message_text.s").read_text()
    assert re.search(r"SAVE_SIZE_FLAGS\s+0 ", (gen / "save_record.h").read_text())
    assert "Save_Point" in err                                          # the warning of R52.12 returns: saves true and no Save_Point
def test_the_pinned_roms_keep_their_bytes(tmp_path):
    for game, prefix in (("slide_demo", SLIDE_DEMO_SHA256_PREFIX), ("sprite_demo", SPRITES_SHA256_PREFIX)):
        code = build_project(REPO_ROOT / "games" / game, tmp_path / game, out=io.StringIO(), err=io.StringIO(), sprites=True)
        assert code == 0
        assert sha(tmp_path / game / f"{game}-sprites" / f"{game}-sprites.nes").startswith(prefix), game
def test_make_study_world_writes_the_files_of_the_game_project(tmp_path):
    subprocess.run([sys.executable, str(MAKE), "--out", str(tmp_path / "g")], check=True, capture_output=True)
    names = sorted(p.relative_to(PROJECT) for p in PROJECT.rglob("*") if p.is_file())
    assert names == sorted(p.relative_to(tmp_path / "g") for p in (tmp_path / "g").rglob("*") if p.is_file())
    for n in names:
        assert (PROJECT / n).read_bytes() == (tmp_path / "g" / n).read_bytes(), n
