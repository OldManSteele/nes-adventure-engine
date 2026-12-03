"""Task 3.2 (decision DR3): the pinned FamiStudio 4.5.4 command line converts a FamiStudio text export into ca65 music and
sound-effect data, the Build_Tool calls it, and the ROM built from the result is byte-identical on a second build (R46.8, R50.2).
Also: a song that needs a feature that audio.s leaves off is a build error, not a BRK at run time (R46.12).
These tests run the real FamiStudio application (headless, through the .NET 8 runtime that `nesbuild setup-tools` unpacks)."""
import hashlib
import io
import re
import tarfile

import pytest

from nesbuild import audio, cli, spike, tools
from nesbuild.spike import BuildError, build_spike
from nesbuild.tools import REPO_ROOT, load_pins

SAMPLE = REPO_ROOT / "test_harness" / "fixtures" / "audio" / "spike_sample.txt"
SONG_CH1 = bytes.fromhex("82 19 f5 1d f5 1b f5 19 f5 42".replace(" ", ""))   # pulse 2 of the sample song, as FamiStudio exports it


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _convert(export, out_dir, **kw):
    return audio.convert_export(export, out_dir, music_songs=[0], sfx_songs=[1], **kw)


# ---- the command line is the pinned one and runs headless ----
def test_the_command_line_is_the_pinned_version():
    assert audio.famistudio_cli_version() == load_pins()["famistudio"]["version"] == "4.5.4"


def test_the_sample_export_converts_to_ca65_music_and_effect_data(tmp_path):
    conv = _convert(SAMPLE, tmp_path)
    music, sfx = conv.music_s.read_text(), conv.sfx_s.read_text()
    assert conv.music_label == "music_data_spike_sample"
    assert "music_data_spike_sample:" in music and "@song0ch0:" in music
    assert "sounds:" in sfx and ".export sounds" in sfx
    assert conv.required_flags == []
    assert SONG_CH1 in _bytes_of(music)


def _bytes_of(ca65_text: str) -> bytes:
    """The .byte values of an export, in file order (labels, pointers and comments ignored)."""
    out = bytearray()
    for line in ca65_text.splitlines():
        m = re.match(r"\s*\.byte\s+(\$[0-9a-f]{2}(?:\s*,\s*\$[0-9a-f]{2})*)\s*(;.*)?$", line)
        if m:
            out += bytes(int(v.strip()[1:], 16) for v in m.group(1).split(","))
    return bytes(out)


def test_the_conversion_is_byte_identical_on_every_run(tmp_path):
    runs = [_convert(SAMPLE, tmp_path / f"run{i}") for i in range(3)]
    for name in ("music_s", "sfx_s"):
        digests = {_sha(getattr(r, name).read_bytes()) for r in runs}
        assert len(digests) == 1, f"{name} differs between runs"


# ---- the ROM built from the converted data: two builds, one hash ----
def test_the_rom_built_from_the_converted_export_is_identical_on_a_second_build(tmp_path):
    first = build_spike(tmp_path / "a", audio_export=SAMPLE)
    second = build_spike(tmp_path / "b", audio_export=SAMPLE)
    rom1, rom2 = first.rom.read_bytes(), second.rom.read_bytes()
    assert _sha(rom1) == _sha(rom2)
    assert SONG_CH1 in rom1, "the converted song is not in the ROM"
    default = build_spike(tmp_path / "default")
    assert _sha(default.rom.read_bytes()) != _sha(rom1), "the hand-written song is still in use"
    assert len(rom1) == len(default.rom.read_bytes())


def test_the_converted_audio_is_written_only_under_the_output_directory(tmp_path):
    before = sorted(p for p in (REPO_ROOT / "engine").rglob("*") if p.is_file())
    build_spike(tmp_path, audio_export=SAMPLE)
    assert sorted(p for p in (REPO_ROOT / "engine").rglob("*") if p.is_file()) == before
    assert (tmp_path / "audio" / "music.s").is_file() and (tmp_path / "audio" / "sfx.s").is_file()


# ---- which features does a song use? (R46.12) ----
VOLUME_AND_VIBRATO = ('Instrument="Lead"', 'Instrument="Lead" Volume="8" VibratoSpeed="4" VibratoDepth="3"')


def _variant(tmp_path, old, new, name="variant.txt", count=1):
    text = SAMPLE.read_text()
    assert old in text
    path = tmp_path / name
    path.write_text(text.replace(old, new, count))
    return path


def test_the_features_that_a_song_uses_are_reported(tmp_path):
    path = _variant(tmp_path, 'Note Time="0" Value="C4" Duration="30" Instrument="Lead"',
                    'Note Time="0" Value="C4" Duration="30" Instrument="Lead" Volume="8" VibratoSpeed="4" VibratoDepth="3"')
    conv = _convert(path, tmp_path / "out", enabled=None)
    assert conv.required_flags == ["FAMISTUDIO_USE_VOLUME_TRACK", "FAMISTUDIO_USE_VIBRATO"]


def test_a_song_that_needs_a_feature_that_audio_s_leaves_off_is_a_build_error(tmp_path):
    path = _variant(tmp_path, 'Note Time="0" Value="C4" Duration="30" Instrument="Lead"',
                    'Note Time="0" Value="C4" Duration="30" Instrument="Lead" Volume="8" VibratoSpeed="4" VibratoDepth="3"')
    with pytest.raises(BuildError) as e:
        _convert(path, tmp_path / "out", enabled=audio.engine_enabled_features())
    assert e.value.stage == "audio"
    # R46.12: the file, the track and the feature
    assert e.value.reason.splitlines()[0] == "variant.txt: track 'Theme' needs FAMISTUDIO_USE_VIBRATO, FAMISTUDIO_USE_VOLUME_TRACK"
    assert "engine/src/audio.s" in e.value.reason and "BRK" in e.value.reason


def test_only_the_track_that_needs_the_feature_is_named(tmp_path):
    text = SAMPLE.read_text()
    second = text[text.index('\tSong Name="Theme"'):text.index('\tSong Name="Blip"')].replace('Song Name="Theme"', 'Song Name="Quiet"')
    text = text.replace('\tSong Name="Blip"', second + '\tSong Name="Blip"', 1)
    text = text.replace('Note Time="0" Value="C4" Duration="30" Instrument="Lead"',
                        'Note Time="0" Value="C4" Duration="30" Instrument="Lead" VibratoSpeed="4" VibratoDepth="3"', 1)
    path = tmp_path / "two.txt"
    path.write_text(text)
    with pytest.raises(BuildError) as e:
        audio.convert_export(path, tmp_path / "out", music_songs=[0, 1], sfx_songs=[2])
    assert [ln for ln in e.value.reason.splitlines() if "track" in ln] == ["two.txt: track 'Theme' needs FAMISTUDIO_USE_VIBRATO"]
def test_the_same_song_passes_when_the_features_are_on(tmp_path):
    path = _variant(tmp_path, 'Note Time="0" Value="C4" Duration="30" Instrument="Lead"',
                    'Note Time="0" Value="C4" Duration="30" Instrument="Lead" Volume="8" VibratoSpeed="4" VibratoDepth="3"')
    on = audio.engine_enabled_features() | {"FAMISTUDIO_USE_VOLUME_TRACK", "FAMISTUDIO_USE_VIBRATO"}
    assert _convert(path, tmp_path / "out", enabled=on).required_flags


def test_the_engine_configuration_has_no_optional_feature_on():
    enabled = audio.engine_enabled_features()
    assert not {f for f in enabled if f.startswith(("FAMISTUDIO_USE_", "FAMISTUDIO_EXP_"))}


def test_the_enabled_features_are_read_from_the_defines_and_not_from_comments():
    text = "; FAMISTUDIO_USE_VIBRATO = 1\nFAMISTUDIO_USE_SLIDE_NOTES = 1\n  FAMISTUDIO_USE_ARPEGGIO=1 ; on\nFAMISTUDIO_USE_PITCH_TRACK = 0\n"
    assert audio.enabled_features(text) == {"FAMISTUDIO_USE_SLIDE_NOTES", "FAMISTUDIO_USE_ARPEGGIO"}


def test_the_build_refuses_a_song_that_needs_a_feature_that_is_off(tmp_path):
    path = _variant(tmp_path, 'Note Time="0" Value="C4" Duration="30" Instrument="Lead"',
                    'Note Time="0" Value="C4" Duration="30" Instrument="Lead" Volume="8"')
    with pytest.raises(BuildError, match="FAMISTUDIO_USE_VOLUME_TRACK"):
        build_spike(tmp_path / "rom", audio_export=path)
    assert not (tmp_path / "rom" / "spike.nes").exists()


def test_dpcm_samples_are_refused_while_the_engine_has_dpcm_off(tmp_path):
    text = SAMPLE.read_text()
    text = text.replace('\tInstrument Name="Lead"',
                        '\tDPCMSample Name="Kick" Data="' + "aa55" * 32 + '"\n\tInstrument Name="Drum"\n'
                        '\t\tDPCMMapping Note="C4" Sample="Kick" Pitch="15" Loop="False" Bank="0"\n\tInstrument Name="Lead"', 1)
    text = text.replace('\t\tChannel Type="DPCM"\n\tSong Name="Blip"',
                        '\t\tChannel Type="DPCM"\n\t\t\tPattern Name="D"\n\t\t\t\tNote Time="0" Value="C4" Duration="10" Instrument="Drum"\n'
                        '\t\t\tPatternInstance Time="0" Pattern="D"\n\tSong Name="Blip"', 1)
    path = tmp_path / "dpcm.txt"
    path.write_text(text)
    with pytest.raises(BuildError, match="DPCM") as e:
        _convert(path, tmp_path / "out", enabled=audio.engine_enabled_features())
    assert e.value.stage == "audio"
    assert e.value.reason.splitlines()[0] == "dpcm.txt: track 'Theme' needs FAMISTUDIO_CFG_DPCM_SUPPORT (DPCM samples)"
    assert e.value.reason.splitlines()[-1] == DPCM_LIMITATION_TEXT + " Remove the DPCM channel and samples from the song."


DPCM_LIMITATION_TEXT = ("DPCM is not supported (known limitation, design.md section 11 item 15): the DMC's sample fetches stall the CPU and "
                        "delay the Scroll_Split writes past the legal window (measured up to 5 dots late on 1 to 16 of about 370 frames, "
                        "cause inferred). Play drums on the noise channel.")


def test_an_engine_configuration_that_enables_dpcm_is_a_config_error_citing_the_limitation(tmp_path):
    """Task 5 decision: DPCM stays off. Turning FAMISTUDIO_CFG_DPCM_SUPPORT on is refused, before FamiStudio runs."""
    with pytest.raises(BuildError) as e:
        _convert(SAMPLE, tmp_path / "out", enabled={"FAMISTUDIO_CFG_DPCM_SUPPORT", "FAMISTUDIO_CFG_SFX_SUPPORT"})
    assert e.value.stage == "audio"
    assert e.value.reason == ("engine/src/audio.s turns on FAMISTUDIO_CFG_DPCM_SUPPORT. " + DPCM_LIMITATION_TEXT + " Remove the define.")
    assert not (tmp_path / "out" / "music.s").exists()


# ---- malformed exports ----
def test_a_truncated_export_is_a_build_error_although_the_command_line_exits_with_zero(tmp_path):
    path = tmp_path / "truncated.txt"
    path.write_text("".join(SAMPLE.read_text().splitlines(keepends=True)[:3]))
    with pytest.raises(BuildError) as e:
        _convert(path, tmp_path / "out")
    assert e.value.stage == "audio"
    assert "Error opening input file" in e.value.reason or "no song" in e.value.reason


def test_a_file_that_is_not_a_famistudio_export_is_a_build_error(tmp_path):
    path = tmp_path / "junk.txt"
    path.write_text("hello\n")
    with pytest.raises(BuildError, match="Project") as e:
        _convert(path, tmp_path / "out")
    assert e.value.stage == "audio"


def test_an_unknown_instrument_name_is_named_with_its_line(tmp_path):
    # FamiStudio itself exports such a note silently, without an instrument; the Build_Tool checks the references first.
    path = _variant(tmp_path, 'Note Time="30" Value="E4" Duration="30" Instrument="Lead"',
                    'Note Time="30" Value="E4" Duration="30" Instrument="Leed"')
    line = [i for i, ln in enumerate(path.read_text().splitlines(), 1) if "Leed" in ln][0]
    with pytest.raises(BuildError) as e:
        _convert(path, tmp_path / "out")
    assert e.value.reason.endswith(f"{path.name}:{line}: instrument 'Leed' is not defined"), e.value.reason


def test_an_unknown_pattern_instance_is_named_with_its_line(tmp_path):
    path = _variant(tmp_path, 'PatternInstance Time="1" Pattern="Lead B"', 'PatternInstance Time="1" Pattern="Lead C"')
    with pytest.raises(BuildError, match=r"pattern 'Lead C' is not defined"):
        _convert(path, tmp_path / "out")


def test_a_song_index_that_does_not_exist_is_a_build_error(tmp_path):
    with pytest.raises(BuildError, match="Invalid song index 7"):
        audio.convert_export(SAMPLE, tmp_path, music_songs=[7], sfx_songs=[1])


def test_the_converted_output_is_not_trusted_when_the_command_line_wrote_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(audio, "_run_cli", lambda args, cwd: "")
    with pytest.raises(BuildError, match="wrote no"):
        _convert(SAMPLE, tmp_path)


# ---- the .NET runtime and the application are found, or the build says what to run ----
def test_a_missing_dotnet_runtime_says_how_to_install_it(monkeypatch, tmp_path):
    monkeypatch.setattr(audio, "REPO_ROOT", tmp_path)
    monkeypatch.delenv("DOTNET_ROOT", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(BuildError, match="setup-tools") as e:
        audio.find_dotnet()
    assert e.value.stage == "audio" and ".NET 8" in e.value.reason


def test_a_missing_famistudio_application_says_how_to_install_it(monkeypatch, tmp_path):
    monkeypatch.setattr(audio, "REPO_ROOT", tmp_path)
    with pytest.raises(BuildError, match="setup-tools"):
        audio.find_famistudio_dll()


# ---- the pinned .NET runtime (the application is a .NET 8 program) ----
def test_the_dotnet_runtime_is_pinned_with_published_digests():
    dn = load_pins()["famistudio"]["dotnet"]
    assert dn["darwin-arm64"]["download"].endswith("/8.0.34/dotnet-runtime-8.0.34-osx-arm64.tar.gz")
    assert dn["darwin-arm64"]["download_sha256"] == "000fdfe324acbc9175577fbf2b8f57f6e38334546dacdd3ceaf41e94caf1de9c"
    assert dn["linux-x64"]["download"].endswith("/8.0.34/dotnet-runtime-8.0.34-linux-x64.tar.gz")
    assert dn["linux-x64"]["download_sha256"] == "eeeccf584ed7f114294eb8feec068f995573c9c2fe058294b5f46df46bbbd10c"


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _tarball() -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        info = tarfile.TarInfo("dotnet")
        data = b"#!/bin/sh\n"
        info.size, info.mode = len(data), 0o755
        t.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def _pins_with_dotnet(digest):
    pins = load_pins()
    pins["famistudio"]["dotnet"] = {tools.platform_key(): {"download": "https://example.invalid/dotnet-test.tar.gz",
                                                           "download_sha256": digest}}
    return pins


def test_setup_downloads_verifies_and_unpacks_the_dotnet_runtime(tmp_path, monkeypatch):
    payload = _tarball()
    monkeypatch.setattr("urllib.request.urlopen", lambda url, timeout=0: _Resp(payload))
    target = tools.setup_dotnet(_pins_with_dotnet(_sha(payload)), root=tmp_path)
    assert target == tmp_path / "tools" / "dotnet" / tools.platform_key()
    assert (target / "dotnet").is_file() and (target / "dotnet").stat().st_mode & 0o100


def test_setup_rejects_a_dotnet_download_with_the_wrong_checksum(tmp_path, monkeypatch):
    payload = _tarball()
    monkeypatch.setattr("urllib.request.urlopen", lambda url, timeout=0: _Resp(payload))
    with pytest.raises(RuntimeError, match="checksum mismatch for dotnet-test.tar.gz"):
        tools.setup_dotnet(_pins_with_dotnet("0" * 64), root=tmp_path)
    assert not (tmp_path / "tools" / "dotnet").exists()


def test_the_build_does_not_need_the_dotnet_runtime_to_report_versions(monkeypatch):
    pins = load_pins()
    pins["famistudio"]["dotnet"] = {}
    assert all(s.ok for s in tools.check_tools(pins))


# ---- expansion audio chips are refused before the feature check (R49.18) ----
MERCURY = REPO_ROOT / "test_harness" / "fixtures" / "audio" / "third_party" / "sketchylogic-nes-shooter" / "Mercury.ftm"


def _ftm_to_text(ftm, out):
    """The first step of the pipeline for a FamiTracker module: the FamiStudio text export (the converter reads that)."""
    out.parent.mkdir(parents=True, exist_ok=True)
    audio._run_cli([str(ftm), "famistudio-txt-export", str(out)], out.parent)
    assert out.is_file()
    return out


def test_a_song_for_an_expansion_chip_is_refused_with_the_chip_named(tmp_path):
    export = _ftm_to_text(MERCURY, tmp_path / "mercury.txt")
    with pytest.raises(BuildError) as e:
        audio.convert_export(export, tmp_path / "out", music_songs=[0])
    assert e.value.stage == "audio"
    assert str(e.value) == ("audio: mercury.txt: track 'New song' uses the VRC6 expansion chip, which an MMC3 board cannot play; "
                            "only the 2A03 channels are supported (R49.18)")


def test_the_expansion_refusal_comes_before_the_feature_check_and_also_without_one(tmp_path):
    export = _ftm_to_text(MERCURY, tmp_path / "mercury.txt")
    for enabled in (None, audio.engine_enabled_features()):
        with pytest.raises(BuildError, match="expansion chip") as e:
            audio.convert_export(export, tmp_path / "out", music_songs=[0], enabled=enabled)
        assert "needs FAMISTUDIO" not in e.value.reason


def test_every_chip_is_named_when_there_is_more_than_one():
    reason = audio.expansion_error("two.txt", ["Song"], ["VRC6", "N163"]).reason
    assert reason == ("two.txt: track 'Song' uses the VRC6 and N163 expansion chips, which an MMC3 board cannot play; "
                      "only the 2A03 channels are supported (R49.18)")


def test_the_chips_of_a_header_come_from_the_exp_defines():
    header = "; Required flags for X:\n; FAMISTUDIO_EXP_VRC6 = 1\n; FAMISTUDIO_USE_VIBRATO = 1\n; FAMISTUDIO_EXP_N163 = 1\n"
    assert audio.expansion_chips_in_header(header) == ["VRC6", "N163"]


def test_a_2a03_only_export_is_not_affected(tmp_path):
    assert "Expansions" not in SAMPLE.read_text().splitlines()[0]
    assert _convert(SAMPLE, tmp_path).required_flags == []
    path = _variant(tmp_path, 'Project TempoMode="FamiStudio"', 'Project TempoMode="FamiStudio" Expansions="None"', "none.txt")
    assert audio.expansion_chips_in_text(path.read_text()) == []
    assert _convert(path, tmp_path / "out2").required_flags == []
