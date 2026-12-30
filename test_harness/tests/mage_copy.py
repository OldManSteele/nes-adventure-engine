"""The mage game's Mana tests build a copy of games/mage with the Mana of task 29.2 (30, no regeneration), so that the demo's own settings (unlimited Mana, and every spell and Levitate from the start, for play-testing, 2026-12) can change without changing what the tests measure. The copy also starts without abilities (the tests pick up the tomes)."""
from __future__ import annotations
import json
import re
import shutil
from pathlib import Path
MAGE = Path(__file__).resolve().parents[2] / "games" / "mage"
TOMES = [{"id": 21, "class": "Item", "name": "frost_tome", "x": 96, "y": 144, "width": 0, "height": 0, "visible": True},
         {"id": 23, "class": "Item", "name": "fire_tome", "x": 128, "y": 144, "width": 0, "height": 0, "visible": True},
         {"id": 24, "class": "Item", "name": "lightning_tome", "x": 160, "y": 144, "width": 0, "height": 0, "visible": True}]
def add_tomes(project: Path, room: str = "start") -> None:
    """The demo has no tomes (the mage starts with every spell, 2026-12); the tests pick them up, so the copy gets them back, in the Room the copy starts in."""
    start = project / "maps" / f"{room}.json"
    data = json.loads(start.read_text())
    data["layers"][1]["objects"].extend(dict(t) for t in TOMES)
    start.write_text(json.dumps(data, indent=1))
def start_in(project: Path, room: str, x: int = 24, y: int = 136) -> None:
    """The copy's Starting_State: Room `room` at (x, y) (2026-12: the lava fireball and the goblin are in Room cave of the fire area, which has the old start Room's layout)."""
    state = project / "config" / "starting_state.yaml"
    lines = []
    for line in state.read_text().splitlines():
        if line.startswith("room:"):
            line = f"room: {room}"
        elif line.startswith("entry_x:"):
            line = f"entry_x: {x}"
        elif line.startswith("entry_y:"):
            line = f"entry_y: {y}"
        lines.append(line)
    state.write_text("\n".join(lines) + "\n")


def mage_with_30_mana(dest: Path, room: str = "start") -> Path:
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
    add_tomes(out, room)
    if room != "start":
        start_in(out, room)
    return out

def mage_with_walker_at(dest: Path, x: int, room: str = "start") -> Path:
    """Copy games/mage to dest/mage with `mana: {max: 30}` (no regeneration, so that the Mana spent by a cast can be read) and the walker of Room start at pixel x (the demo has it at x 640, which does not spawn
    when a test moves the Player; at x 200 it is in play from the start). The copy keeps the Starting_State abilities of the demo (the spells and Levitate)."""
    out = dest / "mage"
    shutil.copytree(MAGE, out)
    game = out / "config" / "game.yaml"
    new, n = re.subn(r"^mana: \{.*\}.*$", "mana: {max: 30}", game.read_text(), flags=re.M)
    assert n == 1
    game.write_text(new)
    start = out / "maps" / f"{room}.json"
    text = start.read_text()
    if room != "start":
        text = text.replace('"name": "goblin"', '"name": "walker"')   # the Room's goblin placement becomes the walker (the Enemy the tests edit and look for)
    new, n = re.subn(r'("name": "walker",\s*"x": )\d+', lambda m: m.group(1) + str(x), text)
    assert n == 1, n
    start.write_text(new)
    add_tomes(out, room)
    if room != "start":
        start_in(out, room)
    return out
