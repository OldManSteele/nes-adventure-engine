"""Task 14.2 part B1: the song limit measurement of the music tracks of games/dust_and_iron (a copy of test_template_song_limits.py for that project) (harness/song_limit.py) is the file `games/dust_and_iron/audio/song_limits.json`
that the build reads (so the build prints no `not measured` warning). The tracks are played in the spike ROM with two sound effects busy (the same method as
test_audio_real_song.py: effects restarted every 24 ticks), and the worst famistudio_update tick of one loop is compared with the committed file, so the file cannot go stale.
To rewrite the file after a change of a track: `PYTHONPATH=test_harness:test_harness/tests:build_tool .venv/bin/python -c "import test_dust_and_iron_song_limits as t; t.write_file()"`."""
import json
import math
import shutil
from pathlib import Path
import pytest
pytestmark = pytest.mark.emulator
from harness import load_symbols
from harness.song_limit import SONG_UPDATE_LIMIT, measurement_entry, song_timing, write_measurements
from nesbuild import audio, spike as spike_mod
from nesbuild.spike import build_spike
from nesbuild.tools import REPO_ROOT
from test_audio import run_ticks, update_cycles
TEMPLATE = REPO_ROOT / "games" / "dust_and_iron"       # the name is kept from the template test
SPIKE_SAMPLE = REPO_ROOT / "test_harness" / "fixtures" / "audio" / "spike_sample.txt"      # song 1 of the spike ROM: the sound effects
EFFECT_STREAMS, EFFECT_PERIOD = 2, 24
RUN = r"""
at_frame(10, function() wr8("t_frame_mode", 1) end)
on_exec("audio_update_end", function()
  local k = rd16("audio_ticks")
  if k >= 40 then
    local m = k % @PERIOD@
    if m == 0 then wr8("audio_sfx_stream", 0); wr8("audio_sfx_req", 1)
    elseif m == 1 then wr8("audio_sfx_stream", 15); wr8("audio_sfx_req", 1) end
  end
end)
at_frame(@END@, function()
  expect_true("the music ran", rd16("audio_ticks") >= @END@ - 20, "ticks " .. rd16("audio_ticks"))
  expect_eq("the engine ran once per NMI, with no skipped or doubled tick", tick_errors, 0)
  expect_eq("no BRK or IRQ reached the handler (the music data is valid)", rd8("irq_count"), 0)
  dump(0, rd16("audio_ticks") - 2)
  finish()
end)
"""


def measure_track(song: str, work: Path) -> dict:
    """The measurement entry of one track file of the template (`song` as audio.yaml names it, for example audio/theme.txt). The Sound_Engine is built in a copy of the
    engine with the features that the track needs (as the game build does). The effects restart every 24 ticks and the
    window is two loops or more (a whole number of effect periods) after the first 192; the worst tick is named by its place in its own loop."""
    text = (TEMPLATE / song).read_text()
    timing = song_timing(text)
    loop = round(timing["length"] * timing["pattern_length"] * timing["frames_per_row"])
    lcm = loop * EFFECT_PERIOD // math.gcd(loop, EFFECT_PERIOD)                      # a whole number of loops and of effect periods
    length = lcm * max(1, -(-2 // (lcm // loop)))                                     # at least two loops
    window = range(192 + 1, 192 + 1 + length)
    flags = audio.convert_export(TEMPLATE / song, work / "probe", music_songs=[0], enabled=None).required_flags
    engine = work / "engine"
    shutil.copytree(REPO_ROOT / "engine", engine)
    audio_s = engine / "src" / "audio.s"
    anchor = "FAMISTUDIO_CFG_SFX_STREAMS  = 2\n"
    assert audio_s.read_text().count(anchor) == 1, "audio.s changed: update the anchor of this test"
    audio_s.write_text(audio_s.read_text().replace(anchor, anchor + "".join(f"{f} = 1\n" for f in flags)))
    mp = pytest.MonkeyPatch()
    mp.setattr(spike_mod, "ENGINE", engine)
    try:
        built = build_spike(work / "out", audio_export=TEMPLATE / song, audio_sfx_export=SPIKE_SAMPLE)
    finally:
        mp.undo()
    script = RUN.replace("@PERIOD@", str(EFFECT_PERIOD)).replace("@END@", str(192 + length + 8))
    result = run_ticks((built.rom, load_symbols(built.label_file)), script, timeout=600)
    assert result.ok, (result.failed, result.output[-1500:])
    cycles = update_cycles(result)
    worst = max(window, key=lambda k: (cycles[k], -k))
    first = worst - (worst - 192) % loop                                   # the start of the loop that holds the worst tick
    return measurement_entry(song, text, cycles, range(worst, worst + 1), first, EFFECT_STREAMS)


def template_tracks() -> list[str]:
    import yaml
    return [t["file"] for t in yaml.safe_load((TEMPLATE / "config" / "audio.yaml").read_text())["tracks"]]


def measure_all(out_dir: Path) -> list[dict]:
    return [measure_track(song, out_dir / Path(song).stem) for song in template_tracks()]


def write_file() -> None:
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        write_measurements(TEMPLATE / "audio" / "song_limits.json", measure_all(Path(d)))


def test_the_committed_song_limits_file_holds_the_measurement_of_the_tracks(tmp_path):
    entries = measure_all(tmp_path)
    committed = json.loads((TEMPLATE / "audio" / "song_limits.json").read_text())
    assert committed["format"] == 1
    assert committed["tracks"] == sorted(entries, key=lambda e: e["song"]), "games/dust_and_iron/audio/song_limits.json is stale: rewrite it (see the docstring)"
    assert all(e["cycles"] <= SONG_UPDATE_LIMIT and e["effect_streams"] == EFFECT_STREAMS for e in entries)
