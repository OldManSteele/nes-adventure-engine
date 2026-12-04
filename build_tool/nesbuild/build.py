"""The single documented build command (R2.3): `nesbuild build <project>`.

The build is a list of named stages (design 2.2). The runner runs them in order, prints each stage name, stops at the first
stage that fails, prints the stage name and the reason, and returns a non-zero exit status (R2.6). All output goes to
`build/<project>/` and nothing is written to the Engine directory or the Game_Project (R2.7, R1.5).

Only the stages that exist so far are listed in STAGES. The later stages add themselves to the list as they are written.
The `load` stage reads every YAML and Tiled JSON file, checks every config file against its Schema (task 6.3, design 2.2
stage 2 is part of it for now), collects every Config_Error of every file and raises them together (R4.10); a build with a
Config_Error writes no stage list and no ROM (R4.12)."""

from __future__ import annotations

import hashlib
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Sequence

from .diagnostics import ConfigError, ConfigErrors, ErrorList, LDict
from .spike import ENGINE, BuildError
from .tiledload import TiledRoom, load_tiled_map
from .tools import REPO_ROOT
from .validate import validate_config
from .yamlload import load_yaml

PROJECT_DIRS = ("config", "maps", "graphics", "audio", "hooks")   # the Game_Project layout (R2.1)
DEFAULT_BUILD_ROOT = REPO_ROOT / "build"


@dataclass
class BuildContext:
    """What every stage can see. `out_dir` is the only place a stage may write."""
    project: Path
    out_dir: Path
    done: list[str] = field(default_factory=list)
    config: dict[str, LDict] = field(default_factory=dict)       # config/*.yaml by file name, filled by the load stage
    rooms: dict[str, TiledRoom] = field(default_factory=dict)    # maps/*.json by file stem, filled by the load stage
    models: dict[str, LDict] = field(default_factory=dict)       # config/*.yaml after the Schema check, defaults applied
    warnings: list[ConfigError] = field(default_factory=list)


Stage = tuple[str, Callable[[BuildContext], None]]


def _inside(path: Path, parent: Path) -> bool:
    return path == parent or parent in path.parents


def stage_prepare(ctx: BuildContext) -> None:
    """Check that the output directory is outside the Engine and the Game_Project, then create it (R2.7, R1.5)."""
    if not ctx.project.is_dir():
        raise BuildError("prepare", f"{ctx.project}: not a directory")
    for forbidden, what in ((ENGINE.resolve(), "the Engine directory"), (ctx.project, "the Game_Project directory")):
        if _inside(ctx.out_dir, forbidden):
            raise BuildError("prepare", f"output directory {ctx.out_dir} is inside {what} {forbidden}")
    ctx.out_dir.mkdir(parents=True, exist_ok=True)


def stage_load(ctx: BuildContext) -> None:
    """Check the Game_Project layout (R2.1), then read every `config/*.yaml` and `maps/*.json` (R3.1, R3.3, R3.4) and check
    each config file against its Schema, with the duplicate and reference checks across files (task 6.3; R4.1, R4.4, R4.5).

    Files are read in sorted order (R2.3 determinism). Every syntax error and every structure error of every file is
    collected, and the stage fails once, at the end, with all of them (R4.10, R4.3)."""
    missing = [d for d in PROJECT_DIRS if not (ctx.project / d).is_dir()]
    if missing:
        raise BuildError("load", f"{ctx.project}: missing directories: {', '.join(missing)}")
    errors = ErrorList()
    for path in sorted((ctx.project / "config").glob("*.yaml")):
        data = load_yaml(path, ctx.project, errors)
        if data is not None:
            ctx.config[path.name] = data
    for path in sorted((ctx.project / "maps").glob("*.json")):
        room = load_tiled_map(path, ctx.project, errors)
        if room is not None:
            ctx.rooms[path.stem] = room
    unreadable = bool(errors.errors)     # a file that cannot be read has no definitions, so names would be reported missing
    ctx.models = validate_config(ctx.config, ctx.rooms, errors, resolve=not unreadable)
    ctx.warnings.extend(errors.warnings)
    if errors.errors:
        ctx.config.clear()
        ctx.rooms.clear()
        ctx.models = {}
        raise ConfigErrors("load", errors.errors)


STAGES: list[Stage] = [("prepare", stage_prepare), ("load", stage_load)]


def run_stages(stages: Sequence[Stage], ctx: BuildContext, out=None, err=None) -> int:
    """Run the stages in order. Stop at the first failure, print its name and reason, return 1; return 0 if all pass."""
    out = out or sys.stdout
    err = err or sys.stderr
    for number, (name, func) in enumerate(stages, 1):
        print(f"stage {number}/{len(stages)}: {name}", file=out)
        try:
            func(ctx)
        except BuildError as e:
            print(f"build failed at stage '{name}': {e.reason}", file=err)
            return 1
        except Exception as e:   # a bug in a stage must still stop the build and name the stage
            print(f"build failed at stage '{name}': {type(e).__name__}: {e}", file=err)
            return 1
        ctx.done.append(name)
    return 0


def build_project(project: Path, build_root: Path | None = None, stages: Sequence[Stage] | None = None, out=None, err=None) -> int:
    project = Path(project).resolve()
    root = Path(build_root).resolve() if build_root is not None else DEFAULT_BUILD_ROOT
    ctx = BuildContext(project=project, out_dir=root / project.name)
    stages = STAGES if stages is None else stages
    status = run_stages(stages, ctx, out, err)
    for warning in ctx.warnings:
        print(warning.format(), file=err or sys.stderr)
    if status == 0:
        (ctx.out_dir / "stages.txt").write_text("".join(f"{n}\n" for n in ctx.done))
        print(f"stages done: {', '.join(ctx.done)}. Output directory: {ctx.out_dir}", file=out or sys.stdout)
        print("no ROM written: the later stages (validation, pipeline, compile, link) are not built yet", file=out or sys.stdout)
    return status


def hash_tree(root: Path) -> str:
    """SHA-256 over every file path and content under `root`, in sorted order. Used to show a build leaves a directory unchanged."""
    h = hashlib.sha256()
    for p in sorted(q for q in Path(root).rglob("*") if q.is_file()):
        h.update(p.relative_to(root).as_posix().encode() + b"\0")
        h.update(p.read_bytes() + b"\0")
    return h.hexdigest()
