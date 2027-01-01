"""The HUD file across files (task 13.1 part B, redesigned in task 13A.12 part A; R45.7, R45.22, R45.24, R45.28, decision 10 of docs/spec-proposals/hud-13-1.md,
decisions 1 to 6 of docs/maintainer-notes/task-13a/13A.12-plan.md).
`engine/schema/hud.schema.yaml` checks each field alone. This module checks what needs the whole file or other files:
- R45.7 and R45.22: every element and icon lies inside the HUD_Band (32 x 6 Tiles); an icon overlaps no other icon and no element; every Tile that an element, icon,
  label or weapon icon names is a Tile of the HUD bank (128 Tiles, and no more than the HUD PNG holds). The icon of a key item (effect `key`) is 1 x 1 Tile.
- 13A.12: the `weapon_icon` element is 2 x 2 Tiles and, when it is defined, every Main_Weapon, Temporary_Weapon and Special_Item has a row in `weapon_icons`; the
  `weapon_meter` is exactly 2 Tiles wide (two digits); a Weapon_Meter value above 99 (Item_Ammo maximum, Temporary_Weapon uses, seconds and maximum) is an error when the
  file defines a `weapon_meter`; an icon of a Special_Item's Ability is an error (the Special_Item's graphic is its `weapon_icons` row). The elements `lives_counter` and
  `temporary_weapon_icon` and the icon key `highlight_tile` are gone: the schema reports each as an unknown key naming the file and the key.
- Decision 10: the Health bar is wide enough for `max_health / segment_size` segments, rounded up, one Tile a segment.
- R45.24: an essential element outside the HUD_Safe_Area (tile rows 2 to 5, columns 1 to 30) is a warning; the build goes on.
- R45.28: the HUD PNG uses only the colour indices 1 to 3 (index 0 is the shared backdrop). Only this bank is checked; `chrconv` still allows 0 for the others.
`hud_table`, `weapon_icon_table` and `boss_bar_table` build the bytes of the ROM tables (layouts below). The `--hud` ROM links `hud_table`, `hud_wicons` and (with `--boss-probe`)
`hud_boss_table` as fixed-bank tables (build.py `stage_pipeline`); the `--arena` ROM links `hud_table` only (it shows the Weapon_Meter and nothing else); no other ROM has them.
Tiles of a picture (decision 13): the HUD PNG is 16 Tiles wide, so a 2 x 2 weapon icon uses `tile`, `tile + 1`, `tile + 16`, `tile + 17`, and an icon of `width` x `height`
Tiles uses `tile + 16 * row + column`. A 2-high icon needs `tile + 16` at most 127. Tiles 126 and 127 are refused for every element, icon, label and weapon icon (decision 14:
the stripes replace them at link time); font Tiles stay allowed. `decorative` on an icon (decision 15) only silences the R45.24 warning; it is not in the ROM table.
Mana bar (task 28.6, R56.7): the `mana_bar` element (x, y, width, `segment_size`, `tile`) is drawn as the Health bar from the Mana value and its maximum; its 5 byte table is mana.py `hud_table`.
Partial fill (task 31.2, docs/spec-proposals/levitate-bar.md): `partial_fill: true` on `health_bar` or `mana_bar` (and always on `levitate_bar`: x, y, width, height 1, tile) makes the bar `width` Tiles of 8 pixels
(1 to 31 Tiles, so at most 248 pixels), drawn from the first of 9 Tiles at `tile` (`tile + n` is the Tile with n pixels lit, 0 to 8). `segment_size` is then not needed (the old ceil(max / segment_size) width rule is not used);
the `health_bar` needs `tile`. A bar without `partial_fill` is as before. Table bytes: the `segment_size` byte of the `hud` table (byte 7) and of the `hud_mana_table` (byte 3) is 0 for a partial bar (a real segment_size is 1 to 255),
so no byte is added and a project without the new keys keeps its bytes. The `levitate_bar` has its own 4 byte `hud_lev_table` (`levitate_bar_table`, the --game ROM with -D LEVITATE_BAR only): 0 x, 1 y, 2 width, 3 tile.
A `levitate_bar` needs a levitate Ability, is 1 Tile high, and overlaps no other element or icon.
Health bar Tiles (task 13.1 part C2, decision 16): one Tile a segment, `segment_size` Health a segment. The full segment is the element's `tile`, the empty segment is `tile + 1` (the next Tile
of the HUD bank; the art is the user's), and a bar position past `ceil(max_health / segment_size)` is the space Tile 0. A segment that holds any Health counts as full: the full segments are
`ceil(health / segment_size)` (health 1 to segment_size = 1 segment, 0 = none). Weapon_Meter `tile` is the first of 10 (the digits 0 to 9; the infinity Tile is gone, a meter that has
nothing to show is blank). A label (`player_label`, `boss_label`) is the word spelled by `width` consecutive Tiles from `tile` (one Tile a letter).
Boss bar (task 11.1 part F, R45.8): the `boss_health_bar` element (full Tile `tile`, empty `tile + 1`, proportional to the Boss's Health) and the `boss_label` element are the 8 byte
`hud_boss_table` of the `--hud --boss-probe` ROM only; the `hud` table below does not carry them. No element means width 0 and no bar or label.
ROM `hud` table (the new fields use header bytes that tasks 13.1 and 13A.11 left reserved, so no offset moves and the table keeps its size):
24 header bytes, then 7 bytes for each icon (icons in the order of hud.yaml). 0xFF in a Tile byte means "none". A field of an element that the file does not define is 0.
  0  flags: bit 0 player_label, bit 1 health_bar, bit 2 weapon_meter, bit 3 weapon_icon
  1  player_label x     2  player_label y     3  player_label length (letters)      17 player_label tile (first Tile)
  4  health_bar x       5  health_bar y       6  health_bar width     7  segment_size (1 to 255)     8  health_bar tile
  9  weapon_meter x     10 weapon_meter y     11 weapon_meter width (always 2)   12 normal_color  13 highlight_color  (NES colour values 0 to 63)
  14 flash_interval_frames  15 flash_frames  16 flash_threshold       23 weapon_meter tile (the first of the 10 digit Tiles)
  18 weapon_icon x   19 weapon_icon y   (the element is 2 x 2 Tiles; its graphic is the `hud_wicons` byte of the equipped weapon)
  20 pulse_frames of the weapon_icon (the spell bar, 2026-12; 0 = the classic weapon icon)      21  reserved (0)
  22 icon count (the icons of key items and other non-Special_Item Abilities)
  24 + 7 * i: Ability id (the `id` of abilities.yaml), x, y, width, height, tile, 0xFF (the byte that was `highlight_tile`: removed, kept so that the record stays 7 bytes)
ROM `hud_wicons` table (`weapon_icon_table`): one byte for each row of `weapon_table` (Main_Weapons by name, then Special_Items in file order: the Weapon id), followed by one
  byte for each row of `temp_weapon_table` (Temporary_Weapons by name). The byte is the first Tile of the weapon's 2 x 2 icon (`weapon_icons` row), 0xFF = no icon.
  Size: weapon_table rows + temp_weapon_table rows. Index of a Temporary_Weapon: weapon_table row count + its row number.
ROM `hud_wslot` table (`spell_slot_table`, the spell bar only): one byte for each row of `weapon_table`, then of `temp_weapon_table` (the order of `hud_wicons`): the column of that weapon's icon
  (its `weapon_icons` row's `x`), 0xFF = not on the bar.
ROM `hud_bg` table (`background_table`, a project with `background` only): the 192 Tiles of the HUD_Band (6 rows of 32), the cells of the `background` picture matched against the HUD bank.
ROM `hud_boss_table` (`boss_bar_table`, 8 bytes): 0 boss_health_bar x, 1 y, 2 width, 3 tile; 4 boss_label x, 5 y, 6 length (letters), 7 tile (first Tile). All 0 for an element that is not defined.
"""
from __future__ import annotations
from pathlib import Path
from typing import Any, Mapping
from .chrconv import TILE, read_indexed_png
from .diagnostics import ErrorList, display_path

BAND_W, BAND_H = 32, 6                  # the HUD_Band in Tiles (256 x 48 pixels; task 30)
SAFE_X0, SAFE_X1, SAFE_Y0, SAFE_Y1 = 1, 30, 2, 5        # the HUD_Safe_Area in Tiles (R45.24): columns 1 to 30, rows 2 to 5
BANK_TILES = 128
PNG_COLUMNS = 16                        # Tiles in a row of the HUD PNG (decision 13)
POPUP_TILES = tuple(range(120, 126))         # task 15A.2: the Message_Popup frame Tiles (popup_frame.py), drawn by the Build_Tool; with the stripes 126 and 127 the 8 Tiles 120 to 127 are reserved in every game
RESERVED_TILES = (126, 127)             # replaced by the stripes at link time (decision 14)
NO_TILE = 0xFF
PARTIAL_TILES = 9                       # task 31.2: a partial-fill bar owns 9 Tiles (0 to 8 pixels lit)
PARTIAL_MAX_WIDTH = 31                  # 31 Tiles = 248 pixels, the most that one byte of pixel count holds
LEV_TABLE_BYTES = 4
FILE = "config/hud.yaml"
HEADER_BYTES, ICON_BYTES = 24, 7
METER_WIDTH = 2                         # 13A.12: two digits, 0 to 99
METER_MAX = 99
METER_DIGITS = 10                       # the Tiles that the meter owns: the digits 0 to 9
ICON_TILES = 2                          # a weapon icon is 2 x 2 Tiles
LABELS = {"player_label", "boss_label"}
MAX_TILE_ERRORS = 10                    # as in chrconv: a wrong picture is reported with its first Tiles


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
def _key_abilities(models: Mapping[str, Any]) -> set[str]:
    return {a["name"] for a in ((models.get("abilities.yaml") or {}).get("abilities") or []) if a.get("effect") == "key"}


def is_partial(name: str, rec: Any) -> bool:
    """Task 31.2: a bar with fine-grained fill: `partial_fill: true` on the health_bar or mana_bar, always the levitate_bar."""
    return name == "levitate_bar" or (name in ("health_bar", "mana_bar") and rec.get("partial_fill") is True)
def partial_in_use(models: Mapping[str, Any]) -> bool:
    """Task 31.2: some bar of hud.yaml is a partial-fill bar (-D HUD_FILL)."""
    return any(is_partial(n, r) for n, r in ((models.get("hud.yaml") or {}).get("elements") or {}).items())
def levitate_bar(models: Mapping[str, Any]) -> Any:
    """The `levitate_bar` element of hud.yaml, or None."""
    return ((models.get("hud.yaml") or {}).get("elements") or {}).get("levitate_bar")
def used_tiles(hud: Mapping[str, Any]) -> list[tuple[str, int, int, str]]:
    """Every Tile range that the file names: (path, first Tile, Tile count, what it is). Used by the 128-Tile check."""
    out = []
    for name, rec in (hud.get("elements") or {}).items():
        if "tile" in rec:
            count = PARTIAL_TILES if is_partial(name, rec) else rec["width"] if name in LABELS else METER_DIGITS if name == "weapon_meter" else 2 if name in ("health_bar", "boss_health_bar", "mana_bar") else 1
            out.append((f"elements.{name}.tile", rec["tile"], count, f"the element {name}"))
    for icon in hud.get("icons") or []:
        w, h = icon.get("width", 1), icon.get("height", 1)
        for row in range(h):                            # one range for each row of the 16-wide PNG layout
            out.append((f"icons[{icon['ability']}].tile", icon["tile"] + PNG_COLUMNS * row, w, f"the icon of {icon['ability']}"))
    spells = "pulse_frames" in ((hud.get("elements") or {}).get("weapon_icon") or {})
    for row in hud.get("weapon_icons") or []:
        for r in range(ICON_TILES):
            out.append((f"weapon_icons[{row['weapon']}].tile", row["tile"] + PNG_COLUMNS * r, 3 * ICON_TILES if spells else ICON_TILES,
                        f"the weapon icon of {row['weapon']}" + (" and its two aura frames" if spells else "")))
    return out


def check_hud(models: Mapping[str, Any], errors: ErrorList) -> None:
    """The checks that need only the config files (everything but the PNG). Errors and the R45.24 warning go to `errors`."""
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
    _check_mana_bar(models, hud, errors)
    _check_partial(models, hud, errors)
    _check_meter(hud, errors)
    _check_weapon_icons(models, hud, errors)
    _check_meter_values(models, hud, errors)
    _check_spell_bar(hud, errors)
    for kind, path, rec, w, h, name in items:
        if path in outside or rec.get("decorative"):
            continue
        if rec["x"] < SAFE_X0 or rec["x"] + w - 1 > SAFE_X1 or rec["y"] < SAFE_Y0 or rec["y"] + h - 1 > SAFE_Y1:
            errors.add_text(FILE, _line(rec), path, f"an essential element inside the HUD_Safe_Area (tile rows {SAFE_Y0} to {SAFE_Y1}, columns {SAFE_X0} to {SAFE_X1}; "
                            f"pixels x {SAFE_X0 * 8} to {SAFE_X1 * 8 + 7}, y {SAFE_Y0 * 8} to {SAFE_Y1 * 8 + 7}), or `decorative: true`", f"{name} at {_extent(rec, w, h)}", severity="warning")


def _check_icons(models, hud, items, outside, errors) -> None:
    special, keys = _special_abilities(models), _key_abilities(models)
    icons = [it for it in items if it[0] == "icon"]
    for kind, path, icon, w, h, name in icons:
        if name in special:
            errors.add_text(FILE, _line(icon, "ability"), f"{path}.ability", f"the name of an Ability that is not the Ability of a Special_Item (the graphic of the Special_Item {special[name]} is its row in weapon_icons)", f'"{name}"')
        if name in keys and (w, h) != (1, 1):
            errors.add_text(FILE, _line(icon, "width" if w != 1 else "height"), f"{path}.{'width' if w != 1 else 'height'}", "1 (the icon of a key item is 1 x 1 Tile)", f"{w} x {h} Tiles")
        if path in outside:
            continue
        for okind, opath, orec, ow, oh, oname in items:
            if opath == path or opath in outside or (okind == "icon" and opath < path):      # each pair of icons is reported once
                continue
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
    kind, label = ("weapon_icons", "weapon") if tpath.startswith("weapon_icons[") else ("icons", "ability")
    name = tpath[len(kind) + 1:tpath.index("]")]
    key = tpath.rsplit(".", 1)[1]
    for rec in hud.get(kind) or []:
        if rec[label] == name:
            return _line(rec, key)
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
        frame = [t for t in POPUP_TILES if first <= t < end]
        if frame and not reported:
            errors.add_text(FILE, _icon_line(hud, tpath), tpath, f"a Tile other than {POPUP_TILES[0]} to {POPUP_TILES[-1]} (the Message_Popup frame Tiles, drawn by the Build_Tool)",
                            f"Tile {frame[0]}" + (f" to {frame[-1]}" if len(frame) > 1 else "") + f" for {what}")
        if end <= bank or (reported and end > reported):
            continue
        errors.add_text(FILE, _icon_line(hud, tpath), tpath, f"Tiles inside the HUD bank (Tiles 0 to {bank - 1}: {why})",
                        f"Tile {first}" + (f" to {end - 1}" if count > 1 else "") + f" for {what}, so the bank needs {end} Tiles")


def _check_bar(models: Mapping[str, Any], hud: Mapping[str, Any], errors: ErrorList) -> None:
    bar = (hud.get("elements") or {}).get("health_bar")
    health = (models.get("starting_state.yaml") or {}).get("max_health")
    if bar is None or not isinstance(health, int) or is_partial("health_bar", bar) or "segment_size" not in bar:
        return
    segments = -(-health // bar["segment_size"])
    if segments > bar["width"]:
        errors.add_text(FILE, _line(bar, "width"), "elements.health_bar.width",
                        f"a width of at least {segments} Tiles (max_health {health} of starting_state.yaml divided by segment_size {bar['segment_size']}, rounded up, one Tile for each segment)",
                        f"width {bar['width']}")


def _check_mana_bar(models: Mapping[str, Any], hud: Mapping[str, Any], errors: ErrorList) -> None:
    """Task 28.6 (R56.7): the `mana_bar` is wide enough for the segments of the highest Mana a Player can have (`mana.max` plus every raise_max_mana amount), one Tile a segment, as the Health bar.
    Without a `mana` entry the bar is mana.py's Config_Error."""
    bar = (hud.get("elements") or {}).get("mana_bar")
    from .mana import reachable_max
    top = reachable_max(models)
    if bar is None or top is None or is_partial("mana_bar", bar) or "segment_size" not in bar:
        return
    segments = -(-top // bar["segment_size"])
    if segments > bar["width"]:
        errors.add_text(FILE, _line(bar, "width"), "elements.mana_bar.width",
                        f"a width of at least {segments} Tiles (the highest Mana {top} divided by segment_size {bar['segment_size']}, rounded up, one Tile for each segment)", f"width {bar['width']}")
def _check_partial(models: Mapping[str, Any], hud: Mapping[str, Any], errors: ErrorList) -> None:
    """Task 31.2: `segment_size` is required unless `partial_fill` is true; a partial-fill bar is 1 to 31 Tiles wide; the health_bar needs `tile`; the `levitate_bar` needs a levitate Ability, is 1 Tile high
    and overlaps no other element or icon."""
    els = hud.get("elements") or {}
    for name in ("health_bar", "mana_bar"):
        bar = els.get(name)
        if bar is not None and bar.get("partial_fill") is not True and "segment_size" not in bar:
            errors.add_text(FILE, _line(bar), f"elements.{name}.segment_size", "an integer from 1 to 255 (the Health or Mana for each segment), or `partial_fill: true`", "neither segment_size nor partial_fill")
    for name, bar in els.items():
        if not is_partial(name, bar):
            continue
        if not 1 <= bar["width"] <= PARTIAL_MAX_WIDTH:
            errors.add_text(FILE, _line(bar, "width"), f"elements.{name}.width", f"a width of 1 to {PARTIAL_MAX_WIDTH} Tiles (a partial-fill bar has 8 pixels of fill a Tile, at most {PARTIAL_MAX_WIDTH * 8})", f"width {bar['width']}")
        if "tile" not in bar:
            errors.add_text(FILE, _line(bar), f"elements.{name}.tile", f"the first of {PARTIAL_TILES} Tiles of the HUD bank (the bar with 0 to 8 pixels lit)", "no tile")
    lev = els.get("levitate_bar")
    if lev is None:
        return
    from .levitate import levitate_ability
    if levitate_ability(models) is None:
        errors.add_text(FILE, _line(lev), "elements.levitate_bar", "an Ability with the effect levitate in config/abilities.yaml (the element levitate_bar draws its charge)", "levitate_bar and no levitate Ability")
    if lev["height"] != 1:
        errors.add_text(FILE, _line(lev, "height"), "elements.levitate_bar.height", "1 (the Levitate bar is one Tile high)", f"height {lev['height']}")
    if lev["x"] + lev["width"] > BAND_W or lev["y"] + lev["height"] > BAND_H:
        return                                      # reported as outside the HUD_Band
    for okind, opath, orec, ow, oh, oname in _items(hud):
        if okind == "icon" or oname == "levitate_bar" or orec["x"] + ow > BAND_W or orec["y"] + oh > BAND_H:
            continue
        if _overlap(lev, lev["width"], lev["height"], orec, ow, oh):
            other = f"the icon of the Ability {oname}" if okind == "icon" else f"the HUD element {oname}"
            errors.add_text(FILE, _line(lev), "elements.levitate_bar", "an area that no other icon and no element covers",
                            f"the Levitate bar ({_extent(lev, lev['width'], lev['height'])}) overlaps {other} ({_extent(orec, ow, oh)})")
def _check_meter(hud: Mapping[str, Any], errors: ErrorList) -> None:
    meter = (hud.get("elements") or {}).get("weapon_meter")
    if meter is not None and meter["width"] != METER_WIDTH:
        errors.add_text(FILE, _line(meter, "width"), "elements.weapon_meter.width",
                        f"a width of exactly {METER_WIDTH} Tiles (the Weapon_Meter shows two digits, 0 to {METER_MAX}, R45.4)", f"width {meter['width']}")
    icon = (hud.get("elements") or {}).get("weapon_icon")
    for key in ("width", "height"):
        if icon is not None and icon[key] != ICON_TILES:
            errors.add_text(FILE, _line(icon, key), f"elements.weapon_icon.{key}", f"{ICON_TILES} (the weapon icon is {ICON_TILES} x {ICON_TILES} Tiles)", f"{key} {icon[key]}")
    palette = hud.get("palette")
    if meter is not None and palette and palette[0] != meter["normal_color"]:
        # palette 3 colour 1 is the Weapon_Meter's own entry: the Room load writes palette[0] and the flash writes normal_color back at its end (task 13.1 part G, decision 22 item 3)
        errors.add_text(FILE, _line(hud, "palette"), "palette[0]", f"the same colour as elements.weapon_meter.normal_color ({meter['normal_color']}): palette 3 colour 1 is the Weapon_Meter's entry, "
                        "written by the Room load and by the end of a flash", f"palette[0] {palette[0]}")
def _check_weapon_icons(models: Mapping[str, Any], hud: Mapping[str, Any], errors: ErrorList) -> None:
    """13A.12 decision 1: with a `weapon_icon` element, every Main_Weapon, Temporary_Weapon and Special_Item has a row in `weapon_icons`. A row that names a weapon that
    weapons.yaml does not define is the Schema's reference error (`ref: weapon`)."""
    if "weapon_icon" not in (hud.get("elements") or {}):
        return
    from .weapons import _sections
    mains, specials, temps = _sections(models)
    have = {row["weapon"] for row in hud.get("weapon_icons") or []}
    for kind, rows in (("Main_Weapon", mains), ("Special_Item", specials), ("Temporary_Weapon", temps)):
        for _file, w in rows:
            if w["name"] not in have:
                errors.add_text(FILE, _line(hud, "weapon_icons") if "weapon_icons" in hud else _line(hud["elements"]["weapon_icon"]), "weapon_icons",
                                f"a row for every Main_Weapon, Temporary_Weapon and Special_Item (the element weapon_icon is defined, so the {kind} {w['name']} needs a graphic)",
                                f"no row for {w['name']}")
def _check_spell_bar(hud: Mapping[str, Any], errors: ErrorList) -> None:
    """The spell bar (weapon_icon.pulse_frames, 2026-12): no `icons` (the Engine keeps the bar's state in their bytes), every `weapon_icons` row has an `x`, and no two icons overlap."""
    icon = (hud.get("elements") or {}).get("weapon_icon")
    if icon is None or "pulse_frames" not in icon:
        return
    if hud.get("icons"):
        errors.add_text(FILE, _line(hud, "icons"), "icons", "no icons (the spell bar, elements.weapon_icon with pulse_frames, keeps its state in the bytes of the icons)",
                        f"{len(hud['icons'])} icons")
    taken: dict[int, str] = {}
    for row in hud.get("weapon_icons") or []:
        if "x" not in row:
            errors.add_text(FILE, _line(row), f"weapon_icons[{row['weapon']}].x", "the column of the weapon's icon on the spell bar (elements.weapon_icon has pulse_frames)", "no x")
            continue
        for c in (row["x"], row["x"] + 1):
            if c in taken:
                errors.add_text(FILE, _line(row, "x"), f"weapon_icons[{row['weapon']}].x", f"a column that no other spell's icon covers", f"x {row['x']} overlaps the icon of {taken[c]}")
                break
        taken.update({row["x"]: row["weapon"], row["x"] + 1: row["weapon"]})
def _check_meter_values(models: Mapping[str, Any], hud: Mapping[str, Any], errors: ErrorList) -> None:
    """13A.12 decision 3: the Weapon_Meter shows two digits, so a value of at most 99: the Item_Ammo maximum of a Special_Item, and the uses, seconds and maximum of a
    Temporary_Weapon (only when the file defines a `weapon_meter`). The error names the file of the weapon and its key."""
    if "weapon_meter" not in (hud.get("elements") or {}):
        return
    from .weapons import _sections
    _mains, specials, temps = _sections(models)
    why = f"the Weapon_Meter shows two digits, at most {METER_MAX}"
    for file, s in specials:
        if s.get("item_ammo_max", 0) > METER_MAX:
            errors.add_text(f"config/{file}", _line(s, "item_ammo_max"), f"special_items[{s['name']}].item_ammo_max", f"an integer from 1 to {METER_MAX} ({why})", str(s["item_ammo_max"]))
    for file, w in temps:
        for key in ("uses", "seconds", "max"):
            if w.get(key, 0) > METER_MAX:
                errors.add_text(f"config/{file}", _line(w, key), f"temporary_weapons[{w['name']}].{key}", f"an integer from 1 to {METER_MAX} ({why})", str(w[key]))
def bank_tiles(hud: Mapping[str, Any]) -> int:
    """The Tiles that the HUD bank needs for what hud.yaml names: the highest named Tile plus one (0 when the file names none). The Limit_Report shows it against 128."""
    return max((first + count for _p, first, count, _w in used_tiles(hud)), default=0)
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
    """The bytes of the ROM `hud` table (layout in the module text). Linked into the `--hud` and `--arena` ROMs."""
    hud = models.get("hud.yaml") or {}
    el = hud.get("elements") or {}
    t = bytearray(HEADER_BYTES)
    bar, meter, label, wicon = el.get("health_bar"), el.get("weapon_meter"), el.get("player_label"), el.get("weapon_icon")
    t[8] = t[17] = t[23] = NO_TILE
    if label is not None:
        t[0] |= 1
        t[1:4] = bytes((label["x"], label["y"], label["width"]))
        t[17] = label["tile"]
    if bar is not None:
        t[0] |= 2
        t[4:8] = bytes((bar["x"], bar["y"], bar["width"], 0 if is_partial("health_bar", bar) else bar["segment_size"]))   # task 31.2: 0 = a partial-fill bar
        t[8] = bar.get("tile", NO_TILE)
    if meter is not None:
        t[0] |= 4
        t[9:17] = bytes((meter["x"], meter["y"], meter["width"], meter["normal_color"], meter["highlight_color"],
                         meter.get("flash_interval_frames", 4), meter.get("flash_frames", 30), meter.get("flash_threshold", 3)))
        t[23] = meter.get("tile", NO_TILE)
    if wicon is not None:
        t[0] |= 8
        t[18:20] = bytes((wicon["x"], wicon["y"]))
        t[20] = wicon.get("pulse_frames", 0)
    icons = hud.get("icons") or []
    t[22] = len(icons)
    ids = {a["name"]: a["id"] for a in ((models.get("abilities.yaml") or {}).get("abilities") or [])}
    for icon in icons:
        t += bytes((ids[icon["ability"]], icon["x"], icon["y"], icon.get("width", 1), icon.get("height", 1), icon["tile"], NO_TILE))
    return bytes(t)
def levitate_bar_table(models: Mapping[str, Any]) -> bytes:
    """The ROM `hud_lev_table` (task 31.2, 4 bytes, the --game ROM with -D LEVITATE_BAR only): the `levitate_bar` element's x, y, width and tile (the first of 9 Tiles)."""
    bar = levitate_bar(models)
    return bytes(LEV_TABLE_BYTES) if bar is None else bytes((bar["x"], bar["y"], bar["width"], bar["tile"]))
def weapon_icon_table(models: Mapping[str, Any]) -> bytes:
    """The ROM `hud_wicons` table (layout in the module text): the first Tile of the 2 x 2 weapon icon for each `weapon_table` row, then for each `temp_weapon_table` row;
    0xFF for a weapon with no `weapon_icons` row."""
    from .weapons import _sections
    tiles = {row["weapon"]: row["tile"] for row in (models.get("hud.yaml") or {}).get("weapon_icons") or []}
    mains, specials, temps = _sections(models)
    return bytes(tiles.get(w["name"], NO_TILE) for _f, w in mains + specials + temps)
def spell_slot_table(models: Mapping[str, Any]) -> bytes:
    """The ROM `hud_wslot` table of the spell bar: the column of each weapon's icon, in the order of `hud_wicons`; 0xFF for a weapon with no `weapon_icons` row."""
    from .weapons import _sections
    xs = {row["weapon"]: row.get("x", NO_TILE) for row in (models.get("hud.yaml") or {}).get("weapon_icons") or []}
    mains, specials, temps = _sections(models)
    return bytes(xs.get(w["name"], NO_TILE) for _f, w in mains + specials + temps)
def background_table(project: Path, models: Mapping[str, Any], errors: ErrorList) -> bytes | None:
    """The ROM `hud_bg` table: the 192 cells of the `background` picture (256 x 48 pixels) as Tiles of the HUD bank (the lowest Tile with the same pixels). A cell that is no Tile of the bank,
    or a picture of another size, is a Config_Error. None when hud.yaml has no `background`."""
    hud = models.get("hud.yaml") or {}
    if not hud.get("background"):
        return None
    bank = read_indexed_png(project / hud["graphics"], project, errors)
    pic = read_indexed_png(project / hud["background"], project, errors)
    if bank is None or pic is None:
        return None
    if (pic.width, pic.height) != (BAND_W * TILE, BAND_H * TILE):
        errors.add_text(FILE, _line(hud, "background"), "background", f"a picture of {BAND_W * TILE} x {BAND_H * TILE} pixels (the HUD_Band)", f"{pic.width} x {pic.height} pixels")
        return None
    def cell(img, cx, cy):
        return tuple(img.indices[(cy * TILE + y) * img.width + cx * TILE + x] for y in range(TILE) for x in range(TILE))
    tiles: dict[tuple, int] = {}
    for n in range(min(BANK_TILES, (bank.width // TILE) * (bank.height // TILE))):
        tiles.setdefault(cell(bank, n % (bank.width // TILE), n // (bank.width // TILE)), n)
    out = bytearray()
    bad = 0
    for cy in range(BAND_H):
        for cx in range(BAND_W):
            n = tiles.get(cell(pic, cx, cy))
            if n is None:
                bad += 1
                if bad <= MAX_TILE_ERRORS:
                    errors.add_text(display_path(project / hud["background"], project), 1, f"cell[column {cx}, row {cy}]", "an 8 x 8 cell that is a Tile of the HUD bank (graphics)", "no Tile of the bank has these pixels")
                n = 0
            out.append(n)
    return bytes(out) if not bad else None
def boss_bar_table(models: Mapping[str, Any]) -> bytes:
    """The ROM `hud_boss_table` of the `--hud --boss-probe` ROM (task 11.1 part F; R45.8; task 13A.12): 8 bytes. Bytes 0 to 3: the `boss_health_bar` element's x, y, width and tile (full Tile; `tile + 1`
    is the empty one, as the Health bar). Bytes 4 to 7: the `boss_label` element's x, y, length (its width, in letters) and first Tile. Each half is 0 when hud.yaml does not define the element
    (width 0: the Engine draws no Boss bar, length 0: no label). No other ROM has this table."""
    el = (models.get("hud.yaml") or {}).get("elements") or {}
    bar, label = el.get("boss_health_bar"), el.get("boss_label")
    return (bytes((bar["x"], bar["y"], bar["width"], bar.get("tile", NO_TILE))) if bar is not None else bytes(4)) + \
           (bytes((label["x"], label["y"], label["width"], label["tile"])) if label is not None else bytes(4))
def format_hud_table(data: bytes) -> str:
    """The table as text, one labelled line for each group of fields (the golden file of the tests)."""
    h = data
    lines = [f"flags {h[0]:#04x} (player_label {h[0] & 1}, health_bar {h[0] >> 1 & 1}, weapon_meter {h[0] >> 2 & 1}, weapon_icon {h[0] >> 3 & 1})",
             f"player_label x {h[1]} y {h[2]} length {h[3]} tile {h[17]}",
             f"health_bar x {h[4]} y {h[5]} width {h[6]} segment_size {h[7]} tile {h[8]}",
             f"weapon_meter x {h[9]} y {h[10]} width {h[11]} normal {h[12]} highlight {h[13]} interval {h[14]} frames {h[15]} threshold {h[16]} tile {h[23]}",
             f"weapon_icon x {h[18]} y {h[19]}",
             f"reserved {h[20]} {h[21]}",
             f"icons {h[22]}"]
    for i in range(h[22]):
        r = data[HEADER_BYTES + ICON_BYTES * i:HEADER_BYTES + ICON_BYTES * (i + 1)]
        lines.append(f"icon {i} ability {r[0]} x {r[1]} y {r[2]} width {r[3]} height {r[4]} tile {r[5]} reserved {r[6]}")
    lines.append("bytes " + data.hex(" "))
    return "\n".join(lines) + "\n"
