"""The lengths of the three Boss sounds of games/mage (boss_hit, boss_death, boss_defeat), read from their FamiStudio text exports: no emulator, no build.

Frame maths: the files are written in the FamiTracker tempo mode with FamiTrackerTempo="150" and FamiTrackerSpeed="1". A tempo of 150 is 150 beats a minute where a beat is 24 ticks, so
the tick rate is 150 * 24 / 60 = 60 ticks a second, which is one NTSC frame; a speed of 1 makes a row one tick. So one row is one frame, and a note of Duration=N is N frames. The length of
an effect is the time of the last note's Stop row of any channel (the Stop at the end of the longest channel). Limits: boss_death must end before the fanfare, which the Engine starts about 59
frames after the killing hit (test_mage_boss_sounds.py asserts at least 40 frames between the two); the fanfare lasts 2.5 to 3 seconds."""
from __future__ import annotations
import re
import pytest
from nesbuild.tools import REPO_ROOT
AUDIO = REPO_ROOT / "games" / "mage" / "audio"
def frames(name: str) -> int:
    text = (AUDIO / f"{name}.txt").read_text()
    assert 'FamiTrackerTempo="150"' in text and 'FamiTrackerSpeed="1"' in text and 'TempoMode="FamiTracker"' in text
    stops = [int(m.group(1)) for m in re.finditer(r'Note Time="(\d+)" Value="Stop"', text)]
    return max(stops)
@pytest.mark.parametrize("name, low, high", [("boss_hit", 10, 18), ("boss_death", 40, 52), ("boss_defeat", 150, 180)])
def test_the_boss_sound_lasts_as_long_as_its_design_says(name, low, high):
    assert low <= frames(name) <= high
def test_the_boss_sounds_use_only_the_two_squares_and_the_noise():
    for name in ("boss_hit", "boss_death", "boss_defeat"):
        text = (AUDIO / f"{name}.txt").read_text()
        for ch in ("Triangle", "DPCM"):
            block = text.split(f'Channel Type="{ch}"')[1].split("Channel Type=")[0]
            assert "Note Time" not in block, (name, ch)
def test_the_boss_sounds_have_steps_and_envelopes_not_one_flat_note():
    for name, notes in (("boss_hit", 5), ("boss_death", 8), ("boss_defeat", 20)):
        text = (AUDIO / f"{name}.txt").read_text()
        assert len(re.findall(r'Value="[A-G]#?\d"', text)) >= notes
        assert any(int(m) > 1 for m in re.findall(r'Envelope Type="Volume" Length="(\d+)"', text))

def test_the_enemy_fire_sound_is_a_short_rising_whoosh_on_the_allowed_channels():
    """2026-12 (R46.13, enemy_fire): 10 to 14 frames, Square1, Square2 and Noise only, Square2 rising in 3 steps."""
    assert 10 <= frames("enemy_fire") <= 14
    text = (AUDIO / "enemy_fire.txt").read_text()
    for ch in ("Triangle", "DPCM"):
        block = text.split(f'Channel Type="{ch}"')[1].split("Channel Type=")[0]
        assert "Note Time" not in block, ch
    sq2 = text.split('Channel Type="Square2"')[1].split("Channel Type=")[0]
    notes = re.findall(r'Note Time="\d+" Value="([A-G]#?\d)"', sq2)
    names = "C C# D D# E F F# G G# A A# B".split()
    pitch = [int(n[-1]) * 12 + names.index(n[:-1]) for n in notes]
    assert len(pitch) == 3 and pitch == sorted(pitch) and len(set(pitch)) == 3
