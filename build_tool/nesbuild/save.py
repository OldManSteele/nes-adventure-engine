"""The Save_Record (task 13A.4 part A; R52.1 to R52.4, R52.9; design 5.9; P32).
One Save_Slot holds two Save_Records side by side in the 8 KB PRG-RAM at $6000. The Build_Tool sizes the record from the Game_Config, writes the
constants for C and assembler (`save_record.h`, `save_record.inc`) and keeps the ONE reference implementation of the layout, the checksum and the
Sequence_Counter rule, which the Emulator_Test_Harness reuses. Nothing here reads a file, so the output depends only on its input (R5.3).
Record layout, in order (all multi-byte values little endian):
  seq        2   Sequence_Counter (wraps at 65536; of two valid records the larger one in serial-number order wins)
  flags      F   Flag_Bitfield: the Collected_Flags (ceil(flags / 8) bytes), then the Defeated_Flags (ceil(Bosses / 8) bytes)
  abilities  A   Ability_Mask (the bytes that hold the bit of the highest Ability_ID: ceil((highest id + 1) / 8), at least 1; task 13A.10 fix, the count of Abilities was used before)
  ammo       S   Item_Ammo of each Special_Item (one byte each, in weapons.yaml order)
  max_health 1   the Player's maximum Health
  max_ammo   S   the maximum Item_Ammo of each Special_Item (0: infinite)
  mana       M   the Mana value (1 byte; M = 0 for a game without a `mana` entry, task 28.6, D1)
  mana_max   M   the Mana maximum (it can be raised by an Item, so the record keeps it)
  wpn_main   1   the Main_Weapon row (R23.44: a load restores the upgrade); a Temporary_Weapon is never saved
  rs_room    1   Respawn_Location Room index
  rs_x       2   Respawn_Location x
  rs_y       2   Respawn_Location y
  checksum   2   last: a record is valid only when complete (R52.8)
No lives, no Health, no Temporary_Weapon and no position inside a Room (R52.3)."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Mapping, Sequence
from .tiledload import TiledRoom

SAVE_HEADER_NAME, SAVE_INCLUDE_NAME = "save_record.h", "save_record.inc"
PRG_RAM_BASE, PRG_RAM_SIZE = 0x6000, 0x2000
SEQ_BYTES, CHECKSUM_BYTES = 2, 2
CHECKSUM_SEED = (0x5A, 0xA5)            # a blank slot (all $00 or all $FF) must not be a valid record: the tests check it
SEQ_MOD = 1 << (8 * SEQ_BYTES)
MAX_ABILITIES = 16                      # the Engine's RAM Ability_Mask is ability_mask[2]
FIELD_ORDER = ("seq", "flags", "abilities", "ammo", "max_health", "max_ammo", "wpn_main", "rs_room", "rs_x", "rs_y", "checksum")
MANA_ORDER = ("seq", "flags", "abilities", "ammo", "max_health", "max_ammo", "mana", "mana_max", "wpn_main", "rs_room", "rs_x", "rs_y", "checksum")      # task 28.6: one byte each with Mana (D1)

def _bytes(bits: int) -> int:
    return (bits + 7) // 8

@dataclass(frozen=True)
class SaveLayout:
    """Sizes of the variable fields; offsets and the record size follow."""
    flag_bits: int          # Collected_Flags (Placed_Items plus Boss rewards)
    defeated_bits: int      # Defeated_Flags (Bosses), then the Saved flags of the Studies (task 28.9, D13)
    ability_count: int      # the Ability_Mask bits to keep: the highest Ability_ID + 1 (task 13A.10: the bit of an Ability is its id, not its position)
    special_count: int      # Special_Items
    mana: bool = False      # task 28.6: the game has a `mana` entry (the record holds the Mana and its maximum)
    weak_count: int = 0     # task 29 part C2 (R63.4): the weak regions of the game; their flags are the Ability_Mask bits 16 and up
    ov_entries: int = 0     # task 29 part C4 (R63): the entries of the override list under -D WEAK = the most override regions (gates, Hazard_Markers, weak regions) in one Room; only with weak_count
    @property
    def sizes(self) -> dict[str, int]:
        return {"seq": SEQ_BYTES, "flags": _bytes(self.flag_bits) + _bytes(self.defeated_bits), "abilities": max(1, _bytes(self.ability_count), _bytes(16 + self.weak_count) if self.weak_count else 0),
                "ammo": self.special_count, "max_health": 1, "max_ammo": self.special_count, "mana": 1, "mana_max": 1, "wpn_main": 1, "rs_room": 1, "rs_x": 2, "rs_y": 2,
                "checksum": CHECKSUM_BYTES}
    @property
    def order(self) -> tuple[str, ...]:
        return MANA_ORDER if self.mana else FIELD_ORDER
    @property
    def collected_bytes(self) -> int:
        return _bytes(self.flag_bits)
    @property
    def offsets(self) -> dict[str, int]:
        out, at = {}, 0
        for name in self.order:
            out[name], at = at, at + self.sizes[name]
        return out
    @property
    def record_size(self) -> int:
        return sum(self.sizes[n] for n in self.order)
    @property
    def slot_size(self) -> int:
        return 2 * self.record_size
    def table(self) -> list[tuple[str, int, int]]:
        return [(n, self.offsets[n], self.sizes[n]) for n in self.order]
    def slot_offset(self, which: int) -> int:
        return which * self.record_size

def layout_of(models: Mapping[str, Any], rooms: Mapping[str, TiledRoom], mana: bool = False) -> SaveLayout:
    """The layout of a Game_Config: Flag_Bitfield size from the placements (flags.py rules: one flag per Item placement and per Boss reward, one
    Defeated_Flag per Room that holds a Boss), Ability count and Special_Item count from the YAML records."""
    from .limits import _records
    from .weapons import _sections
    items = sum(p.kind == "Item" for r in rooms.values() for p in r.placements)
    bosses = sum(any(p.kind == "Boss" for p in r.placements) for r in rooms.values())
    records = _records(models, "abilities", "abilities")
    abilities = len(records)
    if abilities > MAX_ABILITIES:       # the RAM Ability_Mask is 2 bytes (ids 0 to 15, weapon.h): a Save_Record cannot hold more (task 13A.4 part B)
        from .diagnostics import ConfigError, ConfigErrors
        raise ConfigErrors("codegen", [ConfigError("abilities.yaml", 1, "abilities", f"at most {MAX_ABILITIES} Abilities (the Ability_Mask of the Engine holds 2 bytes)", str(abilities))])
    ids = [a.get("id") for a in records if isinstance(a.get("id"), int)]
    bits = max(ids) + 1 if ids else 0     # task 13A.10 (a bug of 13A.4): an Ability is bit `id` of the mask, so the record keeps every byte up to the highest id (Ability_ID 10 of 7 Abilities is in byte 1)
    from .studies import studies_of
    from .weak import weak_count, weak_regions
    from .limits import OVERRIDE_KINDS
    weak = weak_regions(models, rooms)
    ov_entries = max(1, max(sum(p.kind in OVERRIDE_KINDS for p in r.placements) + len(weak.get(n, ())) for n, r in rooms.items())) if weak else 0
    return SaveLayout(items + bosses, bosses + len(studies_of(models)), bits, len(_sections(models)[1]), mana, weak_count(models, rooms), ov_entries)      # task 28.9: the Saved flags (one bit a Study) follow the Defeated_Flags

def special_ammo_maxima(models: Mapping[str, Any]) -> list[int]:
    """item_ammo_max of each Special_Item in weapons.yaml order (0 for infinite)."""
    from .weapons import _sections
    return [int(s.get("item_ammo_max", 0)) for _f, s in _sections(models)[1]]

# ------------------------------------------------------------------------------------------------ the reference implementation
def checksum(data: bytes) -> int:
    """Fletcher-style 16-bit sum modulo 256 of each half (cheap on the 6502): c1 += byte, c2 += c1, both from the seed. Returns c1 | c2 << 8."""
    c1, c2 = CHECKSUM_SEED
    for b in data:
        c1 = (c1 + b) & 0xFF
        c2 = (c2 + c1) & 0xFF
    return c1 | (c2 << 8)

@dataclass(frozen=True)
class SaveValues:
    """What a Save_Record holds (R52.3)."""
    seq: int
    flags: bytes
    abilities: bytes
    ammo: tuple[int, ...]
    max_health: int
    max_ammo: tuple[int, ...]
    wpn_main: int
    rs_room: int
    rs_x: int
    rs_y: int
    mana: int = 0           # task 28.6: both 0 and not stored for a layout without Mana
    mana_max: int = 0

def encode(layout: SaveLayout, v: SaveValues) -> bytes:
    """The bytes of one Save_Record, checksum last. Raises ValueError when a field has the wrong size or range."""
    s = layout.sizes
    if len(v.flags) != s["flags"] or len(v.abilities) != s["abilities"] or len(v.ammo) != s["ammo"] or len(v.max_ammo) != s["max_ammo"]:
        raise ValueError("a field does not have the size of the layout")
    for x in (*v.ammo, *v.max_ammo, v.max_health, v.wpn_main, v.rs_room, v.mana, v.mana_max):
        if not 0 <= x <= 0xFF:
            raise ValueError(f"byte value out of range: {x}")
    for x in (v.seq, v.rs_x, v.rs_y):
        if not 0 <= x <= 0xFFFF:
            raise ValueError(f"16-bit value out of range: {x}")
    body = (v.seq.to_bytes(2, "little") + bytes(v.flags) + bytes(v.abilities) + bytes(v.ammo) + bytes([v.max_health]) + bytes(v.max_ammo)
            + (bytes([v.mana, v.mana_max]) if layout.mana else b"") + bytes([v.wpn_main, v.rs_room]) + v.rs_x.to_bytes(2, "little") + v.rs_y.to_bytes(2, "little"))
    return body + checksum(body).to_bytes(CHECKSUM_BYTES, "little")

def is_valid(layout: SaveLayout, record: bytes) -> bool:
    n = layout.record_size
    return len(record) == n and checksum(record[:n - CHECKSUM_BYTES]) == int.from_bytes(record[n - CHECKSUM_BYTES:], "little")

def decode(layout: SaveLayout, record: bytes) -> SaveValues | None:
    """The values of a valid record, None for a wrong checksum or length (R52.2)."""
    if not is_valid(layout, record):
        return None
    o, s = layout.offsets, layout.sizes
    f = lambda name: record[o[name]:o[name] + s[name]]      # noqa: E731
    return SaveValues(int.from_bytes(f("seq"), "little"), bytes(f("flags")), bytes(f("abilities")), tuple(f("ammo")), f("max_health")[0],
                      tuple(f("max_ammo")), f("wpn_main")[0], f("rs_room")[0], int.from_bytes(f("rs_x"), "little"), int.from_bytes(f("rs_y"), "little"),
                      *((f("mana")[0], f("mana_max")[0]) if layout.mana else (0, 0)))

def is_newer(a: int, b: int) -> bool:
    """True when Sequence_Counter `a` is newer than `b`, wrap-around allowed: a is ahead of b by 1 to 32767 steps modulo 65536."""
    return 0 < (a - b) % SEQ_MOD < SEQ_MOD // 2

def read_slot(layout: SaveLayout, slot: bytes) -> tuple[int, SaveValues] | None:
    """(index 0 or 1 of the record to use, its values), or None when neither record is valid (the title offers NEW GAME only). A wrong checksum is
    ignored; of two valid records the newer Sequence_Counter wins, and on equal counters (never written) record 0."""
    n = layout.record_size
    found = [(i, decode(layout, slot[i * n:(i + 1) * n])) for i in (0, 1)]
    found = [(i, v) for i, v in found if v is not None]
    if not found:
        return None
    if len(found) == 2 and is_newer(found[1][1].seq, found[0][1].seq):
        return found[1]
    return found[0]

def write_target(layout: SaveLayout, slot: bytes) -> tuple[int, int]:
    """(index of the record to overwrite, its new Sequence_Counter): the older record, never the one read as newer, with the counter plus one (R52.5).
    With no valid record: record 0, counter 1. With one valid record: the other one."""
    cur = read_slot(layout, slot)
    if cur is None:
        return 0, 1
    return 1 - cur[0], (cur[1].seq + 1) % SEQ_MOD

def write_record(layout: SaveLayout, slot: bytes, v: SaveValues) -> bytes:
    """The slot after a complete write of `v` (its `seq` is replaced by the new counter) to the older record."""
    idx, seq = write_target(layout, slot)
    n = layout.record_size
    rec = encode(layout, SaveValues(seq, v.flags, v.abilities, v.ammo, v.max_health, v.max_ammo, v.wpn_main, v.rs_room, v.rs_x, v.rs_y, v.mana, v.mana_max))
    out = bytearray(slot)
    out[idx * n:(idx + 1) * n] = rec
    return bytes(out)

# ------------------------------------------------------------------------------------------------ generated constants
def constants(layout: SaveLayout) -> list[tuple[str, int, str]]:
    """(name, value, comment) of every constant of save_record.h and save_record.inc."""
    out = [("SAVE_RAM_BASE", PRG_RAM_BASE, "PRG-RAM at $6000 (R52.1)"), ("SAVE_RAM_SIZE", PRG_RAM_SIZE, "8 KB of PRG-RAM"),
           ("SAVE_RECORD_SIZE", layout.record_size, "bytes of one Save_Record"), ("SAVE_SLOT_SIZE", layout.slot_size, "bytes of the Save_Slot (two Save_Records)"),
           ("SAVE_SLOT_A", layout.slot_offset(0), "offset of the first Save_Record in the Save_Slot"), ("SAVE_SLOT_B", layout.slot_offset(1), "offset of the second Save_Record"),
           ("SAVE_COLLECTED_BYTES", layout.collected_bytes, "bytes of Collected_Flags at the start of the flags field"),
           ("SAVE_SPECIAL_COUNT", layout.special_count, "Special_Items (bytes of the ammo and max_ammo fields)")]
    if layout.weak_count:
        out.append(("WEAK_COUNT", layout.weak_count, "weak wall regions (task 29 part C2): the Ability_Mask bits 16 to 16 + WEAK_COUNT - 1"))
        out.append(("OV_ENTRIES", layout.ov_entries, "entries of the override list ov_list (-D WEAK only): the most override regions in one Room (task 29 part C4)"))
    if layout.mana:
        out.append(("SAVE_MANA", 1, "the record holds the Mana and its maximum (task 28.6)"))
    for name, off, size in layout.table():
        out += [(f"SAVE_OFF_{name.upper()}", off, f"offset of {name} in a Save_Record"), (f"SAVE_SIZE_{name.upper()}", size, f"bytes of {name}")]
    return out

def format_header(layout: SaveLayout) -> str:
    out = ["/* save_record.h: generated by the Build_Tool (task 13A.4). Do not edit. */", "#ifndef SAVE_RECORD_H", "#define SAVE_RECORD_H"]
    cs = constants(layout)
    width = max(len(n) for n, _v, _c in cs)
    out += [f"#define {n.ljust(width)} {v}   /* {c} */" for n, v, c in cs]
    return "\n".join(out + ["#endif", ""])

def format_include(layout: SaveLayout) -> str:
    return "\n".join(["; save_record.inc: generated by the Build_Tool (task 13A.4). Do not edit."] + [f"{n} = {v}" for n, v, _c in constants(layout)] + [""])

def generate(models: Mapping[str, Any], rooms: Mapping[str, TiledRoom], mana: bool = False) -> dict[str, str]:
    layout = layout_of(models, rooms, mana)
    return {SAVE_HEADER_NAME: format_header(layout), SAVE_INCLUDE_NAME: format_include(layout)}
