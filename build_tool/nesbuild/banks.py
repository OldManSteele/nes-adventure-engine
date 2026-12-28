"""The bank packer, the map file and the symbol file (task 7.4; R5.8, R5.9, R6.7, R6.18, R6.24; design 2.3, 3.1, 6.1, DR5).

The tables that the earlier tasks produce (Room blobs, the Metatile_Table, the Area palettes, the CHR of each Area tileset)
come in as `Table` records: a name, bytes, where they live and the file they came from. `pack` gives each one a PRG bank and an
address, or a CHR offset, and returns every placement; a table that does not fit is a Config_Error that names the table, its
size, the bank and the bytes over capacity (R6.7). Nothing here reads a file or writes one except `write_map` and `write_symbols`.

Where tables go (design 3.1, DR5):
- `fixed`: the `$C000` bank (the second-last 8 KB bank). The first `fixed_code_bytes` of it belong to the runtime code that the
  linker places there (3,584 bytes in the spike, DR5); the tables follow, sorted by name, after `room_dir`.
- `room` and `data`: the switchable data banks, mapped at `$A000`. Banks in `reserved_banks` hold code, music or text and are not
  used. Room blobs go first, in Room-index order, first-fit: each takes the lowest-numbered bank with enough free bytes. A Room
  never spans two banks (design 3.1 rule 4). Other data tables (sprite and text tables, later tasks) follow in sorted name order.
- `chr`: CHR-ROM, one after the other in sorted name order, each starting on a 1 KB boundary (the smallest MMC3 CHR bank).

The last two PRG banks are fixed (`$C000` and `$E000`); the packer never puts a table in the `$E000` bank, which the linker fills
with the interrupt core, bank switching and the Sound_Engine (design 3.1). The result depends only on the sorted input (R5.3)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

from .diagnostics import ErrorList
from .flags import FlagTable, format_flag_lines
from .palettes import AreaPalettes, emit_area_palettes
from .rooms import RoomData

BANK_SIZE = 0x2000
DATA_BASE = 0xA000              # a data bank is mapped at $A000 during gameplay (design 3.1 rule 1)
FIXED_BASE = 0xC000
CHR_ALIGN = 1024
AREA_CHR_ENTRY = 4              # task 13A.13: bytes per Area in area_chr_table
AREA_CHR_ALIGN = 2048           # task 13.8: R0 and R1 are 2 KB banks, so each area<i>_chr starts on an even 1 KB bank number
AREA_CHR_TABLE = "area_chr_table"   # 4 bytes per Area (task 13A.13; were 2: the first two are unchanged, then the frame count and `frame_time`): the background R0 bank number and the sprite window base (the area<i>_sprite_chr bank), made by the packer from the CHR placement
MAX_PRG_BANKS = 32              # R9.5: up to 256 KB of PRG-ROM
MAX_CHR_BYTES = 128 * 1024      # R9.5: up to 128 KB of CHR-ROM
SPIKE_FIXED_CODE_BYTES = 3584   # DR5: the Engine's share of the $C000 bank in the spike, a planning figure until 7.9 reads the link map
DEFAULT_RESERVED = tuple(range(8))      # banks 0 to 7: code banks, music, text and graphics data (planning figure, replaced by 7.9)
REGIONS = ("fixed", "room", "data", "chr")
ROOM_DIR = "room_dir"
ROOM_DIR_ENTRY = 3              # bank, address low, address high (design 3.1 rule 5)


@dataclass(frozen=True)
class Table:
    name: str                   # the ROM_Data_Table name, e.g. `room.start` or `metatile_table`
    data: bytes
    region: str                 # "fixed", "room", "data" or "chr"
    source: str                 # the file the table came from, for an error message
    room_index: int = 0         # the order of "room" tables


@dataclass(frozen=True)
class Plan:
    prg_banks: int = MAX_PRG_BANKS
    chr_bytes: int = MAX_CHR_BYTES
    reserved_banks: tuple[int, ...] = DEFAULT_RESERVED
    fixed_code_bytes: int = SPIKE_FIXED_CODE_BYTES
    chr_base: int = 0           # bytes of CHR-ROM that the Engine owns (the HUD bank and the spike CHR); the tables start after them (task 7.9)

    def __post_init__(self) -> None:
        if self.prg_banks < 4 or self.prg_banks > MAX_PRG_BANKS or self.prg_banks & (self.prg_banks - 1):
            raise ValueError(f"prg_banks must be a power of two from 4 to {MAX_PRG_BANKS}, not {self.prg_banks}")
        if not 0 <= self.fixed_code_bytes <= BANK_SIZE:
            raise ValueError("fixed_code_bytes must be from 0 to 8192")
        if not 0 <= self.chr_base <= self.chr_bytes or self.chr_base % CHR_ALIGN:
            raise ValueError("chr_base must be a multiple of 1024 from 0 to chr_bytes")

    @property
    def fixed_bank(self) -> int:
        return self.prg_banks - 2

    @property
    def data_banks(self) -> list[int]:
        return [b for b in range(self.prg_banks - 2) if b not in self.reserved_banks]


@dataclass(frozen=True)
class Placed:
    name: str
    space: str                  # "PRG" or "CHR"
    bank: int                   # PRG: the 8 KB bank number. CHR: the 1 KB CHR bank number of the first byte
    address: int                # PRG: the CPU address. CHR: the byte offset from the start of CHR-ROM
    size: int
    source: str

    @property
    def bank_text(self) -> str:
        return f"{self.space}{self.bank}"


@dataclass
class PackResult:
    placed: list[Placed] = field(default_factory=list)
    used: dict[int, int] = field(default_factory=dict)      # PRG bank -> bytes used by tables (the fixed bank excludes the code)
    chr_used: int = 0
    room_dir: bytes = b""
    area_chr_table: bytes = b""     # task 13.8: made from the CHR placement
    area_anim_bytes: list[int] = field(default_factory=list)    # task 13A.13 (R10.31): the CHR bytes of each Area's animation frames after the first (2 KB each)

    def find(self, name: str) -> Placed:
        return next(p for p in self.placed if p.name == name)


def _space_error(errors: ErrorList, t: Table, bank: str, size: int, free: int, over: int, what: str) -> None:
    errors.add_text(t.source, 1, f"table {t.name}", f"{size} bytes to fit in {what}",
                    f"{bank} has {free} bytes free, {over} bytes over capacity")


def pack(tables: Sequence[Table], plan: Plan, errors: ErrorList) -> PackResult | None:
    """Place every table. Adds one Config_Error per table that does not fit and returns None, else the placements."""
    names = [t.name for t in tables]
    if len(set(names)) != len(names):
        raise ValueError("table names must be unique: " + ", ".join(sorted({n for n in names if names.count(n) > 1})))
    if ROOM_DIR in names:
        raise ValueError(f"the table name {ROOM_DIR} is made by the packer")
    for t in tables:
        if t.region not in REGIONS:
            raise ValueError(f"table {t.name}: region must be one of {', '.join(REGIONS)}, not {t.region}")
    before = len(errors.errors)
    result = PackResult()
    banks = plan.data_banks
    free = {b: BANK_SIZE for b in banks}

    # data banks: Room blobs in Room-index order, then the other data tables by name; first-fit
    rooms = sorted((t for t in tables if t.region == "room"), key=lambda t: (t.room_index, t.name))
    others = sorted((t for t in tables if t.region == "data"), key=lambda t: t.name)
    if [t.room_index for t in rooms] != list(range(len(rooms))):
        raise ValueError("the room tables must have the Room indices 0 to n-1, each once")
    for t in rooms + others:
        size = len(t.data)
        target = next((b for b in banks if free[b] >= size), None)
        if target is None:
            if not banks:
                errors.add_text(t.source, 1, f"table {t.name}", f"{size} bytes in a data bank", "no data bank (every PRG bank is reserved or fixed)")
            elif size > BANK_SIZE:
                errors.add_text(t.source, 1, f"table {t.name}", f"at most {BANK_SIZE} bytes (one PRG bank, a table never spans two banks)", f"{size} bytes, {size - BANK_SIZE} bytes over capacity")
            else:
                best = max(banks, key=lambda b: (free[b], -b))
                _space_error(errors, t, f"PRG{best} (the data bank with the most room)", size, free[best], size - free[best],
                             f"one of the {len(banks)} data banks (PRG {', '.join(str(b) for b in banks)})")
            continue
        address = DATA_BASE + (BANK_SIZE - free[target])
        free[target] -= size
        result.placed.append(Placed(t.name, "PRG", target, address, size, t.source))
    for b in banks:
        if free[b] != BANK_SIZE:
            result.used[b] = BANK_SIZE - free[b]

    # the fixed bank: room_dir (3 bytes per Room), then the fixed tables by name
    fixed_bank = plan.fixed_bank
    fixed_free = BANK_SIZE - plan.fixed_code_bytes
    room_dir = Table(ROOM_DIR, bytes(ROOM_DIR_ENTRY * len(rooms)), "fixed", "config/areas.yaml")
    fixed = ([room_dir] if rooms else []) + sorted((t for t in tables if t.region == "fixed"), key=lambda t: t.name)
    for t in fixed:
        size = len(t.data)
        if size > fixed_free:
            _space_error(errors, t, f"PRG{fixed_bank} (the $C000 bank after {plan.fixed_code_bytes} bytes of code)", size, fixed_free,
                         size - fixed_free, f"the {fixed_free} bytes that the $C000 bank has left")
            continue
        address = FIXED_BASE + BANK_SIZE - fixed_free
        fixed_free -= size
        result.placed.append(Placed(t.name, "PRG", fixed_bank, address, size, t.source))
    if fixed:
        result.used[fixed_bank] = BANK_SIZE - plan.fixed_code_bytes - fixed_free

    # CHR-ROM (the Engine's own CHR, `chr_base` bytes, comes first)
    offset = plan.chr_base
    for t in sorted((t for t in tables if t.region == "chr"), key=lambda t: t.name):
        size = len(t.data)
        align = AREA_CHR_ALIGN if re.fullmatch(r"area\d+_chr", t.name) else CHR_ALIGN
        start = -(-offset // align) * align
        if start + size > plan.chr_bytes:
            _space_error(errors, t, "CHR-ROM", size, max(plan.chr_bytes - start, 0), start + size - plan.chr_bytes,
                         f"the {plan.chr_bytes} bytes of CHR-ROM")
            continue
        result.placed.append(Placed(t.name, "CHR", start // CHR_ALIGN, start, size, t.source))
        offset = start + size
    result.chr_used = offset
    table = next((t for t in tables if t.name == AREA_CHR_TABLE), None)
    if table is not None:
        # the placeholder has 4 bytes per Area (0, 0, frame count, frame_time); the first two come from the placement (a missing tileset or sprite table gives 0)
        rows = bytearray()
        for i in range(len(table.data) // AREA_CHR_ENTRY):
            bg = next((p for p in result.placed if p.name == f"area{i}_chr"), None)
            sp = next((p for p in result.placed if p.name == f"area{i}_sprite_chr"), None)
            count, ftime = table.data[AREA_CHR_ENTRY * i + 2], table.data[AREA_CHR_ENTRY * i + 3]
            rows += bytes([bg.bank if bg else 0, sp.bank if sp else 0, count, ftime])
            result.area_anim_bytes.append(max(count - 1, 0) * 2048)
        result.area_chr_table = bytes(rows)

    if len(errors.errors) != before:
        return None
    entries = bytearray()
    for t in rooms:
        p = result.find(t.name)
        entries += bytes([p.bank, p.address & 0xFF, p.address >> 8])
    if rooms:
        result.room_dir = bytes(entries)
    result.placed.sort(key=lambda p: (p.space != "PRG", p.bank, p.address, p.name))
    return result


# ------------------------------------------------------------------------------------------------ the tables of the project

def room_table_name(room: str) -> str:
    return f"room.{room}"


def tables_from_pipeline(data: RoomData, areas: Sequence[AreaPalettes], area_chr: Sequence[bytes | None] = (),
                        animation: Sequence[tuple[int, int]] = ()) -> list[Table]:
    """The tables that exist after tasks 7.2 and 7.3: one `room.<name>` table per Room blob (placed in Room-index order), the
    Metatile_Table and the Area palettes (`area_table`) in the fixed bank, and one `area<i>_chr` table per Area tileset (an animated Area's table holds its frames too). `animation` is the (frame count, frame_time) of
    each Area, (1, 0) when it has none (task 13A.13)."""
    out = [Table(room_table_name(n), blob, "room", f"maps/{n}.json", data.room_index[n]) for n, blob in data.blobs.items()]
    out.append(Table("metatile_table", data.metatile_table, "fixed", "config/metatiles.yaml"))
    if data.drift_tables is not None:       # task 13B.6: the drift velocity of each Metatile (low and high byte), only for a project with a drifting Metatile
        out += [Table("drift_lo", data.drift_tables[0], "fixed", "config/metatiles.yaml"), Table("drift_hi", data.drift_tables[1], "fixed", "config/metatiles.yaml")]
    if data.weak_tables is not None:        # task 29 part C2: the Weapon id and the Metatile of each weak region, only for a project with a weak region
        out += [Table("weak_by", data.weak_tables[0], "fixed", "config/metatiles.yaml"), Table("weak_to", data.weak_tables[1], "fixed", "config/metatiles.yaml")]
    if areas:
        out.append(Table("area_table", b"".join(emit_area_palettes(a) for a in areas), "fixed", "config/areas.yaml"))
    out += [Table(f"area{i}_chr", chr_bytes, "chr", "config/areas.yaml") for i, chr_bytes in enumerate(area_chr) if chr_bytes]
    if areas and area_chr:
        rows = bytearray()
        for i in range(len(area_chr)):
            count, ftime = animation[i] if i < len(animation) else (1, 0)
            rows += bytes([0, 0, count, ftime])
        out.append(Table(AREA_CHR_TABLE, bytes(rows), "fixed", "config/areas.yaml"))     # task 13.8: the size is final, pack() fills bytes 0 and 1 of each row from the CHR placement
    return out


# ------------------------------------------------------------------------------------------------ the map file and the symbol file

def format_map(result: PackResult, flags: FlagTable | None = None) -> str:
    """The map file (R5.9, R6.18, R6.24): one line per ROM_Data_Table with its name, bank, address and size in bytes, the use of
    each PRG bank, then every Flag_Index and Defeated_Flag index. Plain text, sorted, no host path and no date (R2.4)."""
    lines = ["# nesbuild map file. Sections: table, bank, flag, defeated.",
             "# table NAME BANK ADDRESS SIZE: PRG tables have a CPU address; CHR tables have a byte offset in CHR-ROM and the 1 KB CHR bank of it.",
             "# bank NAME USED: bytes of ROM_Data_Tables in a PRG bank. flag INDEX KIND ..., defeated INDEX KIND ...: R6.18, R6.24."]
    for p in result.placed:
        lines.append(f"table {p.name} {p.bank_text} ${p.address:04X} {p.size}")
    for b in sorted(result.used):
        lines.append(f"bank PRG{b} {result.used[b]}")
    if result.chr_used:
        lines.append(f"bank CHR {result.chr_used}")
    if flags is not None:
        lines += format_flag_lines(flags)
    return "\n".join(lines) + "\n"


def symbol_name(table: str) -> str:
    """The label of a table: its name with every character that is not a letter, digit or underscore turned into `_`."""
    return re.sub(r"[^A-Za-z0-9_]", "_", table)


def format_symbols(result: PackResult, errors: ErrorList | None = None) -> str | None:
    """The symbol file: ld65 label-file lines (`al 00C000 .name`, the format of `-Ln` that the harness reads, R49.4). Each table
    gets its address under its label and its bank under the label plus `_bank`, so a harness or a generated file can find a table.
    Returns None and adds a Config_Error when two tables give one label."""
    seen: dict[str, str] = {}
    rows: list[tuple[int, str]] = []
    bad = False
    for p in result.placed:
        label = symbol_name(p.name)
        for name, value in ((label, p.address), (label + "_bank", p.bank)):
            if name in seen:
                if errors is not None:
                    errors.add_text(p.source, 1, f"table {p.name}", f"a table name whose label {name} is used once", f"also the label of {seen[name]}")
                bad = True
            seen[name] = p.name
            rows.append((value, name))
    if bad:
        return None
    return "".join(f"al {value:06X} .{name}\n" for value, name in sorted(rows, key=lambda r: (r[1])))


def write_map(path: Path, result: PackResult, flags: FlagTable | None = None) -> None:
    Path(path).write_text(format_map(result, flags))


def write_symbols(path: Path, result: PackResult, errors: ErrorList) -> bool:
    text = format_symbols(result, errors)
    if text is None:
        return False
    Path(path).write_text(text)
    return True


def parse_map(text: str) -> dict:
    """Read a map file back (for tests and later tasks): {'tables': {name: (bank, address, size)}, 'flags': [...], 'defeated': [...]}."""
    out: dict = {"tables": {}, "flags": [], "defeated": [], "banks": {}}
    for line in text.splitlines():
        parts = line.split()
        if not parts or parts[0].startswith("#"):
            continue
        if parts[0] == "table":
            out["tables"][parts[1]] = (parts[2], int(parts[3][1:], 16), int(parts[4]))
        elif parts[0] == "bank":
            out["banks"][parts[1]] = int(parts[2])
        elif parts[0] in ("flag", "defeated"):
            out["flags" if parts[0] == "flag" else "defeated"].append((int(parts[1]), parts[2], dict(p.split("=", 1) for p in parts[3:])))
    return out
