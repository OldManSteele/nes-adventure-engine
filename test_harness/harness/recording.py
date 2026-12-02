"""Input recordings (R49.3): a text file with the controller 1 state of each frame, one line per frame.

Format (task 4.1 guide): a line is `-` or `none` (no buttons) or buttons joined by `+`, for example `Right+A`.
Names are not case sensitive. `#` starts a comment; blank lines and comment-only lines are not frames.
The result is one byte per frame in the order of the NES controller shift register: A is bit 7, then B, Select, Start,
Up, Down, Left, Right (bit 0).
"""

from __future__ import annotations

from pathlib import Path

# name -> bit. This is also the byte that a ROM sees when it reads $4016 eight times (first bit read = A = bit 7).
BUTTONS = {"a": 0x80, "b": 0x40, "select": 0x20, "start": 0x10, "up": 0x08, "down": 0x04, "left": 0x02, "right": 0x01}
_NAMES = "A, B, Select, Start, Up, Down, Left, Right"


class RecordingError(Exception):
    """A recording that cannot be used. The text names the file and, where there is one, the line."""


def _parse_line(text: str) -> int:
    if text.lower() in ("-", "none"):
        return 0
    mask = 0
    seen: set[str] = set()
    for token in text.split("+"):
        token = token.strip()
        if not token:
            raise ValueError("empty button name (write buttons as A+B)")
        if " " in token:
            raise ValueError(f"buttons are joined with '+', not spaces: '{token}'")
        if token in ("-",) or token.lower() == "none":
            raise ValueError("'-' (no buttons) cannot be combined with other buttons")
        bit = BUTTONS.get(token.lower())
        if bit is None:
            raise ValueError(f"unknown button '{token}' (buttons: {_NAMES}; '-' for none)")
        if token.lower() in seen:
            raise ValueError(f"button '{token}' is listed twice")
        seen.add(token.lower())
        mask |= bit
    return mask


def parse_recording(path: Path | str) -> list[int]:
    """Return one controller byte per frame (frame 1 first). Raises RecordingError("<file>:<line>: <reason>")."""
    path = Path(path)
    try:
        raw = path.read_text()
    except FileNotFoundError:
        raise RecordingError(f"{path}: cannot read the recording (file not found)") from None
    except (OSError, UnicodeDecodeError) as e:
        raise RecordingError(f"{path}: cannot read the recording ({e})") from None
    frames: list[int] = []
    for number, line in enumerate(raw.splitlines(), start=1):
        text = line.partition("#")[0].strip()
        if not text:
            continue
        try:
            frames.append(_parse_line(text))
        except ValueError as e:
            raise RecordingError(f"{path}:{number}: {e}") from None
    if not frames:
        raise RecordingError(f"{path}: the recording has no frames")
    return frames
