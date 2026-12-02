"""Task 2.1: NMI handler, main-loop handshake, lag flag, cycle counter hook and PPU buffer cap.

The spike ROM starts in the bank stress loop. Each test switches it into the frame loop at frame 10
(after the C runtime has cleared RAM) and then drives it through the t_* control variables.
"""

import pytest

# Every test here runs the ROM in headless Mesen (see tests/test_spike_runtime.py).
pytestmark = pytest.mark.emulator

from harness import load_symbols, run_rom
from nesbuild.spike import build_spike

VBLANK_CYCLES = 2273        # NTSC vblank, design 3.3
FRAME_CYCLES = 29780        # NTSC CPU cycles per frame, design 3.4

# Lua shared by the tests: the cycle counter hook measures the main-loop logic and the NMI vblank work.
HOOK = """
local frame_begin_at, max_logic, max_nmi, nmi_at = nil, 0, 0, 0
on_exec("frame_begin", function() frame_begin_at = cycles() end)
on_exec("frame_end", function()
  if frame_begin_at then
    local d = cycles() - frame_begin_at
    if d > max_logic then max_logic = d end
  end
end)
on_exec("nmi", function() nmi_at = cycles() end)
on_exec("nmi_ppu_done", function()
  local d = cycles() - nmi_at
  if d > max_nmi then max_nmi = d end
end)
at_frame(10, function() wr8("t_frame_mode", 1) end)
"""


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = build_spike(tmp_path_factory.mktemp("frame"))
    return out.rom, load_symbols(out.label_file)


SOAK = HOOK + """
local base_lag, lag_seen, hash = 0, 0, 0
on_frame(function(f)
  if f == 20 then base_lag = rd8("lag_count") end
  if f > 20 and (rd8("lag_count") ~= base_lag or rd8("lag_flag") ~= 0) then lag_seen = lag_seen + 1 end
  hash = (hash * 31 + rd8("lag_count") + 7 * rd16("t_logic_frames") + 13 * rd8("ppu_head")
          + 17 * rd8("ppu_tail") + 19 * rd8("ppu_last_bytes")) % 4294967296
  if f == 3610 then
    expect_eq("no lag flag or lag count change on 3590 frames", lag_seen, 0)
    expect_true("one logic run per NMI", math.abs(rd16("t_logic_frames") - 3600) <= 3,
                "logic frames " .. rd16("t_logic_frames"))
    expect_true("main logic fits one frame", max_logic < @FRAME@, "max logic cycles " .. max_logic)
    expect_true("NMI work fits vblank", max_nmi < @VBLANK@, "max NMI cycles " .. max_nmi)
    info("max_logic_cycles", max_logic)
    info("max_nmi_cycles", max_nmi)
    info("state_hash", hash)
    finish()
    return true
  end
end)
""".replace("@FRAME@", str(FRAME_CYCLES)).replace("@VBLANK@", str(VBLANK_CYCLES))


def test_3600_frames_without_lag_and_replay_is_deterministic(built):
    rom, sym = built
    first = run_rom(rom, sym, SOAK, timeout_s=120)
    assert first.ok, (first.failed, first.output[-800:])
    second = run_rom(rom, sym, SOAK, timeout_s=120)
    assert second.ok, (second.failed, second.output[-800:])
    assert first.info["state_hash"] == second.info["state_hash"]
    print("cycles:", first.info["max_logic_cycles"], "logic,", first.info["max_nmi_cycles"], "NMI")


LAG = HOOK + """
-- Frames 30-89: logic much longer than a frame. Frames 100-199: a delay that fits.
local lag_before, flag_seen, short_logic = 0, 0, 0
on_frame(function(f)
  if f == 30 then lag_before = rd8("lag_count"); wr16("t_delay", 3000) end
  if f > 30 and f < 90 and rd8("lag_flag") == 1 then flag_seen = flag_seen + 1 end
  if f == 90 then
    expect_true("deliberate delay raises the lag count", rd8("lag_count") > lag_before,
                "lag count " .. rd8("lag_count"))
    expect_true("deliberate delay sets the lag flag", flag_seen > 0, "flag seen on " .. flag_seen .. " frames")
    expect_true("measured logic cycles exceed one frame", max_logic > @FRAME@, "max logic " .. max_logic)
    wr16("t_delay", 200)
  end
  if f == 100 then lag_before = rd8("lag_count"); max_logic = 0 end   -- the frame with the long delay has ended
  if f == 200 then
    expect_eq("a delay that fits does not lag", rd8("lag_count"), lag_before)
    expect_eq("lag flag clear again", rd8("lag_flag"), 0)
    expect_true("measured logic cycles are large but under a frame",
                max_logic > 5000 and max_logic < @FRAME@, "max logic " .. max_logic)
    info("short_delay_logic_cycles", max_logic)
    finish()
    return true
  end
end)
""".replace("@FRAME@", str(FRAME_CYCLES))


def test_deliberate_delay_triggers_the_lag_flag(built):
    rom, sym = built
    result = run_rom(rom, sym, LAG, timeout_s=60, allow_lag=True)    # the test causes lag on purpose
    assert result.ok, (result.failed, result.output[-800:])


CAP = HOOK + """
local first_flush_frame, bytes_per_frame, snapshot, deferred_before = nil, {}, nil, 0
on_frame(function(f)
  if f == 30 then
    deferred_before = rd8("ppu_deferred")
    wr8("t_q_req", 20)                     -- far more than the buffer holds
  end
  if f > 30 then
    local b = rd8("ppu_last_bytes")
    if b > 0 and first_flush_frame == nil then
      first_flush_frame = f
      snapshot = {}
      for k = 0, 5 do snapshot[k] = ppu_read(0x2000 + k * 16) end
    end
    if first_flush_frame ~= nil and f <= first_flush_frame + 3 then table.insert(bytes_per_frame, b) end
  end
  if f == 50 then
    expect_eq("buffer accepted only what fits", rd8("t_q_queued"), 6)
    expect_true("first flush stays within the cap", bytes_per_frame[1] <= @BUDGET@ and bytes_per_frame[1] > 0,
                "bytes " .. tostring(bytes_per_frame[1]))
    expect_eq("first flush wrote 3 entries of 16 bytes", bytes_per_frame[1], 48)
    expect_eq("the rest was deferred to the next frame", bytes_per_frame[2], 48)
    expect_eq("then nothing is left", bytes_per_frame[3], 0)
    expect_eq("deferral counted once", rd8("ppu_deferred") - deferred_before, 1)
    expect_eq("buffer empty at the end", rd8("ppu_head"), rd8("ppu_tail"))
    expect_eq("oldest entry written first", snapshot[0], 0x10)
    expect_eq("third entry written in the first flush", snapshot[2], 0x12)
    expect_eq("fourth entry still deferred after the first flush", snapshot[3], 0)
    expect_eq("fifth entry still deferred after the first flush", snapshot[4], 0)
    expect_eq("sixth entry still deferred after the first flush", snapshot[5], 0)
    for k = 0, 5 do
      for i = 0, 15 do
        if ppu_read(0x2000 + k * 16 + i) ~= 0x10 + k then
          expect_eq("nametable byte " .. k .. "/" .. i, ppu_read(0x2000 + k * 16 + i), 0x10 + k)
        end
      end
    end
    expect_true("flush with a full cap fits vblank", max_nmi < @VBLANK@, "max NMI cycles " .. max_nmi)
    info("max_nmi_cycles_full_flush", max_nmi)
    finish()
    return true
  end
end)
""".replace("@BUDGET@", "80").replace("@VBLANK@", str(VBLANK_CYCLES))


def test_ppu_buffer_cap_defers_the_rest(built):
    rom, sym = built
    result = run_rom(rom, sym, CAP, timeout_s=60, allow_lag=True)   # the ROM's test routine queues the entries in one frame (43,105 cycles): lag by design
    assert result.ok, (result.failed, result.output[-800:])
    assert int(result.info["max_nmi_cycles_full_flush"]) < VBLANK_CYCLES


SMALL = HOOK + """
local first_flush_frame, per_frame, deferred_before = nil, {}, 0
on_frame(function(f)
  if f == 30 then
    deferred_before = rd8("ppu_deferred")
    wr8("t_q_len", 1)
    wr8("t_q_req", 40)                     -- 1-byte entries cost the most overhead per data byte
  end
  if f > 30 and f < 40 then table.insert(per_frame, rd8("ppu_last_bytes")) end
  if f == 50 then
    local total = 0
    for _, b in ipairs(per_frame) do
      total = total + b
      expect_true("1-byte entries stay within the cap", b <= 11, "bytes " .. b)
    end
    expect_eq("every queued byte was written", total, rd8("t_q_queued"))
    expect_true("more than one frame was needed", rd8("ppu_deferred") - deferred_before >= 1, "no deferral")
    expect_eq("buffer empty at the end", rd8("ppu_head"), rd8("ppu_tail"))
    expect_true("flush of many small entries fits vblank", max_nmi < @VBLANK@, "max NMI cycles " .. max_nmi)
    info("max_nmi_cycles_small_entries", max_nmi)
    finish()
    return true
  end
end)
""".replace("@VBLANK@", str(VBLANK_CYCLES))


def test_many_small_entries_fit_vblank(built):
    rom, sym = built
    result = run_rom(rom, sym, SMALL, timeout_s=60, allow_lag=True)   # the ROM's test routine queues the entries in one frame (43,105 cycles): lag by design
    assert result.ok, (result.failed, result.output[-800:])
