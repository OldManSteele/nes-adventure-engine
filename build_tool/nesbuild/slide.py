"""The slide Ability for the Build_Tool (task 13A.9; docs/spec-proposals/catalog-13b.md "Slide: details", decisions in docs/spec-proposals/slide-13a9.md).
An Ability whose effect is `slide` (params `duration`, 8 to 32 frames, default 16, and `speed`, default 2.5 pixels a frame; R18.12) gives the Player the SLIDING state of physics.s:
Down, a horizontal direction and a new B press while standing slide the Player for `duration` steps at `speed` pixels a step with a low hitbox 12 pixels tall (R18.13, bottom edge kept). A project with such an Ability builds with -D SLIDE
(build.slide_in_use), and its config_generated.h gets SLIDE_ABILITY, SLIDE_FRAMES, SLIDE_SPEED (Fixed_Point_8_8) and SLIDE_HEIGHT. Every other project keeps its bytes.
Checks (each a Config_Error):
  - at most one Ability has the `slide` effect (the Engine has one set of slide constants);
  - the standing Player_Hitbox is taller than the 12 pixels of the slide hitbox (else the hitbox would not shrink);
  - a low passage is at most the slide distance (frames x speed, rounded down) long. A low passage is a horizontal run of Metatile columns, on one floor row, where the
    standing hitbox would overlap a solid Metatile and the low hitbox would not; it ends at a column where the Player can stand or where a wall blocks the low hitbox too.
    A low passage that reaches the left or right edge of a Room that has a Doorway on that edge is refused too (the Player could leave the Room low).
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Mapping
from .diagnostics import ErrorList
from .sprites import _files
EFFECT = "slide"
DEFAULT_DURATION, DEFAULT_SPEED = 16, 2.5
HEIGHT = 12                             # the slide hitbox height (R18.13)
METATILE = 16
FLOORS = ("solid", "platform")
@dataclass(frozen=True)
class Slide:
    name: str
    id: int
    frames: int                             # the `duration` param
    speed: float
    height: int
    file: str
    line: int
    @property
    def distance(self) -> int:
        """The distance of the timed part of the slide in whole pixels (the Engine adds the Fixed_Point_8_8 speed once a step)."""
        return int(self.frames * self.speed)
@dataclass(frozen=True)
class LowPassage:
    room: str
    row: int            # the Metatile row the Player is in (the floor is the row below)
    first: int          # first and last Metatile column
    last: int
    @property
    def length(self) -> int:
        return (self.last - self.first + 1) * METATILE
    def text(self) -> str:
        return f"a low passage of {self.length} pixels in Room {self.room}, Metatile row {self.row}, columns {self.first} to {self.last}"
def _line(rec: Any, key: str) -> int:
    return getattr(rec, "key_lines", {}).get(key, getattr(rec, "line", 1))
def slide_abilities(models: Mapping[str, Any]) -> list[Slide]:
    out = []
    for file, data in _files(models, "abilities"):
        for a in data.get("abilities", ()):
            if a.get("effect") != EFFECT:
                continue
            p = a.get("params") or {}
            out.append(Slide(a.get("name"), a.get("id"), p.get("duration", DEFAULT_DURATION), float(p.get("speed", DEFAULT_SPEED)), HEIGHT,
                             f"config/{file}", getattr(a, "line", 1)))
    return out
def slide_ability(models: Mapping[str, Any]) -> Slide | None:
    """The slide Ability of the project (the first one in file order), or None."""
    found = slide_abilities(models)
    return found[0] if found else None
def check_slide_abilities(models: Mapping[str, Any], hitbox: tuple[int, int, int, int], errors: ErrorList) -> Slide | None:
    """The one-Ability and height rules. Returns the slide Ability when the rules hold (the passage check needs it), else None."""
    found = slide_abilities(models)
    if not found:
        return None
    ok = True
    for extra in found[1:]:
        errors.add_text(extra.file, extra.line, f"abilities[{extra.name}].effect", f"at most one Ability with the effect slide ({found[0].name} has it)", f'"{EFFECT}"')
        ok = False
    s = found[0]
    if not float(s.speed * 256).is_integer():
        errors.add_text(s.file, s.line, f"abilities[{s.name}].params.speed", "a speed that is a multiple of 1/256 pixel (Fixed_Point_8_8, R15.8)", f"{s.speed:g}")
        ok = False
    standing = hitbox[1]
    if s.height >= standing:
        errors.add_text(s.file, s.line, f"abilities[{s.name}].effect", f"a standing Player_Hitbox taller than the {s.height} pixels of the slide hitbox (R18.13)",
                        f"a standing Player_Hitbox {standing} pixels tall")
        ok = False
    return s if ok else None
def _kind(room: Any, table: Any, row: int, col: int) -> str:
    """The Collision_Type name at a Metatile; outside the Room it is empty (collide.s)."""
    if not (0 <= row < room.height and 0 <= col < room.width) or table is None or not room.metatiles:
        return "empty"
    index = room.metatiles[row * room.width + col]
    return table.entries[index].collision if index < len(table) else "empty"
def _solid_in(room: Any, table: Any, col: int, top: int, bottom: int) -> bool:
    """True when a solid Metatile of column `col` overlaps the pixel rows top .. bottom."""
    return any(_kind(room, table, r, col) == "solid" for r in range(top // METATILE, bottom // METATILE + 1))
def low_passages(room: Any, table: Any, standing_h: int, slide_h: int) -> list[LowPassage]:
    """Every low passage of `room`, row by row from the top, left to right."""
    out = []
    for row in range(room.height - 1):
        floor_top = (row + 1) * METATILE
        run: list[int] = []
        for col in range(room.width + 1):
            low = False
            if col < room.width and _kind(room, table, row + 1, col) in FLOORS and _kind(room, table, row, col) != "solid":
                low = _solid_in(room, table, col, floor_top - standing_h, floor_top - 1) and not _solid_in(room, table, col, floor_top - slide_h, floor_top - 1)
            if low:
                run.append(col)
            elif run:
                out.append(LowPassage(room.name, row, run[0], run[-1]))
                run = []
    return out
def _doorway_sides(room: Any) -> set[str]:
    return {d.direction for d in getattr(room, "doorways", ())}
def check_low_passages(world: Any, slide: Slide, errors: ErrorList) -> None:
    """The passage rules for every Room of `world` (rooms.World)."""
    standing_h = world.hitbox[1]
    for name in world.room_order():
        room = world.rooms[name]
        sides = _doorway_sides(room)
        for p in low_passages(room, world.table, standing_h, slide.height):
            path = f"room {name} low passage"
            if p.length > slide.distance:
                errors.add_text(room.file, 1, path, f"a low passage of at most {slide.distance} pixels, the slide distance of {slide.name} ({slide.frames} frames at {slide.speed:g} pixels a frame, R18.16)",
                                p.text())
            for side, edge in (("left", 0), ("right", room.width - 1)):
                if side in sides and edge in (p.first, p.last):
                    errors.add_text(room.file, 1, path, f"a low passage that does not reach the {side} edge of a Room with a {side} Doorway (the Player would leave the Room low)", p.text())
def slide_constants(models: Mapping[str, Any]) -> list:
    """The config_generated.h constants of the slide Ability (none without one)."""
    from .codegen import Const
    from .physics import to_fixed
    s = slide_ability(models)
    if s is None or not isinstance(s.id, int):
        return []
    return [Const("SLIDE_ABILITY", s.id, f"Ability_ID of the slide Ability {s.name} (task 13A.9)"),
            Const("SLIDE_FRAMES", s.frames, "the slide duration in frames (R18.12)"),
            Const("SLIDE_SPEED", to_fixed(s.speed), f"Fixed_Point_8_8, {s.speed} pixels a frame"),
            Const("SLIDE_HEIGHT", s.height, "the height of the slide Player_Hitbox in pixels (R18.13, bottom edge kept)")]
def report_lines(models: Mapping[str, Any], hitbox: tuple[int, int, int, int]) -> list[str]:
    """The Physics_Report line of the slide (R15.11): the duration, the speed, the slide distance (the speed added once a frame, as the Physics_Step does) and the two hitboxes."""
    s = slide_ability(models)
    if s is None:
        return []
    return [f"  Slide of {s.name}: {s.frames} frames at {s.speed:g} pixels a frame ({s.distance} pixels); hitbox {hitbox[0]} x {s.height} while sliding, {hitbox[0]} x {hitbox[1]} standing"]
