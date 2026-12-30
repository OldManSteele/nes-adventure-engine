"""Writes the sound effects and the jingles of games/boss_sprites/audio (task 13.4 part D2, decision 6 of docs/spec-proposals/audio-13-4.md): the files of games/sound_demo (written by
make_sound_demo.py, original, CC0) that the boss sprite ROM's events use. Run from the repository root: `python build_tool/scripts/make_boss_sprites_sound.py`."""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_sound_demo import files      # noqa: E402
OUT = Path(__file__).resolve().parents[2] / "games" / "boss_sprites" / "audio"
NAMES = ("item.txt", "extra_life.txt", "ability.txt", "boss_defeat.txt", "blocked.txt", "item_jingle.txt", "ability_jingle.txt", "intro.txt")
if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    all_files = files()
    for name in NAMES:
        (OUT / name).write_text(all_files[name])
    print(f"wrote {len(NAMES)} files to {OUT}")
