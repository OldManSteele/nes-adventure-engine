"""Writes the sound effects and the jingles of games/sound_demo/audio (task 13.4 part C, decision 6 of docs/spec-proposals/audio-13-4.md): simple original FamiStudio text exports,
public domain (CC0), written for this project. Run from the repository root: `python build_tool/scripts/make_sound_demo.py`. The effects are one flat note per channel (as the arena's, DR9: every
volume or pitch step and every further note of an effect adds 90 to 160 cycles to the worst tick); the jingles are one flat note at a time on two channels (FamiTracker tempo, 1 frame a row).
The user may replace any of these files; `audio.yaml` names them."""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_arena import _sfx_instrument, _sfx_song      # noqa: E402
OUT = Path(__file__).resolve().parents[2] / "games" / "sound_demo" / "audio"
def jingle(title: str, instruments: str, channels: dict[str, list[tuple[int, str, int, str]]], frames: int) -> str:
    """A jingle as a FamiStudio text export: one song of one pattern of `frames` rows (1 frame a row). Each channel holds notes (time, value, duration, instrument); a Stop ends the last one."""
    out = 'Project Version="4.5.4" TempoMode="FamiTracker"\n' + instruments
    out += f'\tSong Name="{title}" Length="1" LoopPoint="0" PatternLength="{frames}" BeatLength="4" FamiTrackerTempo="150" FamiTrackerSpeed="1"\n'
    for ch in ("Square1", "Square2", "Triangle", "Noise", "DPCM"):
        out += f'\t\tChannel Type="{ch}"\n'
        notes = channels.get(ch)
        if notes:
            out += f'\t\t\tPattern Name="{title}"\n'
            for time, value, dur, ins in notes:
                out += f'\t\t\t\tNote Time="{time}" Value="{value}" Duration="{dur}" Instrument="{ins}"\n'
            end = notes[-1][0] + notes[-1][2]
            if end < frames:
                out += f'\t\t\t\tNote Time="{end}" Value="Stop"\n'
            out += f'\t\t\tPatternInstance Time="0" Pattern="{title}"\n'
    return out
def files() -> dict[str, str]:
    ins = _sfx_instrument
    fx = {
        "fire.txt": _sfx_song("fire", ins("FireThin", 13, 0), {"Square1": ("E6", "FireThin", 7)}),
        "swing.txt": _sfx_song("swing", ins("SwingWhoosh", 10, None), {"Noise": ("A1", "SwingWhoosh", 6)}),
        "item.txt": _sfx_song("item", ins("ItemBright", 12, 2), {"Square2": ("C6", "ItemBright", 10)}),
        "extra_life.txt": _sfx_song("extra_life", ins("LifeHigh", 12, 2) + ins("LifeBase", 10, 1), {"Square2": ("G6", "LifeHigh", 16), "Square1": ("C6", "LifeBase", 10)}),
        "hurt.txt": _sfx_song("hurt", ins("HurtCrack", 15, None) + ins("HurtBuzz", 13, 2), {"Noise": ("C#1", "HurtCrack", 12), "Square2": ("C3", "HurtBuzz", 12)}),
        "death.txt": _sfx_song("death", ins("DeathLow", 14, 2) + ins("DeathNoise", 12, None), {"Square1": ("C2", "DeathLow", 36), "Noise": ("D#1", "DeathNoise", 24)}),
        "ability.txt": _sfx_song("ability", ins("AbilityBell", 12, 1) + ins("AbilityLow", 10, 2), {"Square2": ("A5", "AbilityBell", 22), "Square1": ("A4", "AbilityLow", 14)}),
        "boss_defeat.txt": _sfx_song("boss_defeat", ins("BossLow", 14, 2) + ins("BossHigh", 12, 1) + ins("BossNoise", 12, None),
                                     {"Square1": ("C3", "BossLow", 40), "Square2": ("G5", "BossHigh", 28), "Noise": ("C#1", "BossNoise", 20)}),
        "no_ammo.txt": _sfx_song("no_ammo", ins("NoAmmoDull", 12, 2), {"Square1": ("G2", "NoAmmoDull", 8)}),
        "lasso_hit.txt": _sfx_song("lasso_hit", ins("LassoBright", 12, 2), {"Square2": ("C6", "LassoBright", 12)}),
        "lasso_miss.txt": _sfx_song("lasso_miss", ins("LassoHollow", 12, 3), {"Square1": ("G2", "LassoHollow", 22)}),
        "blocked.txt": _sfx_song("blocked", ins("BlockedThud", 13, 3), {"Square2": ("C3", "BlockedThud", 10)}),
        "low_health.txt": _sfx_song("low_health", ins("LowBeep", 11, 2), {"Square2": ("A4", "LowBeep", 4)}),
    }
    bell, soft = ins("Bell", 13, 2), ins("Soft", 10, 1)
    fx["intro.txt"] = jingle("intro", bell + soft, {
        "Square1": [(0, "C5", 12, "Bell"), (12, "E5", 12, "Bell"), (24, "G5", 12, "Bell"), (36, "C6", 24, "Bell")],
        "Square2": [(0, "C4", 36, "Soft"), (36, "G4", 24, "Soft")]}, 60)
    fx["item_jingle.txt"] = jingle("item_jingle", bell + soft, {
        "Square1": [(0, "E5", 8, "Bell"), (8, "G5", 8, "Bell"), (16, "C6", 20, "Bell")],
        "Square2": [(16, "C5", 20, "Soft")]}, 36)
    fx["ability_jingle.txt"] = jingle("ability_jingle", bell + soft, {
        "Square1": [(0, "C5", 10, "Bell"), (10, "D5", 10, "Bell"), (20, "E5", 10, "Bell"), (30, "G5", 10, "Bell"), (40, "C6", 32, "Bell")],
        "Square2": [(0, "C4", 40, "Soft"), (40, "E4", 32, "Soft")]}, 72)
    return fx
if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, text in files().items():
        (OUT / name).write_text(text)
    print(f"wrote {len(files())} files to {OUT}")
