"""The mage game's Mana tests build a copy of games/mage with the Mana of task 29.2 (30, no regeneration), so that the demo's own setting (unlimited Mana for play-testing, 2026-12) can change without changing what the tests measure."""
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
    return out
