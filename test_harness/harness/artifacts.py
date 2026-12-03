"""Failure artifacts (task 4.4; R49.3, R49.4, design 9.2): what a failing test leaves behind so the failure can be replayed.

Directory: build/test-artifacts/<test id>/ in the repository (override with the environment variable HARNESS_ARTIFACT_DIR).
CI uploads the whole build/test-artifacts directory when the job fails (.github/workflows/ci.yml).

Files (only those that exist for the failing test):
  failure.txt                       test id, the failure text, the failed checks, the first failing frame, the file list
  recording.txt                     the input recording of the last emulator run of the test (4.1 format, with the generator header)
  generator.txt                     seed, profile and frames of each generator call (the seed alone rebuilds the recording)
  state.txt                         the per-frame state hashes of that run (`harness compare` reads it)
  ram_cpu.bin                       the 2,048 bytes of CPU RAM ($0000-$07FF) at the end of the run
  ram_cpu_at_first_failure.bin      the same at the end of the frame in which the first check failed
  ram_prg.bin                       PRG-RAM ($6000-$7FFF, 8,192 bytes), only if the ROM maps it
  ram_prg_at_first_failure.bin      the same at the first failure
The pytest plugin (pytest_artifacts.py) calls save_artifacts for every failed test; run_rom and generate register what they did here.
"""
from __future__ import annotations
import hashlib
import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from nesbuild.tools import REPO_ROOT
from .statehash import StateHashError, format_state, record_from_info

ENV_DIR = "HARNESS_ARTIFACT_DIR"


def artifact_root() -> Path:
    return Path(os.environ[ENV_DIR]) if os.environ.get(ENV_DIR) else REPO_ROOT / "build" / "test-artifacts"


def clear_artifact_root(root: Path | None = None) -> Path | None:
    """Delete everything inside the artifact directory (the one this module writes to: build/test-artifacts, or HARNESS_ARTIFACT_DIR),
    so a run's artifacts are not mixed with those of earlier runs. The directory itself is kept. Returns the directory that was cleared,
    or None when it did not exist. Refuses a directory that is, or contains, the repository, the home directory or the file system
    root (a wrong HARNESS_ARTIFACT_DIR must not delete a project); that raises ValueError."""
    d = (root or artifact_root()).resolve()
    if d == Path(d.anchor) or d == Path.home().resolve() or d == REPO_ROOT.resolve() or d in REPO_ROOT.resolve().parents:
        raise ValueError(f"refusing to clear {d}: it is the repository, one of its parents, the home directory or the file system root")
    if not d.is_dir():
        return None
    for child in d.iterdir():
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child)
        else:
            child.unlink()
    return d
@dataclass(frozen=True)
class GenSpec:
    """What produced a generated recording: enough to rebuild it (generator.generate)."""
    seed: int
    profile: str
    frames: int
    version: int = 1


@dataclass
class Context:
    """What the running test did so far: the emulator runs and the generator calls, in order."""
    runs: list = field(default_factory=list)       # RunResult objects (each carries its recording and RAM)
    generated: list = field(default_factory=list)  # GenSpec objects


CONTEXT = Context()


def reset() -> None:
    CONTEXT.runs.clear()
    CONTEXT.generated.clear()


def note_run(result) -> None:
    CONTEXT.runs.append(result)


def note_generated(spec) -> None:
    if spec not in CONTEXT.generated:
        CONTEXT.generated.append(spec)


def safe_name(test_id: str) -> str:
    """A directory name for a test id: letters, digits, '.', '_' and '-' only, at most 120 characters, and a short hash of the
    whole id so that two different ids never share a directory."""
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", test_id).strip("_")
    digest = hashlib.sha256(test_id.encode()).hexdigest()[:8]
    return f"{stem[-(120 - 9):]}-{digest}"


def _generator_text(spec) -> str:
    return (f"generator={spec.version}\nseed={spec.seed}\nprofile={spec.profile}\nframes={spec.frames}\n"
            f"reproduce: python -m harness generate --seed {spec.seed} --frames {spec.frames} --profile {spec.profile} --out recording.txt\n")


def save_artifacts(test_id: str, *, failure_text: str, run=None, generated=None, root: Path | None = None) -> Path:
    """Write the artifact directory of one failed test and return it. `run` is the RunResult to describe (default: none)."""
    from .generator import format_recording, header_for   # the generator imports this module
    d = (root or artifact_root()) / safe_name(test_id)
    d.mkdir(parents=True, exist_ok=True)
    files: list[str] = []
    notes: list[str] = []

    def put(name: str, data: bytes | str) -> None:
        (d / name).write_bytes(data if isinstance(data, bytes) else data.encode())
        files.append(name)
        notes.append(f"{name}: {len(data)} bytes")

    generated = list(generated or [])
    recording = getattr(run, "recording", None)
    if recording is None and generated:
        from .generator import generate
        s = generated[-1]
        recording = generate(s.seed, s.frames, s.profile)   # note_generated ignores a repeat of a known spec
    if recording is not None:
        s = next((g for g in reversed(generated) if g.frames == len(recording)), None)
        put("recording.txt", format_recording(recording, header_for(s.seed, s.frames, s.profile) if s else None))
    if generated:
        put("generator.txt", "".join(_generator_text(g) for g in generated))
    if run is not None:
        try:
            put("state.txt", format_state(record_from_info(run.info)))
        except StateHashError:
            pass                                          # this run recorded no per-frame state
        for key, name in (("cpu_end", "ram_cpu.bin"), ("cpu_fail", "ram_cpu_at_first_failure.bin"),
                          ("prg_end", "ram_prg.bin"), ("prg_fail", "ram_prg_at_first_failure.bin")):
            if key in run.ram:
                put(name, run.ram[key])
    lines = [f"test: {test_id}", "", failure_text.rstrip()]
    if run is not None:
        lines += ["", f"emulator run: exit code {run.exit_code}, {len(run.passed)} passed, {len(run.failed)} failed"]
        lines += [f"FAIL {f}" for f in run.failed]
        if "fail_frame" in run.ram:
            lines.append(f"first failure at frame: {run.ram['fail_frame']}")
    lines += ["", "files:"] + [f"  {n}" for n in notes]
    (d / "failure.txt").write_text("\n".join(lines) + "\n")
    return d
