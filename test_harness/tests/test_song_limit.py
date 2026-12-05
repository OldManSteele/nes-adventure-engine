"""Task 5 decision: the per-song limit on the worst famistudio_update tick (host tests of harness/song_limit.py, no emulator)."""
from harness.song_limit import SONG_UPDATE_LIMIT, check_song, locate, song_timing

SONG = ('Project Version="4.5.4" TempoMode="FamiTracker"\n'
        '\tSong Name="Theme" Color="2196f3" Length="7" LoopPoint="0" PatternLength="64" BeatLength="4" '
        'FamiTrackerTempo="139" FamiTrackerSpeed="5"\n')


def test_the_limit_is_the_dr9_plan():
    assert SONG_UPDATE_LIMIT == 3700


def test_timing_and_the_row_of_a_frame():
    t = song_timing(SONG)
    assert (t["track"], t["length"], t["pattern_length"]) == ("Theme", 7, 64)
    assert abs(t["frames_per_row"] - 5.3957) < 1e-3
    assert locate(t, 0) == (0, 0)
    assert locate(t, 346) == (1, 0)           # a pattern is 345.3 frames; the engine's rows make the start a frame late
    assert locate(t, 1037) == (3, 0)
    assert locate(t, 100) == (0, 19)          # 100 / 5.3957 = 18.5 rounds to row 19
    assert locate(t, round(7 * 64 * 5 * 150 / 139) - 1) == (0, 0)          # the last frame of a pass rounds to the loop start


def test_a_song_within_the_limit_passes_and_one_over_it_is_refused_with_the_exact_message():
    cycles = {k: 1000 for k in range(1, 2001)}
    assert check_song("a.txt", SONG, cycles, range(1, 2001), 0, 2, lambda k: []) is None
    cycles[1037] = 3700
    assert check_song("a.txt", SONG, cycles, range(1, 2001), 0, 2, lambda k: []) is None          # at the limit: allowed
    cycles[1037] = 3701
    message = check_song("a.txt", SONG, cycles, range(1, 2001), 0, 2, lambda k: ["pulse1", "noise"] if k == 1037 else [])
    assert message == ("a.txt: track 'Theme' is refused: its worst famistudio_update tick costs 3701 cycles with 2 effect streams "
                       "active, over the limit of 3700 cycles. The worst tick is at pattern 3, row 0 (both counted from 0; frame 1037 of the loop; channels "
                       "reading their stream: pulse1, noise). Thin that pattern: fewer channels starting at once, fewer instrument changes.")


def test_the_first_worst_tick_is_named_when_several_tie():
    cycles = {k: 3800 if k in (700, 1400) else 100 for k in range(1, 2001)}
    assert "frame 700 of the loop" in check_song("a.txt", SONG, cycles, range(1, 2001), 0, 2, lambda k: [])


def test_the_measurement_entry_names_the_worst_tick_and_the_file_is_stable(tmp_path):
    import json
    from harness.song_limit import measurement_entry, write_measurements
    cycles = {k: 1000 for k in range(1, 2001)}
    cycles[1037] = 3650
    entry = measurement_entry("audio/a.txt", SONG, cycles, range(1, 2001), 0, 2)
    assert entry == {"song": "audio/a.txt", "track": "Theme", "effect_streams": 2, "cycles": 3650, "pattern": 3, "row": 0}
    other = dict(entry, song="audio/0.txt")
    write_measurements(tmp_path / "m.json", [entry, other])
    data = json.loads((tmp_path / "m.json").read_text())
    assert data["format"] == 1 and [e["song"] for e in data["tracks"]] == ["audio/0.txt", "audio/a.txt"]
