"""Writes the placeholder sound effects of games/mage/audio (task 29.2 sounds, docs/spec-proposals/mage-sounds.md): simple original FamiStudio text exports, public domain (CC0), written for this
project, built on the helpers of make_arena.py. Run from the repository root: `.venv/bin/python build_tool/scripts/make_mage_sounds.py`. Every effect is one flat note a channel (the cost of
a step is 90 to 160 cycles in the worst tick, DR9), except the boss fanfare, which plays a short run of notes. The user replaces any file with their own sound: `config/audio.yaml` names them
(a new file of the same name needs no other change)."""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_arena import _sfx_instrument, _sfx_song      # noqa: E402
OUT = Path(__file__).resolve().parents[2] / "games" / "mage" / "audio"
def files() -> dict[str, str]:
    ins = _sfx_instrument
    return {
        # the four fire sounds, one for each spell
        "player_arcane_fire.txt": _sfx_song("player_arcane_fire", ins("ArcaneThin", 12, 0), {"Square1": ("A5", "ArcaneThin", 6)}),
        "player_frost_fire.txt": _sfx_song("player_frost_fire", ins("FrostChime", 11, 1), {"Square2": ("E6", "FrostChime", 9)}),
        "player_fireball_fire.txt": _sfx_song("player_fireball_fire", ins("FireWhoosh", 11, None) + ins("FireLow", 11, 2), {"Noise": ("A1", "FireWhoosh", 10), "Square1": ("C3", "FireLow", 8)}),
        "player_lightning_fire.txt": _sfx_song("player_lightning_fire", ins("BoltCrack", 14, None) + ins("BoltWhine", 11, 0), {"Noise": ("C#1", "BoltCrack", 14), "Square2": ("A6", "BoltWhine", 10)}),
        # the hit sounds of the spells
        "arcane_hit_enemy.txt": _sfx_song("arcane_hit_enemy", ins("ArcaneTick", 13, 2), {"Square1": ("C5", "ArcaneTick", 5)}),
        "frost_hit_enemy.txt": _sfx_song("frost_hit_enemy", ins("FrostCrack", 13, 1) + ins("FrostHiss", 10, None), {"Square2": ("G6", "FrostCrack", 6), "Noise": ("F2", "FrostHiss", 8)}),
        "fireball_hit_enemy.txt": _sfx_song("fireball_hit_enemy", ins("BlastNoise", 15, None) + ins("BlastLow", 13, 2), {"Noise": ("D#1", "BlastNoise", 20), "Square1": ("C2", "BlastLow", 14)}),
        # Enemies and Bosses
        "enemy_hit.txt": _sfx_song("enemy_hit", ins("EnemyThump", 12, None), {"Noise": ("C2", "EnemyThump", 5)}),
        "enemy_death.txt": _sfx_song("enemy_death", ins("EnemyPop", 13, None) + ins("EnemyFall", 11, 2), {"Noise": ("D#2", "EnemyPop", 12), "Square2": ("A3", "EnemyFall", 12)}),
        "boss_hit.txt": _sfx_song("boss_hit", ins("BossClang", 14, 2) + ins("BossThud", 12, None), {"Square1": ("A2", "BossClang", 8), "Noise": ("C#1", "BossThud", 8)}),
        "boss_death.txt": _sfx_song("boss_death", ins("BossRumble", 14, 2) + ins("BossBoom", 14, None), {"Square1": ("C2", "BossRumble", 40), "Noise": ("D#1", "BossBoom", 30)}),
        # the boss defeat fanfare: a rising run of notes on two voices (about 1.2 seconds)
        "boss_defeat.txt": _sfx_song("boss_defeat", ins("FanfareLead", 13, 2) + ins("FanfareBase", 11, 1),
                                     {"Square1": [("C5", "FanfareLead", 10), ("E5", "FanfareLead", 10), ("G5", "FanfareLead", 10), ("C6", "FanfareLead", 40)],
                                      "Square2": [("C4", "FanfareBase", 20), ("G4", "FanfareBase", 10), ("C5", "FanfareBase", 40)]}),
        # the player
        "player_damage.txt": _sfx_song("player_damage", ins("HurtCrack", 15, None) + ins("HurtBuzz", 13, 2), {"Noise": ("C#1", "HurtCrack", 12), "Square2": ("C3", "HurtBuzz", 12)}),
        "player_item_pickup.txt": _sfx_song("player_item_pickup", ins("ItemBright", 12, 2), {"Square2": ("C6", "ItemBright", 10)}),
        "player_extra_life.txt": _sfx_song("player_extra_life", ins("LifeHigh", 12, 2) + ins("LifeBase", 10, 1), {"Square2": ("G6", "LifeHigh", 16), "Square1": ("C6", "LifeBase", 10)}),
        "player_tome_pickup.txt": _sfx_song("player_tome_pickup", ins("AbilityBell", 12, 1) + ins("AbilityLow", 10, 2), {"Square2": ("A5", "AbilityBell", 22), "Square1": ("A4", "AbilityLow", 14)}),
        "player_no_mana.txt": _sfx_song("player_no_mana", ins("NoManaDull", 12, 2), {"Square1": ("G2", "NoManaDull", 8)}),
        "player_door_locked.txt": _sfx_song("player_door_locked", ins("BlockedThud", 13, 3), {"Square2": ("C3", "BlockedThud", 10)}),
        "player_levitate.txt": _sfx_song("player_levitate", ins("HoverSoft", 8, 1), {"Square2": ("G4", "HoverSoft", 10)}),
        # the world
        "enemy_thaw.txt": _sfx_song("enemy_thaw", ins("ThawDrip", 9, 1), {"Square1": ("A5", "ThawDrip", 6)}),
        "lava_fireball_launch.txt": _sfx_song("lava_fireball_launch", ins("LavaRoar", 11, None) + ins("LavaLow", 10, 2), {"Noise": ("F#1", "LavaRoar", 20), "Square1": ("C3", "LavaLow", 12)}),
    }
if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, text in files().items():
        (OUT / name).write_text(text)
    print(f"wrote {len(files())} files to {OUT}")
