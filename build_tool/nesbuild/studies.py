"""Study rooms: the Desk save and the teleport (task 28.9 part 1; R59; design 5.25; decisions D12 to D16 of docs/spec-proposals/mage-game-engine-features.md).
Game_Config: `studies:` in config/game.yaml, at most MAX_STUDIES entries `{room: <Room name>, name: <menu text>}` (the Schema checks the count, `room` is a known Room, `name` is 1 to NAME_MAX characters),
and a Tiled placement of the kind `Desk` (KIND) in the Room of each Study. The position of the placement is the Player_Position where the Player stands at the Desk (as a Checkpoint). The Desk is not in
the Room blob (no Room header change); the Build_Tool emits tables with each Study's Room index and Desk position instead. A project with studies builds its --game ROM with -D STUDIES (build.studies_in_use)
and links the Message_Popup; a project without studies and without a Desk builds the same bytes as before.
Config_Errors (file, line, field, expected, found): a Study Room without a Desk; a Desk in a Room that is not a Study; a Desk while `saves` is false (each names the Room, R59.1); a Room listed twice; two Desks in
a Room; a name with a character that the character map has no Tile for; more Defeated_Flags than the Engine array holds (Bosses plus Studies at most MAX_FLAG_BITS).
Saved flag (D13): the Saved flag of Study i is bit `Bosses + i` of the Defeated_Flag array (`defeated_flags[]`, DEFEATED_BYTES = 4, 32 bits), the bits after the Defeated_Flags of the Bosses; the flags field of
the Save_Record holds ceil((Bosses + Studies) / 8) bytes there (save.layout_of). No Save_Record format change; a game without studies has the same flag bytes.
Generated for a project with studies (config_generated.h: STUDY_COUNT, STUDY_FLAG_BASE, STUDY_TEXT_SAVE, STUDY_TEXT_TELEPORT, STUDY_TEXT_FIRST; studies_generated.h: the tables; message_text.s: the pop_text entries):
  study_room[i]  u8 Room index of Study i       study_x[i], study_y[i]  u16 Desk Player_Position       study_flag[i]  u8 bit number of the Saved flag in defeated_flags[] (byte = bit >> 3, mask = 1 << (bit & 7))
Message_Popup texts (two lines each, ids after the `strings` of text.yaml): STUDY_TEXT_SAVE "> SAVE" / "  TELEPORT", STUDY_TEXT_TELEPORT "  SAVE" / "> TELEPORT", STUDY_TEXT_FIRST + i "TELEPORT TO" / "< NAME >".
The arrows are the HUD font Tiles 28 ("<") and 30 (">"): rom.with_study_cursors draws them when the game's own font leaves them blank."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Mapping
from .diagnostics import ErrorList

KIND = "Desk"                       # the Tiled object class of the placement (the kinds Checkpoint, Item, ... are capitalised the same way)
MAX_STUDIES = 16                    # R59.1
NAME_MAX = 20                       # characters; "< " and " >" and the 26 Tiles of the popup line leave 22, 20 keeps two spare
MAX_FLAG_BITS = 32                  # defeated_flags[DEFEATED_BYTES = 4]: Bosses plus Studies
GAME_FILE = "config/game.yaml"
HEADER_NAME = "studies_generated.h"
TILE_LEFT, TILE_RIGHT = 28, 30      # "<" and ">" of the HUD font (ASCII minus 32)
LINE_TELEPORT_TO = "TELEPORT TO"
@dataclass(frozen=True)
class Study:
    room: str
    name: str
    line: int
def _line(rec: Any, key: str) -> int:
    return getattr(rec, "key_lines", {}).get(key, getattr(rec, "line", 1))
def studies_of(models: Mapping[str, Any]) -> list[Study]:
    """The `studies` entries of game.yaml in file order (a value the Schema refused is read as given or skipped; the build stops at the Schema)."""
    out = []
    for e in (models.get("game.yaml") or {}).get("studies") or ():
        if isinstance(e, Mapping) and isinstance(e.get("room"), str):
            out.append(Study(e["room"], str(e.get("name", "")), getattr(e, "line", 1)))
    return out
def desks_of(rooms: Mapping[str, Any]) -> list[tuple[Any, Any]]:
    """(Room, placement) of every Desk, in Room name order then Tiled order."""
    return [(r, p) for _n, r in sorted(rooms.items()) for p in r.placements if p.kind == KIND]
def in_use(models: Mapping[str, Any], rooms: Mapping[str, Any]) -> bool:
    """True for a project with a `studies` list or a Desk (content symbol STUDIES, design 1.3)."""
    return bool(studies_of(models)) or bool(desks_of(rooms))
def room_order(models: Mapping[str, Any]) -> list[str]:
    """The Room names in Room index order (the order of `rooms` over the Areas of areas.yaml)."""
    return [r for a in (models.get("areas.yaml") or {}).get("areas") or () for r in a.get("rooms", ())]
def boss_count(rooms: Mapping[str, Any]) -> int:
    """The Defeated_Flags: one per Room that holds a Boss placement (flags.py, save.layout_of)."""
    return sum(any(p.kind == "Boss" for p in r.placements) for r in rooms.values())
def check_studies(models: Mapping[str, Any], rooms: Mapping[str, Any], errors: ErrorList) -> None:
    """The Config_Errors of the module text. The count (at most MAX_STUDIES), the known Room and the name length are the Schema's."""
    from .charmap import charmap_of, unmapped, words
    from .saves import saves_on
    studies = studies_of(models)
    listed = {s.room for s in studies}
    desks = desks_of(rooms)
    game = models.get("game.yaml") or {}
    seen: set[str] = set()
    for s in studies:
        if s.room in seen:
            errors.add_text(GAME_FILE, s.line, f"studies[{s.room}].room", "each Room at most once in `studies` (a Room holds one Desk, R59.1)", f'"{s.room}" listed twice')
        seen.add(s.room)
        bad = unmapped(s.name, charmap_of(models))
        if bad:
            errors.add_text(GAME_FILE, s.line, f"studies[{s.room}].name", f"a name of {words(models)} (the Message_Popup font, R59.1)", f'"{s.name}": {", ".join(repr(c) for c in bad)} not in the character map')
        if s.room in rooms and not any(p.kind == KIND for p in rooms[s.room].placements):
            errors.add_text(GAME_FILE, s.line, f"studies[{s.room}].room", f"a `{KIND}` placement in the Room {s.room} (a Study needs its Desk, R59.1)", f"no {KIND.lower()} in the Room {s.room}")
    if studies:
        bad = unmapped("SAVE TELEPORT TO", charmap_of(models))
        if bad:
            errors.add_text(GAME_FILE, _line(game, "studies"), "studies", f"a character map with a Tile for every letter of the Teleport_Menu words SAVE, TELEPORT and TO (R59.2)", f"no Tile for {', '.join(repr(c) for c in bad)}")
    per_room: dict[str, int] = {}
    for room, p in desks:
        per_room[room.name] = per_room.get(room.name, 0) + 1
        if per_room[room.name] > 1:
            errors.add_text(room.file, p.line, f"placements[{p.name or KIND}]", f"at most one {KIND} in the Room {room.name} (R59.1)", f"a second {KIND}")
            continue
        if room.name not in listed:
            errors.add_text(room.file, p.line, f"placements[{p.name or KIND}]", f"the Room {room.name} listed in `studies` of {GAME_FILE} (a {KIND} belongs to a Study, R59.1)", f"a {KIND} in the Room {room.name}, which is not a Study")
        if not saves_on(models):
            errors.add_text(room.file, p.line, f"placements[{p.name or KIND}]", f"`saves: true` in {GAME_FILE} (the {KIND} in the Room {room.name} writes the Save_Record, R59.1)", "saves is false or absent")
    if studies and boss_count(rooms) + len(studies) > MAX_FLAG_BITS:
        errors.add_text(GAME_FILE, _line(game, "studies"), "studies", f"Bosses plus Studies at most {MAX_FLAG_BITS} (the Saved flags follow the Defeated_Flags, D13)", f"{boss_count(rooms)} Bosses and {len(studies)} Studies")
def study_rows(models: Mapping[str, Any], rooms: Mapping[str, Any]) -> list[tuple[int, int, int, int]]:
    """(Room index, x, y, flag bit) of each Study in `studies` order. A Study whose Room or Desk is missing is skipped (the check reports it)."""
    order = room_order(models)
    base = boss_count(rooms)
    out = []
    for i, s in enumerate(studies_of(models)):
        room = rooms.get(s.room)
        desk = next((p for p in room.placements if p.kind == KIND), None) if room is not None else None
        if desk is None or s.room not in order:
            continue
        out.append((order.index(s.room), desk.x, desk.y, base + i))
    return out
def studies_constants(models: Mapping[str, Any], rooms: Mapping[str, Any]) -> list:
    """The config_generated.h constants (none without studies)."""
    from .codegen import Const
    studies = studies_of(models)
    if not studies:
        return []
    from .message_text import text_keys
    first = len(text_keys(models))
    return [Const("STUDY_COUNT", len(studies), "Studies (game.yaml studies, R59.1)"),
            Const("STUDY_FLAG_BASE", boss_count(rooms), "bit of the Saved flag of Study 0 in defeated_flags[]; Study i is STUDY_FLAG_BASE + i (study_flag[i], D13)"),
            Const("STUDY_TEXT_SAVE", first, "pop_text id of the Teleport_Menu with the cursor on SAVE"),
            Const("STUDY_TEXT_TELEPORT", first + 1, "pop_text id of the Teleport_Menu with the cursor on TELEPORT"),
            Const("STUDY_TEXT_FIRST", first + 2, "pop_text id of the TELEPORT TO text of Study 0; Study i is STUDY_TEXT_FIRST + i")]
def format_header(models: Mapping[str, Any], rooms: Mapping[str, Any]) -> str:
    """`studies_generated.h`: the tables of the module text, written only for a project with studies. Included by one Engine C file (it defines the arrays); needs config_generated.h first."""
    rows = study_rows(models, rooms)
    col = lambda i, fmt="{}": ", ".join(fmt.format(r[i]) for r in rows) or "0"       # noqa: E731
    return "\n".join(["/* studies_generated.h: generated by the Build_Tool (task 28.9). Do not edit. Included by one Engine C file only; config_generated.h (STUDY_COUNT) comes first. */",
                      "#ifndef STUDIES_GENERATED_H", "#define STUDIES_GENERATED_H",
                      f"const unsigned char study_room[STUDY_COUNT] = {{ {col(0)} }};", f"const unsigned int study_x[STUDY_COUNT] = {{ {col(1)} }};",
                      f"const unsigned int study_y[STUDY_COUNT] = {{ {col(2)} }};", f"const unsigned char study_flag[STUDY_COUNT] = {{ {col(3)} }};", "#endif", ""])
def popup_texts(models: Mapping[str, Any]) -> list[tuple[str, list[list[int]]]]:
    """(comment, rows of font Tiles) of the Teleport_Menu texts in id order: SAVE, TELEPORT, then one for each Study."""
    from .charmap import charmap_of, text_to_tiles
    cmap = charmap_of(models)
    t = lambda s: text_to_tiles(s, "studies", GAME_FILE, cmap)       # noqa: E731
    sp = t(" ")
    out = [("study menu: cursor on SAVE", [[TILE_RIGHT, *sp, *t("SAVE")], [*sp, *sp, *t("TELEPORT")]]),
           ("study menu: cursor on TELEPORT", [[*sp, *sp, *t("SAVE")], [TILE_RIGHT, *sp, *t("TELEPORT")]])]
    for s in studies_of(models):
        out.append((f"study: {s.name}", [t(LINE_TELEPORT_TO), [TILE_LEFT, *sp, *t(s.name), *sp, TILE_RIGHT]]))
    return out
def popup_source(models: Mapping[str, Any]) -> list[str]:
    """The assembler lines of the pop_text_N entries (ids after the `strings`), written in the copy segment of message_text.s; the caller adds them to pop_text_ptr."""
    from .message_text import text_keys
    first = len(text_keys(models))
    out = []
    for k, (comment, rows) in enumerate(popup_texts(models)):
        out.append(f"pop_text_{first + k}:                    ; {comment}")
        out.append(f"    .byte {len(rows)}")
        out += [f"    .byte {len(r)}, {', '.join(str(x) for x in r)}" for r in rows]
    return out
CURSOR_GLYPHS = {TILE_LEFT: bytes((0x08, 0x10, 0x20, 0x40, 0x20, 0x10, 0x08, 0x00)),          # "<" in the shape of the font: bit plane 0 (bit plane 1 is the font's background, all ones)
                 TILE_RIGHT: bytes((0x40, 0x20, 0x10, 0x08, 0x10, 0x20, 0x40, 0x00))}         # ">" (the same glyph as rom.FLOW_CURSOR_GLYPH)
def with_study_cursors(hud_chr: bytes) -> bytes:
    """The HUD font of a ROM with studies, with the glyphs "<" (Tile 28) and ">" (Tile 30) of the Teleport_Menu. A Tile that the game's own PNG draws (plane 0 not blank) is kept as it is."""
    out = bytearray(hud_chr)
    for tile, glyph in CURSOR_GLYPHS.items():
        at = tile * 16
        if not any(out[at:at + 8]):
            out[at:at + 16] = glyph + b"\xff" * 8
    return bytes(out)
