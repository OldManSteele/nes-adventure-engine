"""The HUD file across files (task 13.1 part B; R45.7, R45.22, R45.24, R45.28, decision 10 of docs/spec-proposals/hud-13-1.md).
`engine/schema/hud.schema.yaml` checks each field alone. This module checks what needs the whole file or other files:
- R45.7 and R45.22: every element and icon lies inside the HUD_Band (32 x 4 Tiles); an icon overlaps no other icon and no element; an icon of a
  Special_Item's Ability has a `highlight_tile`; every Tile that an element, icon or highlight names is a Tile of the HUD bank (128 Tiles, and no
  more than the HUD PNG holds).
- Decision 10: the Health bar is wide enough for `max_health / segment_size` segments, rounded up, one Tile a segment.
- R45.24: an essential element outside the HUD_Safe_Area (tile rows 2 and 3, columns 1 to 30) is a warning; the build goes on.
- R45.28: the HUD PNG uses only the colour indices 1 to 3 (index 0 is the shared backdrop). Only this bank is checked; `chrconv` still allows 0 for the others.
`hud_table` builds the bytes of the ROM `hud` table (layout below). The `--hud` ROM of task 13.1 (part C1) links it as the fixed-bank table `hud_table` (build.py `stage_pipeline`); no other ROM has it.

Tiles of a picture (decision 13): the HUD PNG is 16 Tiles wide, so an icon of `width` x `height` Tiles uses `tile + 16 * row + column` (a 2 x 2 icon: `tile`,
`tile + 1`, `tile + 16`, `tile + 17`), and the same from `highlight_tile`. A 2-high icon needs `tile + 16` at most 127. Tiles 126 and 127 are refused for every
element, icon and highlight (decision 14: the stripes replace them at link time); font Tiles stay allowed. `decorative` on an icon (decision 15) only
silences the R45.24 warning; it is not in the ROM table (the 7 icon bytes have no flags byte). An element names one Tile with `tile`.

Health bar Tiles (task 13.1 part C2, decision 16): one Tile a segment, `segment_size` Health a segment. The full segment is the element's `tile`, the empty segment is `tile + 1` (the next Tile
of the HUD bank; the art is the user's), and a bar position past `ceil(max_health / segment_size)` is the space Tile 0. A segment that holds any Health counts as full: the full segments are
`ceil(health / segment_size)` (health 1 to segment_size = 1 segment, 0 = none). Weapon_Meter `tile` is the first of 11 (digits 0 to 9, infinity).
ROM `hud_name_init` table (the --hud ROM only, `hud_name_table`): 9 bytes, the `player_name` of starting_state.yaml as HUD font Tiles (ASCII code - 32; A to Z, 0 to 9 and space), at most 8,
padded with the space Tile 0 to 8, then 0xFF. `hud_new_game` copies it to the RAM string `hud_name`; the name entry screen of task 12 will write that string instead.
ROM `hud` table: 24 header bytes, then 7 bytes for each icon (icons in the order of hud.yaml). 0xFF in a Tile byte means "none". A field of an element that the
file does not define is 0.
  0  flags: bit 0 player_name, bit 1 health_bar, bit 2 weapon_meter, bit 3 message_line (1 = defined)
  1  player_name x      2  player_name y      3  player_name length (1 to 8)
  4  health_bar x       5  health_bar y       6  health_bar width     7  segment_size (1 to 255)     8  health_bar tile
  9  weapon_meter x     10 weapon_meter y     11 weapon_meter width   12 normal_color  13 highlight_color  (NES colour values 0 to 63)
  14 flash_interval_frames  15 flash_frames  16 flash_threshold       23 weapon_meter tile
  17 message_line x     18 message_line y     19 message_line width (8 to 28)    20, 21 message_frames (low byte, high byte)
  22 icon count
  24 + 7 * i: Ability id (the `id` of abilities.yaml), x, y, width, height, tile, highlight_tile
"""
from __future__ import annotations
from pathlib import Path
from typing import Any, Mapping
from .chrconv import TILE, read_indexed_png
from .diagnostics import ErrorList, display_path

BAND_W, BAND_H = 32, 4                  # the HUD_Band in Tiles (256 x 32 pixels)
SAFE_X0, SAFE_X1, SAFE_Y0, SAFE_Y1 = 1, 30, 2, 3        # the HUD_Safe_Area in Tiles (R45.24): columns 1 to 30, rows 2 and 3
BANK_TILES = 128
PNG_COLUMNS = 16                        # Tiles in a row of the HUD PNG (decision 13)
RESERVED_TILES = (126, 127)             # replaced by the stripes at link time (decision 14)
NO_TILE = 0xFF
FILE = "config/hud.yaml"
MESSAGE_PATH = "elements.message_line"
HEADER_BYTES, ICON_BYTES = 24, 7
MAX_TILE_ERRORS = 10                    # as in chrconv: a wrong picture is reported with its first Tiles
DEFAULT_MESSAGE = (2, 3, 28, 120)       # R45.27: x, y, width, message_frames when the element is given as `message_line: {}`


def _line(rec: Any, key: str | None = None) -> int:
    lines = getattr(rec, "key_lines", {})
    return lines.get(key, getattr(rec, "line", 1)) if key else getattr(rec, "line", 1)


def _items(hud: Mapping[str, Any]) -> list[tuple[str, str, Any, int, int, str]]:
    """Every element and icon of the file: (kind, path, record, width, height, name). Icons come after the elements."""
    out = []
    for name, rec in (hud.get("elements") or {}).items():
        out.append(("element", f"elements.{name}", rec, rec["width"], rec.get("height", 1), name))
    for icon in hud.get("icons") or []:
        out.append(("icon", f"icons[{icon['ability']}]", icon, icon.get("width", 1), icon.get("height", 1), icon["ability"]))
    return out


def _extent(rec: Any, w: int, h: int) -> str:
    return f"columns {rec['x']} to {rec['x'] + w - 1}, rows {rec['y']} to {rec['y'] + h - 1}"


def _special_abilities(models: Mapping[str, Any]) -> dict[str, str]:
    from .weapons import _sections
    return {s["ability"]: s["name"] for _file, s in _sections(models)[1]}


def used_tiles(hud: Mapping[str, Any]) -> list[tuple[str, int, int, str]]:
    """Every Tile range that the file names: (path, first Tile, Tile count, what it is). Used by the 128-Tile check."""
    out = []
    for name, rec in (hud.get("elements") or {}).items():
        for key in ("tile",):
            if key in rec:
                out.append((f"elements.{name}.{key}", rec[key], 1, f"the element {name}"))
    for icon in hud.get("icons") or []:
        w, h = icon.get("width", 1), icon.get("height", 1)
        for key, what in (("tile", f"the icon of {icon['ability']}"), ("highlight_tile", f"the highlighted icon of {icon['ability']}")):
            if key in icon:
                for row in range(h):                    # one range for each row of the 16-wide PNG layout
                    out.append((f"icons[{icon['ability']}].{key}", icon[key] + PNG_COLUMNS * row, w, what))
    return out


def check_hud(models: Mapping[str, Any], errors: ErrorList) -> None:
    """The checks that need only the config files (everything but the PNG). Errors and the R45.24 warning go to `errors`."""
    check_messages(models, errors)
    hud = models.get("hud.yaml")
    if not hud:
        return
    items = _items(hud)
    outside: set[str] = set()
    for kind, path, rec, w, h, name in items:
        if rec["x"] + w > BAND_W or rec["y"] + h > BAND_H:
            outside.add(path)
            who = f"the icon of the Ability {name}" if kind == "icon" else f"the HUD element {name}"
            errors.add_text(FILE, _line(rec), path, f"an extent inside the HUD_Band of {BAND_W} x {BAND_H} Tiles (x + width at most {BAND_W}, y + height at most {BAND_H})",
                            f"{who} at x {rec['x']}, y {rec['y']}, width {w}, height {h}: x + width = {rec['x'] + w}, y + height = {rec['y'] + h}")
    _check_icons(models, hud, items, outside, errors)
    _check_bar(models, hud, errors)
    _check_meter(hud, errors)
    for kind, path, rec, w, h, name in items:
        if path in outside or rec.get("decorative"):
            continue
        if rec["x"] < SAFE_X0 or rec["x"] + w - 1 > SAFE_X1 or rec["y"] < SAFE_Y0 or rec["y"] + h - 1 > SAFE_Y1:
            errors.add_text(FILE, _line(rec), path, f"an essential element inside the HUD_Safe_Area (tile rows {SAFE_Y0} to {SAFE_Y1}, columns {SAFE_X0} to {SAFE_X1}; "
                            f"pixels x 8 to 247, y 16 to 31), or `decorative: true`", f"{name} at {_extent(rec, w, h)}", severity="warning")


def _check_icons(models, hud, items, outside, errors) -> None:
    special = _special_abilities(models)
    icons = [it for it in items if it[0] == "icon"]
    for kind, path, icon, w, h, name in icons:
        if name in special and "highlight_tile" not in icon:
            errors.add_text(FILE, _line(icon), f"{path}.highlight_tile", f"an integer from 0 to {BANK_TILES - 1} (the Ability {name} is the Ability of the Special_Item {special[name]}, which needs a highlighted graphic)", "missing")
        if path in outside:
            continue
        for okind, opath, orec, ow, oh, oname in items:
            if opath == path or opath in outside or opath == MESSAGE_PATH or (okind == "icon" and opath < path):      # each pair of icons is reported once
                continue                                                      # the message line covers the row-3 elements while a message shows (decision 5), so it may overlap an icon
            if _overlap(icon, w, h, orec, ow, oh):
                other = f"the icon of the Ability {oname}" if okind == "icon" else f"the HUD element {oname}"
                errors.add_text(FILE, _line(icon), path, "an area that no other icon and no element covers",
                                f"the icon of the Ability {name} ({_extent(icon, w, h)}) overlaps {other} ({_extent(orec, ow, oh)})")
    check_tiles(hud, errors, BANK_TILES, 0)


def _icon_line(hud, tpath: str) -> int:
    if tpath.startswith("elements."):
        _e, name, key = tpath.split(".")
        rec = hud["elements"][name]
        return _line(rec, key)
    ability = tpath[len("icons["):tpath.index("]")]
    key = tpath.rsplit(".", 1)[1]
    for icon in hud["icons"]:
        if icon["ability"] == ability:
            return _line(icon, key)
    return 1


def _overlap(a, aw, ah, b, bw, bh) -> bool:
    return a["x"] < b["x"] + bw and b["x"] < a["x"] + aw and a["y"] < b["y"] + bh and b["y"] < a["y"] + ah


def check_tiles(hud: Mapping[str, Any], errors: ErrorList, bank: int, reported: int) -> None:
    """Every Tile range that the file names must end inside the first `bank` Tiles (R45.22). With `reported` set (the second call, for a HUD PNG of fewer
    than 128 Tiles), a range that ends beyond `reported` is left out, because the first call already reported it."""
    why = f"the bank holds {BANK_TILES} Tiles" if bank >= BANK_TILES else f"the HUD PNG holds {bank} Tiles"
    for tpath, first, count, what in used_tiles(hud):
        end = first + count
        hit = [t for t in RESERVED_TILES if first <= t < end]
        if hit and not reported:
            errors.add_text(FILE, _icon_line(hud, tpath), tpath, f"a Tile other than {RESERVED_TILES[0]} and {RESERVED_TILES[1]} (the stripes replace them at link time)",
                            "Tile " + " and ".join(str(t) for t in hit) + f" for {what}")
        if end <= bank or (reported and end > reported):
            continue
        errors.add_text(FILE, _icon_line(hud, tpath), tpath, f"Tiles inside the HUD bank (Tiles 0 to {bank - 1}: {why})",
                        f"Tile {first}" + (f" to {end - 1}" if count > 1 else "") + f" for {what}, so the bank needs {end} Tiles")


def _check_bar(models: Mapping[str, Any], hud: Mapping[str, Any], errors: ErrorList) -> None:
    bar = (hud.get("elements") or {}).get("health_bar")
    health = (models.get("starting_state.yaml") or {}).get("max_health")
    if bar is None or not isinstance(health, int):
        return
    segments = -(-health // bar["segment_size"])
    if segments > bar["width"]:
        errors.add_text(FILE, _line(bar, "width"), "elements.health_bar.width",
                        f"a width of at least {segments} Tiles (max_health {health} of starting_state.yaml divided by segment_size {bar['segment_size']}, rounded up, one Tile for each segment)",
                        f"width {bar['width']}")


METER_MIN_WIDTH = 3                     # R45.4: up to three digits (task 13.1 part E)
def _check_meter(hud: Mapping[str, Any], errors: ErrorList) -> None:
    meter = (hud.get("elements") or {}).get("weapon_meter")
    if meter is not None and meter["width"] < METER_MIN_WIDTH:
        errors.add_text(FILE, _line(meter, "width"), "elements.weapon_meter.width",
                        f"a width of at least {METER_MIN_WIDTH} Tiles (the Weapon_Meter shows up to three digits, R45.4)", f"width {meter['width']}")
    palette = hud.get("palette")
    if meter is not None and palette and palette[0] != meter["normal_color"]:
        # palette 3 colour 1 is the Weapon_Meter's own entry: the Room load writes palette[0] and the flash writes normal_color back at its end (task 13.1 part G, decision 22 item 3)
        errors.add_text(FILE, _line(hud, "palette"), "palette[0]", f"the same colour as elements.weapon_meter.normal_color ({meter['normal_color']}): palette 3 colour 1 is the Weapon_Meter's entry, "
                        "written by the Room load and by the end of a flash", f"palette[0] {palette[0]}")
def check_hud_png(project: Path, models: Mapping[str, Any], errors: ErrorList) -> None:
    """The checks that read the HUD PNG: colour index 0 is never used (R45.28), and a Tile that the file names exists in the PNG (R45.22). A PNG that is missing or
    unreadable is not reported here (the ROM stage reports it)."""
    hud = models.get("hud.yaml")
    if not hud or not (project / hud["graphics"]).is_file():
        return
    path = project / hud["graphics"]
    img = read_indexed_png(path, project, ErrorList())
    if img is None or img.width % TILE or img.height % TILE or not img.width or not img.height:
        return
    cols, rows = img.width // TILE, img.height // TILE
    if cols * rows < BANK_TILES:
        check_tiles(hud, errors, cols * rows, BANK_TILES)       # the references beyond the PNG but inside the 128 Tiles
    shown = display_path(path, project)
    bad = 0
    for ty in range(rows):
        for tx in range(cols):
            hit = next(((x, y) for y in range(ty * TILE, ty * TILE + TILE) for x in range(tx * TILE, tx * TILE + TILE) if img.indices[y * img.width + x] == 0), None)
            if hit is None:
                continue
            bad += 1
            if bad <= MAX_TILE_ERRORS:
                errors.add_text(shown, 1, f"tile[column {tx}, row {ty}]", "pixel color indices 1 to 3 (index 0 is the backdrop color that every palette shares)",
                                f"color index 0 at pixel ({hit[0]}, {hit[1]})")
    if bad > MAX_TILE_ERRORS:
        errors.add_text(shown, 1, "tiles", "pixel color indices 1 to 3", f"{bad - MAX_TILE_ERRORS} more Tiles with color index 0")


def hud_table(models: Mapping[str, Any]) -> bytes:
    """The bytes of the ROM `hud` table (layout in the module text). Linked into the `--hud` ROM only (task 13.1 part C1)."""
    hud = models.get("hud.yaml") or {}
    el = hud.get("elements") or {}
    t = bytearray(HEADER_BYTES)
    name, bar, meter, msg = el.get("player_name"), el.get("health_bar"), el.get("weapon_meter"), el.get("message_line")
    t[8] = t[23] = NO_TILE
    if name is not None:
        t[0] |= 1
        t[1:4] = bytes((name["x"], name["y"], name.get("length", 8)))
    if bar is not None:
        t[0] |= 2
        t[4:8] = bytes((bar["x"], bar["y"], bar["width"], bar["segment_size"]))
        t[8] = bar.get("tile", NO_TILE)
    if meter is not None:
        t[0] |= 4
        t[9:17] = bytes((meter["x"], meter["y"], meter["width"], meter["normal_color"], meter["highlight_color"],
                         meter.get("flash_interval_frames", 4), meter.get("flash_frames", 30), meter.get("flash_threshold", 3)))
        t[23] = meter.get("tile", NO_TILE)
    if msg is not None:
        t[0] |= 8
        frames = msg.get("message_frames", DEFAULT_MESSAGE[3])
        t[17:22] = bytes((msg.get("x", DEFAULT_MESSAGE[0]), msg.get("y", DEFAULT_MESSAGE[1]), msg.get("width", DEFAULT_MESSAGE[2]), frames & 0xFF, frames >> 8))
    icons = hud.get("icons") or []
    t[22] = len(icons)
    ids = {a["name"]: a["id"] for a in ((models.get("abilities.yaml") or {}).get("abilities") or [])}
    for icon in icons:
        t += bytes((ids[icon["ability"]], icon["x"], icon["y"], icon.get("width", 1), icon.get("height", 1), icon["tile"], icon.get("highlight_tile", NO_TILE)))
    return bytes(t)


TEXT_FILE = "config/text.yaml"
MESSAGE_CHARS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 ")      # the characters that the HUD font draws (hud.png: digits, capital letters and the space; Tile = ASCII code - 32)
def message_line_width(models: Mapping[str, Any]) -> int | None:
    """The width in Tiles of the HUD_Message_Line of hud.yaml (the default 28 for `message_line: {}`), None without that element."""
    msg = ((models.get("hud.yaml") or {}).get("elements") or {}).get("message_line")
    return None if msg is None else msg.get("width", DEFAULT_MESSAGE[2])
def hud_message_strings(models: Mapping[str, Any]) -> list[tuple[str, str]]:
    """The HUD messages of text.yaml `hud_messages`, as (key, string) in the order of the file: the message id is the position (task 13.1 part F)."""
    return [(str(k), str(v)) for k, v in ((models.get("text.yaml") or {}).get("hud_messages") or {}).items()]
def check_messages(models: Mapping[str, Any], errors: ErrorList) -> None:
    """R45.27 and R47.3: a HUD message string is at most as wide as the HUD_Message_Line (one Tile a character), and every character is one that the HUD font draws.
    A Config_Error names the file, the text key and the message line (or the character). `hud_messages` without a `message_line` element is an error too: there is no line to show them in."""
    texts = (models.get("text.yaml") or {}).get("hud_messages") or {}
    if not texts:
        return
    lines = getattr(texts, "key_lines", {})
    width = message_line_width(models)
    for key, text in hud_message_strings(models):
        line = lines.get(key, 1)
        bad = sorted({c for c in text if c not in MESSAGE_CHARS})
        if bad:
            errors.add_text(TEXT_FILE, line, f"hud_messages.{key}", "only digits, capital letters and the space (the characters of the HUD font)",
                            f'"{text}": not in the font: {" ".join(repr(c) for c in bad)}')
        if width is None:
            errors.add_text(TEXT_FILE, line, f"hud_messages.{key}", f"an `elements.message_line` in {FILE} (the HUD_Message_Line that shows the message)", "no message_line element")
        elif len(text) > width:
            errors.add_text(TEXT_FILE, line, f"hud_messages.{key}", f"at most {width} characters, the width of the HUD_Message_Line (elements.message_line in {FILE})",
                            f'"{text}" is {len(text)} Tiles wide')
MESSAGE_SYMBOLS = ("hud_msg_count", "hud_msg_ptr")
def format_hud_messages(models: Mapping[str, Any]) -> str:
    """The assembler file `hud_msgs.s` of the --hud ROM (task 13.1 part F, R47, design 5.13): each message as one length byte and then its Tiles (the HUD font: ASCII code - 32),
    in code bank 6 next to the HUD code that draws them; `hud_msg_count` and the table of addresses `hud_msg_ptr` (one word per message, the id is the position in `hud_messages`).
    Strings that `check_messages` refused (a character outside the font, a string wider than the line) must not reach this function."""
    msgs = hud_message_strings(models)
    out = ["; hud_msgs.s: generated by the Build_Tool (task 13.1 part F). Do not edit. The HUD messages of `hud_messages` in config/text.yaml: a length byte, then the font Tiles.",
           f".export {', '.join(MESSAGE_SYMBOLS)}", '.segment "BANK6"', f"hud_msg_count: .byte {len(msgs)}", "hud_msg_ptr:"]
    out += [f"    .addr hud_msg_{i}" for i in range(len(msgs))] or ["    .addr 0"]
    for i, (key, text) in enumerate(msgs):
        tiles = ", ".join(str(ord(c) - 32) for c in text)
        out.append(f"hud_msg_{i}:                    ; {key}")
        out.append(f"    .byte {len(text)}" + (f", {tiles}" if text else ""))
    return "\n".join(out) + "\n"
NAME_BYTES, NAME_MAX = 9, 8
NAME_END = 0xFF
def hud_name_table(models: Mapping[str, Any]) -> bytes:
    """The 9 bytes of the ROM `hud_name_init` table (module text): the Starting_State's `player_name` as HUD font Tiles. The schema allows only A to Z, 0 to 9 and space, at most 8
    (starting_state.schema.yaml); a character outside them is refused here too, so the table never holds a Tile that the font does not draw. Linked into the `--hud` ROM only."""
    name = (models.get("starting_state.yaml") or {}).get("player_name") or ""
    allowed = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 ")
    if len(name) > NAME_MAX or any(c not in allowed for c in name):
        raise ValueError(f"player_name {name!r} is not at most {NAME_MAX} of A to Z, 0 to 9 and space")
    return bytes([ord(c) - 32 for c in name] + [0] * (NAME_MAX - len(name)) + [NAME_END])
def format_hud_table(data: bytes) -> str:
    """The table as text, one labelled line for each group of fields (the golden file of the tests)."""
    h = data
    lines = [f"flags {h[0]:#04x} (player_name {h[0] & 1}, health_bar {h[0] >> 1 & 1}, weapon_meter {h[0] >> 2 & 1}, message_line {h[0] >> 3 & 1})",
             f"player_name x {h[1]} y {h[2]} length {h[3]}",
             f"health_bar x {h[4]} y {h[5]} width {h[6]} segment_size {h[7]} tile {h[8]}",
             f"weapon_meter x {h[9]} y {h[10]} width {h[11]} normal {h[12]} highlight {h[13]} interval {h[14]} frames {h[15]} threshold {h[16]} tile {h[23]}",
             f"message_line x {h[17]} y {h[18]} width {h[19]} message_frames {h[20] | h[21] << 8}",
             f"icons {h[22]}"]
    for i in range(h[22]):
        r = data[HEADER_BYTES + ICON_BYTES * i:HEADER_BYTES + ICON_BYTES * (i + 1)]
        lines.append(f"icon {i} ability {r[0]} x {r[1]} y {r[2]} width {r[3]} height {r[4]} tile {r[5]} highlight {r[6]}")
    lines.append("bytes " + data.hex(" "))
    return "\n".join(lines) + "\n"
