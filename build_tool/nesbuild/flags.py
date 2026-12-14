"""Flag_Index and Defeated_Flag assignment (task 7.4; R6.13, R6.14, R6.16, R6.17, R6.18, R6.24; design 6.1, 6.2).

Every Placed_Item and every Boss reward has one Collected_Flag, and every Boss has one
Defeated_Flag. The Build_Tool gives each a number, and the same Game_Project always gets the same numbers (R6.14, R6.24):

- Flag_Index counts from 0 in ascending Room index; inside a Room it follows the order of the placements in the Room's
  Tiled_Map (the object layers in file order, the objects of a layer in file order). The Boss reward comes
  after the Placed_Items of the same Room.
- Defeated_Flag index counts from 0 in ascending Room index of the Room that holds the Boss placement.

The Room index comes from `rooms.World.room_order` (declaration order of the Rooms in `areas.yaml`, R5.8). The list that the
Room blob emitter and the map file read is `FlagTable`. Nothing here reads a file, so the output depends only on its input (R5.3)."""

from __future__ import annotations

from dataclasses import dataclass

from .diagnostics import ErrorList, LDict
from .tiledload import TiledRoom

MAX_FLAGGED_ITEMS = 256         # R6.13, R6.16
MAX_DEFEATED_FLAGS = 32         # R6.13, R6.17
KIND_ITEM = "Item"
KIND_BOSS_REWARD = "Boss reward"


@dataclass(frozen=True)
class FlagEntry:
    """One Collected_Flag. `placement` is the position of the Boss or Item in `TiledRoom.placements`."""
    flag_index: int
    kind: str                   # "Item" or "Boss reward"
    room: str
    room_index: int
    placement: int
    name: str                   # the Item or Boss named by the placement


@dataclass(frozen=True)
class DefeatedEntry:
    defeated_index: int
    kind: str                   # "Boss"
    room: str
    room_index: int
    placement: int
    name: str


@dataclass(frozen=True)
class FlagTable:
    flags: tuple[FlagEntry, ...]            # in ascending Flag_Index
    defeated: tuple[DefeatedEntry, ...]     # in ascending Defeated_Flag index

    def flag_of(self, room: str, placement: int, reward: bool = False) -> int:
        """The Flag_Index of the Item placement, or of the reward of the Boss placement, `placement` of `room`."""
        for e in self.flags:
            if e.room == room and e.placement == placement and (e.kind != KIND_ITEM) == reward:
                return e.flag_index
        raise KeyError((room, placement, reward))

    def defeated_of(self, room: str, placement: int) -> int:
        for e in self.defeated:
            if e.room == room and e.placement == placement:
                return e.defeated_index
        raise KeyError((room, placement))


def assign_flags(rooms: dict[str, TiledRoom], room_order: list[str], errors: ErrorList) -> FlagTable | None:
    """Assign every Flag_Index and Defeated_Flag index. Adds a Config_Error and returns None when a Room has two Boss
    placements or a count is over its maximum (R6.16, R6.17)."""
    flags: list[FlagEntry] = []
    defeated: list[DefeatedEntry] = []
    before = len(errors.errors)
    for room_index, name in enumerate(room_order):
        room = rooms[name]
        slots = [(i, p) for i, p in enumerate(room.placements) if p.kind == "Boss"]
        for i, p in slots[1:]:
            errors.add_text(room.file, p.line, f"placements[{p.name}]",
                            "at most one Boss placement in a Room",
                            f"{p.kind} {p.name} after {slots[0][1].kind} {slots[0][1].name}")
        for i, p in enumerate(room.placements):
            if p.kind == "Item":
                flags.append(FlagEntry(len(flags), KIND_ITEM, name, room_index, i, p.name))
        for i, p in slots[:1]:
            defeated.append(DefeatedEntry(len(defeated), p.kind, name, room_index, i, p.name))
            flags.append(FlagEntry(len(flags), KIND_BOSS_REWARD, name, room_index, i, p.name))
    if len(flags) > MAX_FLAGGED_ITEMS:
        errors.add_text("maps", 1, "placements", f"at most {MAX_FLAGGED_ITEMS} Placed_Items plus Boss rewards (R6.16)",
                        f"{len(flags)} ({sum(f.kind == KIND_ITEM for f in flags)} Placed_Items, "
                        f"{sum(f.kind == KIND_BOSS_REWARD for f in flags)} Boss rewards)")
    if len(defeated) > MAX_DEFEATED_FLAGS:
        errors.add_text("maps", 1, "placements", f"at most {MAX_DEFEATED_FLAGS} Bosses (R6.17)", f"{len(defeated)} Bosses")
    if len(errors.errors) != before:
        return None
    return FlagTable(tuple(flags), tuple(defeated))


def format_flag_lines(table: FlagTable) -> list[str]:
    """The Flag_Index and Defeated_Flag lines of the map file (R6.18, R6.24), one per flag, in index order."""
    lines = [f"flag {e.flag_index} {e.kind.replace(' ', '_')} room={e.room} room_index={e.room_index} name={e.name}" for e in table.flags]
    lines += [f"defeated {e.defeated_index} {e.kind} room={e.room} room_index={e.room_index} name={e.name}" for e in table.defeated]
    return lines
