"""Task 9.7: the Sound_Engine across the transitions of the tour (R14.6; requirement 12 criterion 6). The recording of the tour (test_harness/recordings/tour.txt) is replayed
on the tour ROM and test_harness/lua/tour_audio.lua logs, for every frame, the Sound_Engine's update counter, the APU register writes of its last update, the Transition
mode and the music requests. Expected values come from the requirement, not from an earlier run:
  - every Transition_Scroll frame and every Fade_Transition frame (the load frames included) runs exactly one Sound_Engine update, so the music does not stall;
  - on every frame of a Transition_Scroll the update writes APU registers (the song goes on playing);
  - a Transition_Scroll and a Fade_Transition inside one Area make no play and no stop request (the track is not restarted); an Area change makes the stop, the jingle and
    the Area music of Requirement 13 criteria 6 and 7 and nothing else."""
import pytest
from harness import load_symbols, parse_recording, run_rom
from nesbuild.build import build_project
from test_tour_session import RECORDING, TOUR, HARNESS_DIR, read_marks

emulator = pytest.mark.emulator
LUA = (HARNESS_DIR / "lua" / "tour_audio.lua").read_text()
APU_LOG = (HARNESS_DIR / "lua" / "apu_log.lua").read_text()
SCROLL, FADEMODE = 1, 2
FP_INTRO = 2


@pytest.fixture(scope="module")
def rows(tmp_path_factory):
    root = tmp_path_factory.mktemp("tour_audio")
    assert build_project(TOUR, root / "build", tour=True) == 0
    out = root / "build" / "tour-tour"
    sym = load_symbols(out / "tour-tour.lbl")
    frames, _ = read_marks()
    n = len(frames) + 3
    result = run_rom(out / "tour-tour.nes", sym, f"RUN_FRAMES = {n}\n" + APU_LOG + LUA, recording=frames + [0, 0, 0], timeout_s=270, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-800:])
    keys = ("ticks", "writes", "tf", "flags", "phase", "plays", "stops")
    return [dict(zip(keys, map(int, item.split(",")))) for item in result.info["audio"].split(";")]


def runs(rows):
    """(first frame, last frame, mode, flags) of every transition: the frames whose tf mode is not 0 and equal."""
    out, start = [], None
    for f, r in enumerate(rows):
        if r["tf"] and start is None:
            start = f
        elif not r["tf"] and start is not None:
            out.append((start, f - 1, rows[start]["tf"]))
            start = None
    return out


@emulator
def test_every_frame_of_every_transition_runs_one_sound_update_and_a_scroll_writes_the_apu(rows):
    trs = runs(rows)
    assert sum(1 for t in trs if t[2] == SCROLL) == 6 and sum(1 for t in trs if t[2] == FADEMODE) == 7, trs
    for first, last, mode in trs:
        for f in range(first, last + 1):
            assert rows[f]["ticks"] - rows[f - 1]["ticks"] == 1, (f, mode, rows[f - 1]["ticks"], rows[f]["ticks"])
            if mode == SCROLL:
                assert rows[f]["writes"] > 0, (f, "no APU write in a scroll frame")


@emulator
def test_a_scroll_makes_no_music_request_and_only_an_area_change_stops_and_starts_the_music(rows):
    """Per transition: a Transition_Scroll, a Door and a fallback fade make no request; a respawn stops and starts the Area music (R51.16); an Area change stops it, plays the
    jingle and then the Area music (R13.6, R46.1)."""
    kinds = {"scroll": 0, "fade": 0, "respawn": 0, "area_change": 0}
    for first, last, mode in runs(rows):
        d = (rows[last]["plays"] - rows[first - 1]["plays"], rows[last]["stops"] - rows[first - 1]["stops"])
        if mode == SCROLL:
            kind, want = "scroll", (0, 0)
        elif rows[first]["flags"] & 1:
            kind, want = "respawn", (1, 1)
        elif any(rows[f]["phase"] == FP_INTRO for f in range(first, last + 1)):
            kind, want = "area_change", (2, 1)
        else:
            kind, want = "fade", (0, 0)
        assert d == want, (kind, first, last, d)
        kinds[kind] += 1
    assert kinds["scroll"] >= 6 and kinds["fade"] >= 3 and kinds["respawn"] == 2 and kinds["area_change"] == 2, kinds
