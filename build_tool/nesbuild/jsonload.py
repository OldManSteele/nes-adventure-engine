"""JSON loader with line marks (task 6.2; R3.3, R4.3).

Python's `json` module reports the line of a syntax error but not the line of each value, and a schema error must name a
line. This is a small strict JSON parser (RFC 8259) that returns `LDict` and `LList` objects, so every key and list item has
a line. It reports the first syntax error of a file with its line, and a key that appears twice in one object."""

from __future__ import annotations

import bisect
import re
from pathlib import Path
from typing import Any

from .diagnostics import ErrorList, LDict, LList, display_path, read_text

MAX_DEPTH = 100
_NUMBER = re.compile(r"-?(?:0|[1-9][0-9]*)(\.[0-9]+)?([eE][+-]?[0-9]+)?")
_ESCAPES = {'"': '"', "\\": "\\", "/": "/", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t"}
_WS = " \t\n\r"


class _Syntax(Exception):
    def __init__(self, pos: int, expected: str, found: str):
        self.pos, self.expected, self.found = pos, expected, found


class _Parser:
    def __init__(self, text: str, shown: str, errors: ErrorList):
        self.s = text
        self.shown = shown
        self.errors = errors
        self.i = 0
        self.newlines = [i for i, c in enumerate(text) if c == "\n"]

    def line(self, pos: int) -> int:
        return bisect.bisect_left(self.newlines, pos) + 1

    def skip(self) -> None:
        s, n = self.s, len(self.s)
        while self.i < n and s[self.i] in _WS:
            self.i += 1

    def what(self) -> str:
        return "end of file" if self.i >= len(self.s) else repr(self.s[self.i])

    def parse(self) -> Any:
        self.skip()
        value = self.value("", 0)
        self.skip()
        if self.i < len(self.s):
            raise _Syntax(self.i, "end of file after the value", self.what())
        return value

    def value(self, path: str, depth: int) -> Any:
        if depth > MAX_DEPTH:
            raise _Syntax(self.i, f"nesting of at most {MAX_DEPTH} levels", "deeper nesting")
        if self.i >= len(self.s):
            raise _Syntax(self.i, "a JSON value", "end of file")
        c = self.s[self.i]
        if c == "{":
            return self.obj(path, depth)
        if c == "[":
            return self.arr(path, depth)
        if c == '"':
            return self.string()
        for word, val in (("true", True), ("false", False), ("null", None)):
            if self.s.startswith(word, self.i):
                self.i += len(word)
                return val
        if c == "-" or c.isdigit():
            m = _NUMBER.match(self.s, self.i)
            if not m:
                raise _Syntax(self.i, "a number", repr(self.s[self.i:self.i + 8]))
            self.i = m.end()
            text = m.group(0)
            return float(text) if (m.group(1) or m.group(2)) else int(text)
        raise _Syntax(self.i, "a JSON value", self.what())

    def string(self) -> str:
        s = self.s
        start = self.i
        self.i += 1
        out: list[str] = []
        while True:
            if self.i >= len(s):
                raise _Syntax(start, "a closing quote", "end of file")
            c = s[self.i]
            if c == '"':
                self.i += 1
                return "".join(out)
            if c == "\n" or ord(c) < 0x20:
                raise _Syntax(self.i, "a closing quote before the end of the line", "a line break" if c == "\n" else "a control character")
            if c == "\\":
                self.i += 1
                e = s[self.i] if self.i < len(s) else ""
                if e in _ESCAPES:
                    out.append(_ESCAPES[e])
                    self.i += 1
                elif e == "u":
                    out.append(self.unicode_escape())
                else:
                    raise _Syntax(self.i, "a valid escape (\\n, \\t, \\\", \\\\, \\/, \\b, \\f, \\r or \\uXXXX)", repr("\\" + e) if e else "end of file")
            else:
                out.append(c)
                self.i += 1

    def hex4(self) -> int:
        h = self.s[self.i + 1:self.i + 5]
        if len(h) != 4 or any(ch not in "0123456789abcdefABCDEF" for ch in h):
            raise _Syntax(self.i, "four hex digits after \\u", repr(h))
        self.i += 5
        return int(h, 16)

    def unicode_escape(self) -> str:
        code = self.hex4()
        if 0xD800 <= code < 0xDC00 and self.s.startswith("\\u", self.i):
            self.i += 1
            low = self.hex4()
            if 0xDC00 <= low < 0xE000:
                return chr(0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00))
            raise _Syntax(self.i, "a low surrogate after a high surrogate", f"\\u{low:04x}")
        return chr(code)

    def obj(self, path: str, depth: int) -> LDict:
        out = LDict()
        out.line = self.line(self.i)
        self.i += 1
        self.skip()
        if self.i < len(self.s) and self.s[self.i] == "}":
            self.i += 1
            return out
        while True:
            self.skip()
            if self.i >= len(self.s) or self.s[self.i] != '"':
                raise _Syntax(self.i, 'a quoted key (JSON keys need double quotes)', self.what())
            key_line = self.line(self.i)
            key = self.string()
            self.skip()
            if self.i >= len(self.s) or self.s[self.i] != ":":
                raise _Syntax(self.i, "':' after the key", self.what())
            self.i += 1
            self.skip()
            child = f"{path}.{key}" if path else key
            val = self.value(child, depth + 1)
            if key in out:
                self.errors.add_text(self.shown, key_line, child, "a key that appears once",
                                     f"the key again (first at line {out.key_lines[key]})")
            else:
                out[key] = val
                out.key_lines[key] = key_line
            self.skip()
            if self.i < len(self.s) and self.s[self.i] == ",":
                self.i += 1
                continue
            if self.i < len(self.s) and self.s[self.i] == "}":
                self.i += 1
                return out
            raise _Syntax(self.i, "',' or '}'", self.what())

    def arr(self, path: str, depth: int) -> LList:
        out = LList()
        out.line = self.line(self.i)
        self.i += 1
        self.skip()
        if self.i < len(self.s) and self.s[self.i] == "]":
            self.i += 1
            return out
        while True:
            self.skip()
            line = self.line(self.i)
            out.append(self.value(f"{path}[{len(out)}]", depth + 1))
            out.item_lines.append(line)
            self.skip()
            if self.i < len(self.s) and self.s[self.i] == ",":
                self.i += 1
                continue
            if self.i < len(self.s) and self.s[self.i] == "]":
                self.i += 1
                return out
            raise _Syntax(self.i, "',' or ']'", self.what())


def load_json_text(text: str, shown: str, errors: ErrorList) -> Any:
    """Parse `text`. Returns the value (LDict, LList or a plain value), or None after a Config_Error."""
    parser = _Parser(text, shown, errors)
    before = len(errors)
    try:
        value = parser.parse()
    except _Syntax as e:
        errors.add_text(shown, parser.line(e.pos), "syntax", e.expected, e.found)
        return None
    if len(errors) != before:        # a duplicate key was reported
        return None
    return value


def load_json(path: Path, project: Path, errors: ErrorList) -> Any:
    shown = display_path(path, project)
    text = read_text(path, shown, errors)
    if text is None:
        return None
    if text.startswith("\ufeff"):
        text = text[1:]
    return load_json_text(text, shown, errors)
