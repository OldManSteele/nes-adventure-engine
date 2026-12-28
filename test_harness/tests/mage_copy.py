"""The mage game's Mana tests build a copy of games/mage with the Mana of task 29.2 (30, no regeneration), so that the demo's own settings (unlimited Mana, and every spell and Levitate from the start, for play-testing, 2026-12) can change without changing what the tests measure. The copy also starts without abilities (the tests pick up the tomes)."""
from __future__ import annotations
import re
import shutil
from pathlib import Path
MAGE = Path(__file__).resolve().parents[2] / "games" / "mage"
def mage_with_30_mana(dest: Path) -> Path:
    """Copy games/mage to dest/mage and give the copy `mana: {max: 30}` (the line the demo replaced)."""
    out = dest / "mage"
    shutil.copytree(MAGE, out)
    game = out / "config" / "game.yaml"
    text = game.read_text()
    new, n = re.subn(r"^mana: \{.*\}.*$", "mana: {max: 30}", text, flags=re.M)
    assert n == 1, text
    game.write_text(new)
    state = out / "config" / "starting_state.yaml"
    text = state.read_text()
    new, n = re.subn(r"^abilities: \[.*\].*\n", "", text, flags=re.M)
    assert n == 1, text
    state.write_text(new)
    return out

def mage_with_walker_at(dest: Path, x: int) -> Path:
    """Copy games/mage to dest/mage with `mana: {max: 30}` (no regeneration, so that the Mana spent by a cast can be read) and the walker of Room start at pixel x (the demo has it at x 640, which does not spawn
    when a test moves the Player; at x 200 it is in play from the start). The copy keeps the Starting_State abilities of the demo (the spells and Levitate)."""
    out = dest / "mage"
    shutil.copytree(MAGE, out)
    game = out / "config" / "game.yaml"
    new, n = re.subn(r"^mana: \{.*\}.*$", "mana: {max: 30}", game.read_text(), flags=re.M)
    assert n == 1
    game.write_text(new)
    start = out / "maps" / "start.json"
    text = start.read_text()
    new, n = re.subn(r'("name": "walker",\s*"x": )\d+', lambda m: m.group(1) + str(x), text)
    assert n == 1, n
    start.write_text(new)
    return out
