"""Task 15F.4: optional saves and Save_Points in the Build_Tool (build_tool/nesbuild/saves.py; R52.1, R52.5, R52.11, R52.12, R51.2; docs/spec-proposals/configured-game-flow.md section 4).
Covers the exact Config_Errors and the warning of R52.12, the iNES header (`saves: false`: no battery bit and no PRG-RAM; `saves: true`: both, as before), the save code that a `saves: false` flow ROM does not
link (symbols), the config_generated.h constants of the Save_Points that are off (none when every Save_Point is on, which keeps the bytes of every ROM that was built before the keys existed), the Room header
byte 20 of a Checkpoint that is not a Save_Point, the item_table flag, and two equal builds. No emulator (test_harness/tests/test_saves.py runs the ROMs). Long tests: none."""
from __future__ import annotations
import io
import json
import re
import shutil
import pytest
from nesbuild.build import build_project
from nesbuild.diagnostics import ErrorList
from nesbuild.items import decode_item_table, emit_item_table
from nesbuild.rooms import decode_room_blob, emit_room_blob, check_world
from nesbuild.tiledload import Placement
from nesbuild.tools import REPO_ROOT
from test_checkpoints import cells, world
from build_helpers import sha, symbols
from test_sprites import build as build_sprites_of
PROJECT = REPO_ROOT / "games" / "mana_world"
def run(project, root, **kw):
    err = io.StringIO()
    code = build_project(project, root, out=io.StringIO(), err=err, game=True, **kw)
    return code, [ln for ln in err.getvalue().splitlines() if "theme.txt" not in ln]
def edit(proj, name, old, new):
    p = proj / "config" / name
    text = p.read_text()
    assert old in text, old
    p.write_text(text.replace(old, new, 1))
@pytest.fixture
def project(tmp_path):
    proj = tmp_path / "mana_world"
    shutil.copytree(PROJECT, proj)
    return proj
def no_saves(proj):
    """The project with `saves` and every Save_Point key taken out."""
    edit(proj, "game.yaml", "saves: true\n", "")
    edit(proj, "areas.yaml", "    save_on_enter: true\n", "")
def errors(project, tmp_path):
    code, lines = run(project, tmp_path / "out")
    assert code != 0, lines
    return [ln for ln in lines if re.match(r"\S+:\d+: ", ln)]
def header(path):
    return path.read_bytes()[:16]
# ------------------------------------------------------------------------------------------------ the header and the code
def test_a_game_with_saves_has_the_battery_bit_and_8_kb_of_prg_ram(project, tmp_path):
    code, lines = run(project, tmp_path / "out")
    assert code == 0, lines
    h = header(tmp_path / "out" / "mana_world-game" / "mana_world-game.nes")
    assert h[6] == 0x42 and h[8] == 1                                # flags 6 with the battery bit, one 8 KB PRG-RAM unit (R52.1)
    sym = symbols(tmp_path / "out" / "mana_world-game" / "mana_world-game.lbl")
    assert {"_save_write", "_save_read_slot", "_save_load", "_save_erase"} <= set(sym)
def test_a_game_without_saves_has_no_battery_bit_no_prg_ram_and_no_save_code(project, tmp_path):
    no_saves(project)
    code, lines = run(project, tmp_path / "out")
    assert code == 0, lines
    built = tmp_path / "out" / "mana_world-game"
    h = header(built / "mana_world-game.nes")
    assert h[6] == 0x40 and h[8] == 0                                # R52.11
    assert h[:4] == b"NES\x1a" and h[4] == 8 and h[7] == 0
    sym = symbols(built / "mana_world-game.lbl")
    assert not {"_save_write", "_save_read_slot", "_save_load", "_save_erase", "_save_probe"} & set(sym)
    assert "_flow_menu_read" in sym                                  # the title menu code stays; with no record it shows NEW GAME only
def test_a_game_without_saves_gives_no_warning_and_no_error(project, tmp_path):
    no_saves(project)
    code, lines = run(project, tmp_path / "out")
    assert code == 0 and not [ln for ln in lines if "saves" in ln], lines
def test_two_builds_of_a_game_without_saves_are_the_same_bytes(project, tmp_path):
    no_saves(project)
    for n in ("one", "two"):
        assert run(project, tmp_path / n)[0] == 0
    assert sha(tmp_path / "one" / "mana_world-game" / "mana_world-game.nes") == sha(tmp_path / "two" / "mana_world-game" / "mana_world-game.nes")
def test_the_flow_rom_of_a_game_without_saves_keeps_the_battery_header_of_the_other_roms(project, tmp_path):
    """Only the flow and game ROMs follow `saves`: the view-only ROM of the same project keeps its header."""
    no_saves(project)
    assert build_project(project, tmp_path / "out", out=io.StringIO(), err=io.StringIO()) == 0
    h = header(next((tmp_path / "out").glob("*/*.nes")))
    assert h[6] == 0x42 and h[8] == 1
# ------------------------------------------------------------------------------------------------ R52.12: the Config_Errors and the warning
def test_a_save_point_in_a_game_whose_saves_is_false_is_a_config_error_for_each_key(project, tmp_path):
    edit(project, "game.yaml", "saves: true\n", "")
    edit(project, "items.yaml", "  - name: mana_potion\n", "  - name: mana_potion\n    save_on_collect: true\n")
    got = errors(project, tmp_path)
    want = "expected no Save_Point in a game whose saves is false (set `saves: true` in config/game.yaml, R52.12), found true"
    assert sorted(e.split(": ", 1)[1] for e in got) == [f"areas[Meadow].save_on_enter: {want}", f"items[mana_potion].save_on_collect: {want}"], got
    assert sorted(e.split(":")[0] for e in got) == ["config/areas.yaml", "config/items.yaml"]
def test_a_boss_and_a_checkpoint_save_point_without_saves_are_config_errors(tmp_path):
    root = REPO_ROOT / "games" / "checkpoint_world"
    proj = tmp_path / "checkpoint_world"
    shutil.copytree(root, proj)
    edit(proj, "game.yaml", "saves: true\n", "")
    areas = proj / "config" / "areas.yaml"
    areas.write_text(areas.read_text().replace("    save_on_enter: true\n", ""))
    got = errors(proj, tmp_path)
    by_field = {e.split(": ", 1)[1].split(": ")[0]: e.split(":")[0] for e in got}
    assert by_field == {"bosses[warden].save_on_defeat": "config/bosses.yaml", "placements[climb_cp].properties.save": "maps/climb.json",
                        "placements[hub_cp].properties.save": "maps/hub.json"}, got
def test_saves_true_with_no_save_point_is_one_warning_and_the_build_goes_on(project, tmp_path):
    edit(project, "areas.yaml", "    save_on_enter: true\n", "")
    code, lines = run(project, tmp_path / "out")
    assert code == 0, lines
    warns = [ln for ln in lines if "saves" in ln]
    assert len(warns) == 1 and warns[0].startswith("warning: config/game.yaml:") and "saves: true and no Save_Point: the game would never write a Save_Record" in warns[0], warns
def test_a_checkpoint_save_property_must_be_a_boolean(tmp_path):
    proj = tmp_path / "checkpoint_world"
    shutil.copytree(REPO_ROOT / "games" / "checkpoint_world", proj)
    p = proj / "maps" / "hub.json"
    doc = json.loads(p.read_text())
    for layer in doc["layers"]:
        for o in layer.get("objects", ()) if layer["type"] == "objectgroup" else ():
            if o.get("class") == "Checkpoint":
                o["properties"] = [{"name": "save", "type": "string", "value": "yes"}]
    p.write_text(json.dumps(doc, indent=1) + "\n")
    got = errors(proj, tmp_path)
    assert len(got) == 1 and got[0].startswith("maps/hub.json:") and "placements[hub_cp].properties.save: expected a boolean (true marks the Checkpoint as a Save_Point, R52.12), found 'yes'" in got[0], got
# ------------------------------------------------------------------------------------------------ the data
def test_every_save_point_on_is_the_bytes_of_before_no_constant_is_generated(project, tmp_path):
    assert run(project, tmp_path / "out")[0] == 0
    h = (tmp_path / "out" / "mana_world-game" / "generated" / "config_generated.h").read_text()
    assert not re.search(r"SAVE_(CHECKPOINT_OFF|BOSS_OFF|AREA_OFF|ITEM)\b", h)
def test_an_area_without_save_on_enter_and_an_item_with_save_on_collect_have_their_constants(project, tmp_path):
    edit(project, "areas.yaml", "    save_on_enter: true\n", "    save_on_enter: false\n")
    edit(project, "items.yaml", "  - name: mana_potion\n", "  - name: mana_potion\n    save_on_collect: true\n")
    edit(project, "game.yaml", "saves: true\n", "saves: true\n")
    code, lines = run(project, tmp_path / "out")
    assert code == 0, lines
    built = tmp_path / "out" / "mana_world-game"
    h = (built / "generated" / "config_generated.h").read_text()
    assert re.search(r"#define SAVE_AREA_OFF\s+1\b", h) and re.search(r"#define SAVE_ITEM\s+1\b", h)
    assert not re.search(r"SAVE_(CHECKPOINT_OFF|BOSS_OFF)\b", h)
def test_the_item_table_flag_bit_1_is_save_on_collect(project):
    edit(project, "items.yaml", "  - name: mana_potion\n", "  - name: mana_potion\n    save_on_collect: true\n")
    sb, errs, ctx = build_sprites_of(project)
    assert not errs.errors
    rows = decode_item_table(emit_item_table(ctx.models, sb.sprite_index))
    names = sorted(["heart", "canteen", "mana_potion", "big_potion", "mana_crystal"])
    flags = {n: r[5] for n, r in zip(names, rows)}
    assert flags == {"big_potion": 0, "canteen": 1, "heart": 0, "mana_crystal": 1, "mana_potion": 0 | 2}, flags      # canteen and mana_crystal are Protected_Items (bit 0)
def blob_with(props):
    w = world([Placement("Checkpoint", "cp", 64, 144, 0, 0, props, "things", 9)])      # task 30: the floor of a 12-row Room is at y 176, so the standing Checkpoint is at y 144 (160 before)
    errors_ = ErrorList()
    checks = check_world(w, errors_)
    assert checks.ok and not errors_.errors
    return emit_room_blob(w, "r", checks)
def test_room_header_byte_20_is_1_for_a_checkpoint_that_is_not_a_save_point():
    assert blob_with({})[20] == 1 and blob_with({"save": False})[20] == 1
    assert blob_with({"save": True})[20] == 0
    assert decode_room_blob(blob_with({}))["checkpoints"] == [(64, 144)]
def test_a_room_without_a_checkpoint_has_byte_20_zero():
    errors_ = ErrorList()
    w = world()
    checks = check_world(w, errors_)
    assert emit_room_blob(w, "r", checks)[20] == 0
def test_a_checkpoint_save_point_changes_only_byte_20(tmp_path):
    a, b = blob_with({"save": True}), blob_with({})
    assert len(a) == len(b) and [i for i in range(len(a)) if a[i] != b[i]] == [20]
# ------------------------------------------------------------------------------------------------ the template game and the slice keep their bytes
TEMPLATE_GAME_SHA256_PREFIX = "68ab0c0b"         # 2026-12 (task 31.8, popup.c: the open draws a whole Tile row a frame: the Engine change forces a new pin); before: 54786df3 2026-12 (oam_build.s span, -D ARENA: one walk of the Sprite list for x and y with biased compares, the lag frame of the mage Boss card closing: the Engine change forces a new pin); before: a83b5e47 task 31.7 (enemy_a.s patrol_wall, -D PATROL_TURN: a Patrol with an asymmetric hitbox keeps its mirrored box flush with the wall at a turn: the Engine change forces a new pin); before: 79d638f7 2026-12: the climb Animation goes on in a Transition_Scroll that a climbing Player left (oam_build.s, -D LADDER; the template has a ladder Metatile): the Engine change forces a new pin; before: 1159932b 2026-12 (task 29.3): popup.c, a Message_Popup in a Non_Scrolling Room writes 32 cells and 8 Attribute_Table bytes, not 33 and 9 (the extra cell and byte went into the other nametable and were never restored): the Engine change forces a new pin; before: 0d59f73c; task 30 (the 48-pixel HUD_Band, 12-row Rooms) and its follow-up Engine fixes of 2026-12 (the Room load turns the NMI on at a vblank, slot 0 of the vertical ring, flow_rows in data bank 1, the shared Attribute byte of a vertical Transition_Scroll, a shorter Physics_Step): the Engine change forces a new pin; before: 71efa17a; 2026-12 (second): task 30, the hit-stop and hit flash, the ladder hooks in the $C000 code area, no hit-stop on a kill, fade.c area bank in assembler; before: 327e962f 2026-12: the game-ROM Engine changes of the mage work (call_bank stack, hazard turn, explosion fix, explosion in bank 8); before: bf915032; task 15F.4: the first pin of the game ROM of games/template (`saves: true`, `save_on_enter` on its Area: every Save_Point it had before the keys existed)
# These ROMs had no pin before this task. They are the bytes of before: with every Save_Point on the Build_Tool writes no new constant, header byte 20 is 0 and no item flag changes (the tests above), and the
# pin of a flow ROM (games/key_world, test_key_items.py, 33e701c8, set in task 15 part B1) that takes the same code held.
@pytest.mark.parametrize("game, prefix", [("template", TEMPLATE_GAME_SHA256_PREFIX)])             # dust_and_iron was retired in the trim of 2026-12
def test_the_template_game_and_the_slice_keep_their_rom_bytes(game, prefix, tmp_path):
    assert build_project(REPO_ROOT / "games" / game, tmp_path / game, out=io.StringIO(), err=io.StringIO(), game=True) == 0
    rom = tmp_path / game / f"{game}-game" / f"{game}-game.nes"
    assert sha(rom).startswith(prefix)
    assert header(rom)[6] == 0x42 and header(rom)[8] == 1
def test_add_saves_keys_restores_the_keys_of_a_project_and_changes_nothing_when_run_again(tmp_path):
    """build_tool/scripts/add_saves_keys.py: on a copy of games/checkpoint_world with every key taken out it writes back the files as they are; a second run changes nothing."""
    import subprocess
    import sys
    tool = REPO_ROOT / "build_tool" / "scripts" / "add_saves_keys.py"
    src = REPO_ROOT / "games" / "checkpoint_world"
    proj = tmp_path / "cw"
    shutil.copytree(src, proj)
    edit(proj, "game.yaml", "saves: true\n", "")
    (proj / "config" / "areas.yaml").write_text((proj / "config" / "areas.yaml").read_text().replace("    save_on_enter: true\n", ""))
    (proj / "config" / "bosses.yaml").write_text((proj / "config" / "bosses.yaml").read_text().replace("    save_on_defeat: true\n", ""))
    for f in (proj / "maps").glob("*.json"):
        text = f.read_text()
        doc = json.loads(text)
        cps = [o for layer in doc["layers"] if layer["type"] == "objectgroup" for o in layer["objects"] if o.get("class") == "Checkpoint"]
        if cps:
            for o in cps:
                o.pop("properties", None)
            f.write_text(json.dumps(doc, indent=1) + ("\n" if text.endswith("\n") else ""))
    for _ in range(2):
        subprocess.run([sys.executable, str(tool), str(proj)], check=True, capture_output=True)
        for f in sorted(p.relative_to(src) for p in src.rglob("*") if p.is_file()):
            assert (proj / f).read_bytes() == (src / f).read_bytes(), f
