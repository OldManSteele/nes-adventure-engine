"""The single build command (task 6.1; R2.3, R2.6, R2.7, R1.5; design 2.2, 2.4): exit codes, the stage name in the failure output,
output only under build/<project>/, and the Engine directory unchanged (hash before and after)."""
import json
import shutil
import subprocess
import sys

from nesbuild.build import BuildContext, PROJECT_DIRS, STAGES, build_project, hash_tree, run_stages
from rom_project import ROM_NAME, write_rom_project
from nesbuild.cli import main
from nesbuild.spike import BuildError, ENGINE
from nesbuild.tools import REPO_ROOT

TEMPLATE = REPO_ROOT / "games" / "template"


def test_template_has_the_project_layout():
    for d in PROJECT_DIRS:
        assert (TEMPLATE / d).is_dir(), d


STAGE_NAMES = ["prepare", "load", "pipeline", "compile", "link", "rom"]       # task 7.9, part A


def test_the_stage_list_is_the_six_stages_in_order():
    assert [name for name, _ in STAGES] == STAGE_NAMES


def test_build_of_a_complete_game_exits_zero_writes_the_rom_and_leaves_the_engine_unchanged(tmp_path, capsys):
    """The ROM comes from a complete fixture game: games/template has too few config files for a ROM until part B of task 7.9."""
    game = write_rom_project(tmp_path / "work" / "game")
    build = tmp_path / "build"
    before, game_before = hash_tree(ENGINE), hash_tree(game)
    assert main(["build", str(game), "--build-root", str(build)]) == 0
    assert hash_tree(ENGINE) == before and hash_tree(game) == game_before
    out = capsys.readouterr().out
    assert all(f"stage {i}/6: {name}" in out for i, name in enumerate(STAGE_NAMES, 1))
    assert (build / "game" / "stages.txt").read_text() == "".join(f"{n}\n" for n in STAGE_NAMES)
    assert [p.name for p in build.iterdir()] == ["game"]                       # nothing else was written there
    rom = build / "game" / f"{ROM_NAME}.nes"
    assert rom.read_bytes()[:4] == b"NES\x1a" and f"ROM written: {rom}" in out and "Limit_Report" in out
    assert [p.name for p in (build / "game").glob("*.nes")] == [rom.name]       # one iNES file


def test_the_template_builds_through_all_six_stages_to_a_rom(tmp_path, capsys):
    """Task 7.9, part B: games/template is a complete game. The build writes template.nes, prints no warning but the audio measurement one."""
    before = hash_tree(ENGINE)
    assert main(["build", str(TEMPLATE), "--build-root", str(tmp_path)]) == 0
    assert hash_tree(ENGINE) == before
    captured = capsys.readouterr()
    assert all(f"stage {i}/6: {name}" in captured.out for i, name in enumerate(STAGE_NAMES, 1))
    rom = tmp_path / "template" / "template.nes"
    assert rom.read_bytes()[:4] == b"NES\x1a" and f"ROM written: {rom}" in captured.out
    warnings = [ln for ln in captured.err.splitlines() if ln.startswith("warning:")] or [ln for ln in captured.out.splitlines() if ln.startswith("warning:")]
    assert warnings == []                                                          # task 14.1: audio/song_limits.json holds the measurement of the one track


def test_a_real_build_prints_the_room_warnings_and_a_clean_one_prints_none(tmp_path, capsys):
    """Stage 3 copies the warnings of the Room checks into the build's warning output, in the same format as the others (found in task 9.6)."""
    game = tmp_path / "game"
    shutil.copytree(TEMPLATE, game)
    assert main(["build", str(game), "--build-root", str(tmp_path / "b0")]) == 0
    clean = [ln for ln in capsys.readouterr().err.splitlines() if ln.startswith("warning:")]
    assert clean == []                                                           # task 14.1: the template has its audio/song_limits.json
    path = game / "maps" / "start.json"
    doc = json.loads(path.read_text())
    east = next(o for layer in doc["layers"] for o in layer.get("objects", []) if o.get("name") == "east" and o.get("class") == "Doorway")
    assert (east["x"], east["width"]) == (760, 8)
    east["x"], east["width"] = 752, 16                                            # 16 pixels deep, flush with the right edge: R11.21 warns (the rule is 8)
    path.write_text(json.dumps(doc))
    assert main(["build", str(game), "--build-root", str(tmp_path / "b1")]) == 0
    warnings = [ln for ln in capsys.readouterr().err.splitlines() if ln.startswith("warning:")]
    depth = [w for w in warnings if "doorways[east]" in w]
    assert len(warnings) == 1 and len(depth) == 1
    assert depth[0].startswith("warning: maps/start.json:") and "expected a trigger region 8 pixels deep and flush with the right edge" in depth[0]
    assert "found depth 16 pixels, 0 pixels from the right edge" in depth[0]
def test_the_build_reads_audio_song_limits_json_of_the_project(tmp_path, capsys):
    """Task 14.1 part E: with audio/song_limits.json (the harness song_limit measurement) the build prints no `not measured` warning and the Limit_Report shows the figure;
    without it, one warning; a file that does not parse is a Config_Error of the pipeline stage."""
    game = tmp_path / "game"
    shutil.copytree(TEMPLATE, game)
    assert main(["build", str(game), "--build-root", str(tmp_path / "b0")]) == 0
    out = capsys.readouterr()
    assert [ln for ln in out.err.splitlines() if ln.startswith("warning:")] == [] and "track theme: 2915 of 3700 cycles at pattern 0, row 0" in out.out
    (game / "audio" / "song_limits.json").unlink()
    assert main(["build", str(game), "--build-root", str(tmp_path / "b1")]) == 0
    out = capsys.readouterr()
    warnings = [ln for ln in out.err.splitlines() if ln.startswith("warning:")]
    assert len(warnings) == 1 and "tracks[theme]" in warnings[0] and "track theme: not measured" in out.out
    (game / "audio" / "song_limits.json").write_text("{not json")
    assert main(["build", str(game), "--build-root", str(tmp_path / "b2")]) != 0
    assert "song_limits.json:1: tracks: expected" in capsys.readouterr().err
def test_missing_directory_fails_at_the_load_stage(tmp_path, capsys):
    game = tmp_path / "game"
    shutil.copytree(TEMPLATE, game)
    shutil.rmtree(game / "hooks")
    before = hash_tree(ENGINE)
    assert main(["build", str(game), "--build-root", str(tmp_path / "b")]) == 1
    err = capsys.readouterr().err
    assert "build failed at stage 'load'" in err and "hooks" in err
    assert hash_tree(ENGINE) == before


def test_failure_names_the_stage_and_the_reason(tmp_path, capsys):
    game = tmp_path / "game"
    shutil.copytree(TEMPLATE, game)
    shutil.rmtree(game / "hooks")
    main(["build", str(game), "--build-root", str(tmp_path / "b")])
    err = capsys.readouterr().err
    assert err.startswith("build failed at stage 'load': ") and "missing directories: hooks" in err


def test_not_a_directory_fails_at_prepare(tmp_path, capsys):
    assert main(["build", str(tmp_path / "nothing"), "--build-root", str(tmp_path / "b")]) == 1
    assert "build failed at stage 'prepare'" in capsys.readouterr().err


def test_output_directory_inside_the_engine_is_refused(capsys):
    before = hash_tree(ENGINE)
    assert main(["build", str(TEMPLATE), "--build-root", str(ENGINE)]) == 1
    err = capsys.readouterr().err
    assert "build failed at stage 'prepare'" in err and "inside the Engine directory" in err
    assert hash_tree(ENGINE) == before


def test_output_directory_inside_the_game_project_is_refused(tmp_path, capsys):
    game = tmp_path / "game"
    shutil.copytree(TEMPLATE, game)
    assert main(["build", str(game), "--build-root", str(game)]) == 1
    assert "inside the Game_Project directory" in capsys.readouterr().err


def test_runner_stops_at_the_first_failing_stage(tmp_path, capsys):
    ran = []

    def ok(name):
        return name, lambda ctx: ran.append(name)

    def bad(ctx):
        raise BuildError("second", "the reason")

    ctx = BuildContext(project=tmp_path, out_dir=tmp_path / "o")
    assert run_stages([ok("first"), ("second", bad), ok("third")], ctx) == 1
    assert ran == ["first"] and ctx.done == ["first"]
    cap = capsys.readouterr()
    assert "stage 2/3: second" in cap.out and "stage 3/3" not in cap.out
    assert cap.err == "build failed at stage 'second': the reason\n"


def test_unexpected_exception_in_a_stage_still_stops_and_names_the_stage(tmp_path, capsys):
    def boom(ctx):
        raise KeyError("x")

    assert run_stages([("explode", boom)], BuildContext(tmp_path, tmp_path)) == 1
    assert "build failed at stage 'explode': KeyError" in capsys.readouterr().err


def test_failed_build_writes_no_stage_list(tmp_path):
    game = tmp_path / "game"
    shutil.copytree(TEMPLATE, game)
    shutil.rmtree(game / "maps")
    assert build_project(game, tmp_path / "b") == 1
    assert not (tmp_path / "b" / "game" / "stages.txt").exists()


def test_command_line_exit_codes(tmp_path):
    """The real command, as a user runs it: python -m nesbuild build <project>."""
    game = write_rom_project(tmp_path / "work" / "game")
    good = subprocess.run([sys.executable, "-m", "nesbuild", "build", str(game), "--build-root", str(tmp_path / "b")], capture_output=True, text=True)
    assert good.returncode == 0, good.stderr
    assert (tmp_path / "b" / "game" / f"{ROM_NAME}.nes").is_file()
    bad = subprocess.run([sys.executable, "-m", "nesbuild", "build", str(tmp_path / "none"), "--build-root", str(tmp_path)], capture_output=True, text=True)
    assert bad.returncode == 1 and "stage 'prepare'" in bad.stderr


def test_hash_tree_detects_a_change(tmp_path):
    (tmp_path / "a.txt").write_text("one")
    h = hash_tree(tmp_path)
    (tmp_path / "a.txt").write_text("two")
    assert hash_tree(tmp_path) != h
