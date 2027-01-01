"""Writes the sound effects of games/mage/audio (task 29.2 sounds, docs/spec-proposals/mage-sounds.md): simple original FamiStudio text exports, public domain (CC0), written for this
project, built on the helpers of make_arena.py. Run from the repository root: `.venv/bin/python build_tool/scripts/make_mage_sounds.py`. Most effects are one flat note a channel (the cost of
a step is 90 to 160 cycles in the worst tick, DR9). The three Boss sounds (boss_hit, boss_death, boss_defeat) are real effects: several notes a channel, with Volume and Duty envelopes, on Square1, Square2
and Noise only (the Triangle and the DPCM belong to the music). The user replaces any file with their own sound: `config/audio.yaml` names them
(a new file of the same name needs no other change)."""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_arena import _sfx_instrument, _sfx_song      # noqa: E402
OUT = Path(__file__).resolve().parents[2] / "games" / "mage" / "audio"
def _env_instrument(name: str, volumes: list[int], duties: list[int] | None = None) -> str:
    """An instrument with a Volume envelope of several values (it restarts at each note and holds its last value) and an optional Duty envelope. One row is one frame (tempo 150, speed 1), so a
    Volume value lasts one frame."""
    out = f'\tInstrument Name="{name}"\n\t\tEnvelope Type="Volume" Length="{len(volumes)}" Values="{",".join(map(str, volumes))}"\n'
    return out + (f'\t\tEnvelope Type="DutyCycle" Length="{len(duties)}" Values="{",".join(map(str, duties))}"\n' if duties else "")
def _ramp(start: int, end: int, n: int) -> list[int]:
    """n Volume values falling evenly from start to end."""
    return [round(start + (end - start) * i / (n - 1)) for i in range(n)]
def _boss_sounds() -> dict[str, str]:
    """boss_hit (14 frames): a metal clang, Square1 dropping A2, F2, C2 at 50% duty with a flickering Duty envelope, over a Noise crack (D#2 then C2) with a fast decay.
    boss_death (48 frames, under the 59 frames before the fanfare): four Noise steps falling in pitch with one volume fall from 15 to 0, over a Square1 rumble G2, E2, C2, A1 that fades.
    boss_defeat (165 frames): a C major fanfare. Square1 lead (25% duty): C5 E5 G5 C6, then D5 F5 A5 D6, then a dotted G5 G5 C6 C6, then a held C6 that fades to 0 over 81 frames; Square2
    (50% duty): a bass under each figure, then E5, G5, C5 under the held chord."""
    e = _env_instrument
    hit = e("BossClang", [15, 13, 11, 9, 8], [2, 1, 2, 1, 2]) + e("BossClangLow", [11, 9, 8, 6], [2]) + e("BossCrack", [15, 10, 6, 3, 1, 0]) + e("BossCrackLow", [9, 6, 3, 1, 0])
    death_noise = [15, 15, 14, 13, 12, 11, 10, 9, 8, 8, 7, 7, 7, 6, 6, 5, 5, 5, 4, 4, 4, 3, 3, 3, 3, 2, 2, 2, 2, 2, 1, 1, 1, 1, 1, 1, 1, 0]
    death = (e("BossBoomA", death_noise[0:12]) + e("BossBoomB", death_noise[12:24]) + e("BossBoomC", death_noise[24:36]) + e("BossBoomD", death_noise[36:])
             + e("BossRumbleA", _ramp(15, 10, 14), [1, 2]) + e("BossRumbleB", _ramp(10, 7, 14), [1, 2]) + e("BossRumbleC", _ramp(7, 4, 12), [1, 2]) + e("BossRumbleD", _ramp(4, 0, 8), [2]))
    fan = (e("FanLead", [15, 14, 13, 12, 12], [1]) + e("FanEnd", _ramp(14, 6, 12), [1]) + e("FanHold", [v for v in _ramp(14, 0, 41) for _ in (0, 1)][:81], [1])
           + e("FanBase", [11, 10, 10, 9], [2]) + e("FanChordA", _ramp(11, 7, 27), [2]) + e("FanChordB", _ramp(7, 4, 27), [2]) + e("FanChordC", _ramp(4, 0, 27), [2]))
    return {
        "boss_hit.txt": _sfx_song("boss_hit", hit, {"Square1": [("A2", "BossClang", 5), ("F2", "BossClang", 4), ("C2", "BossClangLow", 5)], "Noise": [("D#2", "BossCrack", 3), ("C2", "BossCrackLow", 6)]}),
        "boss_death.txt": _sfx_song("boss_death", death, {"Noise": [("F2", "BossBoomA", 12), ("D#2", "BossBoomB", 12), ("C2", "BossBoomC", 12), ("F#1", "BossBoomD", 12)],
                                                       "Square1": [("G2", "BossRumbleA", 14), ("E2", "BossRumbleB", 14), ("C2", "BossRumbleC", 12), ("A1", "BossRumbleD", 8)]}),
        "boss_defeat.txt": _sfx_song("boss_defeat", fan, {
            "Square1": [("C5", "FanLead", 6), ("E5", "FanLead", 6), ("G5", "FanLead", 6), ("C6", "FanEnd", 12),
                        ("D5", "FanLead", 6), ("F5", "FanLead", 6), ("A5", "FanLead", 6), ("D6", "FanEnd", 12),
                        ("G5", "FanLead", 9), ("G5", "FanLead", 3), ("C6", "FanLead", 9), ("C6", "FanLead", 3), ("C6", "FanHold", 81)],
            "Square2": [("C4", "FanBase", 12), ("G4", "FanBase", 18), ("F4", "FanBase", 12), ("G4", "FanBase", 18), ("C4", "FanBase", 12), ("E4", "FanBase", 12),
                        ("E5", "FanChordA", 27), ("G5", "FanChordB", 27), ("C5", "FanChordC", 27)]}),
    }
def _enemy_fire_sound() -> str:
    """enemy_fire (12 frames, 2026-12): an enemy's shot, a rising whoosh unlike the player's low fireball cast. Square2 (25% duty) rises in three steps of 4 frames, A3, D4, A4, each with a volume
    decay (13 to 9, 11 to 7, 9 to 0), over a short high Noise hiss (5 frames, 9 to 0)."""
    e = _env_instrument
    ins = (e("ShotRiseA", _ramp(13, 9, 4), [1]) + e("ShotRiseB", _ramp(11, 7, 4), [1]) + e("ShotRiseC", _ramp(9, 0, 4), [1]) + e("ShotHiss", _ramp(9, 0, 5)))
    return _sfx_song("enemy_fire", ins, {"Square2": [("A3", "ShotRiseA", 4), ("D4", "ShotRiseB", 4), ("A4", "ShotRiseC", 4)], "Noise": [("A2", "ShotHiss", 5)]})
def files() -> dict[str, str]:
    ins = _sfx_instrument
    return {
        **_boss_sounds(),
        "enemy_fire.txt": _enemy_fire_sound(),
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
