"""Spike ROM build (tasks 1.2 and 1.3). Replaced by the full stage runner in task 6.1.

Compiles the Engine spike sources with cc65, assembles, links with ld65 and writes the ROM, the
map file and the label file to <out_dir>. The Engine directory is never written (R1.5).
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .tools import REPO_ROOT, check_tools, format_report

ENGINE = REPO_ROOT / "engine"
C_SOURCES = ["banksig", "main", "bank0", "bank2", "bank3_data", "ppu_queue", "oam", "ram", "room_spike", "room_vspike", "room", "vroom"]   # banksig first: signatures start each window
ASM_SOURCES = ["header", "crt0", "mmc3", "frame", "stream", "split", "chr"]          # link order matters: header first, crt0 before the rest
LINK_ORDER_ASM = ["header", "crt0", "mmc3", "frame", "stream", "split", "chr"]


class BuildError(Exception):
    def __init__(self, stage: str, reason: str):
        super().__init__(f"{stage}: {reason}")
        self.stage = stage
        self.reason = reason


@dataclass(frozen=True)
class SpikeOutput:
    rom: Path
    map_file: Path
    label_file: Path


def cc65_home() -> Path:
    env = os.environ.get("CC65_HOME")
    if env:
        return Path(env)
    exe = shutil.which("cc65")
    if exe is None:
        raise BuildError("toolchain", "cc65 not found on PATH and CC65_HOME is not set")
    home = Path(exe).resolve().parents[1] / "share" / "cc65"
    if not home.is_dir():
        raise BuildError("toolchain", f"cc65 data directory not found at {home}; set CC65_HOME")
    return home


def _run(stage: str, cmd: list[str], cwd: Path) -> None:
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if result.returncode != 0:
        detail = (result.stdout + result.stderr).strip()
        raise BuildError(stage, f"{' '.join(cmd[:1])} failed:\n{detail}")


def build_spike(out_dir: Path) -> SpikeOutput:
    statuses = check_tools()
    bad = [s for s in statuses if not s.ok]
    if bad:
        raise BuildError("toolchain", "tool version mismatch:\n" + format_report(statuses))

    out_dir = Path(out_dir).resolve()
    obj_dir = out_dir / "obj"
    obj_dir.mkdir(parents=True, exist_ok=True)
    home = cc65_home()

    for name in C_SOURCES:
        src = ENGINE / "src" / f"{name}.c"
        asm = obj_dir / f"{name}.s"
        _run(f"compile {name}.c",
             ["cc65", "-t", "nes", "-O", "-W", "error", "-I", str(ENGINE / "include"), "-o", str(asm), str(src)], out_dir)
        _run(f"assemble {name}.s", ["ca65", "-t", "nes", "-o", str(obj_dir / f"{name}.o"), str(asm)], out_dir)
    for name in ASM_SOURCES:
        src = ENGINE / "src" / f"{name}.s"
        _run(f"assemble {name}.s", ["ca65", "-t", "nes", "-o", str(obj_dir / f"{name}.o"), str(src)], out_dir)

    objects = [str(obj_dir / f"{n}.o") for n in LINK_ORDER_ASM] + [str(obj_dir / f"{n}.o") for n in C_SOURCES]
    rom = out_dir / "spike.nes"
    map_file = out_dir / "spike.map"
    labels = out_dir / "spike.lbl"
    _run("link",
         ["ld65", "-C", str(ENGINE / "cfg" / "mmc3_spike.cfg"), "-o", str(rom), "-m", str(map_file),
          "-Ln", str(labels), *objects, str(home / "lib" / "nes.lib")], out_dir)
    return SpikeOutput(rom, map_file, labels)


def _digest(path: Path) -> str:
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_determinism(work_dir: Path, build=build_spike) -> tuple[bool, str, str]:
    """Build twice into separate directories and compare the ROM hashes (R2.4, R5.3)."""
    work_dir = Path(work_dir).resolve()
    first = build(work_dir / "run1")
    second = build(work_dir / "run2")
    a, b = _digest(first.rom), _digest(second.rom)
    return a == b, a, b
