"""The single build command (task 6.1; R2.3, R2.6, R2.7, R1.5; design 2.2, 2.4): exit codes, the stage name in the failure output,
output only under build/<project>/, and the Engine directory unchanged (hash before and after)."""
import shutil
import subprocess
import sys

from nesbuild.build import BuildContext, PROJECT_DIRS, build_project, hash_tree, run_stages
from nesbuild.cli import main
from nesbuild.spike import BuildError, ENGINE
from nesbuild.tools import REPO_ROOT

TEMPLATE = REPO_ROOT / "games" / "template"


def test_template_has_the_project_layout():
    for d in PROJECT_DIRS:
        assert (TEMPLATE / d).is_dir(), d


def test_build_of_the_template_exits_zero_and_leaves_the_engine_unchanged(tmp_path, capsys):
    before, game_before = hash_tree(ENGINE), hash_tree(TEMPLATE)
    assert main(["build", str(TEMPLATE), "--build-root", str(tmp_path)]) == 0
    assert hash_tree(ENGINE) == before and hash_tree(TEMPLATE) == game_before
    out = capsys.readouterr().out
    assert "stage 1/2: prepare" in out and "stage 2/2: load" in out
    assert (tmp_path / "template" / "stages.txt").read_text() == "prepare\nload\n"
    assert [p.name for p in tmp_path.iterdir()] == ["template"]          # nothing else was written there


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
    good = subprocess.run([sys.executable, "-m", "nesbuild", "build", str(TEMPLATE), "--build-root", str(tmp_path)], capture_output=True, text=True)
    assert good.returncode == 0, good.stderr
    bad = subprocess.run([sys.executable, "-m", "nesbuild", "build", str(tmp_path / "none"), "--build-root", str(tmp_path)], capture_output=True, text=True)
    assert bad.returncode == 1 and "stage 'prepare'" in bad.stderr


def test_hash_tree_detects_a_change(tmp_path):
    (tmp_path / "a.txt").write_text("one")
    h = hash_tree(tmp_path)
    (tmp_path / "a.txt").write_text("two")
    assert hash_tree(tmp_path) != h
