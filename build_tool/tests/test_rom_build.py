"""Task 7.9, part A: the ROM stages of the build command (pipeline, compile, link, rom; R2.3 to R2.6, R2.8, R5.3, R9.1; design 2.2, 2.3, 2.4).
Most ROMs here are built from a complete fixture game (rom_project.py); part B adds the tests of games/template itself (the end of this file).
Needs cc65 like the spike build tests."""
from __future__ import annotations

import hashlib
import re
import shutil
import sys
from pathlib import Path

import pytest

from nesbuild import rom as romlib
from nesbuild import spike
from nesbuild.banks import Plan, Table, pack
from nesbuild.build import STAGES, build_project, hash_tree
from nesbuild.cli import main
from nesbuild.diagnostics import ErrorList
from nesbuild.tools import REPO_ROOT
from rom_project import ROM_NAME, write_rom_project


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def roms(root: Path) -> list[Path]:
    return sorted(root.rglob("*.nes"))


# ------------------------------------------------------------------------------------------------ R2.4: the same ROM twice

def test_two_builds_of_the_fixture_game_give_the_same_rom_sha256(tmp_path):
    a = write_rom_project(tmp_path / "a" / "game")
    b = write_rom_project(tmp_path / "b" / "deeper" / "other_directory_name")        # another path and another directory name
    assert build_project(a, tmp_path / "build-a") == 0
    assert build_project(b, tmp_path / "build-b") == 0
    rom_a, rom_b = tmp_path / "build-a" / "game" / f"{ROM_NAME}.nes", tmp_path / "build-b" / "other_directory_name" / f"{ROM_NAME}.nes"
    assert sha256(rom_a) == sha256(rom_b)
    for name in ("tables.map", "tables.lbl", f"{ROM_NAME}.lbl"):         # the ld65 map lists the host path of every object file, so it is not compared
        assert (tmp_path / "build-a" / "game" / name).read_bytes() == (tmp_path / "build-b" / "other_directory_name" / name).read_bytes(), name


def test_the_rom_is_an_ines_file_with_the_tables_at_the_addresses_of_the_map_file(tmp_path):
    game = write_rom_project(tmp_path / "game")
    assert build_project(game, tmp_path / "build") == 0
    out = tmp_path / "build" / "game"
    rom = (out / f"{ROM_NAME}.nes").read_bytes()
    assert rom[:4] == b"NES\x1a" and rom[4] == 8 and rom[5] == 2 and (rom[6] >> 4) == 4        # 16 banks of 8 KB, two CHR units, mapper 4
    assert len(rom) == 16 + 16 * 8192 + 2 * 8192
    tables = {m[1]: (int(m[2]), int(m[3], 16), int(m[4])) for m in re.finditer(r"^table (\S+) PRG(\d+) \$([0-9A-F]+) (\d+)$",
                                                                                (out / "tables.map").read_text(), re.M)}
    assert {"room.start", "room.hall", "room_dir", "area_table", "metatile_table"} <= tables.keys()
    for name, (bank, address, size) in tables.items():
        data = (out / "data" / f"{name.replace('.', '_')}.bin").read_bytes()
        offset = 16 + bank * 8192 + (address & 0x1FFF)
        assert rom[offset:offset + size] == data == data[:size], name
    labels = (out / f"{ROM_NAME}.lbl").read_text()
    assert re.search(r"^al 00D006 \._area_table$", labels, re.M) or "._area_table" in labels
    assert "._viewer_state" in labels and "._viewer_frames" in labels


def test_the_build_prints_the_limit_report_after_a_successful_build(tmp_path, capsys):
    game = write_rom_project(tmp_path / "game")
    assert build_project(game, tmp_path / "build") == 0
    out = capsys.readouterr().out
    assert out.index("Physics_Report") < out.index("Limit_Report") < out.index("ROM written")
    assert "PRG bank 8" in out and "PRG banks" in out                            # the ROM rows come from the packer's result


# ------------------------------------------------------------------------------------------------ R2.6: a failing stage

def engine_copy(tmp_path, monkeypatch, *edits):
    """A copy of the Engine with edits (file in engine/src, old text, new text), used instead of the real one by the ROM stages."""
    copy = tmp_path / "engine"
    shutil.copytree(REPO_ROOT / "engine", copy)
    for file, old, new in edits:
        path = copy / "src" / file
        text = path.read_text()
        assert old in text, f"{file} has no {old!r}"
        path.write_text(text.replace(old, new, 1))
    monkeypatch.setattr(spike, "ENGINE", copy)


def break_prepare(game, build, tmp_path, monkeypatch):
    return game / "out"                                              # the output directory inside the Game_Project


def break_load(game, build, tmp_path, monkeypatch):
    path = game / "config" / "enemies.yaml"
    path.write_text(path.read_text().replace("health: 3", "health: 0", 1))


def break_pipeline(game, build, tmp_path, monkeypatch):
    (game / "config" / "metatiles.yaml").unlink()


def break_compile(game, build, tmp_path, monkeypatch):
    engine_copy(tmp_path, monkeypatch, ("viewer.c", "ppu_mask = 0;", "ppu_mask = ;"))


def break_link(game, build, tmp_path, monkeypatch):
    engine_copy(tmp_path, monkeypatch, ("viewer.c", "ppu_mask = 0;", "nowhere_to_be_found();"), ("viewer.c", "void main(void)", "void nowhere_to_be_found(void);\nvoid main(void)"))


def break_rom(game, build, tmp_path, monkeypatch):
    real = romlib.link

    def link_and_damage(out_dir, objects, config, image, map_file, labels):
        real(out_dir, objects, config, image, map_file, labels)
        data = bytearray(image.read_bytes())
        data[16 + 8 * 8192 + 5] ^= 0xFF                              # a byte of the first Room blob in PRG bank 8
        image.write_bytes(bytes(data))

    monkeypatch.setattr(romlib, "link", link_and_damage)


@pytest.mark.parametrize("stage, breaker", [("prepare", break_prepare), ("load", break_load), ("pipeline", break_pipeline),
                                            ("compile", break_compile), ("link", break_link), ("rom", break_rom)])
def test_a_failing_stage_names_itself_exits_non_zero_and_leaves_no_rom(stage, breaker, tmp_path, monkeypatch, capsys):
    game = write_rom_project(tmp_path / "work" / "game")
    build = tmp_path / "build"
    build_root = breaker(game, build, tmp_path, monkeypatch) or build
    assert main(["build", str(game), "--build-root", str(build_root)]) != 0
    err = capsys.readouterr().err
    assert f"build failed at stage '{stage}'" in err, err
    assert not roms(tmp_path / "work") and not roms(build_root) and not roms(build)
    assert not list(Path(build_root).rglob("stages.txt"))                    # a failed build writes no stage list either


def test_a_failing_build_removes_the_rom_of_an_earlier_build(tmp_path):
    game = write_rom_project(tmp_path / "game")
    assert build_project(game, tmp_path / "build") == 0
    assert roms(tmp_path / "build")
    (game / "config" / "metatiles.yaml").unlink()
    assert build_project(game, tmp_path / "build") == 1
    assert not roms(tmp_path / "build")


def test_the_stage_names_are_in_the_documented_order():
    assert [n for n, _ in STAGES] == ["prepare", "load", "pipeline", "compile", "link", "rom"]


def test_a_game_without_a_tileset_png_fails_in_the_pipeline_stage_and_names_the_file(tmp_path, capsys):
    game = write_rom_project(tmp_path / "game")
    (game / "graphics" / "town.png").unlink()
    assert build_project(game, tmp_path / "build") == 1
    err = capsys.readouterr().err
    assert "build failed at stage 'pipeline'" in err and "graphics/town.png" in err


# ------------------------------------------------------------------------------------------------ the link configuration

def norm(line: str) -> str:
    return re.sub(r"\s+", " ", line.split("#")[0]).strip()


def test_the_generated_link_configuration_keeps_the_spike_layout_for_everything_but_the_prg_and_chr_sizes(tmp_path):
    game = write_rom_project(tmp_path / "game")
    assert build_project(game, tmp_path / "build") == 0
    generated = {norm(l) for l in (tmp_path / "build" / "game" / "link.cfg").read_text().splitlines()}
    spike_lines = {norm(l) for l in (REPO_ROOT / "engine" / "cfg" / "mmc3_spike.cfg").read_text().splitlines()}
    own = {l for l in spike_lines if l.startswith(("PRGC:", "CHR:"))}         # the two areas that depend on the size of the ROM
    assert own and (spike_lines - own) - {""} <= generated, sorted(((spike_lines - own) - {""}) - generated)


# ------------------------------------------------------------------------------------------------ the packer with the Engine's CHR

def test_chr_tables_start_after_the_engines_own_chr():
    plan = Plan(prg_banks=16, reserved_banks=tuple(range(8)), chr_base=0x2000)
    result = pack([Table("area0_chr", bytes(100), "chr", "config/areas.yaml"), Table("area1_chr", bytes(1500), "chr", "config/areas.yaml")], plan, ErrorList())
    assert [(p.name, p.address, p.bank) for p in result.placed] == [("area0_chr", 0x2000, 8), ("area1_chr", 0x2800, 10)]     # task 13.8: area<i>_chr starts on a 2 KB boundary (R0 and R1 are 2 KB banks)


def test_chr_base_must_be_a_multiple_of_1024_inside_the_chr_size():
    for bad in (100, 0x2000 + 1, 256 * 1024):
        with pytest.raises(ValueError, match="chr_base"):
            Plan(chr_base=bad)


# ------------------------------------------------------------------------------------------------ part B: games/template
TEMPLATE = REPO_ROOT / "games" / "template"
SCRIPTS = REPO_ROOT / "build_tool" / "scripts"


def test_the_template_rom_is_the_same_in_two_builds_from_two_directories(tmp_path):
    """R2.4: copy the template to two places with different names and build both; the ROMs are byte-identical."""
    a, b = tmp_path / "a" / "template", tmp_path / "b" / "deeper" / "another_name"
    shutil.copytree(TEMPLATE, a)
    shutil.copytree(TEMPLATE, b)
    assert build_project(a, tmp_path / "build-a") == 0 and build_project(b, tmp_path / "build-b") == 0
    assert sha256(tmp_path / "build-a" / "template" / "template.nes") == sha256(tmp_path / "build-b" / "another_name" / "template.nes")


def test_the_template_has_one_room_of_each_room_type_in_the_order_of_areas_yaml(tmp_path):
    from nesbuild.build import BuildContext, stage_load
    ctx = BuildContext(project=TEMPLATE, out_dir=tmp_path)
    stage_load(ctx)
    assert [(n, ctx.rooms[n].room_type) for n in ("start", "climb", "hub")] == [
        ("start", "Horizontal_Scrolling"), ("climb", "Vertical_Scrolling"), ("hub", "Non_Scrolling")]
    areas = ctx.models["areas.yaml"]["areas"]
    assert [a["rooms"] for a in areas] == [["start", "climb", "hub"]]              # Room 0, Room 1, Room 2 (R5.8)


@pytest.mark.parametrize("width, height", [(32, 26), (100, 120), (256, 240)])
def test_a_second_game_project_with_other_room_sizes_builds_with_no_change_in_the_engine(width, height, tmp_path, capsys):
    """R1.3, R2.5: a copy of the template whose Rooms have other legal sizes builds through all six stages, and engine/ is byte-identical after."""
    sys.path.insert(0, str(SCRIPTS))
    try:
        import make_template
    finally:
        sys.path.remove(str(SCRIPTS))
    game = tmp_path / "second_game"
    shutil.copytree(TEMPLATE, game)
    make_template.write_maps(game, width, height)
    before = hash_tree(spike.ENGINE)
    assert main(["build", str(game), "--build-root", str(tmp_path / "build")]) == 0
    assert hash_tree(spike.ENGINE) == before
    err = capsys.readouterr().err
    assert [ln for ln in err.splitlines() if ln.startswith("warning:") and "famistudio_update" not in ln] == []     # no Room warning
    rom = tmp_path / "build" / "second_game" / "template.nes"
    assert rom.read_bytes()[:4] == b"NES\x1a"

# ------------------------------------------------------------------------------------------------ part C: the Room loader's inputs
def test_game_data_s_defines_the_number_of_rooms_as_an_absolute_symbol(tmp_path):
    game = write_rom_project(tmp_path / "game")
    assert build_project(game, tmp_path / "build") == 0
    text = (tmp_path / "build" / "game" / "game_data.s").read_text()
    assert ".export _room_count: absolute" in text and re.search(r"^_room_count = 2\b", text, re.M)      # the fixture has Rooms start and hall


def test_the_hud_bank_of_the_rom_is_the_converted_hud_png_with_the_two_stripe_tiles_at_the_end(tmp_path):
    assert build_project(REPO_ROOT / "games" / "template", tmp_path / "build") == 0
    out = tmp_path / "build" / "template"
    hud = (out / "data" / "hud_chr.bin").read_bytes()
    assert len(hud) == 2048 and hud[33 * 16:34 * 16] != bytes(16)                    # Tile 33 is the letter A
    rom = (out / "template.nes").read_bytes()
    chr_start = 16 + 16 * 8192
    assert rom[chr_start:chr_start + 0x7E * 16] == hud[:0x7E * 16]
    assert rom[chr_start + 0x7E * 16:chr_start + 0x80 * 16] == bytes([0xFF] * 8 + [0] * 8 + [0xFF] * 16)       # stripe tiles: colour 1 and colour 3


def test_a_game_whose_hud_png_is_missing_gets_a_blank_hud_bank(tmp_path):
    assert romlib.hud_chr_bytes(tmp_path, {"hud.yaml": {"graphics": "graphics/none.png"}}, ErrorList()) == bytes(2048)
    assert romlib.hud_chr_bytes(tmp_path, {}, ErrorList()) == bytes(2048)
