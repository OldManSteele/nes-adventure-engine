"""Task 2.7: 20-minute soak of both Room types (Definition of done items 5 and 6; R9.3, R9.25, R45.14, R10.12 to R10.19).

A soak drives a Room for 20 minutes of game time (72,000 frames at 60 Hz) from a stored input sequence, and on every frame
runs the shared PPU scroll check (scroll_check.lua), the lag check and the Camera rules (the checks of test_horizontal_room.py
and test_vertical_room.py, reused as they are with one new plan, "stored"). The nametable round trip runs on every frame
that streams a column or a row and, as a full picture, every FULL_EVERY frames. Each soak runs twice and the per-frame state
hashes must match.

The input sequence is a plain text fixture, one signed Player step per line (one line per frame):
test_harness/recordings/soak_horizontal.txt and soak_vertical.txt. They are made from a seed by `make_inputs` below
(a test checks that the stored file still equals the generator output). The general recording format is task 4.1 / 4.4.

The length can be shortened for development: SOAK_FRAMES=3600 pytest -q -m soak test_harness/tests/test_soak.py
"""
import json
import os
import random
import time
from pathlib import Path

import pytest

pytestmark = [pytest.mark.emulator, pytest.mark.soak]

import test_horizontal_room as horizontal
import test_vertical_room as vertical
from harness import load_symbols, run_rom
from nesbuild.memmap import measure, parse_segments
from nesbuild.spike import build_spike

RECORDINGS = Path(__file__).resolve().parents[1] / "recordings"
FULL_FRAMES = 72_000                                     # 20 minutes at 60 Hz
FRAMES = int(os.environ.get("SOAK_FRAMES", FULL_FRAMES))
FULL_EVERY = 60          # full nametable round trip once per second of game time (plus every streaming frame)
PIX_EVERY = 240          # rendered-screen comparison of the Vertical Room, 4 seconds (plus every 60 frames at a wrap)
SEEDS = {"horizontal": 2701, "vertical": 2702}
VBLANK_CYCLES, FRAME_CYCLES = 2273, 29780
BUDGET_STACK = 64        # design 3.2: hardware stack
BUDGET_SOFT_STACK = 128 - 16   # cc65 software stack of 128 bytes with the 16-byte margin of task 4.2


def make_inputs(seed: int, frames: int = FULL_FRAMES) -> list[int]:
    """Random Player steps in runs of 10 to 109 frames (a sixth of them standing still), -16..16 pixels per frame.
    Every 3000 frames a 150-frame run at full speed, alternating direction, so the Camera reaches both ends."""
    rng = random.Random(seed)
    out: list[int] = []
    sign = 1
    while len(out) < frames:
        run = rng.randrange(10, 110)
        out.extend([0 if rng.randrange(6) == 0 else rng.randrange(-16, 17)] * run)
        if len(out) // 3000 != (len(out) - run) // 3000:
            out.extend([16 * sign] * 150)
            sign = -sign
    return out[:frames]


def stored(kind: str) -> list[int]:
    return [int(x) for x in (RECORDINGS / f"soak_{kind}.txt").read_text().split()]


PRELUDE = r"""
INPUTS = {@INPUTS@}
local LAG_AT = @LAG_AT@
local M = { frames = 0, logic_sum = 0, logic_n = 0, nmi_sum = 0, nmi_n = 0, sp_depth = 0, soft_depth = 0, soft_skipped = 0 }
local fb, nt0 = nil, nil
local function sample()
  local d = 255 - emu.getState()["cpu.sp"]
  if d > M.sp_depth then M.sp_depth = d end
  -- cc65 changes its 16-bit stack pointer in two instructions; an interrupt between them reads a pointer that is off by
  -- 256. That sample is no depth: skip it (a depth over the 128-byte stack that is not such a transient is kept)
  local soft = 0x800 - rd16("sp")
  if soft % 256 == 0 and soft > 128 then M.soft_skipped = M.soft_skipped + 1; return end
  if soft > M.soft_depth then M.soft_depth = soft end
end
for _, name in ipairs({ "nmi", "irq", "irq_exit", "split_nmi_done", "stream_flush", "stream_build", "stream_build_row" }) do
  if SYM[name] then on_exec(name, sample) end
end
on_exec("frame_begin", function()
  fb = cycles()
  M.frames = M.frames + 1
  if LAG_AT > 0 and M.frames == LAG_AT then wr16("t_delay", 3000) end       -- fault: the main loop overruns its frame
  if LAG_AT > 0 and M.frames == LAG_AT + 60 then wr16("t_delay", 0) end
end)
on_exec("frame_end", function()
  if fb and M.frames > 20 then M.logic_sum = M.logic_sum + (cycles() - fb); M.logic_n = M.logic_n + 1 end
end)
on_exec("nmi", function() nt0 = cycles() end)
on_exec("split_nmi_done", function()
  if nt0 and M.frames > 20 then M.nmi_sum = M.nmi_sum + (cycles() - nt0); M.nmi_n = M.nmi_n + 1 end
end)
local real_finish = finish
function finish()
  info("logic_cycles_mean", M.logic_n > 0 and (M.logic_sum // M.logic_n) or 0)
  info("nmi_cycles_mean", M.nmi_n > 0 and (M.nmi_sum // M.nmi_n) or 0)
  info("hw_stack_depth", M.sp_depth)
  info("soft_stack_depth", M.soft_depth)
  info("soft_stack_transients_skipped", M.soft_skipped)
  real_finish()
end
"""


def _run(built, kind, *, frames=FRAMES, fault="", fault_at=0, lag_at=0):
    rom, sym, _ = built
    mod = horizontal if kind == "horizontal" else vertical
    kw = dict(plan="stored", seqs=1, frames=frames, full_every=FULL_EVERY, seed=SEEDS[kind], start=0,
              fault=fault, fault_at=fault_at)
    if kind == "vertical":
        kw.update(pix_every=PIX_EVERY, origin=0)
    inputs = ",".join(str(v) for v in stored(kind)[:frames])
    script = PRELUDE.replace("@INPUTS@", inputs).replace("@LAG_AT@", str(lag_at)) + mod.body(**kw)
    t0 = time.time()
    # the run needs about 0.5 ms of host time per frame in Mesen; a generous timeout, never the cause of a pass
    result = run_rom(rom, sym, script, timeout_s=max(600, frames // 8), allow_lag=lag_at > 0)    # lag_at: the fault test causes lag on purpose
    result.info["host_seconds"] = f"{time.time() - t0:.1f}"
    return result


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = build_spike(tmp_path_factory.mktemp("soak"))
    return out.rom, load_symbols(out.label_file), measure(parse_segments(out.map_file.read_text()))


@pytest.fixture(scope="module", params=["horizontal", "vertical"])
def soak(request, built):
    """The two replays of one Room type's soak."""
    kind = request.param
    first = _run(built, kind)
    second = _run(built, kind)
    return kind, first, second, built[2]


# ---- the fixtures ----
@pytest.mark.parametrize("kind", ["horizontal", "vertical"])
def test_stored_sequence_is_the_seeded_one(kind):
    values = stored(kind)
    assert len(values) == FULL_FRAMES
    assert values == make_inputs(SEEDS[kind])
    assert min(values) >= -16 and max(values) <= 16


# ---- the soaks ----
def test_soak_runs_clean_and_reports_figures(soak):
    kind, first, second, memory = soak
    for r in (first, second):
        assert r.ok, (r.failed, r.output[-1500:])
    info = first.info
    assert int(info["lag_count"]) == 0
    assert int(info["frames_checked"]) >= FRAMES - 4          # every frame judged (the first frames are start-up)
    assert int(info["max_entries_per_frame"]) == 1
    assert int(info["entries"]) > FRAMES // 40                # the Camera really streamed
    assert int(info["full_checks"]) >= FRAMES // FULL_EVERY
    assert int(info["nmi_cycles_max"]) < VBLANK_CYCLES
    assert int(info["logic_cycles_max"]) < FRAME_CYCLES
    assert int(info["hw_stack_depth"]) <= BUDGET_STACK
    assert int(info["soft_stack_depth"]) <= BUDGET_SOFT_STACK
    if FRAMES >= FULL_FRAMES:                                 # the whole Room was visited
        if kind == "horizontal":
            assert int(info["cam_min"]) == 0 and int(info["cam_max"]) == horizontal.ROOM.max_camera
        else:
            assert int(info["cam_min"]) == 0 and int(info["cam_max"]) == vertical.VROOM.max_camera_y
            assert int(info["distances_covered"]) == 191                      # 1 to 191 (task 30: the 192-line Playfield), each at least once
    figures = {k: v for k, v in info.items() if k not in ("png",)}
    figures.update(zeropage_bytes=memory.zeropage_used, ram_bytes=memory.ram_used,
                   second_run_host_seconds=second.info["host_seconds"])
    print(f"SOAK {kind} frames={FRAMES}", figures)
    out = RECORDINGS.parents[1] / "build" / "soak"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{kind}_{FRAMES}.json").write_text(json.dumps(figures, indent=1, sort_keys=True) + "\n")


def test_soak_replay_gives_identical_state_hashes(soak):
    kind, first, second, _ = soak
    assert first.ok and second.ok
    assert first.info["state_hash"] == second.info["state_hash"]
    assert first.info["frames_checked"] == second.info["frames_checked"]


# ---- negative cases: the soak checks must notice a broken run (short, 3600 frames) ----
SHORT = 3600


@pytest.mark.parametrize("kind", ["horizontal", "vertical"])
def test_soak_detects_a_lag_frame(built, kind):
    result = _run(built, kind, frames=SHORT, lag_at=1000)
    assert not result.ok
    assert any("no lag frames" in f for f in result.failed), result.failed


@pytest.mark.parametrize("kind", ["horizontal", "vertical"])
def test_soak_detects_a_dropped_stream_entry(built, kind):
    result = _run(built, kind, frames=SHORT, fault="drop", fault_at=40)
    assert not result.ok
    assert any("every queued entry was flushed" in f for f in result.failed), result.failed


@pytest.mark.parametrize("kind", ["horizontal", "vertical"])
def test_soak_detects_a_wrong_tile_by_the_round_trip(built, kind):
    result = _run(built, kind, frames=SHORT, fault="tile", fault_at=40)
    assert not result.ok
    assert any("nametable equals the decoded map" in f for f in result.failed), result.failed


def test_soak_detects_a_missing_second_split(built):
    result = _run(built, "vertical", frames=SHORT, fault="no_second", fault_at=10)
    assert not result.ok
    assert any("second split" in f for f in result.failed), result.failed


def test_soak_detects_a_camera_jump(built):
    result = _run(built, "horizontal", frames=SHORT, fault="cam_jump", fault_at=300)
    assert not result.ok
    assert any("Camera equals the model" in f for f in result.failed), result.failed
