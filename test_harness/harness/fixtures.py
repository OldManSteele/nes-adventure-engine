"""The fixture library (task 4.4; R49.3, R49.5, R49.6): one place that loads Rooms, physics files, Game_Projects, input
recordings and step sequences, for host tests and harness (emulator) tests alike.

Where things are:
  Rooms            the spike Rooms, read from the C source through roomdata.py (names: spike_horizontal, spike_vertical)
  physics files    test_harness/fixtures/physics/<name>.yaml
  Game_Projects    test_harness/fixtures/projects/<name>/   (every .yaml file in it)
  recordings       test_harness/recordings/<name>.txt       (4.1 format); stored failures: regressions/<name>
  step sequences   test_harness/recordings/<name>.txt       (one signed Player step per line: the 2.7 soak inputs)

PLACEHOLDERS: the physics file and the Game_Project fixture are placeholders. The schemas of both come from the Build_Tool
(task 6, task 7). Until then the library only checks what is true of any such file (it is YAML, a mapping at the top level).
Task 6 and 7 replace the two files with schema-validated ones and add the schema check to the loaders.

Every loader raises FixtureError (or RecordingError for a recording that does not parse, which names file and line) with a text
that names the fixture and, where there is one, the file. The `directory` and `source` arguments exist so that tests can aim a
loader at a broken file.
"""
from __future__ import annotations
import re
from dataclasses import dataclass
from pathlib import Path
import yaml
from . import roomdata
from .recording import parse_recording

HARNESS_DIR = Path(__file__).resolve().parents[1]
FIXTURES_DIR = HARNESS_DIR / "fixtures"
RECORDINGS_DIR = HARNESS_DIR / "recordings"
REGRESSIONS_DIR = RECORDINGS_DIR / "regressions"
_NAME = re.compile(r"[A-Za-z0-9_-]+(/[A-Za-z0-9_-]+)?")


class FixtureError(Exception):
    """A fixture that is missing or malformed. The text names the fixture and the file."""


@dataclass(frozen=True)
class GameProject:
    name: str
    path: Path
    config: dict[str, object]       # file name relative to the project directory -> parsed YAML


def _check_name(kind: str, name: str) -> None:
    if not isinstance(name, str) or not _NAME.fullmatch(name):
        raise FixtureError(f"{kind} fixture '{name}': the name may use only letters, digits, '_', '-' and one '/'")


def _yaml(kind: str, name: str, path: Path) -> object:
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        reason = str(e).strip().splitlines()[0] if str(e).strip() else "unreadable"
        raise FixtureError(f"{kind} fixture '{name}' ({path}): not valid YAML: {reason}") from None
    except (OSError, UnicodeDecodeError) as e:
        raise FixtureError(f"{kind} fixture '{name}' ({path}): cannot read the file ({e})") from None


def _kind_of(value: object) -> str:
    return {list: "a list", str: "a string", int: "a number", float: "a number", bool: "a boolean", type(None): "empty"}.get(type(value), type(value).__name__)


# ---- Rooms ----
def room_names() -> list[str]:
    return ["spike_horizontal", "spike_vertical"]


def load_room(name: str, *, source: Path | None = None) -> roomdata.Room:
    """A spike Room. `source` replaces the C file that holds the Room's map (the Metatile_Table of the vertical Room still comes
    from the horizontal spike source)."""
    if name not in room_names():
        raise FixtureError(f"room fixture '{name}': unknown (rooms: {', '.join(room_names())})")
    try:
        if name == "spike_horizontal":
            return roomdata.load_room(source or roomdata.ROOM_SOURCE)
        return roomdata.load_vroom(source or roomdata.VROOM_SOURCE)
    except (ValueError, OSError) as e:
        raise FixtureError(f"room fixture '{name}' ({source or (roomdata.ROOM_SOURCE if name == 'spike_horizontal' else roomdata.VROOM_SOURCE)}): {e}") from None


# ---- physics files (PLACEHOLDER: no schema yet, task 6) ----
def physics_names(directory: Path | None = None) -> list[str]:
    return sorted(p.stem for p in (directory or FIXTURES_DIR / "physics").glob("*.yaml"))


def load_physics(name: str, *, directory: Path | None = None) -> dict:
    _check_name("physics", name)
    path = (directory or FIXTURES_DIR / "physics") / f"{name}.yaml"
    if not path.is_file():
        raise FixtureError(f"physics fixture '{name}': not found (looked for {path})")
    data = _yaml("physics", name, path)
    if not isinstance(data, dict):
        raise FixtureError(f"physics fixture '{name}' ({path}): the top level must be a mapping, got {_kind_of(data)}")
    return data


# ---- Game_Projects (PLACEHOLDER: no schema yet, task 7) ----
def project_names(directory: Path | None = None) -> list[str]:
    return sorted(p.name for p in (directory or FIXTURES_DIR / "projects").iterdir() if p.is_dir())


def load_project(name: str, *, directory: Path | None = None) -> GameProject:
    _check_name("game project", name)
    path = (directory or FIXTURES_DIR / "projects") / name
    if not path.is_dir():
        raise FixtureError(f"game project fixture '{name}': not found (looked for {path})")
    files = sorted(path.rglob("*.yaml"))
    if not files:
        raise FixtureError(f"game project fixture '{name}' ({path}): no .yaml files")
    return GameProject(name, path, {str(f.relative_to(path)): _yaml("game project", name, f) for f in files})


# ---- input recordings and step sequences ----
def recording_names(directory: Path | None = None) -> list[str]:
    return sorted(p.stem for p in (directory or RECORDINGS_DIR).glob("*.txt"))


def regression_names() -> list[str]:
    """Stored failing sequences (`harness regress`). Replay each one in the test that covers the failure."""
    return sorted(p.stem for p in REGRESSIONS_DIR.glob("*.txt")) if REGRESSIONS_DIR.is_dir() else []


def load_recording(name: str, *, directory: Path | None = None) -> list[int]:
    """One controller byte per frame. `name` is a file in test_harness/recordings (without .txt), or `regressions/<name>`."""
    _check_name("recording", name)
    path = (directory or RECORDINGS_DIR) / f"{name}.txt"
    if not path.is_file():
        raise FixtureError(f"recording fixture '{name}': not found (looked for {path})")
    return parse_recording(path)


def load_steps(name: str, *, directory: Path | None = None) -> list[int]:
    """A stored Player-step sequence (the 2.7 soaks): one signed whole number per frame."""
    _check_name("step", name)
    path = (directory or RECORDINGS_DIR) / f"{name}.txt"
    if not path.is_file():
        raise FixtureError(f"step fixture '{name}': not found (looked for {path})")
    steps = []
    for number, line in enumerate(path.read_text().splitlines(), start=1):
        text = line.partition("#")[0].strip()
        if not text:
            continue
        try:
            steps.append(int(text))
        except ValueError:
            raise FixtureError(f"step fixture '{name}' ({path}:{number}): '{text}' is not a whole number") from None
    return steps
