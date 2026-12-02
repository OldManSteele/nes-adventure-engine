"""Task 4.4: the seeded input generator (harness/generator.py) and the regression command. Host tests: no emulator."""
import hashlib
import subprocess
import sys
from pathlib import Path
import pytest
from harness import parse_recording
from harness.generator import (GENERATOR_VERSION, PROFILES, GeneratorError, Lcg, format_recording, generate, header_for,
                               parse_header)
HARNESS_DIR = Path(__file__).resolve().parents[1]


def test_lcg_matches_the_documented_algorithm():
    # state' = (state * 1103515245 + 12345) mod 2^31; a draw is (state >> 8) mod n: the generator of the 2.7 Room tests.
    r = Lcg(1)
    assert r.state == 1
    assert r.below(1 << 30) == 4310654                 # (1 * 1103515245 + 12345) = 1103527590 = 0x41C67EA6; >> 8 = 4310654
    assert r.state == 1103527590
    state = 1103527590
    state = (state * 1103515245 + 12345) % 2147483648
    assert r.below(1 << 30) == state >> 8


def test_the_same_seed_gives_the_same_recording():
    for profile in PROFILES:
        assert generate(1234, 500, profile) == generate(1234, 500, profile)
        assert generate(1234, 500, profile) != generate(1235, 500, profile)


def test_a_shorter_recording_is_the_start_of_a_longer_one():
    for profile in PROFILES:
        assert generate(9, 100, profile) == generate(9, 400, profile)[:100]


@pytest.mark.parametrize("profile,frames", [(p, n) for p in PROFILES for n in (1, 2, 333)])
def test_length_is_exact_and_bytes_are_controller_bytes(profile, frames):
    out = generate(5, frames, profile)
    assert len(out) == frames and all(0 <= b <= 255 for b in out)


def test_the_output_does_not_change_between_machines_or_versions():
    # Pinned: if this fails the generator changed, and every seed written in a bug report means something else (raise GENERATOR_VERSION).
    assert GENERATOR_VERSION == 1
    got = {p: hashlib.sha256(bytes(generate(2701, 3000, p))).hexdigest()[:16] for p in PROFILES}
    assert got == GOLDEN


GOLDEN = {"walk": "af81aff1871361bc", "run": "ec0a5efa13ffbaa1", "mix": "1efbb794d4b83add", "hold": "3604f6ec1941e773"}


def test_profiles_have_their_documented_shape():
    walk, run = generate(3, 2000, "walk"), generate(3, 2000, "run")
    dirs = 0x0F
    assert all(b & ~dirs == 0 for b in walk)                                  # walk: directions only, never B or A
    assert all((b & dirs) == 0 or b & 0x40 for b in run) and all(b & 0x40 == 0 for b in run if b & dirs == 0)   # run: B whenever a direction
    assert {b & dirs for b in walk} >= {0, 1, 2, 4, 8}                        # every direction and standing still appear
    mix = generate(3, 4000, "mix")
    assert any(b & 0x80 for b in mix) and any(b & 0x10 for b in mix) and any(b & 0x20 for b in mix)
    hold = generate(3, 4000, "hold")
    runs = 1 + sum(1 for a, b in zip(hold, hold[1:]) if a != b)
    assert runs < 4000 / 40                                                    # long holds: few changes


def test_unknown_profile_gives_the_exact_error():
    with pytest.raises(GeneratorError) as e:
        generate(1, 10, "sprint")
    assert str(e.value) == "unknown generator profile 'sprint' (profiles: hold, mix, run, walk)"


@pytest.mark.parametrize("seed,text", [(-1, "-1"), (2 ** 31, "2147483648"), ("7", "'7'"), (1.5, "1.5"), (True, "True")])
def test_bad_seed_gives_the_exact_error(seed, text):
    with pytest.raises(GeneratorError) as e:
        generate(seed, 10, "walk")
    assert str(e.value) == f"seed must be a whole number from 0 to 2147483647, got {text}"


@pytest.mark.parametrize("frames,text", [(0, "0"), (-5, "-5"), ("9", "'9'")])
def test_bad_length_gives_the_exact_error(frames, text):
    with pytest.raises(GeneratorError) as e:
        generate(1, frames, "walk")
    assert str(e.value) == f"frames must be a whole number of at least 1, got {text}"


def test_the_text_form_reads_back_and_names_its_seed(tmp_path):
    frames = generate(77, 120, "mix")
    text = format_recording(frames, header_for(77, 120, "mix"))
    assert text.splitlines()[0] == f"# generated: generator={GENERATOR_VERSION} seed=77 profile=mix frames=120"
    p = tmp_path / "r.txt"
    p.write_text(text)
    assert parse_recording(p) == frames                                       # the recording reader of task 4.1
    assert parse_header(text) == (GENERATOR_VERSION, 77, "mix", 120)
    assert generate(*[parse_header(text)[i] for i in (1, 3, 2)]) == frames    # the header alone reproduces it


def test_header_of_a_hand_written_recording_is_none():
    assert parse_header("-\nRight\n") is None


def cli(*args):
    return subprocess.run([sys.executable, "-m", "harness", *map(str, args)], cwd=HARNESS_DIR, capture_output=True, text=True, timeout=60)


def test_generate_command_writes_the_same_file_twice(tmp_path):
    a, b = tmp_path / "a.txt", tmp_path / "b.txt"
    for out in (a, b):
        p = cli("generate", "--seed", 42, "--frames", 200, "--profile", "run", "--out", out)
        assert p.returncode == 0, p.stderr
    assert a.read_bytes() == b.read_bytes()
    assert parse_recording(a) == generate(42, 200, "run")


def test_generate_command_unknown_profile_exits_2():
    p = cli("generate", "--seed", 1, "--frames", 10, "--profile", "sprint")
    assert p.returncode == 2
    assert "error: unknown generator profile 'sprint' (profiles: hold, mix, run, walk)" in p.stderr


def test_regress_command_stores_a_seed_as_a_permanent_recording(tmp_path):
    p = cli("regress", "--seed", 99, "--frames", 150, "--profile", "mix", "--name", "demo_case",
            "--note", "Player 5 pixels short at frame 60", "--dir", tmp_path)
    assert p.returncode == 0, p.stderr
    stored = tmp_path / "demo_case.txt"
    assert f"wrote {stored}" in p.stdout
    text = stored.read_text()
    assert "# what failed: Player 5 pixels short at frame 60" in text
    assert "# generated: generator=1 seed=99 profile=mix frames=150" in text
    assert parse_recording(stored) == generate(99, 150, "mix")
    again = cli("regress", "--seed", 99, "--frames", 150, "--profile", "mix", "--name", "demo_case", "--note", "x", "--dir", tmp_path)
    assert again.returncode == 2
    assert f"error: {stored} already exists (a stored regression recording is permanent; pick another --name)" in again.stderr


def test_regress_command_needs_a_note_and_a_safe_name(tmp_path):
    p = cli("regress", "--seed", 1, "--frames", 10, "--profile", "walk", "--name", "x", "--note", "  ", "--dir", tmp_path)
    assert p.returncode == 2 and "error: --note must say what failed" in p.stderr
    p = cli("regress", "--seed", 1, "--frames", 10, "--profile", "walk", "--name", "../x", "--note", "n", "--dir", tmp_path)
    assert p.returncode == 2 and "error: --name '../x' may use only letters, digits, '_' and '-'" in p.stderr


def test_regress_command_can_store_the_recording_of_a_failure_artifact(tmp_path):
    art = tmp_path / "art"
    art.mkdir()
    (art / "recording.txt").write_text(format_recording(generate(8, 40, "walk"), ["hand made"]))
    p = cli("regress", "--from-artifacts", art, "--name", "from_art", "--note", "failed in CI", "--dir", tmp_path)
    assert p.returncode == 0, p.stderr
    assert parse_recording(tmp_path / "from_art.txt") == generate(8, 40, "walk")
    assert "# what failed: failed in CI" in (tmp_path / "from_art.txt").read_text()
    p = cli("regress", "--from-artifacts", tmp_path / "missing", "--name", "z", "--note", "n", "--dir", tmp_path)
    assert p.returncode == 2 and f"error: {tmp_path / 'missing' / 'recording.txt'}: not found (was this a failure artifact directory?)" in p.stderr
