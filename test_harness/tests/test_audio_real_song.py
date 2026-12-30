"""Task 5, real-song measurement: two songs of a third-party pack, reduced to the 2A03 channels, through the whole sound path.

The songs are Mercury and Mars of the SketchyLogic pack (CC0). Both use the VRC6 chip, which an MMC3 board cannot play (R49.18), so
the fixtures are derived copies with the VRC6 channels and instruments removed by `nesbuild.strip_expansion`, each with and without
its DPCM channel: third_party/sketchylogic-nes-shooter/{mercury,mars}-2a03[-nodpcm].txt. This file checks:
  * the derived files are exactly what the strip script makes from the originals (no drift), and the originals are unchanged;
  * the converter refuses every derived track with the engine's own configuration (the features it needs, R46.12), and refuses the
    two tracks with DPCM samples with the DPCM limitation (decision of task 5: DPCM stays off, design.md section 11 item 15);
  * for the two tracks without DPCM, the figures of a build of a COPY of the engine with the features the track needs (Sound_Engine
    RAM, zero page, ROM, music data), within the limits of ram-budget.md;
  * a full loop of the song plays: the APU is written on every tick and the loop length is measured in frames; the per-song limit
    (harness/song_limit.py: worst famistudio_update tick, two effect streams busy, at most 3,700 cycles, DR9) accepts Mars and refuses
    Mercury with the exact message that names the song, the track and the pattern and row of the worst tick;
  * the worst whole NMI in the horizontal and vertical Rooms at the song's worst tick (the song is run ahead before the NMI starts,
    so that the Room scripts see the worst tick), and that the split lands correctly with the IRQ inside the update (decision DR9).
The engine under engine/ is never changed: every build is of a copy in a temporary directory. The method and the scripts are those of
test_audio.py (task 3.1) and test_audio_converted_song.py (task 3.2). Needs .NET and FamiStudio (`python -m nesbuild setup-tools`).
Set NES_REAL_SONG_REPORT=<file> to write the measured figures of the run as JSON.
"""
import hashlib
import json
import os
import re
import shutil
from pathlib import Path

import pytest

pytestmark = pytest.mark.emulator

from harness import load_symbols, run_rom
from harness.song_limit import SONG_UPDATE_LIMIT, check_song
from nesbuild import audio, spike as spike_mod, strip_expansion
from nesbuild.memmap import check_limits, fixed_banks, load_limits, measure, module_segments, parse_segments
from nesbuild.spike import BuildError, build_spike
from nesbuild.tools import REPO_ROOT
from test_audio import (APU_LOG, LAG_STRICT, NMI_FRAME_LEFT_MIN, NMI_TIMING, PAD_FRAME_LEFT_MIN, PAD_TIMING,
                        SCROLL_CHECK, TICKS, VBLANK_CYCLES, horizontal, pad_asm, parse_snaps, update_cycles, vertical)

PACK = REPO_ROOT / "test_harness" / "fixtures" / "audio" / "third_party" / "sketchylogic-nes-shooter"
SPIKE_SAMPLE = REPO_ROOT / "test_harness" / "fixtures" / "audio" / "spike_sample.txt"      # the sound effect (song 1, "Blip")
BUDGET_FILE = REPO_ROOT / ".kiro" / "specs" / "nes-adventure-engine" / "ram-budget.md"
DR9_PLAN = SONG_UPDATE_LIMIT  # cycles: design 3.4 plans 3,700 for famistudio_update (DR9); it is also the per-song limit
ORIGINAL_SHA256 = {          # the pack's files as they were downloaded: the derived files must come from these
    "Mercury.ftm": "43b6a44155fdc05aa31b31f2be64f2746ae7967c877cf66e823f07c5603d1230",
    "Mars.ftm": "badf29b536f56dc32b22a9fab7d4dc1fc8faf8eb842aa9d077004c535e8e66e0",
}
EFFECT_PERIOD = 24           # two effects (one per stream) restarted every 24 ticks: both streams busy almost all the time

# name -> (original, with DPCM)
VARIANTS = {
    "mercury-2a03": ("Mercury", True),
    "mercury-2a03-nodpcm": ("Mercury", False),
    "mars-2a03": ("Mars", True),
    "mars-2a03-nodpcm": ("Mars", False),
}
# 4415 (was 4403): measured after task 30 (taller HUD_Band), the Engine rebuild makes the worst tick 12 cycles longer.
EXPECTED_SONG_REFUSAL = {     # the per-song limit on the worst update tick (design 3.4, DR9): Mars passes, Mercury is refused
    "mars-2a03-nodpcm": None,
    "mercury-2a03-nodpcm": ("mercury-2a03-nodpcm.txt: track 'New song' is refused: its worst famistudio_update tick costs 4415 cycles with 2 effect streams "
                            "active, over the limit of 3700 cycles. The worst tick is at pattern 5, row 0 (both counted from 0; frame 1729 of the "
                            "loop; channels reading their stream: pulse1, pulse2, triangle, noise). Thin that pattern: fewer channels starting at "
                            "once, fewer instrument changes."),
}
BUILT = ("mercury-2a03-nodpcm", "mars-2a03-nodpcm")          # the variants that are built: DPCM is refused (see DPCM_VARIANTS)
DPCM_VARIANTS = ("mercury-2a03", "mars-2a03")
EFFECT_STREAMS = 2           # the engine's configuration (FAMISTUDIO_CFG_SFX_STREAMS)
REPORT = {}

def record(name, key, value):
    REPORT.setdefault(name, {})[key] = value
    target = os.environ.get("NES_REAL_SONG_REPORT")
    if target:
        Path(target).write_text(json.dumps(REPORT, indent=1, sort_keys=True))


# ---- the derivation ----
def export_original(name, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{name}.txt"
    audio._run_cli([str(PACK / f"{name}.ftm"), "famistudio-txt-export", str(target)], out_dir)
    assert target.is_file(), f"FamiStudio wrote no text export of {name}.ftm"
    return target


@pytest.fixture(scope="module")
def exports(tmp_path_factory):
    out = tmp_path_factory.mktemp("exports")
    return {name: export_original(name, out) for name in ("Mercury", "Mars")}


def test_the_originals_are_unchanged():
    for file, sha in ORIGINAL_SHA256.items():
        assert hashlib.sha256((PACK / file).read_bytes()).hexdigest() == sha, f"{file} was modified"


@pytest.mark.parametrize("variant", sorted(VARIANTS))
def test_the_derived_file_is_what_the_strip_script_makes_from_the_original(exports, variant):
    original, with_dpcm = VARIANTS[variant]
    text = exports[original].read_text()
    assert strip_expansion.project_chips(text) == ["VRC6"]
    derived = strip_expansion.strip_expansion(text, dpcm=with_dpcm)
    assert (PACK / f"{variant}.txt").read_text() == derived, f"{variant}.txt drifted from `strip_expansion` of {original}.ftm"
    # nothing of the chip is left, and the 2A03 channels are the original's, line for line
    assert "VRC6" not in derived and "Expansion" not in derived
    channels = lambda t: re.findall(r'Channel Type="(\w+)"', t)
    assert channels(derived) == [c for c in channels(text) if not c.startswith("VRC6") and (with_dpcm or c != "DPCM")]
    for chan in ("Square1", "Square2", "Triangle", "Noise"):
        assert _channel_block(derived, chan) == _channel_block(text, chan)
    assert ("DPCMSample" in derived) == with_dpcm


def _channel_block(text, chan):
    lines = text.split("\n")
    start = next(i for i, ln in enumerate(lines) if ln.strip() == f'Channel Type="{chan}"')
    end = start + 1
    while end < len(lines) and lines[end].startswith("\t\t\t"):
        end += 1
    return lines[start:end]


# ---- the build of a copy of the engine, with exactly the features the track needs ----
def feature_lines(flags):
    return "\n".join(f"{f} = 1" for f in flags) + "\n"


SKIP_ASM = """    ; test only: run the song ahead of the NMI so that a Room script sees a chosen part of it
    lda #0
    sta $2000               ; NMI off (crt0 enabled it with $88)
    lda #<{n}
    sta _audio_ticks
    lda #>{n}
    sta _audio_ticks+1
@skip:
    jsr famistudio_update
    lda _audio_ticks
    bne @skip_lo
    dec _audio_ticks+1
@skip_lo:
    dec _audio_ticks
    lda _audio_ticks
    ora _audio_ticks+1
    bne @skip
    lda #$88
    sta $2000
"""


class Built:
    pass


def build_engine_copy(root, monkeypatch, track, flags, skip=0, pad=0):
    """Build the track in a copy of the engine (root/engine). Returns a Built with the ROM, symbols and map text."""
    engine = root / "engine"
    shutil.copytree(REPO_ROOT / "engine", engine)
    audio_s = engine / "src" / "audio.s"
    text = audio_s.read_text()
    anchors = ["FAMISTUDIO_CFG_SFX_STREAMS  = 2\n"]
    assert all(text.count(a) == 1 for a in anchors), "audio.s changed: update the anchors of this test"
    monkeypatch.setattr(spike_mod, "ENGINE", engine)

    t = text.replace(anchors[0], anchors[0] + feature_lines(flags))
    if skip:
        old = "    jsr famistudio_music_play\n    pla\n"
        assert t.count(old) == 1
        t = t.replace(old, "    jsr famistudio_music_play\n" + SKIP_ASM.format(n=skip) + "    pla\n")
    if pad:
        assert t.count("@bank_ok:\n") == 1
        t = t.replace("@bank_ok:\n", pad_asm(pad))
    audio_s.write_text(t)
    out = root / "out"
    b = Built()
    try:
        result = build_spike(out, audio_export=PACK / f"{track}.txt", audio_sfx_export=SPIKE_SAMPLE)
    except BuildError as e:
        over = re.search(r"Segment '(\w+)' .*overflows memory area '(\w+)' by (\d+) bytes", str(e))
        b.error = (str(e), int(over.group(3)) if over else None)
        return b
    b.error = None
    b.rom, b.symbols = result.rom, load_symbols(result.label_file)
    b.map_text = result.map_file.read_text()
    b.segments = parse_segments(b.map_text)
    b.audio_dir = root / "out" / "audio"
    b.engine = engine
    return b


def required(track, probe_dir):
    conv = audio.convert_export(PACK / f"{track}.txt", probe_dir / track, music_songs=[0], enabled=None)
    return conv.required_flags, conv.dpcm.stat().st_size if conv.dpcm else 0


@pytest.fixture(scope="module", params=sorted(BUILT))
def variant(request, tmp_path_factory):
    name = request.param
    mp = pytest.MonkeyPatch()
    try:
        flags, dpcm_bytes = required(name, tmp_path_factory.mktemp('probe'))
        assert dpcm_bytes == 0, f"{name} has DPCM data: DPCM is not supported"
        b = build_engine_copy(tmp_path_factory.mktemp(name.replace("-", "_")), mp, name, flags)
    finally:
        mp.undo()
    b.name, b.flags, b.dpcm_bytes, b.root = name, flags, dpcm_bytes, tmp_path_factory.getbasetemp()
    b.factory = tmp_path_factory
    return b


GENERIC_TAIL = ("\nengine/src/audio.s leaves these off. A song that uses a feature that is off would hit BRK at run time (R46.12). "
                "Enable the define (it costs ROM and RAM, see ram-budget.md) or remove the feature from the song")
DPCM_LIMITATION = ("\nDPCM is not supported (known limitation, design.md section 11 item 15): the DMC's sample fetches stall the CPU and delay "
                   "the Scroll_Split writes past the legal window (measured up to 5 dots late on 1 to 16 of about 370 frames, cause "
                   "inferred). Play drums on the noise channel. Remove the DPCM channel and samples from the song.")
FEATURES = "FAMISTUDIO_USE_FAMITRACKER_TEMPO, FAMISTUDIO_USE_SLIDE_NOTES, FAMISTUDIO_USE_VIBRATO, FAMISTUDIO_USE_VOLUME_TRACK"
EXACT_REFUSALS = {          # the Config_Error of each derived track with the engine's own configuration (R46.12 and the DPCM decision)
    "mercury-2a03": f"audio: mercury-2a03.txt: track 'New song' needs {FEATURES}, FAMISTUDIO_CFG_DPCM_SUPPORT (DPCM samples)" + GENERIC_TAIL + DPCM_LIMITATION,
    "mars-2a03": ("audio: mars-2a03.txt: track 'New song' needs FAMISTUDIO_USE_FAMITRACKER_TEMPO, FAMISTUDIO_USE_VOLUME_TRACK, "
                  "FAMISTUDIO_CFG_DPCM_SUPPORT (DPCM samples)") + GENERIC_TAIL + DPCM_LIMITATION,
    "mercury-2a03-nodpcm": f"audio: mercury-2a03-nodpcm.txt: track 'New song' needs {FEATURES}" + GENERIC_TAIL,
    "mars-2a03-nodpcm": ("audio: mars-2a03-nodpcm.txt: track 'New song' needs FAMISTUDIO_USE_FAMITRACKER_TEMPO, "
                         "FAMISTUDIO_USE_VOLUME_TRACK") + GENERIC_TAIL,
}


@pytest.mark.parametrize("name", sorted(VARIANTS))
def test_the_converter_refuses_every_track_with_the_engines_own_configuration_and_the_dpcm_ones_for_the_dpcm_limitation(name, tmp_path):
    """The default audio.s has none of the features, so the Config_Error of R46.12 names them. The two tracks with DPCM samples
    also get the DPCM limitation (task 5 decision: DPCM stays off; Mercury and Mars play with their drums on the noise channel)."""
    with pytest.raises(audio.AudioError) as e:
        audio.convert_export(PACK / f"{name}.txt", tmp_path / "refused", music_songs=[0])
    assert str(e.value) == EXACT_REFUSALS[name]
    assert "expansion" not in str(e.value), "the derived track must not be refused for an expansion chip"
    assert ("DPCM is not supported" in str(e.value)) == (name in DPCM_VARIANTS)


@pytest.mark.parametrize("name", DPCM_VARIANTS)
def test_enabling_dpcm_to_play_a_dpcm_track_is_refused_too(name, tmp_path):
    """A game cannot get round the refusal by turning FAMISTUDIO_CFG_DPCM_SUPPORT on (the converter refuses that configuration)."""
    with pytest.raises(audio.AudioError) as e:
        audio.convert_export(PACK / f"{name}.txt", tmp_path / "refused", music_songs=[0],
                             enabled=audio.engine_enabled_features() | {"FAMISTUDIO_CFG_DPCM_SUPPORT"})
    assert str(e.value) == ("audio: engine/src/audio.s turns on FAMISTUDIO_CFG_DPCM_SUPPORT." + DPCM_LIMITATION.replace(
        "\nDPCM", " DPCM").replace(" Remove the DPCM channel and samples from the song.", " Remove the define."))


def test_the_engine_copy_builds_and_its_figures_are_within_the_limits(variant):
    assert variant.error is None, variant.error
    segs, map_text = variant.segments, variant.map_text
    report = measure(segs)
    limits = load_limits(BUDGET_FILE)
    assert check_limits(report, limits) == [], check_limits(report, limits)
    a = module_segments(map_text, "audio.o")
    sym = variant.symbols
    figures = {
        "features": variant.flags,
        "sound_engine_zeropage": a.get("ZEROPAGE", 0), "sound_engine_ram": a.get("BSS", 0), "sound_engine_rom": a["AUDIO"],
        "sound_engine_glue_rom": sym["audio_code_end"] - sym["_audio_init"],
        "music_bank_used": segs["BANK5"].size, "music_data_bytes": sym["sounds"] - sym["music_data"],
        "fixed_bank_e_used": segs["STARTUP"].size + segs["LOWCODE"].size + segs["AUDIO"].size,
        "fixed_bank_c_used_without_dpcm": fixed_banks(segs)["c_used"],
        "fixed_bank_c_engine_used_without_dpcm": fixed_banks(segs)["c_engine_used"],
        "zeropage_used": report.zeropage_used, "ram_used": report.ram_used, "reserve": report.reserve,
        "engine_zeropage": report.engine_zeropage, "engine_ram": report.engine_ram, "engine_reserve": report.engine_reserve,
    }
    # DR6: the Sound_Engine with the optional music features is assumed to be 196 bytes of RAM (174 + 22)
    assert figures["sound_engine_ram"] <= 196 + 12, figures["sound_engine_ram"]
    assert "DPCM" not in segs
    for key, value in figures.items():
        record(variant.name, key, value)
    print(variant.name, figures)


# ---- one full loop on the real APU writes ----
LOOP = r"""
local SKIP, PERIOD, NCH, END_FRAME = 0, @PERIOD@, 5, @END@
local dsh, dmc_starts = {}, {}
emu.addMemoryCallback(function(a, v)
  dsh[a] = v
  if a == 0x4015 and (v & 0x10) ~= 0 then
    local key = string.format("%02X:%02X", dsh[0x4012] or 0, dsh[0x4013] or 0)
    dmc_starts[key] = (dmc_starts[key] or 0) + 1
  end
end, emu.callbackType.write, 0x4010, 0x4015)
at_frame(10, function() wr8("t_frame_mode", 1) end)
local ext = {}
local plo, phi = sym("famistudio_chn_ptr_lo"), sym("famistudio_chn_ptr_hi")
on_exec("audio_update_end", function()
  local k = rd16("audio_ticks")
  local t = { string.format("%02X%02X%02X%02X", dsh[0x4010] or 0, dsh[0x4011] or 0, dsh[0x4012] or 0, dsh[0x4013] or 0) }
  for i = 0, NCH - 1 do t[#t + 1] = string.format("%02X%02X", rd8(phi + i), rd8(plo + i)) end
  ext[k] = table.concat(t)
  if PERIOD > 0 and k >= 40 then
    local m = (k + SKIP) % PERIOD
    if m == 0 then wr8("audio_sfx_stream", 0); wr8("audio_sfx_req", 1)
    elseif m == 1 then wr8("audio_sfx_stream", 15); wr8("audio_sfx_req", 1) end
  end
end)
at_frame(END_FRAME, function()
  expect_true("the music ran", rd16("audio_ticks") >= END_FRAME - 20, "ticks " .. rd16("audio_ticks"))
  expect_eq("the engine ran once per NMI, with no skipped or doubled tick", tick_errors, 0)
  expect_eq("no NMI saw the wrong bank at $A000", rd8("nmi_errors"), 0)
  expect_eq("no BRK or IRQ reached the handler (the music data is valid)", rd8("irq_count"), 0)
  local e = {}
  for k = 0, rd16("audio_ticks") - 1 do e[#e + 1] = ext[k] or "-" end
  info("ext", table.concat(e, ","))
  local keys = {}
  for key, n in pairs(dmc_starts) do keys[#keys + 1] = key .. "x" .. n end
  table.sort(keys)
  info("dmc_starts", table.concat(keys, ","))
  info("update_count", N_UPDATE)
  dump(0, rd16("audio_ticks") - 2)
  finish()
end)
"""


def song_frames(name):
    """The length of one pass of the song in frames by the tempo formula of FamiTracker tempo mode (rows x speed x 150 / tempo)."""
    text = (PACK / f"{name}.txt").read_text()
    song = re.search(r'Song .*Length="(\d+)".*PatternLength="(\d+)".*FamiTrackerTempo="(\d+)" FamiTrackerSpeed="(\d+)"', text)
    length, pattern, tempo, speed = (int(x) for x in song.groups())
    return length * pattern * speed * 150 / tempo


def run_loop(variant, period, frames):
    body = TICKS.replace("@APU@", APU_LOG) + LOOP.replace("@PERIOD@", str(period)).replace("@END@", str(frames))
    result = run_rom(variant.rom, variant.symbols, body, timeout_s=280)
    assert result.ok, (result.failed, result.output[-1500:])
    ticks = parse_snaps(result)
    ext = dict(enumerate(result.info["ext"].split(",")))
    assert int(result.info["first_tick"]) == 0
    return ticks, ext, update_cycles(result), result


def find_passes(ext):
    """The ticks at which the first three passes of the song start, from the channel pointers of the engine (ext[k][8:]).
    The pointers change when a channel reads its stream (a row). In FamiTracker tempo mode a row lasts 5 or 6 frames (speed 5 at tempo
    137 or 139: 5.47 and 5.40 frames on average), so one pass is not always the same number of frames, and the tick sequence of a pass
    repeats only after several passes. The sequence of pointer states (one entry per change) does repeat on every pass: its period P
    is the shortest one for which the last P entries repeat the P before them, and the first pass starts at the first entry from which
    every entry equals the one P later. Returns the ticks of entries a, a + P and a + 2P, or None if the run holds fewer passes."""
    states, at = [], []
    for k in range(len(ext)):
        state = ext[k][8:]
        if not states or state != states[-1]:
            states.append(state)
            at.append(k)
    states, at = states[:-1], at[:-1]            # the last entry may be cut short by the end of the run
    m = len(states)
    for period in range(8, m // 2 + 1):
        if states[m - 2 * period:m - period] == states[m - period:]:
            break
    else:
        return None
    a = m - 2 * period
    while a > 0 and states[a - 1] == states[a - 1 + period]:
        a -= 1
    return [at[a], at[a + period], at[a + 2 * period]] if a + 2 * period < m else None


def stats(cycles, ticks):
    window = [cycles[k] for k in ticks]
    return {"min": min(window), "mean": sum(window) // len(window), "max": max(window)}


def describe_tick(k, ext, cycles, first, length):
    """What happens on tick k, from the engine's channel pointers: which channels read their stream (the pointer moves), and a jump back."""
    names = ("pulse1", "pulse2", "triangle", "noise", "dpcm")

    def ptr(tick):
        fields = ext[tick][8:]
        return [int(fields[i:i + 4], 16) for i in range(0, len(fields), 4)]
    now, before = ptr(k), ptr(k - 1)
    return {"tick": k, "loop_position": k - first, "cycles": cycles[k],
            "channels_reading": [names[i] for i in range(5) if now[i] != before[i]],
            "pointer_jumped_back": [names[i] for i in range(5) if now[i] < before[i]]}


@pytest.fixture(scope="module")
def loops(variant):
    assert variant.error is None, variant.error
    expected = song_frames(variant.name)
    base = run_loop(variant, 0, int(2 * expected) + 200)          # two passes and the start of a third: two loop lengths measured
    with_effects = run_loop(variant, EFFECT_PERIOD, int(expected) + 250)
    passes = find_passes(base[1])
    assert passes is not None, "the song did not loop three times in the run"
    return base, with_effects, passes, expected


def test_the_song_loops_the_apu_is_written_every_frame_and_the_per_song_update_limit_decides(variant, loops):
    (ticks, ext, cycles, result), (ticks_fx, _, cycles_fx, _), passes, expected = loops
    lengths = [b - a for a, b in zip(passes, passes[1:])]
    first, length = passes[0], lengths[0]
    record(variant.name, "loop_start_ticks", passes[:4])
    record(variant.name, "loop_frames_measured", lengths)
    record(variant.name, "loop_frames_by_the_tempo_formula", round(expected, 1))
    assert all(abs(n - expected) <= 0.01 * expected for n in lengths), (lengths, expected)    # the engine's tempo steps differ from the formula by 0.4 percent
    assert max(lengths) - min(lengths) <= 2, lengths          # the fractional frames per row make a pass a frame longer or shorter
    window = range(first + 1, first + length + 1)          # one loop; tick 0 (the start of the song) is reported on its own
    both = range(first + 1, passes[2] + 1)
    # the APU is written on every tick of the first two passes, and the registers of the song change on most ticks
    for k in both:
        assert ticks[k][1] > 0, f"tick {k}: the sound update wrote no APU register"
    changing = sum(1 for k in window if ticks[k][0] != ticks[k - 1][0])
    record(variant.name, "ticks_in_a_loop_where_the_apu_registers_change", changing)
    assert changing > length // 4, changing
    s, sfx, s_two_passes = stats(cycles, window), stats(cycles_fx, window), stats(cycles, both)
    worst = sorted(window, key=lambda k: -cycles[k])[:6]
    worst_fx = sorted(window, key=lambda k: -cycles_fx[k])[:6]
    record(variant.name, "update_music_alone", s)
    record(variant.name, "update_music_alone_two_passes", s_two_passes)
    record(variant.name, "update_two_effects", sfx)
    record(variant.name, "update_tick_0", cycles[0])
    record(variant.name, "worst_ticks", [describe_tick(k, ext, cycles, first, length) for k in worst])
    record(variant.name, "worst_ticks_two_effects", [describe_tick(k, ext, cycles_fx, first, length) for k in worst_fx])
    record(variant.name, "worst_tick", worst[0])
    record(variant.name, "worst_tick_two_effects", worst_fx[0])
    record(variant.name, "ticks_over_dr9_plan_music_alone", sum(1 for k in window if cycles[k] > DR9_PLAN))
    record(variant.name, "ticks_over_dr9_plan_two_effects", sum(1 for k in window if cycles_fx[k] > DR9_PLAN))
    record(variant.name, "ticks_with_a_row_start_mean_cycles",
           (lambda t: sum(cycles[k] for k in t) // max(len(t), 1))([k for k in window if ext[k][8:] != ext[k - 1][8:]]))
    record(variant.name, "ticks_without_a_row_start_mean_cycles",
           (lambda t: sum(cycles[k] for k in t) // max(len(t), 1))([k for k in window if ext[k][8:] == ext[k - 1][8:]]))
    # the effect run really had effects: pulse 2 differs from the music while the effects play
    assert any(ticks[k][0] != ticks_fx[k][0] for k in range(60, 400))
    # no DPCM sample is started (DPCM is refused, so the music has none)
    assert not [p for p in result.info["dmc_starts"].split(",") if p and not p.startswith("00:00")], result.info["dmc_starts"]
    # the per-song limit (DR9: 3,700 cycles for the update, two effect streams busy): Mars is accepted, Mercury refused by name
    refusal = check_song(f"{variant.name}.txt", (PACK / f"{variant.name}.txt").read_text(), cycles_fx, window, first, EFFECT_STREAMS,
                         lambda k: describe_tick(k, ext, cycles_fx, first, length)["channels_reading"])
    record(variant.name, "song_limit_refusal", refusal)
    assert refusal == EXPECTED_SONG_REFUSAL[variant.name], refusal
    print(variant.name, "loop", lengths, "frames; update", s, "| two effects", sfx, "| worst", worst[:3])


# ---- the worst whole NMI in the Rooms, with the song run ahead so that the Room scripts see its worst tick ----
PRELUDE = r"""
-- The song was run ahead inside audio_init with the NMI off: frames are counted from the first NMI, as in the other scripts.
local OFF = nil
local raw_frame_number, raw_at_frame = frame_number, at_frame
function frame_number() return raw_frame_number() - (OFF or 0) end
function at_frame(n, fn)
  if n <= 20 then return raw_at_frame(n, fn) end
  on_frame(function(f) if OFF ~= nil and f - OFF == n then fn(f); return true end end)
end
"""
AFTER_TICKS = r"""
on_exec("nmi", function() if OFF == nil then OFF = raw_frame_number() - 1; N_UPDATE = 0 end end)
"""
EFFECTS_ALWAYS = r"""
on_exec("audio_update_end", function()
  local k = rd16("audio_ticks")
  if k >= 5 then
    local m = (k + @SKIP@) % @PERIOD@
    if m == 0 then wr8("audio_sfx_stream", 0); wr8("audio_sfx_req", 1)
    elseif m == 1 then wr8("audio_sfx_stream", 15); wr8("audio_sfx_req", 1) end
  end
end)
"""


def rooms_script(room, skip, effects):
    mod = horizontal if room == "horizontal" else vertical
    budget = mod.BUDGET.replace("@VBLANK@", str(VBLANK_CYCLES)).replace(LAG_STRICT, "")
    sfx = EFFECTS_ALWAYS.replace("@SKIP@", str(skip)).replace("@PERIOD@", str(EFFECT_PERIOD)) if effects else ""
    nmi = NMI_TIMING.replace("@SCROLL@", SCROLL_CHECK).replace("@SFX@", sfx).replace("@LAGCHECK@", "")
    nmi = nmi.replace("@LEFT@", "@LEFTMIN@")
    return PRELUDE + TICKS.replace("@APU@", APU_LOG) + AFTER_TICKS + nmi + budget


def run_rooms(built, room, skip, effects, left_min):
    body = rooms_script(room, skip, effects).replace("@LEFTMIN@", str(left_min))
    return run_rom(built.rom, built.symbols, body, timeout_s=200, allow_lag=True)


def build_skipped(variant, tag, skip, pad=0):
    mp = pytest.MonkeyPatch()
    try:
        b = build_engine_copy(variant.factory.mktemp(f"{variant.name.replace('-', '_')}_{tag}"), mp, variant.name, variant.flags,
                              skip=skip, pad=pad)
    finally:
        mp.undo()
    assert b.error is None, b.error
    return b


def window_start(worst_tick):
    """The run-ahead: audio_ticks counts from 0 at the first NMI, so the worst tick lands 40 NMIs into the Room run."""
    return max(worst_tick - 40, 0)


@pytest.fixture(scope="module")
def room_runs(variant, loops):
    (ticks, ext, cycles, _), (_, _, cycles_fx, _), passes, _ = loops
    window = range(passes[0] + 1, passes[1] + 1)
    worst = max(window, key=lambda k: cycles[k])
    worst_fx = max(window, key=lambda k: cycles_fx[k])
    plain = build_skipped(variant, "skip", window_start(worst))
    effects = build_skipped(variant, "skipfx", window_start(worst_fx))
    runs = {}
    for room in ("horizontal", "vertical"):
        runs[room, False] = run_rooms(plain, room, window_start(worst), False, NMI_FRAME_LEFT_MIN)
        runs[room, True] = run_rooms(effects, room, window_start(worst_fx), True, NMI_FRAME_LEFT_MIN)
    return runs, cycles, cycles_fx, worst, worst_fx


@pytest.mark.parametrize("room,effects", [("horizontal", False), ("vertical", False), ("horizontal", True), ("vertical", True)],
                         ids=["horizontal", "vertical", "horizontal-two-effects", "vertical-two-effects"])
def test_the_worst_nmi_in_the_rooms_fits_and_the_split_lands_on_every_frame(variant, room_runs, room, effects):
    runs, cycles, cycles_fx, worst, worst_fx = room_runs
    result = runs[room, effects]
    info = result.info
    keys = ("nmi_cycles_max", "nmi_cycles_without_irq_max", "irq_cycles_in_nmi_max", "ppu_work_cycles_max", "sound_call_cycles_max",
            "update_cycles_max", "update_cycles_min", "frame_left_min", "margin_min", "irqs_in_sound", "irqs_in_update",
            "stack_bytes_max", "window_first_dot_min", "window_first_dot_max", "second_dot_min", "second_dot_max")
    record(variant.name, f"nmi_{room}{'_two_effects' if effects else ''}",
           dict({k: info.get(k) for k in keys}, failed=result.failed, worst_tick=worst_fx if effects else worst))
    assert result.ok, (result.failed, result.output[-1500:])
    assert int(info["frames_checked"]) >= 360 and int(info["scroll_frames_checked"]) >= 360
    assert int(info["ppu_work_cycles_max"]) < VBLANK_CYCLES
    assert int(info["frame_left_min"]) >= NMI_FRAME_LEFT_MIN
    assert int(info["stack_bytes_max"]) <= 64
    assert 248 <= int(info["window_first_dot_min"]) and int(info["window_first_dot_max"]) <= 284
    assert (int(info["split_latch"]), int(info["split_delay"])) == (47, 5)
    if room == "vertical":
        assert 257 - 9 <= int(info["second_dot_min"]) and int(info["second_dot_max"]) + 12 < 321
    expected = (cycles_fx if effects else cycles)[worst_fx if effects else worst]
    # the window of the Room run contains the worst tick of the whole loop: its update is the one measured over the loop
    assert abs(int(info["update_cycles_max"]) - expected) <= 16, (info["update_cycles_max"], expected)
    # the per-song limit agrees with what the Room run sees: Mars's worst tick is within 3,700 cycles, Mercury's is over it
    assert (int(info["update_cycles_max"]) > DR9_PLAN) == (EXPECTED_SONG_REFUSAL[variant.name] is not None), info["update_cycles_max"]
    print(variant.name, room, "two effects" if effects else "", {k: info[k] for k in keys})


@pytest.fixture(scope="module")
def padded_runs(variant, loops):
    (ticks, ext, cycles, _), _, passes, _ = loops
    worst = max(range(passes[0] + 1, passes[1] + 1), key=lambda k: cycles[k])
    padded = build_skipped(variant, "pad", window_start(worst), pad=PAD_TIMING)
    return {room: run_rooms(padded, room, window_start(worst), False, PAD_FRAME_LEFT_MIN) for room in ("horizontal", "vertical")}


@pytest.mark.parametrize("room", ["horizontal", "vertical"])
def test_the_split_lands_correctly_when_it_interrupts_the_update_of_this_song(variant, padded_runs, room):
    """The 3.2 padded build (a counted wait of about 5,140 cycles at the start of the sound call since task 30) puts the split IRQ inside
    famistudio_update on many frames; the scroll check (HUD, Playfield, scanline 46, both splits) runs on every frame."""
    result = padded_runs[room]
    info = result.info
    record(variant.name, f"padded_{room}", dict({k: info.get(k) for k in ("nmi_cycles_max", "irqs_in_sound", "irqs_in_update",
                                                  "frames_with_irq_in_sound", "frame_left_min", "stack_bytes_max", "window_first_dot_min",
                                                  "window_first_dot_max", "second_dot_min", "second_dot_max")}, failed=result.failed))
    assert result.ok, (result.failed, result.output[-1500:])
    assert int(info["frames_checked"]) >= 360 and int(info["scroll_frames_checked"]) >= 360
    assert int(info["frames_with_irq_in_sound"]) >= 40, info["frames_with_irq_in_sound"]
    assert int(info["irqs_in_update"]) >= 20, info["irqs_in_update"]
    assert int(info["ppu_work_cycles_max"]) < VBLANK_CYCLES
    assert 248 <= int(info["window_first_dot_min"]) and int(info["window_first_dot_max"]) <= 284
    assert int(info["margin_min"]) < 0
    assert int(info["frame_left_min"]) >= PAD_FRAME_LEFT_MIN
    assert int(info["stack_bytes_max"]) <= 64
