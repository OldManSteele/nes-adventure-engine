"""Task 4.4: failure artifacts (harness/artifacts.py, harness/pytest_artifacts.py) and the state file of the hash tool.
Host tests: no emulator. A real failing test is run in a subprocess (pytester) and its artifact directory is read back."""
import json
import os
import subprocess
import sys
from pathlib import Path
import pytest
from harness import artifacts, parse_recording
from harness.generator import generate
from harness.runner import RunResult
from harness.statehash import StateHashError, StateRecord, compare, format_state, parse_state

pytest_plugins = ["pytester"]
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
RECORD = StateRecord(["pad", "player"], [[0, 0], [1, 2], [1, 4]])


# ---- the state file (the shared per-frame hash tool) ----
def test_state_file_round_trips_and_lists_one_hash_per_frame():
    text = format_state(RECORD)
    lines = text.splitlines()
    assert lines[0] == "# fields: pad,player"
    assert len(lines) == 1 + 3
    assert lines[1].split()[0] == f"{RECORD.hashes[0]:08X}"
    back = parse_state(text, "mem")
    assert back.names == RECORD.names and back.frames == RECORD.frames and back.hashes == RECORD.hashes


def test_state_file_with_a_wrong_hash_is_rejected_with_the_frame():
    lines = format_state(RECORD).splitlines()
    lines[2] = "DEADBEEF " + lines[2].split(" ", 1)[1]
    with pytest.raises(StateHashError) as e:
        parse_state("\n".join(lines), "mem")
    assert str(e.value) == f"mem:3: the hash DEADBEEF is not the hash of this frame's fields ({RECORD.hashes[1]:08X})"


@pytest.mark.parametrize("text,reason", [
    ("", "mem: empty state file (no '# fields:' line)"),
    ("0000 1,2\n", "mem:1: the first line must be '# fields: <names>'"),
    ("# fields: a,b\nFFFFFFFF 1\n", "mem:2: 1 values but the file names 2 fields (a,b)"),
    ("# fields: a\nzz 1\n", "mem:2: 'zz' is not a hash (8 hex digits)"),
    ("# fields: a\nFFFFFFFF x\n", "mem:2: 'x' is not a whole number"),
])
def test_malformed_state_file_gives_the_exact_error(text, reason):
    with pytest.raises(StateHashError) as e:
        parse_state(text, "mem")
    assert str(e.value) == reason


def test_compare_command_reports_the_first_differing_frame(tmp_path):
    other = StateRecord(["pad", "player"], [[0, 0], [1, 2], [1, 5]])
    a, b = tmp_path / "a.state", tmp_path / "b.state"
    a.write_text(format_state(RECORD))
    b.write_text(format_state(other))
    p = subprocess.run([sys.executable, "-m", "harness", "compare", str(a), str(a)], cwd=HARNESS_DIR, capture_output=True, text=True)
    assert p.returncode == 0 and p.stdout.strip() == "identical: 3 frames, hash 0x%08X" % RECORD.final_hash
    p = subprocess.run([sys.executable, "-m", "harness", "compare", str(a), str(b)], cwd=HARNESS_DIR, capture_output=True, text=True)
    assert p.returncode == 1
    assert p.stdout.strip() == "differ: " + compare(RECORD, other)
    assert "differ at frame 3" in p.stdout and "player 4 vs 5" in p.stdout


# ---- save_artifacts: what is in the directory ----
def sample_run():
    cpu = bytes(range(256)) * 8
    return RunResult(1, passed=["a"], failed=["Player position: frame 60"], info={"frames": "3"}, recording=[0, 1, 1],
                     ram={"cpu_end": cpu, "cpu_fail": bytes(2048), "prg_end": b"\x55" * 8192, "fail_frame": 2})


def test_artifacts_hold_recording_ram_and_failure_text(tmp_path):
    run = sample_run()
    run.info.update({"session_fields": "pad,player"})
    for n, row in enumerate(RECORD.frames, start=1):
        run.info[f"sf{n}"] = ",".join(map(str, row))
    d = artifacts.save_artifacts("tests/x.py::test_y[a b]", failure_text="assert 1 == 2", run=run, root=tmp_path)
    assert d == tmp_path / artifacts.safe_name("tests/x.py::test_y[a b]") and d.parent == tmp_path
    assert sorted(p.name for p in d.iterdir()) == ["failure.txt", "ram_cpu.bin", "ram_cpu_at_first_failure.bin", "ram_prg.bin",
                                                   "recording.txt", "state.txt"]
    assert parse_recording(d / "recording.txt") == [0, 1, 1]
    assert (d / "ram_cpu.bin").read_bytes() == run.ram["cpu_end"] and len(run.ram["cpu_end"]) == 2048
    assert (d / "ram_cpu_at_first_failure.bin").read_bytes() == bytes(2048)
    assert (d / "ram_prg.bin").read_bytes() == b"\x55" * 8192
    assert parse_state((d / "state.txt").read_text(), "state.txt").hashes == RECORD.hashes
    text = (d / "failure.txt").read_text()
    assert "test: tests/x.py::test_y[a b]" in text and "assert 1 == 2" in text and "FAIL Player position: frame 60" in text
    assert "first failure at frame: 2" in text and "ram_cpu.bin: 2048 bytes" in text


def test_artifacts_of_a_host_test_hold_the_failure_text_and_the_generator_seed(tmp_path):
    spec = artifacts.GenSpec(seed=31, profile="hold", frames=90)
    d = artifacts.save_artifacts("t::host", failure_text="boom", generated=[spec], root=tmp_path)
    assert sorted(p.name for p in d.iterdir()) == ["failure.txt", "generator.txt", "recording.txt"]
    assert (d / "generator.txt").read_text() == ("generator=1\nseed=31\nprofile=hold\nframes=90\n"
                                                 "reproduce: python -m harness generate --seed 31 --frames 90 --profile hold --out recording.txt\n")
    assert parse_recording(d / "recording.txt") == generate(31, 90, "hold")      # the seed alone gives the recording


def test_a_run_without_ram_writes_no_ram_files(tmp_path):
    run = RunResult(1, failed=["x"], recording=[0])
    d = artifacts.save_artifacts("t::noram", failure_text="f", run=run, root=tmp_path)
    assert sorted(p.name for p in d.iterdir()) == ["failure.txt", "recording.txt"]


def test_safe_name_is_a_short_single_directory_name():
    n = artifacts.safe_name("test_harness/tests/test_a.py::test_b[x/y z-\u00e9]" + "q" * 300)
    assert "/" not in n and " " not in n and len(n) <= 120 and n == artifacts.safe_name("test_harness/tests/test_a.py::test_b[x/y z-\u00e9]" + "q" * 300)
    assert artifacts.safe_name("a::b") != artifacts.safe_name("a/b")                # different ids stay different


def test_artifact_root_follows_the_environment(monkeypatch, tmp_path):
    monkeypatch.delenv("HARNESS_ARTIFACT_DIR", raising=False)
    assert artifacts.artifact_root() == REPO / "build" / "test-artifacts"
    monkeypatch.setenv("HARNESS_ARTIFACT_DIR", str(tmp_path))
    assert artifacts.artifact_root() == tmp_path


# ---- the pytest plugin: a failing test leaves its artifacts, a passing test leaves nothing ----
CONFTEST = f"""
import sys
sys.path.insert(0, {str(HARNESS_DIR)!r})
pytest_plugins = ["harness.pytest_artifacts"]
"""
INNER = """
from harness import artifacts
from harness.generator import generate
from harness.runner import RunResult

def test_passes():
    generate(1, 10, "walk")

def test_fails_with_a_generated_sequence():
    frames = generate(4242, 60, "mix")
    artifacts.note_run(RunResult(1, failed=["boom"], recording=frames, ram={"cpu_end": bytes(2048)}))
    assert frames == [], "the sequence is not empty"

def test_fails_on_host_only():
    assert 1 + 1 == 3
"""


def test_a_failing_test_saves_its_artifacts_and_a_passing_test_saves_none(pytester, tmp_path, monkeypatch):
    monkeypatch.setenv("HARNESS_ARTIFACT_DIR", str(tmp_path / "art"))
    pytester.makeconftest(CONFTEST)
    pytester.makepyfile(test_inner=INNER)
    result = pytester.runpytest_subprocess("-q", "-p", "no:cacheprovider")
    result.assert_outcomes(passed=1, failed=2)
    dirs = sorted(p.name for p in (tmp_path / "art").iterdir())
    assert len(dirs) == 2, dirs
    gen = next(tmp_path / "art" / d for d in dirs if "generated_sequence" in d)
    assert sorted(p.name for p in gen.iterdir()) == ["failure.txt", "generator.txt", "ram_cpu.bin", "recording.txt"]
    assert parse_recording(gen / "recording.txt") == generate(4242, 60, "mix")
    assert "seed=4242" in (gen / "generator.txt").read_text() and (gen / "ram_cpu.bin").stat().st_size == 2048
    assert "the sequence is not empty" in (gen / "failure.txt").read_text()
    host = next(tmp_path / "art" / d for d in dirs if "host_only" in d)
    assert sorted(p.name for p in host.iterdir()) == ["failure.txt"]
    assert "assert (1 + 1) == 3" in (host / "failure.txt").read_text() or "1 + 1 == 3" in (host / "failure.txt").read_text()
    assert "artifacts: " in result.stdout.str()                                    # the report says where they are


def test_the_ci_workflow_uploads_the_artifact_directory_when_the_job_fails():
    import yaml
    steps = yaml.safe_load((REPO / ".github" / "workflows" / "ci.yml").read_text())["jobs"]["test"]["steps"]
    (upload,) = [s for s in steps if str(s.get("uses", "")).startswith("actions/upload-artifact@")]
    assert upload["if"] == "failure()" and upload["with"]["path"] == "build/test-artifacts"
    assert upload["with"]["if-no-files-found"] == "ignore"
    assert steps.index(upload) > max(i for i, s in enumerate(steps) if s.get("name") == "Run CI script")
# ---- the artifact directory is cleared at the start of a session ----
def test_clear_empties_the_directory_but_keeps_it(tmp_path):
    art = tmp_path / "art"
    (art / "old_test-1234" / "sub").mkdir(parents=True)
    (art / "old_test-1234" / "failure.txt").write_text("x")
    (art / "stray.txt").write_text("y")
    assert artifacts.clear_artifact_root(art) == art.resolve()
    assert art.is_dir() and list(art.iterdir()) == []
def test_clear_does_nothing_when_the_directory_does_not_exist(tmp_path):
    assert artifacts.clear_artifact_root(tmp_path / "none") is None
    assert not (tmp_path / "none").exists()
def test_clear_never_follows_a_link_out_of_the_directory(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep.txt").write_text("k")
    art = tmp_path / "art"
    art.mkdir()
    (art / "link").symlink_to(outside, target_is_directory=True)
    artifacts.clear_artifact_root(art)
    assert list(art.iterdir()) == [] and (outside / "keep.txt").read_text() == "k"
@pytest.mark.parametrize("path", [Path("/"), Path.home(), REPO, REPO.parent])
def test_clear_refuses_a_directory_that_holds_the_repository_or_the_home(path):
    with pytest.raises(ValueError, match="refusing to clear"):
        artifacts.clear_artifact_root(path)
def test_a_session_clears_old_artifacts_of_its_directory_only_and_keeps_its_own(pytester, tmp_path, monkeypatch):
    art, other = tmp_path / "art", tmp_path / "other"
    (art / "earlier_run-1").mkdir(parents=True)
    (art / "earlier_run-1" / "failure.txt").write_text("old")
    other.mkdir()
    (other / "keep.txt").write_text("not ours")
    monkeypatch.setenv("HARNESS_ARTIFACT_DIR", str(art))
    pytester.makeconftest(f"import sys\nsys.path.insert(0, {str(HARNESS_DIR)!r})\npytest_plugins = ['harness.pytest_artifacts']\n")
    pytester.makepyfile(test_inner="def test_fails():\n    assert 1 + 1 == 3\n")
    result = pytester.runpytest_subprocess("-q", "-p", "no:cacheprovider")
    result.assert_outcomes(failed=1)
    names = [p.name for p in art.iterdir()]
    assert len(names) == 1 and "test_fails" in names[0]                      # the old folder is gone, this run's is there
    assert (other / "keep.txt").read_text() == "not ours"
