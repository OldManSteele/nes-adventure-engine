"""Task 5 (real songs): nesbuild.strip_expansion removes the channels and instruments of expansion chips from a FamiStudio text
export, and with dpcm=False the DPCM channel and samples, and leaves every other line unchanged. Host tests, no FamiStudio needed."""
import pytest

from nesbuild import audio
from nesbuild.strip_expansion import main, project_chips, strip_expansion

EXPORT = "\n".join([
    'Project Version="4.5.4" TempoMode="FamiTracker" Expansions="VRC6"',
    '\tDPCMSample Name="kick" Data="aa55"',
    '\tInstrument Name="Lead" Color="00bcd4"',
    '\t\tEnvelope Type="Volume" Length="2" Values="15,12"',
    '\tInstrument Name="Drums"',
    '\t\tDPCMMapping Note="C3" Sample="kick" Pitch="15" Loop="False" Bank="0"',
    '\tInstrument Name="Saw" Expansion="VRC6" Vrc6SawMasterVolume="Half"',
    '\t\tEnvelope Type="Volume" Length="1" Values="15"',
    '\tSong Name="Theme" Length="1" LoopPoint="0" PatternLength="16" BeatLength="4" FamiTrackerTempo="150" FamiTrackerSpeed="6"',
    '\t\tChannel Type="Square1"',
    '\t\t\tPattern Name="00"',
    '\t\t\t\tNote Time="0" Value="C4" Duration="4" Instrument="Lead"',
    '\t\t\tPatternInstance Time="0" Pattern="00"',
    '\t\tChannel Type="DPCM"',
    '\t\t\tPattern Name="00"',
    '\t\t\t\tNote Time="0" Value="C3" Duration="1" Instrument="Drums"',
    '\t\t\tPatternInstance Time="0" Pattern="00"',
    '\t\tChannel Type="VRC6Saw"',
    '\t\t\tPattern Name="00"',
    '\t\t\t\tNote Time="0" Value="C2" Duration="4" Instrument="Saw"',
    '\t\t\tPatternInstance Time="0" Pattern="00"',
    '',
])


def test_the_chip_channels_and_instruments_and_the_project_attribute_are_removed():
    out = strip_expansion(EXPORT)
    assert out.split("\n")[0] == 'Project Version="4.5.4" TempoMode="FamiTracker"'
    assert "VRC6" not in out and 'Instrument Name="Saw"' not in out
    lines = EXPORT.split("\n")
    # everything that is not the chip's is kept byte for byte, in order: the Saw instrument (lines 6 and 7) and the VRC6Saw channel
    # block (lines 17 to 20) are gone
    assert out.split("\n") == [out.split("\n")[0]] + lines[1:6] + lines[8:17] + lines[21:]
    assert out.count('Channel Type="') == 2
    assert project_chips(out) == []
    audio.check_export_text(out, "derived.txt")               # still a valid export: no reference to a removed name


def test_without_dpcm_the_channel_the_samples_and_the_mapping_instrument_are_removed():
    out = strip_expansion(EXPORT, dpcm=False)
    assert "DPCM" not in out and 'Instrument Name="Drums"' not in out
    assert 'Instrument Name="Lead"' in out and 'Channel Type="Square1"' in out
    assert out.count('Channel Type="') == 1
    audio.check_export_text(out, "derived.txt")


def test_only_the_named_chips_are_removed_and_the_rest_stay_on_the_project_line():
    two = EXPORT.replace('Expansions="VRC6"', 'Expansions="VRC6,N163"')
    out = strip_expansion(two, ["VRC6"])
    assert out.split("\n")[0].endswith('Expansions="N163"')
    assert project_chips(out) == ["N163"]


def test_an_export_without_chips_is_returned_unchanged():
    plain = EXPORT.replace(' Expansions="VRC6"', "").replace(' Expansion="VRC6"', "")
    plain = "\n".join(ln for ln in plain.split("\n") if "VRC6Saw" not in ln)
    assert strip_expansion(plain) == plain


def test_stripping_twice_gives_the_same_text():
    once = strip_expansion(EXPORT, dpcm=False)
    assert strip_expansion(once, dpcm=False) == once


def test_an_unknown_chip_name_is_an_error():
    with pytest.raises(ValueError, match="unknown expansion chip 'XYZ'"):
        strip_expansion(EXPORT, ["XYZ"])


def test_the_command_line_writes_the_derived_file(tmp_path, capsys):
    src, dst = tmp_path / "in.txt", tmp_path / "out.txt"
    src.write_text(EXPORT)
    assert main([str(src), str(dst), "--no-dpcm"]) == 0
    assert dst.read_text() == strip_expansion(EXPORT, dpcm=False)
    assert "out.txt" in capsys.readouterr().out
