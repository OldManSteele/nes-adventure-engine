"""Task 3.2 (decision DR3): the ROM plays the music and the sound effect that the FamiStudio command line converted from the
sample text export (test_harness/fixtures/audio/spike_sample.txt), in headless Mesen.

What is checked, on the real APU writes of the emulator:
  * the converted song plays for 10 seconds with no BRK, no skipped or doubled tick, and loops after 240 frames;
  * its notes are the notes of the export (pulse 1 plays C4 D4 E4 G4 B4 and nothing else), all four melodic channels play;
  * the converted sound effect takes over pulse 2 only, and the music resumes without restarting;
  * the cost of famistudio_update with the converted song, in the worst-case Rooms of tasks 2.4 and 2.5, with and without two
    effects, and that the split still lands on every frame while the update runs with IRQs enabled (decision DR9).
The method of every check is the one of task 3.1 (test_audio.py); this file re-uses its scripts.
"""
import pytest

pytestmark = pytest.mark.emulator
from harness import load_symbols
from nesbuild.spike import build_spike
from nesbuild.tools import REPO_ROOT
from test_audio import (FIRST, LAST, LOOP_FRAMES, NMI_FRAME_LEFT_MIN, SFX_AT, VBLANK_CYCLES, channel, parse_snaps, run_sfx,
                        run_timing, same_sound, ten_seconds, update_cycles)

SAMPLE = REPO_ROOT / "test_harness" / "fixtures" / "audio" / "spike_sample.txt"
DR9_UPDATE_LIMIT = 4000      # cycles: famistudio_update must stay far below the frame (DR9 measured 3,437 at worst, 3,629 with two effects)
# NTSC pulse period for the notes of the export (C4 D4 E4 G4 B4): 1789773 / (16 * f) - 1. FamiStudio names its notes one octave
# higher than scientific pitch: its own WAV export of this song renders C4 at 522 Hz (period 213), and the ROM plays the same period.
NOTE_PERIODS = {"C4": 213, "D4": 190, "E4": 169, "G4": 142, "B4": 113}
BLIP_PERIODS = (53, 71, 85, 106)       # C6 G5 E5 C5 of the sound effect, in the same naming


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = build_spike(tmp_path_factory.mktemp("audio_conv"), audio_export=SAMPLE)
    return out.rom, load_symbols(out.label_file)


def period(block):
    return ((int(block[6:8], 16) & 7) << 8) | int(block[4:6], 16)


def volume(block):
    return int(block[0:2], 16) & 0x0F


def test_the_converted_song_plays_for_ten_seconds_and_loops(built):
    snaps, result = ten_seconds(built)
    assert int(result.info["update_count"]) >= 640
    for n, name in enumerate(("pulse 1", "pulse 2", "triangle", "noise")):
        values = {channel(snaps[k][0], n) for k in range(FIRST, LAST + 1)}
        assert len(values) >= 2, f"{name} never changed ({values})"
    for k in range(FIRST, FIRST + LOOP_FRAMES):
        assert snaps[k][0] == snaps[k + LOOP_FRAMES][0], f"the loop is not {LOOP_FRAMES} frames long at tick {k}"


def test_the_notes_that_play_are_the_notes_of_the_export(built):
    snaps, _ = ten_seconds(built)
    heard = {period(channel(snaps[k][0], 0)) for k in range(FIRST, LAST + 1) if volume(channel(snaps[k][0], 0)) > 0}
    for name, expected in NOTE_PERIODS.items():
        assert any(abs(p - expected) <= 2 for p in heard), f"{name} (period {expected}) never played; heard {sorted(heard)}"
    for p in heard:
        assert any(abs(p - e) <= 2 for e in NOTE_PERIODS.values()), f"pulse 1 played period {p}, which is not in the export"
    # the lead plays 8 notes of 30 frames (C E G B G E D C): its note changes 7 times per loop, 14 in two loops, one of them can fall outside the window
    seq = [min(NOTE_PERIODS.values(), key=lambda e: abs(e - period(channel(snaps[k][0], 0))))
           for k in range(FIRST, FIRST + 2 * LOOP_FRAMES) if volume(channel(snaps[k][0], 0)) > 0]
    changes = sum(1 for a, b in zip(seq, seq[1:]) if a != b)
    assert changes >= 13, changes
    # pulse 2 plays 4 pad notes (C3 E3 D3 C3) at volume 12 with duty 2: the duty bits of its first register are 10
    pad = [channel(snaps[k][0], 1) for k in range(FIRST, LAST + 1) if volume(channel(snaps[k][0], 1)) > 0]
    assert pad and all((int(b[0:2], 16) >> 6) == 2 for b in pad)


def test_the_converted_song_replays_identically(built):
    first, _ = ten_seconds(built)
    second, _ = ten_seconds(built)
    assert first == second


def test_the_converted_sound_effect_mutes_only_pulse_2_and_the_music_resumes(built):
    base, sfx = run_sfx(built, "base"), run_sfx(built, "sfx")
    ticks = sorted(base)
    assert ticks == sorted(sfx) and len(ticks) > 400
    assert all(base[k] == sfx[k] for k in ticks if k < SFX_AT)
    taken = [k for k in ticks if channel(sfx[k][0], 1) != channel(base[k][0], 1)]
    assert taken and taken[0] == SFX_AT, taken[:5]
    assert 15 <= len(taken) <= 80, len(taken)
    assert channel(sfx[SFX_AT][0], 1)[:2] == "BF"                    # the effect's first volume write: duty 2, volume 15
    for k in ticks:
        for n in (0, 2, 3):
            assert same_sound(channel(sfx[k][0], n), channel(base[k][0], n), n), (k, n)
    end = taken[-1]
    assert end < ticks[-1] - 100
    assert all(sfx[k][0] == base[k][0] for k in ticks if k > end), "pulse 2 did not return to the music"
    # the four blip notes are the notes of the export (C6 G5 E5 C5)
    periods = sorted({period(channel(sfx[k][0], 1)) for k in taken})
    for expected in BLIP_PERIODS:
        assert any(abs(p - expected) <= 2 for p in periods), (expected, periods)


# ---- cost: famistudio_update with the converted song, and the split on every frame with the update running IRQs enabled (DR9) ----
@pytest.fixture(scope="module", params=[("horizontal", False), ("vertical", False), ("horizontal", True), ("vertical", True)],
                ids=["horizontal", "vertical", "horizontal-two-effects", "vertical-two-effects"])
def timing(request, built):
    room, effects = request.param
    result = run_timing(built, room, effects)
    result.info["case"] = room + ("-two-effects" if effects else "")
    return room, effects, result


def test_the_converted_song_costs_what_it_costs_and_the_split_still_lands_on_every_frame(timing):
    """DR9 (task 3.2): the sound update runs after the PPU work with IRQs enabled, so its cost is limited by the frame, not by the
    split. The converted song's update (3437 cycles at the loop tick) is reported; the PPU work still ends inside vblank, and the
    split IRQ lands on scanline 30 with its write window legal on every frame (the scroll check of task 2.6)."""
    room, effects, result = timing
    assert result.ok, (result.failed, result.output[-1500:])
    info = result.info
    assert int(info["frames_checked"]) >= 360 and int(info["scroll_frames_checked"]) >= 360
    assert int(info["ppu_work_cycles_max"]) < VBLANK_CYCLES
    assert int(info["frame_left_min"]) >= NMI_FRAME_LEFT_MIN
    assert int(info["update_cycles_max"]) <= DR9_UPDATE_LIMIT, f"famistudio_update takes {info['update_cycles_max']} cycles"
    assert 248 <= int(info["window_first_dot_min"]) and int(info["window_first_dot_max"]) <= 284
    assert (int(info["split_latch"]), int(info["split_delay"])) == (31, 5)
    if room == "vertical":
        assert 257 - 9 <= int(info["second_dot_min"]) and int(info["second_dot_max"]) + 12 < 321
    print(f"converted song, {info['case']}:",
          {k: info[k] for k in ("nmi_cycles_max", "nmi_cycles_without_irq_max", "irq_cycles_in_nmi_max", "ppu_work_cycles_max",
                                "sound_call_cycles_max", "update_cycles_max", "update_cycles_min", "frame_left_min",
                                "margin_min", "irqs_in_sound", "irqs_in_update", "frames_with_irq_in_sound", "stack_bytes_max",
                                "window_first_dot_min", "window_first_dot_max", "second_dot_min", "second_dot_max")})


def test_the_update_cycles_of_the_converted_song_per_tick(built):
    runs = []
    run_sfx(built, "base", runs)
    run_sfx(built, "sfx", runs)
    base, sfx = update_cycles(runs[0]), update_cycles(runs[1])
    print("converted song update cycles: music alone min", min(base.values()), "max", max(base.values()),
          "mean", sum(base.values()) // len(base), "| with one effect max", max(sfx.values()))
    assert max(base.values()) <= DR9_UPDATE_LIMIT and max(sfx.values()) <= DR9_UPDATE_LIMIT
