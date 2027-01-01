"""The shared Mana pool for the Build_Tool (task 28.6; R56; design 5.22; decisions D1 to D5 of docs/spec-proposals/mage-game-engine-features.md).
A `mana` entry in config/game.yaml (`max` 1 to 255, `start` 0 to `max`, default `max`, `regen_frames` 0 to 255, default 0 = none) gives the Player one Mana value with a maximum. The Schema checks the
ranges and `start <= max`. A project with the entry builds its --game ROM with -D MANA (build.mana_in_use) and its config_generated.h and .inc get MANA_MAX, MANA_START and MANA_REGEN; a project
without it builds no mana code and every ROM keeps its bytes.
A Special_Item (a spell) spends from the pool with `pool: mana` and `cost` (1 to 255). It has no `item_ammo_max` of its own: the weapon_table row has byte 18 (Item_Ammo maximum) 0 and byte 19
(Item_Ammo start) holds the cost, so the row size and every other ROM stay as they are (weapons.py). The Main_Weapon spends nothing. The Item effects `mana` (refill by `amount`, capped at the maximum) and
`raise_max_mana` (raise the maximum by `amount`) are item_table effects 7 and 8 (items.py).
HUD: the element `mana_bar` (x, y, width, height 1, segment_size, tile: the full segment is `tile`, the empty one `tile + 1`, as the Health bar). `hud_mana_table` (5 bytes, game ROM with a `mana`
entry only): 0 x, 1 y, 2 width (0: no mana_bar), 3 segment_size (0: a `partial_fill` bar, task 31.2), 4 tile.
Save_Record (save.py): with Mana the record has two more bytes after the maxima of the Special_Items, the Mana value and its maximum (D1).
Config_Errors (each names the file, the field, the expected and the found value): `pool` without a `mana` entry; `pool` without `cost` and `cost` without `pool`; `pool` with an
`item_ammo_max` or on a utility Special_Item; a `cost` above the Mana a Player can reach (`max` plus every `raise_max_mana` amount); an Item of the effect `mana` or `raise_max_mana` without a `mana` entry; `max` plus
every raise above 255 (R39.9); a `mana_bar` without a `mana` entry; a `mana_bar` too narrow for the segments of the highest Mana (hud.py); a 7th or 8th Special_Item without a `mana` entry (task 28.7: SPECIAL_MAX is 8 with -D MANA, else 6)."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Mapping
from .diagnostics import ErrorList
from .sprites import _files

FILE = "config/game.yaml"
HUD_TABLE_BYTES = 5


@dataclass(frozen=True)
class Mana:
    max: int
    start: int
    regen_frames: int


def _line(rec: Any, key: str) -> int:
    return getattr(rec, "key_lines", {}).get(key, getattr(rec, "line", 1))


def mana_of(models: Mapping[str, Any]) -> Mana | None:
    """The `mana` entry of game.yaml, or None. `start` defaults to `max`. A value the Schema refused is read as given (the build stops at the Schema)."""
    m = (models.get("game.yaml") or {}).get("mana")
    if not isinstance(m, Mapping) or not isinstance(m.get("max"), int):
        return None
    start = m.get("start")
    return Mana(m["max"], start if isinstance(start, int) else m["max"], m.get("regen_frames", 0) if isinstance(m.get("regen_frames", 0), int) else 0)


def mana_constants(models: Mapping[str, Any]) -> list:
    """The config_generated.h constants (none without a `mana` entry)."""
    from .codegen import Const
    m = mana_of(models)
    if m is None:
        return []
    return [Const("MANA_MAX", m.max, "the Mana maximum at the start (game.yaml mana.max, R56.1)"), Const("MANA_START", m.start, "the Mana at a New Game (mana.start, default max)"),
            Const("MANA_REGEN", m.regen_frames, "frames for 1 Mana, 0 = none (mana.regen_frames)")]


def raise_total(models: Mapping[str, Any]) -> int:
    """The sum of the `amount` of every Item of the effect `raise_max_mana`."""
    return sum(it["amount"] for _f, data in _files(models, "items") for it in data.get("items", ()) if it.get("effect") == "raise_max_mana" and isinstance(it.get("amount"), int))


def reachable_max(models: Mapping[str, Any]) -> int | None:
    """The highest Mana maximum a Player can have (`max` plus every raise), None without a `mana` entry."""
    m = mana_of(models)
    return None if m is None else m.max + raise_total(models)


def spells(models: Mapping[str, Any]) -> list[tuple[str, Mapping[str, Any]]]:
    """(file, Special_Item) of every Special_Item that has `pool` or `cost`."""
    from .weapons import _sections
    return [(f, s) for f, s in _sections(models)[1] if "pool" in s or "cost" in s]


def check_mana(models: Mapping[str, Any], errors: ErrorList) -> None:
    """The Config_Errors that need more than one field or file (see the module text). The ranges and `start <= max` are the Schema's."""
    m = mana_of(models)
    reach = reachable_max(models)
    from .weapons import _sections
    specials = _sections(models)[1]
    if m is None and len(specials) > 6:          # task 28.7 (D5): the Engine holds 8 Special_Items only in a ROM built with -D MANA
        file, extra = specials[6]
        errors.add_text(f"config/{file}", _line(extra, "name"), f"special_items[{extra['name']}]", f"at most 6 Special_Items (7 and 8 need a `mana` entry in {FILE}, task 28.7)", f"{len(specials)} Special_Items and no mana entry")
    for file, s in spells(models):
        where = f"config/{file}"
        name = s["name"]
        if "pool" in s and m is None:
            errors.add_text(where, _line(s, "pool"), f"special_items[{name}].pool", f"a `mana` entry in {FILE} (the pool that the spell {name} spends from, R56.3)", "pool: mana and no mana entry")
        if "pool" in s and "cost" not in s:
            errors.add_text(where, _line(s, "pool"), f"special_items[{name}].cost", "a cost from 1 to 255 (a spell that spends from the Mana needs its cost, R56.3)", "missing")
        if "cost" in s and "pool" not in s:
            errors.add_text(where, _line(s, "cost"), f"special_items[{name}].pool", "pool: mana (a cost is the cost from the Mana pool)", "missing")
        if "item_ammo_max" in s and "pool" in s:
            errors.add_text(where, _line(s, "item_ammo_max"), f"special_items[{name}].item_ammo_max", "no item_ammo_max (a spell spends from the Mana pool, not from Item_Ammo of its own)", str(s["item_ammo_max"]))
        if s.get("action", "weapon") == "utility" and "pool" in s:     # a utility Special_Item (the Grapple) spends no Mana
            errors.add_text(where, _line(s, "pool"), f"special_items[{name}].pool", "no pool on a utility Special_Item (only a weapon spell spends Mana)", "pool: mana")
        cost = s.get("cost")
        if isinstance(cost, int) and reach is not None and cost > reach:
            errors.add_text(where, _line(s, "cost"), f"special_items[{name}].cost",
                            f"a cost of at most {reach} (mana.max {m.max} plus every raise_max_mana Item; the spell would never fire)", str(cost))
    for file, data in _files(models, "items"):
        for it in data.get("items", ()):
            if it.get("effect") in ("mana", "raise_max_mana") and m is None:
                errors.add_text(f"config/{file}", _line(it, "effect"), f"items[{it['name']}].effect", f"a `mana` entry in {FILE} (the effect {it['effect']} changes the Mana pool)", f'"{it["effect"]}" and no mana entry')
    if m is not None and m.max + raise_total(models) > 255:
        errors.add_text(FILE, _line((models.get("game.yaml") or {}).get("mana"), "max"), "mana.max",
                        "a Mana maximum that, with every raise_max_mana amount, is at most 255 (R39.9)", f"{m.max} + {raise_total(models)} = {m.max + raise_total(models)}")
    bar = ((models.get("hud.yaml") or {}).get("elements") or {}).get("mana_bar")
    if bar is not None and m is None:
        errors.add_text("config/hud.yaml", _line(bar, "x"), "elements.mana_bar", f"a `mana` entry in {FILE} (the element mana_bar draws the Mana)", "mana_bar and no mana entry")


def hud_table(models: Mapping[str, Any]) -> bytes:
    """The ROM `hud_mana_table` (5 bytes, layout in the module text); all 0 without a `mana_bar` element."""
    bar = ((models.get("hud.yaml") or {}).get("elements") or {}).get("mana_bar")
    if bar is None:
        return bytes(HUD_TABLE_BYTES)
    from .hud import is_partial
    return bytes((bar["x"], bar["y"], bar["width"], 0 if is_partial("mana_bar", bar) else bar["segment_size"], bar["tile"]))      # task 31.2: segment_size 0 = a partial-fill bar
