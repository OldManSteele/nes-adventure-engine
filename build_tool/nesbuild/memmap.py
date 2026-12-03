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
# Task 5: harness test variables, demo variables and test-only code are in their own linker segments (engine/cfg/mmc3_spike.cfg), so that the
# budget and the DR6 reserve estimate use the Engine figures. The link-map limits apply to the TOTAL, because the test ROM must also fit.
TEST_SEGMENTS = ("TESTZP", "TESTBSS", "TESTCODE", "TESTRODATA")
ENGINE_C_SEGMENTS = ("ONCE", "CODE", "RODATA", "DATA")      # the $C000 bank (DATA is its load image)
TEST_C_SEGMENTS = ("TESTCODE", "TESTRODATA")
ENGINE_E_SEGMENTS = ("STARTUP", "LOWCODE", "AUDIO")         # the $E000 bank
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
    """Zero page and RAM use. `zeropage_used` and `ram_used` are the TOTAL (Engine plus test segments); the limit checks apply to them.
    `test_zeropage` and `test_ram` are the part in TESTZP and TESTBSS; the Engine figures are the total minus the test part."""
    zeropage_used: int      # ZEROPAGE + TESTZP
    ram_used: int           # DATA + BSS + TESTBSS, excluding the software stack
    oam_size: int
    test_zeropage: int = 0
    test_ram: int = 0

    @property
    def engine_zeropage(self) -> int:
        return self.zeropage_used - self.test_zeropage

    @property
    def engine_ram(self) -> int:
        return self.ram_used - self.test_ram

    @property
    def reserve(self) -> int:
        """Unallocated bytes over zero page and general RAM of the whole ROM (the stack page is not counted)."""
        return (ZP_REGION - self.zeropage_used) + (RAM_REGION - self.ram_used)

    @property
    def engine_reserve(self) -> int:
        """The same with the test segments left out: the figure of the budget and of DR6."""
        return (ZP_REGION - self.engine_zeropage) + (RAM_REGION - self.engine_ram)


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
    return MemoryReport(size("ZEROPAGE") + size("TESTZP"), size("DATA") + size("BSS") + size("TESTBSS"), size("OAM"),
                        size("TESTZP"), size("TESTBSS"))


def fixed_banks(segments: dict[str, Segment]) -> dict[str, int]:
    """Bytes used in the two fixed banks. The $C000 bank is split into the Engine part and the test part (TESTCODE and TESTRODATA)."""
    def total(names) -> int:
        return sum(segments[n].size for n in names if n in segments)
    engine_c, test_c = total(ENGINE_C_SEGMENTS), total(TEST_C_SEGMENTS)
    return {"e_used": total(ENGINE_E_SEGMENTS), "c_engine_used": engine_c, "c_test_used": test_c, "c_used": engine_c + test_c}


def label_addresses(label_text: str) -> dict[str, int]:
    """Labels of the ld65 label file (`-Ln`), as the linker names them: a C name has a leading underscore. The map's export list leaves out
    exports that nothing imports (the `t_` variables), the label file does not. Equates (constants) are in it too: they are upper case."""
    return {m.group(2): int(m.group(1), 16) for m in re.finditer(r"^al ([0-9A-Fa-f]+) \.(\S+)$", label_text, re.M)}


def segment_of(addr: int, segments: dict[str, Segment], names) -> str | None:
    """The segment among `names` whose address range holds `addr`."""
    for name in names:
        seg = segments.get(name)
        if seg is not None and seg.size and seg.start <= addr <= seg.end:
            return name
    return None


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
