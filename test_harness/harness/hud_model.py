"""The Python reference model of the HUD_Band of the --hud ROM (task 13.1; parts C2 to F moved here in part G so that the session test can use it too).
It does not use the Engine's method: from config/hud.yaml, weapons.yaml, abilities.yaml, text.yaml and a state (Health, the weapon state, the Ability_Mask, the message) it computes the Tiles
of tile rows 2 and 3 (64 Tiles) and, with the stripes of rows 0 and 1, of the four rows of the HUD_Band (128 Tiles).
Rules (decisions of docs/spec-proposals/hud-13-1.md): row 3 holds the stripe Tiles $7E/$7F by column parity and rows 0, 1 the same (row 2 blank = the space Tile 0); the name is left aligned in `length`
Tiles padded with the space Tile; the Health bar is one Tile per segment (full = `tile`, empty = `tile + 1`, no segment = the space Tile) and a segment that holds any Health is full; the Weapon_Meter
is the number (or the infinity symbol) left aligned in its width, the rest the space Tile, from the meter's 11 own Tiles (digit d = `tile` + d, infinity = `tile` + 10); an icon is drawn only while its
Ability is held, in its highlight graphic when it is the equipped Special_Item's (Tile = first Tile + 16 row + column), else the band's own background; a message covers `mon` Tiles of the line from its x:
the string as font Tiles (ASCII code - 32) and, when it replaced a longer message, the band's background up to the end of the older one.
The two layouts of the HUD demo share the weapons, the Abilities and the messages; only hud.yaml and hud.png differ, so every function takes the hud mapping (default: the file of the chosen layout)."""
from __future__ import annotations
import math
import atexit
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
import yaml
REPO = Path(__file__).resolve().parents[2]
LAYOUT = int(os.environ.get("HUD_LAYOUT", "2"))        # which Game_Project the per-part HUD tests build and read: 2 = games/hud_demo (the default), 1 = the older layout written by make_hud_demo.py --layout 1 into a temporary directory
_LAYOUT1 = []
def layout_project(layout: int) -> Path:
    """The Game_Project of a layout: games/hud_demo is layout 2; layout 1 is generated once per process into a temporary directory named hud_demo (so that the ROM is hud_demo-hud.nes) and removed at exit."""
    if layout == 2:
        return REPO / "games" / "hud_demo"
    if not _LAYOUT1:
        root = Path(tempfile.mkdtemp(prefix="hud_layout1_"))
        atexit.register(shutil.rmtree, root, True)
        subprocess.run([sys.executable, str(REPO / "build_tool" / "scripts" / "make_hud_demo.py"), "--layout", "1", "--out", str(root / "hud_demo")], check=True, capture_output=True, timeout=120)
        _LAYOUT1.append(root / "hud_demo")
    return _LAYOUT1[0]
HUD_DEMO = layout_project(LAYOUT)
STRIPE = 0x7E
def load(project: Path, name: str) -> dict:
    return yaml.safe_load((project / "config" / name).read_text())
GAME_ID = load(HUD_DEMO, "game.yaml")["id"]            # the ROM's file name is <id>-hud.nes in build/<project directory>-hud/
HUD = load(HUD_DEMO, "hud.yaml")
WEAPONS = load(HUD_DEMO, "weapons.yaml")
TEXT = load(HUD_DEMO, "text.yaml")
START = load(HUD_DEMO, "starting_state.yaml")
MESSAGES = list(TEXT["hud_messages"].values())
ABILITY_IDS = {a["name"]: a["id"] for a in load(HUD_DEMO, "abilities.yaml")["abilities"]}
SPECIAL_ITEMS = WEAPONS["special_items"]
TEMPORARY = sorted(WEAPONS["temporary_weapons"], key=lambda w: w["name"])      # the rows of temp_weapon_table are in name order (weapons.py); the Special_Items stay in file order
def font(text):
    return [ord(c) - 32 for c in text]
def expected(health, max_health, name, hud=HUD, extra=None):
    """Rows 2 and 3 (64 Tiles) of the HUD_Band for the given state, from hud.yaml alone. `extra` is {index in the 64 Tiles: Tiles} (icons, the meter's number, a message)."""
    rows = [[0] * 32, [STRIPE + (x & 1) for x in range(32)]]       # row 2 blank, row 3 the stripes (rows 0 and 1 are not part of this model)
    el = hud["elements"]
    n = el["player_name"]
    tiles = (font(name) + [0] * 8)[: n["length"]]
    rows[n["y"] - 2][n["x"]: n["x"] + len(tiles)] = tiles
    b = el["health_bar"]
    for i in range(b["width"]):
        if i * b["segment_size"] < max_health:                      # the segment exists
            tile = b["tile"] if i * b["segment_size"] < health else b["tile"] + 1     # full while it holds any Health, else empty
        else:
            tile = 0
        rows[b["y"] - 2][b["x"] + i] = tile
    m = el["weapon_meter"]                                          # the Weapon_Meter shows infinity (the Main_Weapon) unless `extra` says otherwise
    rows[m["y"] - 2][m["x"]: m["x"] + m["width"]] = [m["tile"] + 10] + [0] * (m["width"] - 1)
    out = rows[0] + rows[1]
    for index, tiles in (extra or {}).items():
        out[index: index + len(tiles)] = tiles
    return out
def icon_extra(mask, sel, hud=HUD):
    """The Tiles of the item icons (R45.22) as `extra` for `expected`: {index in rows 2 and 3: Tiles}. `mask` is the Ability_Mask as a 16 bit number (byte 0 low), `sel` is wpn_sel.
    An icon is drawn only while its Ability is held: the normal graphic, or the highlighted one when the equipped Special_Item (the `sel`-th of weapons.yaml) is that Ability's; the Tile of
    column c of row r is the first Tile + 16 r + c (decision 13); a Passive_Item's Ability is never a Special_Item's, so it never highlights. Not held: the band's own background (the stripe Tile of the
    column in row 3, the space Tile in row 2)."""
    equipped = ABILITY_IDS[SPECIAL_ITEMS[sel - 1]["ability"]] if 1 <= sel <= len(SPECIAL_ITEMS) else None
    extra = {}
    for icon in hud.get("icons") or []:
        ident = ABILITY_IDS[icon["ability"]]
        held = ident < 16 and (mask >> ident) & 1
        base = icon.get("highlight_tile") if held and equipped == ident else icon["tile"]
        for r in range(icon.get("height", 1)):
            background = [STRIPE + ((icon["x"] + c) & 1) if icon["y"] + r == 3 else 0 for c in range(icon.get("width", 1))]     # not held: the band as it is without the icon
            extra[(icon["y"] - 2 + r) * 32 + icon["x"]] = [base + 16 * r + c if held else background[c] for c in range(icon.get("width", 1))]
    return extra
def shows(state, special_items=None, temporary=None):
    """What the Weapon_Meter shows for this weapon state: ('inf', None), ('uses', n), ('seconds', n) or ('ammo', n). The weapons are the HUD demo's unless the caller gives its own
    (part H: the arena's test passes the Special_Items in file order and the Temporary_Weapons in name order of games/arena/config/weapons.yaml)."""
    special_items = SPECIAL_ITEMS if special_items is None else special_items
    temporary = TEMPORARY if temporary is None else temporary
    if 1 <= state["sel"] <= len(special_items):
        item = special_items[state["sel"] - 1]
        return ("ammo", state["ammo"][state["sel"] - 1]) if "item_ammo_max" in item else ("inf", None)
    if state["type"] != 0xFF:
        weapon = temporary[state["type"]]
        if "seconds" in weapon:
            assert state["val"] & 0x8000                                   # a timed Temporary_Weapon has the time limit bit
            return ("seconds", math.ceil((state["val"] & 0x7FFF) / 60))
        assert not state["val"] & 0x8000
        return ("uses", state["val"])
    return ("inf", None)
def meter_index(hud=HUD):
    m = hud["elements"]["weapon_meter"]
    return (m["y"] - 2) * 32 + m["x"]                      # the first Tile of the meter in rows 2 and 3 (64 Tiles)
def meter_tiles(kind, value, hud=HUD):
    m = hud["elements"]["weapon_meter"]
    glyphs = [m["tile"] + 10] if kind == "inf" else [m["tile"] + int(c) for c in str(value)]
    return (glyphs + [0] * m["width"])[: m["width"]]
def background(y, x, n):
    """The band's own Tiles in the line's row from column x, n Tiles: stripes by column parity in rows 0, 1 and 3, the space Tile in row 2."""
    return [0 if y == 2 else STRIPE + ((x + k) & 1) for k in range(n)]
def screen(state, hud=HUD, name="HERO"):
    """Rows 2 and 3 for the state: keys health, max, sel, type, val, ammo (list of 6), mask, mon, msid. The line covers `mon` Tiles."""
    kind, value = shows(state)
    msg = hud["elements"]["message_line"]
    meter = {meter_index(hud): meter_tiles(kind, value, hud)}
    rows = expected(state["health"], state["max"], name, hud=hud, extra={**icon_extra(state["mask"], state["sel"], hud), **meter})
    if state["mon"]:
        text = font(MESSAGES[state["msid"]])
        n = state["mon"]
        assert n >= len(text)
        at = (msg["y"] - 2) * 32 + msg["x"]
        rows[at: at + n] = text + background(msg["y"], msg["x"] + len(text), n - len(text))
    return rows
def band(state, hud=HUD, name="HERO"):
    """All four rows (128 Tiles): the stripes of rows 0 and 1, then rows 2 and 3."""
    return [STRIPE + (x & 1) for x in range(64)] + screen(state, hud, name)
