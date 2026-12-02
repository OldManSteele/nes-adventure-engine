"""Seeded input generator (task 4.4; R49.3, R49.5, design 9.2): a controller recording from a seed, a length and a profile.

Reproducibility: the same (seed, frames, profile) gives the same recording on every machine and Python version. The generator does
not use Python's `random` module. It uses a linear congruential generator that is written out here (the generator of the 2.7 Room
tests, test_horizontal_room.py and test_vertical_room.py):

    state' = (state * 1103515245 + 12345) mod 2^31          the state starts as the seed (0 to 2^31 - 1)
    draw(n) = (state' >> 8) mod n                            the state is advanced first, then the draw is taken

A recording is built from holds: a hold is a length and a button byte, both drawn from the LCG in this order (length, then the
button draws of the profile), until `frames` frames exist; the last hold is cut. So a shorter recording is the start of a longer one.

Profiles (the buttons are the NES controller; D = one of none, Right, Left, Up, Down, drawn with equal chance):
  walk  holds of 5 to 60 frames of D. No B: the spike walks.
  run   as walk, with B added whenever D is not none: the spike runs.
  mix   holds of 1 to 40 frames of D plus one extra drawn from A, B, B, Start, Select, none, none, none.
  hold  holds of 60 to 300 frames of a random combination (each of the eight buttons is in it with chance 1 in 4).

Changing any of this changes what a seed means: raise GENERATOR_VERSION. The version is written in every generated file (the header
line) and a stored regression recording keeps its frames, so old files stay valid.
"""
from __future__ import annotations
import re
from . import artifacts
from .artifacts import GenSpec
from .recording import BUTTONS

GENERATOR_VERSION = 1   # artifacts.GenSpec has the same default
SEED_MAX = 2 ** 31 - 1
_MODULUS = 2 ** 31
_MULTIPLIER, _INCREMENT = 1103515245, 12345
_A, _B, _SELECT, _START = BUTTONS["a"], BUTTONS["b"], BUTTONS["select"], BUTTONS["start"]
_DIRS = [0, BUTTONS["right"], BUTTONS["left"], BUTTONS["up"], BUTTONS["down"]]
_EXTRAS = [_A, _B, _B, _START, _SELECT, 0, 0, 0]
_ALL_BUTTONS = list(BUTTONS.values())


class GeneratorError(Exception):
    """Unusable generator arguments. The text names the argument and the allowed values."""


class Lcg:
    def __init__(self, seed: int):
        self.state = seed

    def below(self, n: int) -> int:
        self.state = (self.state * _MULTIPLIER + _INCREMENT) % _MODULUS
        return (self.state >> 8) % n


def _walk(r: Lcg):
    return 5 + r.below(56), _DIRS[r.below(5)]


def _run(r: Lcg):
    length, mask = _walk(r)
    return length, mask | (_B if mask else 0)


def _mix(r: Lcg):
    length = 1 + r.below(40)
    direction = _DIRS[r.below(5)]
    return length, direction | _EXTRAS[r.below(8)]


def _hold(r: Lcg):
    length = 60 + r.below(241)
    mask = 0
    for bit in _ALL_BUTTONS:
        if r.below(4) == 0:
            mask |= bit
    return length, mask


_PROFILE_FUNCS = {"walk": _walk, "run": _run, "mix": _mix, "hold": _hold}
PROFILES = tuple(sorted(_PROFILE_FUNCS))


def validate(seed, frames, profile) -> None:
    if profile not in _PROFILE_FUNCS:
        raise GeneratorError(f"unknown generator profile '{profile}' (profiles: {', '.join(PROFILES)})")
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= SEED_MAX:
        raise GeneratorError(f"seed must be a whole number from 0 to {SEED_MAX}, got {seed!r}")
    if isinstance(frames, bool) or not isinstance(frames, int) or frames < 1:
        raise GeneratorError(f"frames must be a whole number of at least 1, got {frames!r}")


def generate(seed: int, frames: int, profile: str) -> list[int]:
    """One controller byte per frame (frame 1 first). The call is noted for the failure artifacts (artifacts.note_generated)."""
    validate(seed, frames, profile)
    step, r, out = _PROFILE_FUNCS[profile], Lcg(seed), []
    while len(out) < frames:
        length, mask = step(r)
        out.extend([mask] * length)
    artifacts.note_generated(GenSpec(seed, profile, frames, GENERATOR_VERSION))
    return out[:frames]


# ---- text form ----
_NAMES = [("A", 0x80), ("B", 0x40), ("Select", 0x20), ("Start", 0x10), ("Up", 0x08), ("Down", 0x04), ("Left", 0x02), ("Right", 0x01)]


def format_buttons(mask: int) -> str:
    """The recording-file text of one frame (`-` for none), the inverse of recording.parse_recording for one line."""
    return "+".join(name for name, bit in _NAMES if mask & bit) or "-"


def header_for(seed: int, frames: int, profile: str) -> list[str]:
    return [f"generated: generator={GENERATOR_VERSION} seed={seed} profile={profile} frames={frames}"]


def format_recording(frames: list[int], header: list[str] | None = None) -> str:
    """A recording file: `# <header line>` lines, then one line per frame."""
    return "".join(f"# {line}\n" for line in header or []) + "".join(format_buttons(m) + "\n" for m in frames)


_HEADER = re.compile(r"#\s*generated:\s*generator=(\d+) seed=(\d+) profile=(\w+) frames=(\d+)\s*$")


def parse_header(text: str) -> tuple[int, int, str, int] | None:
    """(generator version, seed, profile, frames) from the `# generated:` line of a file, or None for a hand-made recording."""
    for line in text.splitlines():
        m = _HEADER.match(line)
        if m:
            return int(m.group(1)), int(m.group(2)), m.group(3), int(m.group(4))
    return None
