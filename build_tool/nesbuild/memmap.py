"""Link-map reader and RAM budget check (task 2.2, R9.2, R9.26).
Reads the "Segment list" of the ld65 map file and the limit tables of ram-budget.md.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

ZP_REGION = 0xFE        # $0002-$00FF, from the MEMORY block of engine/cfg/mmc3_spike.cfg
RAM_REGION = 0x480      # $0300-$077F; the 128-byte software stack sits above it at $0780
REQUIRED_LIMITS = ("zeropage_max", "ram_max", "oam_size", "reserve_min")
LIMITS_SECTION = "Link-map limits"


class BudgetError(Exception):
    pass


@dataclass(frozen=True)
class Segment:
    start: int
    end: int
    size: int


@dataclass(frozen=True)
class MemoryReport:
    zeropage_used: int
    ram_used: int           # DATA + BSS, excluding the software stack
    oam_size: int

    @property
    def reserve(self) -> int:
        """Unallocated bytes over zero page and general RAM (the stack page is not counted)."""
        return (ZP_REGION - self.zeropage_used) + (RAM_REGION - self.ram_used)


def parse_segments(map_text: str) -> dict[str, Segment]:
    part = map_text.split("Segment list:", 1)[-1].split("Exports list", 1)[0]
    segments = {}
    for m in re.finditer(r"^(\w+)\s+([0-9A-F]{6})\s+([0-9A-F]{6})\s+([0-9A-F]{6})\s+[0-9A-F]+\s*$", part, re.M):
        segments[m.group(1)] = Segment(int(m.group(2), 16), int(m.group(3), 16), int(m.group(4), 16))
    return segments


def module_segments(map_text: str, module: str) -> dict[str, int]:
    """Segment sizes that one object file contributes, from the "Modules list" of the map (for example module "audio.o")."""
    part = map_text.split("Modules list:", 1)[-1].split("Segment list:", 1)[0]
    m = re.search(r"^" + re.escape(module) + r":\n((?:[ \t]+\w+\s+Offs=[0-9A-F]+\s+Size=[0-9A-F]+.*\n)+)", part, re.M)
    if m is None:
        return {}
    return {name: int(size, 16) for name, size in re.findall(r"^\s+(\w+)\s+Offs=[0-9A-F]+\s+Size=([0-9A-F]+)", m.group(1), re.M)}


def measure(segments: dict[str, Segment]) -> MemoryReport:
    def size(name: str) -> int:
        return segments[name].size if name in segments else 0
    return MemoryReport(size("ZEROPAGE"), size("DATA") + size("BSS"), size("OAM"))


def load_limits(path: Path, section: str = LIMITS_SECTION) -> dict[str, int]:
    """Read `| key | number |` rows from the markdown section whose heading contains `section`."""
    text = Path(path).read_text()
    m = re.search(r"^## [^\n]*" + re.escape(section) + r"[^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    if m is None:
        raise BudgetError(f"{path}: no '{section}' section")
    values = {k: int(v) for k, v in re.findall(r"^\|\s*([a-z_]+)\s*\|\s*(\d+)\s*\|", m.group(1), re.M)}
    if section == LIMITS_SECTION:
        for key in REQUIRED_LIMITS:
            if key not in values:
                raise BudgetError(f"ram-budget limit '{key}' is missing from the '{section}' section")
    return values


def check_limits(report: MemoryReport, limits: dict[str, int]) -> list[str]:
    errors = []
    if report.zeropage_used > limits["zeropage_max"]:
        errors.append(f"zero page use {report.zeropage_used} bytes exceeds the budget of {limits['zeropage_max']} bytes")
    if report.ram_used > limits["ram_max"]:
        errors.append(f"RAM use {report.ram_used} bytes exceeds the budget of {limits['ram_max']} bytes")
    if report.oam_size != limits["oam_size"]:
        errors.append(f"OAM_Shadow_Buffer is {report.oam_size} bytes, the budget requires {limits['oam_size']} bytes")
    if report.reserve < limits["reserve_min"]:
        errors.append(f"unallocated reserve {report.reserve} bytes is below the required {limits['reserve_min']} bytes")
    return errors
