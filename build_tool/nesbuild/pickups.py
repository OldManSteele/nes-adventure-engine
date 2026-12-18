"""The pickup table of the arena ROM (task 10.7 part C, decision 1 of docs/spec-proposals/combat-10-7.md). Not the general Placed_Item section of the Room blob (task 7.4).
The project file `pickups.txt` (in the Game_Project directory, next to config/) holds one pickup a line, `#` starts a comment:
    <room> <x> <y> temp <weapon> <amount>      a Temporary_Weapon (weapons.yaml temporary_weapons name; amount = uses, or seconds of a timed one)
    <room> <x> <y> special <weapon>            a Special_Item (weapons.yaml special_items name; it gives the Item_Ammo start value and its Ability, abilities.yaml id from the weapon's `ability`)
<room> is the Room name (the maps/ file stem); x and y are the top left of the 8 by 8 pickup in Room pixels. At most 8 pickups a Room (OAM entries 40 to 47).
The ROM table (`pickup_table` in engine/src/pickup.c) is a byte array of 8 byte records, ended by 0xFF in the room byte:
    room, x low, x high, y low, y high, kind, value, tile
tile (engine fix list item 5) is the sprite Tile the pickup is drawn with: the ASCII code of the first letter of the weapon's name, upper case (for example a weapon named
`rope_gun` gets R); a stand-in of the arena demo, not an Engine rule. The arena's stand-in sprite bank holds a letter Tile at every capital's ASCII code (pickup_letters_chr, engine/src/chr.s).
kind bit 7 = a Special_Item (bits 0 to 6 = row of weapon_table), else a Temporary_Weapon (bits 0 to 6 = row of temp_weapon_table); value = the amount of a Temporary_Weapon; for a Special_Item the Ability id of its weapons.yaml `ability` (abilities.yaml id; pickup_collect grants it, decision 24 of docs/spec-proposals/combat-10-7.md)."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence
from .spike import BuildError
from .weapons import _ability_ids, _sections
FILE_NAME = "pickups.txt"
RECORD = 8
END = 0xFF
MAX_PER_ROOM = 8
SPECIAL = 0x80
@dataclass(frozen=True)
class Pickup:
    room: int
    x: int
    y: int
    kind: int       # bit 7 set: Special_Item row of weapon_table; else row of temp_weapon_table
    value: int
    tile: int = 0   # the letter Tile: ord of the weapon name's first letter, upper case
def letter_tile(name: str) -> int:
    """The pickup's letter: the first letter of the weapon name, upper case (a letter A to Z, else a BuildError)."""
    c = name[:1].upper()
    if not ("A" <= c <= "Z"):
        raise BuildError("pickups", f"weapon {name!r}: a pickup is drawn with the first letter of its name, which must be a letter")
    return ord(c)
def read_pickups(path: Path, room_order: Sequence[str], models: Mapping[str, Any]) -> list[Pickup]:
    """Parse `pickups.txt` (a missing file is an error: the arena has pickups) and resolve the names."""
    if not path.is_file():
        raise BuildError("pickups", f"{path}: the arena build needs this file")
    mains, specials, temps = _sections(models)
    temp_rows = {w["name"]: (i, w) for i, (_f, w) in enumerate(temps)}
    special_rows = {s["name"]: len(mains) + i for i, (_f, s) in enumerate(specials)}
    abilities = _ability_ids(models)
    special_ability = {s["name"]: abilities[s["ability"]] for _f, s in specials}
    out: list[Pickup] = []
    for n, raw in enumerate(path.read_text().splitlines(), 1):
        line = raw.split("#", 1)[0].split()
        if not line:
            continue
        where = f"{path.name}:{n}"
        if len(line) < 5 or line[3] not in ("temp", "special"):
            raise BuildError("pickups", f"{where}: expected `<room> <x> <y> temp <weapon> <amount>` or `<room> <x> <y> special <weapon>`")
        room, kind = line[0], line[3]
        if room not in room_order:
            raise BuildError("pickups", f"{where}: unknown Room {room!r} (known: {', '.join(room_order)})")
        try:
            x, y = int(line[1]), int(line[2])
        except ValueError:
            raise BuildError("pickups", f"{where}: x and y must be whole numbers") from None
        if not (0 <= x <= 0xFFFF and 0 <= y <= 0xFFFF):
            raise BuildError("pickups", f"{where}: x and y must be 0 to 65535")
        if kind == "temp":
            if len(line) != 6 or line[4] not in temp_rows:
                raise BuildError("pickups", f"{where}: `temp` needs a Temporary_Weapon name ({', '.join(temp_rows)}) and an amount")
            row, w = temp_rows[line[4]]
            try:
                amount = int(line[5])
            except ValueError:
                raise BuildError("pickups", f"{where}: the amount must be a whole number") from None
            top = int(w.get("max", 255))
            if not 1 <= amount <= min(top, 255):
                raise BuildError("pickups", f"{where}: the amount of {line[4]} must be 1 to {top} (its max)")
            out.append(Pickup(room_order.index(room), x, y, row, amount, letter_tile(line[4])))
        else:
            if len(line) != 5 or line[4] not in special_rows:
                raise BuildError("pickups", f"{where}: `special` needs a Special_Item name ({', '.join(special_rows)})")
            out.append(Pickup(room_order.index(room), x, y, SPECIAL | special_rows[line[4]], special_ability[line[4]], letter_tile(line[4])))
    for r in {p.room for p in out}:
        if sum(1 for p in out if p.room == r) > MAX_PER_ROOM:
            raise BuildError("pickups", f"{path.name}: Room {room_order[r]} has more than {MAX_PER_ROOM} pickups (OAM entries 40 to 47)")
    if len(out) > 30:
        raise BuildError("pickups", f"{path.name}: more than 30 pickups")
    return sorted(out, key=lambda p: p.room)      # stable: the file order inside a Room is the slot order
def encode(pickups: Sequence[Pickup]) -> bytes:
    b = bytearray()
    for p in pickups:
        b += bytes([p.room, p.x & 0xFF, p.x >> 8, p.y & 0xFF, p.y >> 8, p.kind, p.value, p.tile])
    return bytes(b) + bytes([END])
def decode(blob: bytes) -> list[Pickup]:
    out = []
    i = 0
    while blob[i] != END:
        r = blob[i:i + RECORD]
        out.append(Pickup(r[0], r[1] | r[2] << 8, r[3] | r[4] << 8, r[5], r[6], r[7]))
        i += RECORD
    return out
def pickup_header(pickups: Sequence[Pickup]) -> str:
    blob = encode(pickups)
    rows = [", ".join(f"0x{b:02X}" for b in blob[i:i + RECORD]) for i in range(0, len(blob), RECORD)]
    return ("/* Generated by the Build_Tool from pickups.txt (nesbuild/pickups.py). Do not edit. */\n"
            f"#define PICKUP_COUNT {len(pickups)}\n"
            "const unsigned char pickup_table[] = {\n    " + ",\n    ".join(rows) + "\n};\n")
LETTERS_FIRST = ord("A")                 # the first letter Tile (sprite Tile $41); 26 Tiles, A to Z
def letter_chr(hud_chr: bytes) -> bytes:
    """The 26 pickup letter Tiles (A to Z) for the arena's stand-in sprite bank (engine/src/chr.s, data/pickup_letters.bin): a solid 8 by 8 box of colour 1 with the letter in colour 3,
    the glyph taken from the game's HUD font (HUD Tile n is ASCII n + 32; a glyph pixel is colour 3 there). Bit plane 0 is all ones; bit plane 1 is the glyph."""
    out = bytearray()
    for code in range(LETTERS_FIRST, LETTERS_FIRST + 26):
        t = hud_chr[(code - 32) * 16:(code - 32) * 16 + 16]
        out += bytes([0xFF] * 8) + bytes(t[r] & t[8 + r] for r in range(8))
    return bytes(out)
