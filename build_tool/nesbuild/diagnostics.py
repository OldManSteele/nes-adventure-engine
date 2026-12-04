"""Config_Error and the helpers every loader shares (task 6.2; R4.2, R4.3, R4.10; design 2.5).

Every error prints as `file:line: field.path: expected <type or range>, found <value>`. A warning prints the same text
with the prefix `warning: ` and never changes the exit status. File names are written relative to the Game_Project
directory with `/` separators, so the text does not contain a host path (R2.4, design 2.3).

`LDict` and `LList` are a dict and a list that remember the line of the mapping or list and the line of each key or item.
Both loaders (YAML and Tiled JSON) return them, so a later stage can name a line for any field it checks."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .spike import BuildError

MISSING = object()   # "the field is not in the file", different from a field whose value is null


@dataclass(frozen=True)
class ConfigError:
    file: str
    line: int
    field: str
    expected: str
    found: str
    severity: str = "error"      # "error" or "warning"

    def format(self) -> str:
        text = f"{self.file}:{self.line}: {self.field}: expected {self.expected}, found {self.found}"
        return f"warning: {text}" if self.severity == "warning" else text


class ErrorList:
    """Collects every Config_Error of a stage (R4.10). Nothing stops at the first one."""

    def __init__(self) -> None:
        self.items: list[ConfigError] = []

    def add(self, file: str, line: int, field: str, expected: str, found: Any = MISSING, severity: str = "error") -> None:
        """`found` is a value read from the file; it is turned into text by `describe`."""
        self.items.append(ConfigError(file, line, field, expected, describe(found), severity))

    def add_text(self, file: str, line: int, field: str, expected: str, found_text: str, severity: str = "error") -> None:
        """Like `add`, but `found_text` is already the text to print."""
        self.items.append(ConfigError(file, line, field, expected, found_text, severity))

    @property
    def errors(self) -> list[ConfigError]:
        return [e for e in self.items if e.severity == "error"]

    @property
    def warnings(self) -> list[ConfigError]:
        return [e for e in self.items if e.severity == "warning"]

    def __len__(self) -> int:
        return len(self.items)


class ConfigErrors(BuildError):
    """Raised at the end of a stage that found one or more Config_Errors. The reason lists every one, one per line."""

    def __init__(self, stage: str, errors: list[ConfigError]):
        self.errors = list(errors)
        n = len(self.errors)
        head = f"{n} Config_Error{'' if n == 1 else 's'}"
        super().__init__(stage, "\n".join([head] + [e.format() for e in self.errors]))


class LDict(dict):
    """A mapping that knows its own line and the line of each key."""
    line: int = 1

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.line = 1
        self.key_lines: dict[Any, int] = {}


class LList(list):
    """A list that knows its own line and the line of each item."""

    def __init__(self, *args):
        super().__init__(*args)
        self.line = 1
        self.item_lines: list[int] = []


def describe(value: Any) -> str:
    """The text printed after `found`."""
    if value is MISSING:
        return "missing"
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, str):
        shown = value if len(value) <= 40 else value[:37] + "..."
        return json.dumps(shown, ensure_ascii=False)
    if isinstance(value, dict):
        return "a mapping"
    if isinstance(value, list):
        return "a list"
    return type(value).__name__


def display_path(path: Path, project: Path) -> str:
    """The file name used in messages: relative to the Game_Project, `/` separators."""
    try:
        return Path(path).relative_to(project).as_posix()
    except ValueError:
        return Path(path).as_posix()


def read_text(path: Path, shown: str, errors: ErrorList) -> str | None:
    """Read a UTF-8 file (R3.1). An unreadable or non-UTF-8 file is a Config_Error naming the file and a line."""
    try:
        raw = Path(path).read_bytes()
    except OSError as e:
        errors.add_text(shown, 1, "file", "a readable file", e.strerror or type(e).__name__)
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as e:
        line = raw.count(b"\n", 0, e.start) + 1
        errors.add_text(shown, line, "syntax", "UTF-8 text", f"byte 0x{raw[e.start]:02x} that is not valid UTF-8")
        return None


_KIND_TEXT = {"str": "a string", "int": "an integer", "bool": "true or false", "list": "a list", "mapping": "a mapping"}


def expected_text(kind: str, *, choices=None, lo=None, hi=None, nonempty=False) -> str:
    if choices is not None:
        return "one of " + ", ".join(str(c) for c in choices)
    if kind == "int":
        if lo is not None and hi is not None:
            return f"an integer from {lo} to {hi}"
        if lo is not None:
            return f"an integer of {lo} or more"
        if hi is not None:
            return f"an integer of {hi} or less"
    if kind == "str" and nonempty:
        return "a non-empty string"
    return _KIND_TEXT[kind]


class Reader:
    """Type and range checks for the fields of one file. Each failed check adds a Config_Error and returns None, so the
    caller can go on to the next field and report everything the file gets wrong."""

    def __init__(self, file: str, errors: ErrorList):
        self.file = file
        self.errors = errors

    def error(self, line: int, field: str, expected: str, found: Any = MISSING) -> None:
        self.errors.add(self.file, line, field, expected, found)

    def error_text(self, line: int, field: str, expected: str, found_text: str) -> None:
        """Like `error`, but `found_text` is already the text to print (not a value to quote)."""
        self.errors.add_text(self.file, line, field, expected, found_text)

    def check(self, value: Any, line: int, path: str, kind: str, *, choices=None, lo=None, hi=None,
              nonempty=False, integral_float=False) -> Any:
        """Check one value that is already in hand. Return it (an integral float becomes an int) or None after an error."""
        exp = expected_text(kind, choices=choices, lo=lo, hi=hi, nonempty=nonempty)
        ok = False
        if kind == "str":
            ok = isinstance(value, str)
        elif kind == "int":
            if isinstance(value, float) and integral_float and value.is_integer():
                value = int(value)
            ok = isinstance(value, int) and not isinstance(value, bool)
        elif kind == "bool":
            ok = isinstance(value, bool)
        elif kind == "list":
            ok = isinstance(value, list)
        elif kind == "mapping":
            ok = isinstance(value, dict)
        if ok and kind == "str" and nonempty and value == "":
            ok = False
        if ok and choices is not None and value not in choices:
            ok = False
        if ok and kind == "int" and ((lo is not None and value < lo) or (hi is not None and value > hi)):
            ok = False
        if not ok:
            self.error(line, path, exp, value)
            return None
        return value

    def field(self, parent: LDict, key: str, kind: str, base: str = "", *, required: bool = True, default: Any = None,
              **rules) -> Any:
        """Read `parent[key]`. A missing required field is an error (found missing); a missing optional one gives `default`."""
        path = f"{base}.{key}" if base else key
        if key not in parent:
            if required:
                self.error(parent.line, path, expected_text(kind, **{k: v for k, v in rules.items() if k != "integral_float"}))
                return None
            return default
        return self.check(parent[key], parent.key_lines.get(key, parent.line), path, kind, **rules)
