"""The Python reference model of the HUD_Band of the --hud ROM (task 13.1; parts C2 to F moved here in part G so that the session test can use it too; redesigned in task 13A.12 part C1).
It does not use the Engine's method: from config/hud.yaml, weapons.yaml, abilities.yaml, text.yaml and a state (Health, the weapon state, the Ability_Mask, the Boss) it computes the Tiles
of tile rows 2 and 3 (64 Tiles) and, with the stripes of rows 0 and 1, of the four rows of the HUD_Band (128 Tiles).
Rules (decisions of docs/spec-proposals/hud-13-1.md and docs/maintainer-notes/task-13a/13A.12-plan.md): row 3 holds the stripe Tiles $7E/$7F by column parity wherever nothing is drawn, and rows 0, 1 the same
(row 2 where nothing is drawn = the space Tile 0); the weapon icon is 2 x 2 Tiles (first, first + 1, first + 16, first + 17) of the equipped weapon (the selected Special_Item, else the Temporary_Weapon, else
the Main_Weapon; the first Tile is the `weapon_icons` row of hud.yaml); the Weapon_Meter is the number (rounds, uses, Item_Ammo or seconds, 0 to 99) left aligned in its width (2), the rest the space Tile, from the
meter's 10 own Tiles (digit d = `tile` + d), and two space Tiles when it is blank (the Main_Weapon, a Special_Item without Item_Ammo); the label PLAYER is the Tiles `tile` + i; the Health bar is one Tile per
segment (full = `tile`, empty = `tile + 1`, no segment = the space Tile) and a segment that holds any Health is full; the BOSS label and the Boss bar are drawn only while a Boss is active (the stripes otherwise);
a key item's icon (an Ability with the effect `key`) is drawn once the Ability is held, never highlighted (Tile = first Tile + 16 row + column), else the band's own background.
Every function takes the hud mapping (default: the file of games/hud_demo). Layout 1 of task 13.1 is gone (the generator writes one layout); the variable HUD_LAYOUT no longer exists."""
from __future__ import annotations
import math
from pathlib import Path
import yaml
REPO = Path(__file__).resolve().parents[2]
HUD_DEMO = REPO / "games" / "hud_demo"
STRIPE = 0x7E
def load(project: Path, name: str) -> dict:
    return yaml.safe_load((project / "config" / name).read_text())
def layout_project(layout: int) -> Path:
    """The Game_Project of a layout. Only layout 2 (games/hud_demo) exists since 13A.12 part A: make_hud_demo.py no longer writes layout 1 (test_hud_session.py and screenshot_hud.py, part C2, still ask for it)."""
    if layout != 2:
        raise ValueError("layout 1 of the HUD is gone (task 13A.12): only games/hud_demo exists")
    return HUD_DEMO
GAME_ID = load(HUD_DEMO, "game.yaml")["id"]            # the ROM's file name is <id>-hud.nes in build/<project directory>-hud/
HUD = load(HUD_DEMO, "hud.yaml")
WEAPONS = load(HUD_DEMO, "weapons.yaml")
TEXT = load(HUD_DEMO, "text.yaml")
START = load(HUD_DEMO, "starting_state.yaml")
ABILITY_IDS = {a["name"]: a["id"] for a in load(HUD_DEMO, "abilities.yaml")["abilities"]}
SPECIAL_ITEMS = WEAPONS["special_items"]
TEMPORARY = sorted(WEAPONS["temporary_weapons"], key=lambda w: w["name"])      # the rows of temp_weapon_table are in name order (weapons.py); the Special_Items stay in file order
MAIN_WEAPON = WEAPONS["main_weapons"][0]["name"]
def font(text):
    return [ord(c) - 32 for c in text]
def weapon_tiles(first):
    """The 2 x 2 Tiles of a weapon icon in the 16-wide HUD PNG: first, first + 1, first + 16, first + 17 (row 2 pair, row 3 pair)."""
    return [first, first + 1], [first + 16, first + 17]
def weapon_name(state, special_items=None, temporary=None, main=None):
    """The equipped weapon of a state (keys sel, type): the selected Special_Item, else the Temporary_Weapon, else the Main_Weapon."""
    special_items = SPECIAL_ITEMS if special_items is None else special_items
    temporary = TEMPORARY if temporary is None else temporary
    if 1 <= state["sel"] <= len(special_items):
        return special_items[state["sel"] - 1]["name"]
    if state["type"] != 0xFF:
        return temporary[state["type"]]["name"]
    return MAIN_WEAPON if main is None else main
def weapon_first(name, hud=HUD):
    return next(w["tile"] for w in hud["weapon_icons"] if w["weapon"] == name)
def weapon_extra(state, hud=HUD):
    """The Tiles of the weapon icon as `extra` for `expected`: {index in rows 2 and 3: the two Tiles of the row}."""
    e = hud["elements"]["weapon_icon"]
    top, bottom = weapon_tiles(weapon_first(weapon_name(state), hud))
    return {(e["y"] - 2) * 32 + e["x"]: top, (e["y"] - 1) * 32 + e["x"]: bottom}
def label_tiles(element):
    return [element["tile"] + i for i in range(element["width"])]
def expected(health, max_health, hud=HUD, extra=None, boss=None, weapon=None):
    """Rows 2 and 3 (64 Tiles) of the HUD_Band for the given state, from hud.yaml alone: the PLAYER label, the Health bar, the Main_Weapon's icon (`weapon`: a weapon name, default the Main_Weapon), a blank
    Weapon_Meter, no key icon, no Boss (the stripes), unless `extra` ({index in the 64 Tiles: Tiles}) says otherwise. `boss` is None (no Boss) or the Boss bar's value 0 to the Boss's maximum as (value, max)."""
    rows = [[0] * 32, [STRIPE + (x & 1) for x in range(32)]]       # row 2 blank, row 3 the stripes (rows 0 and 1 are not part of this model)
    el = hud["elements"]
    b = el["health_bar"]
    for i in range(b["width"]):
        if i * b["segment_size"] < max_health:                      # the segment exists
            tile = b["tile"] if i * b["segment_size"] < health else b["tile"] + 1     # full while it holds any Health, else empty
        else:
            tile = 0
        rows[b["y"] - 2][b["x"] + i] = tile
    if "player_label" in el:
        p = el["player_label"]
        rows[p["y"] - 2][p["x"]: p["x"] + p["width"]] = label_tiles(p)
    m = el["weapon_meter"]                                          # blank unless `extra` says otherwise (the Main_Weapon)
    rows[m["y"] - 2][m["x"]: m["x"] + m["width"]] = [0] * m["width"]
    if "weapon_icon" in el:
        w = el["weapon_icon"]
        top, bottom = weapon_tiles(weapon_first(weapon or MAIN_WEAPON, hud))
        rows[w["y"] - 2][w["x"]: w["x"] + 2] = top
        rows[w["y"] - 1][w["x"]: w["x"] + 2] = bottom
    out = rows[0] + rows[1]
    if boss is not None:
        for index, tiles in boss_extra(*boss, hud=hud).items():
            out[index: index + len(tiles)] = tiles
    for index, tiles in (extra or {}).items():
        out[index: index + len(tiles)] = tiles
    return out
def boss_extra(value, maximum, hud=HUD):
    """The BOSS label and the Boss bar while a Boss is active (Tile i of the bar is full when i * maximum < value * width), as `extra`."""
    el = hud["elements"]
    extra = {}
    if "boss_label" in el:
        l = el["boss_label"]
        extra[(l["y"] - 2) * 32 + l["x"]] = label_tiles(l)
    if "boss_health_bar" in el:
        b = el["boss_health_bar"]
        extra[(b["y"] - 2) * 32 + b["x"]] = [b["tile"] if i * maximum < value * b["width"] else b["tile"] + 1 for i in range(b["width"])]
    return extra
def icon_extra(mask, sel=0, hud=HUD):
    """The Tiles of the key item icons (R45.22) as `extra` for `expected`: {index in rows 2 and 3: Tiles}. `mask` is the Ability_Mask as a 16 bit number (byte 0 low). An icon is drawn only while its Ability is held, and is
    never highlighted (13A.12; `sel` stays a parameter so that callers keep their signature); the Tile of column c of row r is the first Tile + 16 r + c (decision 13). Not held: the band's own background (the stripe Tile of
    the column in row 3, the space Tile in row 2)."""
    extra = {}
    for icon in hud.get("icons") or []:
        ident = ABILITY_IDS[icon["ability"]]
        held = ident < 16 and (mask >> ident) & 1
        for r in range(icon.get("height", 1)):
            background = [STRIPE + ((icon["x"] + c) & 1) if icon["y"] + r == 3 else 0 for c in range(icon.get("width", 1))]     # not held: the band as it is without the icon
            extra[(icon["y"] - 2 + r) * 32 + icon["x"]] = [icon["tile"] + 16 * r + c if held else background[c] for c in range(icon.get("width", 1))]
    return extra
def shows(state, special_items=None, temporary=None):
    """What the Weapon_Meter shows for this weapon state: ('blank', None), ('uses', n), ('seconds', n) or ('ammo', n); the Engine's kinds 0 to 3 (hud_nk). The weapons are the HUD demo's unless the caller gives its own
    (the arena's test passes the Special_Items in file order and the Temporary_Weapons in name order of games/arena/config/weapons.yaml)."""
    special_items = SPECIAL_ITEMS if special_items is None else special_items
    temporary = TEMPORARY if temporary is None else temporary
    if 1 <= state["sel"] <= len(special_items):
        item = special_items[state["sel"] - 1]
        return ("ammo", state["ammo"][state["sel"] - 1]) if "item_ammo_max" in item else ("blank", None)
    if state["type"] != 0xFF:
        weapon = temporary[state["type"]]
        if "seconds" in weapon:
            assert state["val"] & 0x8000                                   # a timed Temporary_Weapon has the time limit bit
            return ("seconds", math.ceil((state["val"] & 0x7FFF) / 60))
        assert not state["val"] & 0x8000
        return ("uses", state["val"])
    return ("blank", None)
def meter_index(hud=HUD):
    m = hud["elements"]["weapon_meter"]
    return (m["y"] - 2) * 32 + m["x"]                      # the first Tile of the meter in rows 2 and 3 (64 Tiles)
def meter_tiles(kind, value, hud=HUD):
    assert kind == "blank" or 0 <= value <= 99, (kind, value)       # the Build_Tool keeps every shown number at 99 or less
    m = hud["elements"]["weapon_meter"]
    glyphs = [] if kind == "blank" else [m["tile"] + int(c) for c in str(value)]
    return (glyphs + [0] * m["width"])[: m["width"]]
def screen(state, hud=HUD, boss=None):
    """Rows 2 and 3 for the state: keys health, max, sel, type, val, ammo (list of 6), mask; `boss` = (value, maximum) while a Boss is active."""
    kind, value = shows(state)
    meter = {meter_index(hud): meter_tiles(kind, value, hud)}
    return expected(state["health"], state["max"], hud=hud, boss=boss, extra={**weapon_extra(state, hud), **icon_extra(state["mask"], state["sel"], hud), **meter})
def band(state, hud=HUD, boss=None):
    """All four rows (128 Tiles): the stripes of rows 0 and 1, then rows 2 and 3."""
    return [STRIPE + (x & 1) for x in range(64)] + screen(state, hud, boss)
