"""Spike ROM build (tasks 1.2 and 1.3). Replaced by the full stage runner in task 6.1.

Compiles the Engine spike sources with cc65, assembles, links with ld65 and writes the ROM, the
map file and the label file to <out_dir>. The Engine directory is never written (R1.5).
"""

from __future__ import annotations

import dataclasses
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .tools import REPO_ROOT, check_tools, format_report

ENGINE = REPO_ROOT / "engine"
C_SOURCES = ["banksig", "main", "bank0", "bank2", "bank3_data", "ppu_queue", "oam", "ram", "room_spike", "room_vspike", "room", "vroom"]   # banksig first: signatures start each window
ASM_SOURCES = ["header", "crt0", "mmc3", "frame", "stream", "split", "chr", "audio", "audio_data"]   # link order matters: header first, crt0 before the rest
LINK_ORDER_ASM = ["header", "crt0", "mmc3", "frame", "stream", "split", "chr", "audio"]
LINK_LAST = ["audio_data"]       # after banksig, so that the signature byte stays first in each switchable window (music bank 5)
FAMISTUDIO_DIR = "third_party/famistudio"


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
    detail = (result.stdout + result.stderr).strip()
    if result.returncode != 0:
        raise BuildError(stage, f"{' '.join(cmd[:1])} failed:\n{detail}")
    # cc65 gets -W error. ca65 and ld65 have no such option, so any warning they print is an error here (Definition of done, item 7).
    if cmd[0] in ("ca65", "ld65") and "Warning" in detail:
        raise BuildError(stage, f"{cmd[0]} printed a warning (warnings are errors):\n{detail}")


DEMO_C_SOURCES = ["demo"]        # compiled only in the demo build, after main
def build_spike(out_dir: Path, audio_export: Path | None = None, demo: bool = False, audio_sfx_export: Path | None = None) -> SpikeOutput:
    """Build the spike ROM. With `audio_export` (a FamiStudio text export) the music bank holds the converted songs (song 0 is
    the music, song 1 the sound effect; task 3.2) instead of the hand-written data of engine/src/audio_data.s.
    With `demo` (task 4.5) the same sources are built with -D DEMO into demo.nes, demo.map and demo.lbl: the ROM for the hardware
    gate, which runs with no harness (engine/src/demo.c). The harness build (demo=False) is unchanged by the option.
    With `audio_sfx_export` (task 5, real songs) the sound effect (song 1) comes from that export and `audio_export` holds only the
    music (song 0). DPCM sample data of the music is linked into the segment DPCM (the linker configuration must define it)."""
    statuses = check_tools()
    bad = [s for s in statuses if not s.ok]
    if bad:
        raise BuildError("toolchain", "tool version mismatch:\n" + format_report(statuses))

    out_dir = Path(out_dir).resolve()
    c_sources = list(C_SOURCES)
    defines: list[str] = []
    if demo:
        c_sources[c_sources.index("main") + 1:c_sources.index("main") + 1] = DEMO_C_SOURCES
        defines = ["-D", "DEMO"]
    obj_dir = out_dir / "obj"
    obj_dir.mkdir(parents=True, exist_ok=True)
    home = cc65_home()

    for name in c_sources:
        src = ENGINE / "src" / f"{name}.c"
        asm = obj_dir / f"{name}.s"
        _run(f"compile {name}.c",
             ["cc65", "-t", "nes", "-O", "-W", "error", *defines, "-I", str(ENGINE / "include"), "-o", str(asm), str(src)], out_dir)
        _run(f"assemble {name}.s", ["ca65", "-t", "nes", "-o", str(obj_dir / f"{name}.o"), str(asm)], out_dir)
    famistudio = str(ENGINE / FAMISTUDIO_DIR)       # the vendored sound engine: .include and .incbin search here
    audio_dir = out_dir / "audio"                   # the converted music and effect data (audio_export only)
    if audio_export is not None:
        from . import audio
        export = Path(audio_export)
        conv = audio.convert_export(export, audio_dir, music_songs=[0], sfx_songs=[] if audio_sfx_export else [1],
                                    enabled=audio.engine_enabled_features(ENGINE))
        if audio_sfx_export is not None:
            sfx = audio.convert_export(Path(audio_sfx_export), audio_dir / "sfx_source", music_songs=[0], sfx_songs=[1], enabled=None)
            shutil.copy(sfx.sfx_s, audio_dir / "sfx.s")
            conv = dataclasses.replace(conv, sfx_s=audio_dir / "sfx.s")
        (audio_dir / "audio_data.s").write_text(audio.audio_data_source(conv, export.name))
    for name in ASM_SOURCES:
        src = ENGINE / "src" / f"{name}.s"
        if name == "audio_data" and audio_export is not None:
            src = audio_dir / "audio_data.s"
        _run(f"assemble {name}.s", ["ca65", "-t", "nes", *defines, "-I", famistudio, "-I", str(audio_dir), "-I", str(ENGINE / "src"), "--bin-include-dir", famistudio, "--bin-include-dir", str(audio_dir),
                                    "-o", str(obj_dir / f"{name}.o"), str(src)], out_dir)

    objects = ([str(obj_dir / f"{n}.o") for n in LINK_ORDER_ASM] + [str(obj_dir / f"{n}.o") for n in c_sources]
               + [str(obj_dir / f"{n}.o") for n in LINK_LAST])
    stem = "demo" if demo else "spike"
    rom = out_dir / f"{stem}.nes"
    map_file = out_dir / f"{stem}.map"
    labels = out_dir / f"{stem}.lbl"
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
