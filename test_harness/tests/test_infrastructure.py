"""Task 4.4: the shared test infrastructure on the emulator: fixtures in a harness test, a seed that reproduces an injected fault,
the RAM dump of a failing run, and the `harness hash` / `harness compare` commands. See docs/engineering-notes/task-04/4.4-shared-test-infrastructure.md."""
import subprocess
import sys
from pathlib import Path
import pytest
from harness import artifacts, fixtures, load_symbols, parse_recording, run_rom
from harness.cli import DEFAULT_SCRIPT
from harness.generator import generate
from harness.statehash import compare, parse_state, record_from_info

HARNESS_DIR = Path(__file__).resolve().parents[1]
LUA_DIR = HARNESS_DIR / "lua"
pytestmark = pytest.mark.emulator
pytest_plugins = ["pytester"]
SEED, FRAMES, PROFILE = 4401, 240, "mix"
FAULT_FRAME = 100


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    from nesbuild.spike import build_spike
    out = build_spike(tmp_path_factory.mktemp("infra"))
    return out.rom, out.label_file, load_symbols(out.label_file)


def session_body(room="horizontal", fault=False):
    parts = [f'SESSION_ROOM = "{room}"\n', (LUA_DIR / "scroll_check.lua").read_text()]
    if fault:
        parts.append(f'FAULT_FRAME = {FAULT_FRAME}\nFAULT_SYMBOL = "player_x"\nFAULT_ADD = 1\n' + (LUA_DIR / "fault_inject.lua").read_text())
    parts.append((LUA_DIR / "session_check.lua").read_text())
    return "\n".join(parts)


# ---- fixtures load in a harness test ----
def test_fixture_recording_and_room_drive_a_harness_run(built):
    rom, _, sym = built
    room = fixtures.load_room("spike_horizontal")
    result = run_rom(rom, sym, session_body(), recording=fixtures.load_recording("session_spike"), timeout_s=120)
    assert result.ok, (result.failed, result.output[-600:])
    # the ROM's Player reached the far end of the Room that the library reads from the C source
    assert result.info["player_range"] == f"0-{room.width * 16 - 1}"
    assert result.info["camera_range"] == f"0-{room.max_camera}"


def test_fixture_recording_plays_the_whole_file(built):
    rom, _, sym = built
    result = run_rom(rom, sym, DEFAULT_SCRIPT, recording=fixtures.load_recording("pad_buttons"), timeout_s=60)
    assert result.ok and result.info["frames"] == str(len(fixtures.load_recording("pad_buttons")))


# ---- a seed reproduces a failing sequence ----
def faulty_run(built, seed):
    rom, _, sym = built
    return run_rom(rom, sym, session_body(fault=True), recording=generate(seed, FRAMES, PROFILE), timeout_s=120)


def test_the_seed_alone_reproduces_an_injected_failure_and_its_first_differing_frame(built):
    rom, _, sym = built
    clean = run_rom(rom, sym, session_body(), recording=generate(SEED, FRAMES, PROFILE), timeout_s=120)
    first = faulty_run(built, SEED)          # each run builds its recording from the seed again: nothing else is shared
    second = faulty_run(built, SEED)
    fault_failures = [f for f in first.failed if f.startswith("Player position equals the controller mapping model")]
    assert fault_failures, first.failed
    assert f"frame {FAULT_FRAME}: Player " in fault_failures[0]                 # the failure names the injected frame
    assert not any(f.startswith("Player position equals") for f in clean.failed)   # and the same seed without the fault does not fail it
    assert first.failed == second.failed                                        # same failure, text for text
    a, b, c = record_from_info(first.info), record_from_info(second.info), record_from_info(clean.info)
    assert compare(a, b) is None and a.final_hash == b.final_hash
    message = compare(c, a)
    assert message.startswith(f"state hashes differ at frame {FAULT_FRAME} (first of "), message
    assert "player " in message
    assert compare(c, b) == message                                             # the same first differing frame, from the seed alone


def test_a_different_seed_does_not_reproduce_the_run(built):
    assert compare(record_from_info(faulty_run(built, SEED).info), record_from_info(faulty_run(built, SEED + 1).info)) is not None


# ---- the RAM dump of a failing run ----
FAILING_BODY = """
at_frame(3, function() wr8("t_pad_mode", 0xA5) end)
at_frame(5, function() expect_true("deliberate failure", false, "this test fails on purpose") end)
at_frame(8, function() wr8("t_pad_mode", 0x3C); finish() end)
"""


def test_a_failing_run_carries_a_2k_ram_dump_taken_at_the_first_failure_and_at_the_end(built, tmp_path):
    rom, _, sym = built
    rec = generate(7, 8, "walk")
    result = run_rom(rom, sym, FAILING_BODY, recording=rec, timeout_s=60)
    assert not result.ok and result.failed == ["deliberate failure: this test fails on purpose"]
    assert "ram_cpu_end" not in result.info                                      # the dump is not left in the info keys
    addr = sym["t_pad_mode"]
    assert len(result.ram["cpu_end"]) == len(result.ram["cpu_fail"]) == 2048
    assert result.ram["cpu_fail"][addr] == 0xA5 and result.ram["cpu_end"][addr] == 0x3C
    assert result.ram["fail_frame"] == 5
    assert len(result.ram["prg_end"]) == len(result.ram["prg_fail"]) == 8192      # PRG-RAM, $6000-$7FFF
    d = artifacts.save_artifacts("emulator::deliberate", failure_text="deliberate", run=result, root=tmp_path)
    assert (d / "ram_cpu.bin").read_bytes() == result.ram["cpu_end"]
    assert (d / "ram_cpu_at_first_failure.bin").read_bytes()[addr] == 0xA5
    assert parse_recording(d / "recording.txt") == rec
    assert "first failure at frame: 5" in (d / "failure.txt").read_text()


def test_a_passing_run_carries_the_final_ram_dump_only(built):
    rom, _, sym = built
    result = run_rom(rom, sym, DEFAULT_SCRIPT, recording=generate(7, 20, "walk"), timeout_s=60)
    assert result.ok and len(result.ram["cpu_end"]) == 2048 and "cpu_fail" not in result.ram


def test_a_failing_harness_test_in_pytest_leaves_the_recording_and_the_ram_dump(pytester, built, tmp_path, monkeypatch):
    monkeypatch.setenv("HARNESS_ARTIFACT_DIR", str(tmp_path / "art"))
    rom, labels, _ = built
    pytester.makeconftest(f"import sys\nsys.path.insert(0, {str(HARNESS_DIR)!r})\npytest_plugins = ['harness.pytest_artifacts']\n")
    pytester.makepyfile(test_inner=f"""
from pathlib import Path
from harness import load_symbols, run_rom
from harness.generator import generate

def test_harness_failure():
    result = run_rom(Path({str(rom)!r}), load_symbols(Path({str(labels)!r})), {FAILING_BODY!r}, recording=generate(7, 8, "walk"), timeout_s=60)
    assert result.ok, result.failed
""")
    result = pytester.runpytest_subprocess("-q", "-p", "no:cacheprovider")
    result.assert_outcomes(failed=1)
    (d,) = list((tmp_path / "art").iterdir())
    assert sorted(p.name for p in d.iterdir()) == ["failure.txt", "generator.txt", "ram_cpu.bin", "ram_cpu_at_first_failure.bin", "ram_prg.bin",
                                                   "ram_prg_at_first_failure.bin", "recording.txt"]   # Mesen gives the spike's MMC3 cartridge 8 KB of PRG-RAM
    assert parse_recording(d / "recording.txt") == generate(7, 8, "walk")
    assert (d / "ram_cpu.bin").stat().st_size == 2048 and "seed=7" in (d / "generator.txt").read_text()


# ---- the commands ----
def cli(*args):
    return subprocess.run([sys.executable, "-m", "harness", *map(str, args)], cwd=HARNESS_DIR, capture_output=True, text=True, timeout=240)


def test_hash_command_writes_a_state_file_that_compare_accepts_twice(built, tmp_path):
    rom, _, _ = built
    rec = tmp_path / "rec.txt"
    assert cli("generate", "--seed", SEED, "--frames", 150, "--profile", PROFILE, "--out", rec).returncode == 0
    files = []
    for n in (1, 2):
        out = tmp_path / f"run{n}.state"
        p = cli("hash", rom, rec, "--script", LUA_DIR / "scroll_check.lua", "--script", LUA_DIR / "session_check.lua",
                "--define", "SESSION_ROOM=horizontal", "--out", out)
        assert "state hash: 0x" in p.stdout and "over 150 frames" in p.stdout, p.stdout + p.stderr
        files.append(out)
    state = parse_state(files[0].read_text(), str(files[0]))
    assert len(state.frames) == 150 and state.names[:2] == ["pad", "pad_reads"]
    p = cli("compare", *files)
    assert p.returncode == 0 and p.stdout.startswith("identical: 150 frames, hash 0x"), p.stdout + p.stderr


def test_hash_command_without_state_says_so(built, tmp_path):
    rom, _, _ = built
    rec = tmp_path / "rec.txt"
    cli("generate", "--seed", 1, "--frames", 20, "--profile", "walk", "--out", rec)
    p = cli("hash", rom, rec, "--out", tmp_path / "x.state")
    assert p.returncode == 1
    assert "error: the run recorded no per-frame state (no session_fields key; did the script reach finish()?)" in p.stderr
    assert not (tmp_path / "x.state").exists()
