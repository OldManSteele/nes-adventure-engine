"""Ladders for the Build_Tool (task 18.3; R20; design 5.15).
- `in_use`: the project's Metatile_Table has a Metatile whose collision is `ladder`; build.py turns it into -D LADDER for the --game ROM (physics.s, ladder_a.s, phys_cfg.c).
- `check_ladder_hitbox`: the Engine climbs with the Player_Hitbox centered on the 16 pixel ladder column and tests the cells of that column only (ladder_a.s), so a project with ladders
  needs a Player_Hitbox at most 16 pixels wide; a wider one is a Config_Error naming the sprite file and the width.
"""
from __future__ import annotations
from typing import Any, Mapping
from .diagnostics import ErrorList

COLUMN = 16                         # pixels of a ladder column (one Metatile)
FILE = "config/metatiles.yaml"


def in_use(models: Mapping[str, Any]) -> bool:
    table = (models.get("metatiles.yaml") or {}).get("metatiles") or []
    return any(isinstance(m, Mapping) and m.get("collision") == "ladder" for m in table)


def check_ladder_hitbox(models: Mapping[str, Any], hitbox: tuple[int, int, int, int], errors: ErrorList) -> None:
    """R20.10 with the column test of ladder_a.s: a Player_Hitbox of at most 16 pixels across when the project has a ladder Metatile."""
    if in_use(models) and hitbox[0] > COLUMN:
        errors.add_text("config/sprites.yaml", 1, "hitbox.width", f"a Player_Hitbox at most {COLUMN} pixels wide in a project with ladder Metatiles (R20.10: the climb keeps the hitbox inside the ladder column)",
                        f"{hitbox[0]} pixels")
