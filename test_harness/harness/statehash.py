"""Per-frame state hash of a replayed session (task 4.3, R50.2).
A Lua script (lua/session_check.lua) reads a list of named fields at the end of every frame and prints them as INFO keys:
`session_fields=a,b,c` and `sf<frame>=1,2,3` (frame 1 first). This module turns them into one hash per frame, and compares two
runs. The hash of a frame is made of that frame's fields only (it is not chained to the frames before), so a run that differs in
one frame differs in that frame's hash and in no other, and the first differing frame is the exact frame of the difference.
Hash: 32 bit FNV-1a over the fields in order, each field as four bytes, little endian (a negative field in two's complement).
"""
from __future__ import annotations
import re
from dataclasses import dataclass
FNV_OFFSET = 0x811C9DC5
FNV_PRIME = 0x01000193
class StateHashError(Exception):
    """The run's recorded state cannot be used. The text says what is missing."""
def fnv1a32(values) -> int:
    h = FNV_OFFSET
    for v in values:
        v &= 0xFFFFFFFF
        for shift in (0, 8, 16, 24):
            h = ((h ^ ((v >> shift) & 0xFF)) * FNV_PRIME) & 0xFFFFFFFF
    return h
def frame_hash(values) -> int:
    return fnv1a32(values)
@dataclass
class StateRecord:
    names: list[str]
    frames: list[list[int]]          # frames[k] is the field list of frame k + 1
    @property
    def hashes(self) -> list[int]:
        return [frame_hash(row) for row in self.frames]
    @property
    def final_hash(self) -> int:
        """One number for the whole run: the hash of the per-frame hashes."""
        return fnv1a32(self.hashes)
def _count(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"
def record_from_info(info: dict[str, str]) -> StateRecord:
    """Build the record from RunResult.info. Raises StateHashError with the reason."""
    if "session_fields" not in info:
        raise StateHashError("the run recorded no per-frame state (no session_fields key; did the script reach finish()?)")
    names = info["session_fields"].split(",")
    rows: dict[int, list[int]] = {}
    for key, value in info.items():
        m = re.fullmatch(r"sf(\d+)", key)
        if m:
            rows[int(m.group(1))] = [int(x) for x in value.split(",")]
    last = max(rows, default=0)
    for n in range(1, last + 1):
        if n not in rows:
            raise StateHashError(f"the run recorded {len(rows)} frames of state but the last is frame {last}: frame {n} is missing")
        if len(rows[n]) != len(names):
            raise StateHashError(f"frame {n} has {len(rows[n])} values but the run names {len(names)} fields ({','.join(names)})")
    return StateRecord(names, [rows[n] for n in range(1, last + 1)])
def compare(a: StateRecord, b: StateRecord) -> str | None:
    """None when the runs are identical, else the first difference: the frame and the fields that differ (a vs b)."""
    if a.names != b.names:
        return f"the runs record different fields: {','.join(a.names)} and {','.join(b.names)}"
    ha, hb = a.hashes, b.hashes
    common = min(len(ha), len(hb))
    differing = [k for k in range(common) if ha[k] != hb[k]]
    if differing:
        k = differing[0]
        fields = ", ".join(f"{n} {x} vs {y}" for n, x, y in zip(a.names, a.frames[k], b.frames[k]) if x != y)
        return f"state hashes differ at frame {k + 1} (first of {_count(len(differing), 'differing frame')}): {fields}"
    if len(ha) != len(hb):
        return (f"the runs have different lengths: {_count(len(ha), 'frame')} and {_count(len(hb), 'frame')} "
                f"(the frames they share are equal)")
    return None
