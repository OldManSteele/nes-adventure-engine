"""Task 3.1: the FamiStudio Sound_Engine in the fixed bank, one track and one sound effect, played from the NMI
(R5.6, R46.4, R46.8, R46.10, design 5.12, 3.1 and 3.3, decision D4), in headless Mesen.

What is checked, all on the real APU writes and MMC3 registers that Mesen sees:
  * 10 seconds of music: the sound engine runs once per NMI, writes the APU on every frame, and the registers change every frame;
  * a sound effect takes over its own channel (pulse 2) only, and the music is where it would have been without the effect;
  * a lag frame neither skips nor doubles a sound tick;
  * after every NMI the bank-select value and both windows are as the interrupted code left them, while the main loop switches banks;
  * the NMI runs with IRQs masked, ends before the split IRQ is due, and the PPU work still ends inside vblank, before the sound update.
Negative controls: a sound update that does not restore the bank, one that does not restore the select value, one placed
before the PPU flush, one that unmasks IRQs and one that runs twice must each be caught by the same checks.
"""
import shutil
from pathlib import Path

import pytest

pytestmark = pytest.mark.emulator

import test_horizontal_room as horizontal
import test_vertical_room as vertical
from harness import load_symbols, run_rom
from nesbuild import spike as spike_mod
from nesbuild.spike import build_spike
from nesbuild.tools import REPO_ROOT

LUA = Path(__file__).resolve().parents[1] / "lua"
APU_LOG = (LUA / "apu_log.lua").read_text()
SCROLL_CHECK = (LUA / "scroll_check.lua").read_text()
VBLANK_CYCLES = 2273
LOOP_FRAMES = 240            # the test track repeats every 240 frames (4 seconds)
MUSIC_BANK = 5
SPLIT_IRQ_LINE = 30


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = build_spike(tmp_path_factory.mktemp("audio"))
    return out.rom, load_symbols(out.label_file)


def build_with(tmp_path, monkeypatch, *edits):
    """Build a copy of the Engine with edits (file in engine/src, old text, new text): a fault for a negative control."""
    engine_copy = tmp_path / "engine"
    shutil.copytree(REPO_ROOT / "engine", engine_copy)
    for file, old, new in edits:
        path = engine_copy / "src" / file
        text = path.read_text()
        assert old in text, f"{file} has no {old!r}"
        path.write_text(text.replace(old, new, 1))
    monkeypatch.setattr(spike_mod, "ENGINE", engine_copy)
    out = build_spike(tmp_path / "broken")
    return out.rom, load_symbols(out.label_file)


# One tick log, shared by the music tests: the snapshot of the APU after every sound update, the number of times the
# engine ran per NMI, and the MMC3 state around each NMI.
TICKS = r"""
@APU@
local N_NMI, N_UPDATE, FIRST_N = 0, 0, nil
local tick_errors, snaps, writes = 0, {}, {}
local cyc, ut0 = {}, 0
on_exec("audio_update_begin", function() ut0 = cycles() end)
on_exec("audio_update_end", function() cyc[rd16("audio_ticks")] = cycles() - ut0 end)
on_exec("nmi", function() N_NMI = N_NMI + 1 end)
on_exec("famistudio_update", function() N_UPDATE = N_UPDATE + 1 end)
apu_tick_hook(function(k, snap, w)
  if FIRST_N == nil then FIRST_N = N_NMI end
  -- one engine update per NMI and one tick per update: nothing skipped, nothing doubled
  if k ~= N_NMI - FIRST_N then tick_errors = tick_errors + 1 end
  if N_UPDATE ~= N_NMI - FIRST_N + 1 then tick_errors = tick_errors + 1 end
  snaps[k] = snap; writes[k] = w
end)
local function dump(first, last)
  local t = {}
  for k = first, last do t[#t + 1] = (snaps[k] or "-") .. ":" .. tostring(writes[k] or 0) end
  info("snaps", table.concat(t, ","))
  local c = {}
  for k = first, last do c[#c + 1] = tostring(cyc[k] or 0) end
  info("cycles", table.concat(c, ","))
  info("first_tick", first)
end
"""


def run_ticks(built, body, *, timeout=120):
    rom, sym = built
    return run_rom(rom, sym, TICKS.replace("@APU@", APU_LOG) + body, timeout_s=timeout)


def parse_snaps(result):
    first = int(result.info["first_tick"])
    out = {}
    for i, item in enumerate(result.info["snaps"].split(",")):
        snap, _, w = item.partition(":")
        out[first + i] = (snap, int(w))
    return out


def update_cycles(result):
    """Cycles of famistudio_update on each tick of a run, as {tick: cycles}."""
    first = int(result.info["first_tick"])
    return {first + i: int(c) for i, c in enumerate(result.info["cycles"].split(","))}


def channel(snap, n):
    return snap[n * 8:n * 8 + 8]


def same_sound(a, b, n):
    """Two register blocks of channel n sound the same: equal, or both silent. The engine lets an effect's idle (volume 0)
    buffer replace the registers of a music channel whose own volume is 0 at that moment, which changes no sound. The
    triangle has no volume field and is compared exactly."""
    if a == b:
        return True
    return n != 2 and (int(a[:2], 16) & 0x0F) == 0 and (int(b[:2], 16) & 0x0F) == 0


FIRST, LAST = 30, 629        # ticks 30 to 629: 600 updates, 10 seconds

TEN_SECONDS = r"""
at_frame(10, function() wr8("t_frame_mode", 1) end)
at_frame(700, function()
  expect_true("the music ran for at least 640 ticks", rd16("audio_ticks") >= 640, "ticks " .. rd16("audio_ticks"))
  expect_eq("the engine ran once per NMI, with no skipped or doubled tick", tick_errors, 0)
  expect_eq("no NMI saw the wrong bank at $A000", rd8("nmi_errors"), 0)
  expect_eq("no BRK or IRQ reached the handler (the music data is valid)", rd8("irq_count"), 0)
  expect_true("the music is still playing", rd8("famistudio_song_speed") ~= 0, "song speed " .. rd8("famistudio_song_speed"))
  info("update_count", N_UPDATE); info("nmi_count", N_NMI)
  dump(@FIRST@, @LAST@)
  finish()
end)
""".replace("@FIRST@", str(FIRST - 1)).replace("@LAST@", str(LAST + LOOP_FRAMES))


def ten_seconds(built):
    result = run_ticks(built, TEN_SECONDS)
    assert result.ok, (result.failed, result.output[-1500:])
    return parse_snaps(result), result


def test_ten_seconds_of_music_change_the_apu_registers_on_every_frame(built):
    snaps, result = ten_seconds(built)
    for k in range(FIRST, LAST + 1):
        snap, writes = snaps[k]
        assert writes > 0, f"tick {k}: the sound update wrote no APU register"
        assert snap != snaps[k - 1][0], f"tick {k}: the APU registers did not change"
    # every one of the four melodic channels played: each register block took several different values
    for n, name in enumerate(("pulse 1", "pulse 2", "triangle", "noise")):
        values = {channel(snaps[k][0], n) for k in range(FIRST, LAST + 1)}
        assert len(values) >= 2, f"{name} never changed ({values})"
    # the track loops: the APU state repeats after one loop
    for k in range(FIRST, FIRST + LOOP_FRAMES):
        assert snaps[k][0] == snaps[k + LOOP_FRAMES][0], f"the loop is not {LOOP_FRAMES} frames long at tick {k}"
    assert int(result.info["update_count"]) >= 640


def test_ten_seconds_replay_gives_identical_apu_registers(built):
    first, _ = ten_seconds(built)
    second, _ = ten_seconds(built)
    assert first == second


# ---- a sound effect takes over its own channel only; the music resumes where it would have been ----
SFX_AT = 100                 # the tick on which the effect starts
SFX_RUN = r"""
local MODE = "@MODE@"
at_frame(10, function() wr8("t_frame_mode", 1) end)
on_exec("audio_update_end", function()
  if MODE == "sfx" and rd16("audio_ticks") == @SFX_AT@ - 1 then wr8("audio_sfx_stream", 0); wr8("audio_sfx_req", 1) end
end)
at_frame(560, function()
  expect_eq("the engine ran once per NMI, with no skipped or doubled tick", tick_errors, 0)
  expect_eq("the effect request was taken", rd8("audio_sfx_req"), 0)
  expect_eq("no NMI saw the wrong bank at $A000", rd8("nmi_errors"), 0)
  dump(60, 520)
  finish()
end)
""".replace("@SFX_AT@", str(SFX_AT))


def run_sfx(built, mode, result_out=None):
    result = run_ticks(built, SFX_RUN.replace("@MODE@", mode))
    assert result.ok, (result.failed, result.output[-1500:])
    if result_out is not None:
        result_out.append(result)
    return parse_snaps(result)


def test_a_sound_effect_mutes_only_its_own_channel_and_the_music_resumes_without_restarting(built):
    base, sfx = run_sfx(built, "base"), run_sfx(built, "sfx")
    ticks = sorted(base)
    assert ticks == sorted(sfx) and len(ticks) > 400
    # before the request the two runs are identical
    assert all(base[k] == sfx[k] for k in ticks if k < SFX_AT)
    # the effect is audible: pulse 2 differs from the music for a while, starting on the tick of the request
    taken = [k for k in ticks if channel(sfx[k][0], 1) != channel(base[k][0], 1)]
    assert taken and taken[0] == SFX_AT, taken[:5]
    assert 20 <= len(taken) <= 80, len(taken)
    assert channel(sfx[SFX_AT][0], 1)[:2] == "BF"                  # the effect's first volume write ($4004)
    assert channel(base[SFX_AT][0], 1)[:2] != "BF"
    # the other channels never notice it: pulse 1, triangle and noise are the music's, tick for tick (see same_sound)
    for k in ticks:
        for n in (0, 2, 3):
            assert same_sound(channel(sfx[k][0], n), channel(base[k][0], n), n), (k, n)
    # pulse 1 and the triangle are exactly the music's, and so is the noise whenever it makes a sound
    for k in ticks:
        for n in (0, 2):
            assert channel(sfx[k][0], n) == channel(base[k][0], n), (k, n)
    # the music resumes without restarting: once the effect has ended, pulse 2 equals the uninterrupted music again
    end = taken[-1]
    assert end < ticks[-1] - 100
    assert all(sfx[k][0] == base[k][0] for k in ticks if k > end), "pulse 2 did not return to the music"


def test_the_sound_update_cycles_with_and_without_an_effect(built):
    """Cost of the engine per tick: the music alone, and the same ticks with an effect running (reported in cpu-budget.md)."""
    runs = []
    run_sfx(built, "base", runs)
    run_sfx(built, "sfx", runs)
    base, sfx = update_cycles(runs[0]), update_cycles(runs[1])
    during = [k for k in range(SFX_AT, SFX_AT + 28)]
    extra = [sfx[k] - base[k] for k in during]
    print("update cycles, music alone: min", min(base.values()), "max", max(base.values()),
          "| with the effect on 28 ticks: extra min", min(extra), "max", max(extra), "| max with effect", max(sfx.values()))
    assert max(extra) > 0, "an effect costs no cycles?"
    assert all(base[k] == sfx[k] for k in base if k < SFX_AT)          # the cost is deterministic
    assert max(sfx.values()) < 4000


def test_a_sound_effect_run_replays_identically(built):
    assert run_sfx(built, "sfx") == run_sfx(built, "sfx")


# ---- the main loop switches the song through the mailbox (R46.2, R46.3): in effect on the next NMI ----
MUSIC_AT = 137               # the tick on which the request is taken (in the middle of a note)
MUSIC_RUN = r"""
at_frame(10, function() wr8("t_frame_mode", 1) end)
on_exec("audio_update_end", function()
  if rd16("audio_ticks") == @AT@ - 1 then wr8("audio_music_req", 1) end         -- song 0 again, from its start
end)
at_frame(400, function()
  expect_eq("the engine ran once per NMI, with no skipped or doubled tick", tick_errors, 0)
  expect_eq("the music request was taken", rd8("audio_music_req"), 0)
  dump(10, 380)
  finish()
end)
""".replace("@AT@", str(MUSIC_AT))


def test_a_music_request_switches_the_song_on_the_next_nmi(built):
    result = run_ticks(built, MUSIC_RUN)
    assert result.ok, (result.failed, result.output[-1500:])
    snaps = parse_snaps(result)
    base = run_sfx(built, "base")
    # before the request the music is the uninterrupted music; after it the song starts again from its first tick
    assert all(snaps[k] == base[k] for k in range(60, MUSIC_AT))
    assert any(snaps[k] != base[k] for k in range(MUSIC_AT, MUSIC_AT + 60)), "the request changed nothing"
    for j in range(10, MUSIC_AT):    # (the first ticks of a start differ: the registers still hold the values of the initialisation)
        assert snaps[MUSIC_AT + j][0] == snaps[j][0], f"tick {MUSIC_AT + j} is not tick {j} of the song"


# ---- a lag frame neither skips nor doubles a sound tick ----
LAG_RUN = r"""
local MODE = "@MODE@"
at_frame(10, function() wr8("t_frame_mode", 1) end)
local lag_nmis, lag_updates = 0, 0
on_exec("nmi_audio_call", function() if rd8("lag_flag") == 1 then lag_updates = lag_updates + 1 end end)
on_frame(function(f)
  if MODE == "lag" and f == 100 then wr16("t_delay", 3000) end        -- the main loop overruns its frame
  if MODE == "lag" and f == 160 then wr16("t_delay", 0) end
  if MODE == "lag" and f == 300 then wr16("t_delay", 3000) end
  if MODE == "lag" and f == 303 then wr16("t_delay", 0) end
end)
at_frame(560, function()
  expect_eq("the engine ran once per NMI, with no skipped or doubled tick", tick_errors, 0)
  info("lag_count", rd8("lag_count")); info("lag_updates", lag_updates)
  dump(40, 520)
  finish()
end)
"""


def run_lag(built, mode):
    result = run_ticks(built, LAG_RUN.replace("@MODE@", mode))
    assert result.ok, (result.failed, result.output[-1500:])
    return parse_snaps(result), result


def test_a_forced_lag_frame_neither_skips_nor_doubles_a_sound_tick(built):
    base, base_result = run_lag(built, "base")
    lag, lag_result = run_lag(built, "lag")
    assert int(base_result.info["lag_count"]) == 0
    assert int(lag_result.info["lag_count"]) >= 5, "the delay did not cause lag frames"
    assert int(lag_result.info["lag_updates"]) >= 5, "no sound update ran on a lag frame"
    assert base == lag, "the music differs when the frames lag"


# ---- bank state after every NMI, with a main-loop bank switch in progress when the NMI fires ----
BANKS = r"""
-- no t_frame_mode: the ROM stays in its bank stress loop, switching R6 and R7 continuously (task 1.2)
local entry, n, mid, bad_ram, bad_hw, bad_map, mapped = nil, 0, 0, 0, 0, 0, 0
local first_bad = nil
local function note(what, detail) if not first_bad then first_bad = what .. ": " .. detail end end
on_exec("nmi", function()
  local st = emu.getState()
  entry = { sel = rd8("mmc3_select"), r6 = rd8("bank_r6"), r7 = rd8("bank_r7"),
            hw_cur = st["mapper.currentRegister"], hw6 = st["mapper.registers6"], hw7 = st["mapper.registers7"] }
  n = n + 1
  -- a switch was in progress when the interrupt came: the RAM copy and the register disagree
  if entry.hw_cur ~= (entry.sel & 7) or entry.hw6 ~= entry.r6 or entry.hw7 ~= entry.r7 then mid = mid + 1 end
end)
on_exec("audio_update_begin", function()
  local st = emu.getState()
  if st["mapper.registers7"] ~= @MUSIC_BANK@ then bad_map = bad_map + 1; note("music bank", "R7 = " .. st["mapper.registers7"]) end
  mapped = mapped + 1
end)
on_exec("nmi_end", function()
  if entry == nil then return end
  local st = emu.getState()
  if rd8("mmc3_select") ~= entry.sel or rd8("bank_r6") ~= entry.r6 or rd8("bank_r7") ~= entry.r7 then
    bad_ram = bad_ram + 1; note("RAM copy", string.format("sel %d->%d r6 %d->%d r7 %d->%d", entry.sel, rd8("mmc3_select"),
        entry.r6, rd8("bank_r6"), entry.r7, rd8("bank_r7")))
  end
  -- the registers: select as the RAM copy says, R7 as the RAM copy says, R6 untouched
  if st["mapper.currentRegister"] ~= (entry.sel & 7) or st["mapper.registers7"] ~= entry.r7 or st["mapper.registers6"] ~= entry.hw6 then
    bad_hw = bad_hw + 1
    note("registers", string.format("select %d (want %d) R7 %d (want %d) R6 %d (want %d)", st["mapper.currentRegister"],
        entry.sel & 7, st["mapper.registers7"], entry.r7, st["mapper.registers6"], entry.hw6))
  end
end)
at_frame(@FRAMES@, function()
  expect_true("NMIs ran on every frame", n >= @FRAMES@ - 5, "NMIs " .. n)
  expect_true("a bank switch was in progress when the NMI fired, on many frames", mid >= 20, "only " .. mid)
  expect_eq("the music bank is mapped at $A000 while the sound engine runs", bad_map, 0)
  expect_eq("RAM copy of the bank state is the same after every NMI", bad_ram, 0)
  expect_eq("select value and both windows are as the interrupted code left them", bad_hw, 0)
  expect_eq("the NMI never saw the wrong bank at $A000", rd8("nmi_errors"), 0)
  expect_eq("the main loop never saw the wrong bank", rd8("t_errors"), 0)
  expect_true("the main loop kept switching", rd16("t_iters") > 1000, "iterations " .. rd16("t_iters"))
  expect_eq("the engine ran once per NMI, with no skipped or doubled tick", tick_errors, 0)
  info("nmis", n); info("nmis_during_a_switch", mid); info("updates", mapped); info("first_problem", first_bad or "none")
  finish()
end)
""".replace("@MUSIC_BANK@", str(MUSIC_BANK))


def run_banks(rom_sym, frames=1200):
    rom, sym = rom_sym
    body = TICKS.replace("@APU@", APU_LOG) + BANKS.replace("@FRAMES@", str(frames))
    return run_rom(rom, sym, body, timeout_s=180)


def test_bank_state_is_correct_after_every_nmi_with_a_switch_in_progress(built):
    result = run_banks(built)
    assert result.ok, (result.failed, result.info.get("first_problem"), result.output[-1500:])
    print("NMIs during a bank switch:", result.info["nmis_during_a_switch"], "of", result.info["nmis"])


def test_a_sound_update_that_does_not_restore_the_bank_is_caught(tmp_path, monkeypatch):
    rom_sym = build_with(tmp_path, monkeypatch, ("audio.s", "    pla\n    jsr mmc3_set_r7         ; restore R7",
                                                 "    pla                     ; fault: R7 not restored"))
    result = run_banks(rom_sym)
    assert any("same after every NMI" in f or "interrupted code left them" in f or "wrong bank" in f
               for f in result.failed), result.failed


def test_a_sound_update_that_does_not_restore_the_select_value_is_caught(tmp_path, monkeypatch):
    rom_sym = build_with(tmp_path, monkeypatch, ("audio.s", "    sta _mmc3_select        ; restore the select value\n    sta $8000\n",
                                                 "    sta _mmc3_select\n"))
    result = run_banks(rom_sym)
    assert not result.ok
    assert any("interrupted code left them" in f or "wrong bank" in f for f in result.failed), result.failed


# ---- the NMI with the sound update: IRQs masked, PPU work first, ends before the split IRQ is due ----
# The Lua below is added to the worst-case Room scripts of tasks 2.4 and 2.5 (a Streaming column or row and a full generic
# PPU buffer in every frame). It also attaches the PPU scroll check (task 2.6), so the split still lands on scanline 30
# with its write window unchanged.
MARGIN_MIN = 400             # cycles that the NMI must end before the split IRQ is due, at least (measured margin: see the guide)
NMI_TIMING = r"""
@SCROLL@
local SC = scroll_check{ irq_line = @LINE@, last_hud_line = 31, hud_r0 = 0, area_r0 = 4, area_r1 = 6, camera = "symbols",
                        active = function() return frame_number() >= 30 end }
local NT = { frames = 0, nmi_max = 0, ppu_end_max = 0, sound_max = 0, sound_min = 1e9, update_max = 0, update_min = 1e9,
             margin_min = 1e9, due_min = 1e9, due_max = 0, ps_bad = 0, order_bad = 0, first_order = nil, stack_max = 0, upd_t0 = 0 }
local t0, ppu_done, split_done, sound_t0 = 0, false, false, 0
local CPUMEM, paint = emu.memType.nesMemory, 0x5A
on_exec("nmi", function()
  t0 = cycles(); ppu_done = false; split_done = false
  -- paint the free part of the hardware stack, to find how deep the NMI (with the sound engine) goes
  paint = (paint == 0x5A) and 0xA5 or 0x5A
  local sp = emu.getState()["cpu.sp"]
  for a = 0x100, 0x100 + sp - 1 do emu.write(a, paint, CPUMEM) end
end)
on_exec("nmi_ppu_done", function() ppu_done = true end)
on_exec("split_nmi_done", function()
  split_done = true
  if frame_number() >= 30 then NT.ppu_end_max = math.max(NT.ppu_end_max, cycles() - t0) end
end)
on_exec("nmi_audio_call", function()
  sound_t0 = cycles()
  if frame_number() < 30 then return end
  -- the PPU writes (OAM DMA, flush, registers, HUD scroll, CHR, IRQ latch) come first
  if (rd8("lag_flag") == 0 and not ppu_done) or (rd8("split_enable") ~= 0 and not split_done) then
    NT.order_bad = NT.order_bad + 1
    NT.first_order = NT.first_order or ("sound update at cycle " .. (cycles() - t0))
  end
end)
on_exec("audio_update_begin", function() NT.upd_t0 = cycles() end)
on_exec("audio_update_end", function()
  if frame_number() < 30 then return end
  local d = cycles() - NT.upd_t0
  NT.update_max, NT.update_min = math.max(NT.update_max, d), math.min(NT.update_min, d)
end)
on_exec("nmi_audio_done", function()
  if frame_number() < 30 then return end
  local d = cycles() - sound_t0
  NT.sound_max, NT.sound_min = math.max(NT.sound_max, d), math.min(NT.sound_min, d)
end)
on_exec("nmi_end", function()
  if frame_number() < 30 then return end
  local st = emu.getState()
  local low = 0x100
  while low < 0x200 and emu.read(low, CPUMEM) == paint do low = low + 1 end
  NT.stack_max = math.max(NT.stack_max, 0x200 - low)                       -- bytes of hardware stack used at the deepest point
  NT.frames = NT.frames + 1
  if st["cpu.ps"] & 4 == 0 then NT.ps_bad = NT.ps_bad + 1 end              -- the I flag is set by the interrupt and never cleared
  local len = cycles() - t0
  NT.nmi_max = math.max(NT.nmi_max, len)
  -- where the PPU is when the NMI ends, and how far that is from the dot where the split IRQ is due
  local s = st["ppu.scanline"]
  if s < 0 then s = s + 262 end
  local lin = (s >= 241) and (s - 262) or s                                -- lines relative to the start of the next frame
  local dots_left = @LINE@ * 341 + 260 - (lin * 341 + st["ppu.cycle"])      -- the counter reaches 0 on dot 260 of the IRQ line
  local margin = dots_left // 3
  NT.margin_min = math.min(NT.margin_min, margin)
  NT.due_min, NT.due_max = math.min(NT.due_min, len + margin), math.max(NT.due_max, len + margin)
end)
@SFX@
at_frame(399, function()
  SC.report(expect_true)
  expect_eq("the engine ran once per NMI, with no skipped or doubled tick", tick_errors, 0)
  expect_eq("the NMI runs with IRQs masked from its first to its last instruction", NT.ps_bad, 0)
  expect_true("PPU writes and OAM DMA come before the sound update", NT.order_bad == 0, NT.first_order or "")
  expect_true("the PPU work of the NMI ends inside vblank (2273 cycles)", NT.ppu_end_max < 2273, "cycles " .. NT.ppu_end_max)
  expect_true("the NMI ends before the split IRQ is due, with at least @MARGIN@ cycles to spare", NT.margin_min >= @MARGIN@,
              "margin " .. NT.margin_min)
  expect_eq("no lag frames", rd8("lag_count"), 0)
  expect_true("hardware stack stays within 64 bytes (design 3.2)", NT.stack_max <= 64, "bytes " .. NT.stack_max)
  info("nmi_cycles_max", NT.nmi_max); info("ppu_work_cycles_max", NT.ppu_end_max)
  info("sound_call_cycles_max", NT.sound_max); info("sound_call_cycles_min", NT.sound_min)
  info("update_cycles_max", NT.update_max); info("update_cycles_min", NT.update_min)
  info("margin_min", NT.margin_min); info("irq_due_after_nmi_start_min", NT.due_min); info("irq_due_after_nmi_start_max", NT.due_max)
  info("stack_bytes_max", NT.stack_max); info("frames_checked", NT.frames)
  info("window_first_dot_min", SC.stats.first_dot_min); info("window_first_dot_max", SC.stats.first_dot_max)
  info("second_dot_min", SC.stats.second_dot_min); info("second_dot_max", SC.stats.second_dot_max)
  info("scroll_frames_checked", SC.stats.frames)
  info("split_latch", rd8("split_const_latch")); info("split_delay", rd8("split_const_delay"))
end)
""".replace("@LINE@", str(SPLIT_IRQ_LINE)).replace("@MARGIN@", str(MARGIN_MIN))


# Two effects at once, one on each stream, running across the tick where all four music channels start a note (the loop
# boundary, tick 240): the most that the engine configuration can run in one update (R46.6, R46.9).
TWO_EFFECTS = r"""
on_exec("audio_update_end", function()
  local k = rd16("audio_ticks")
  if k >= 40 and k % 240 == 236 then wr8("audio_sfx_stream", 0); wr8("audio_sfx_req", 1) end
  if k >= 40 and k % 240 == 237 then wr8("audio_sfx_stream", 15); wr8("audio_sfx_req", 1) end
end)
"""


def timing_script(room, effects=False):
    mod = horizontal if room == "horizontal" else vertical
    budget = mod.BUDGET.replace("@VBLANK@", str(VBLANK_CYCLES))
    nmi = NMI_TIMING.replace("@SCROLL@", SCROLL_CHECK).replace("@SFX@", TWO_EFFECTS if effects else "")
    return TICKS.replace("@APU@", APU_LOG) + nmi + budget


def run_timing(rom_sym, room, effects=False):
    rom, sym = rom_sym
    return run_rom(rom, sym, timing_script(room, effects), timeout_s=180)


@pytest.fixture(scope="module", params=[("horizontal", False), ("vertical", False), ("horizontal", True), ("vertical", True)],
                ids=["horizontal", "vertical", "horizontal-two-effects", "vertical-two-effects"])
def timing(request, built):
    room, effects = request.param
    result = run_timing(built, room, effects)
    result.info["case"] = room + ("-two-effects" if effects else "")
    return room, result


def test_nmi_with_sound_ends_before_the_split_irq_with_irqs_masked_and_the_split_unchanged(timing):
    room, result = timing
    assert result.ok, (result.failed, result.output[-1500:])
    info = result.info
    assert int(info["frames_checked"]) >= 360
    assert int(info["scroll_frames_checked"]) >= 360
    assert int(info["margin_min"]) >= MARGIN_MIN
    # the write window of the split: task 2.3 measured the first write on dots 259 to 270 and found it legal from dot 248 to dot 284.
    # With the main loop running other code when the IRQ arrives the jitter is a few dots wider; the constants are unchanged.
    assert 248 <= int(info["window_first_dot_min"]) and int(info["window_first_dot_max"]) <= 284
    assert (int(info["split_latch"]), int(info["split_delay"])) == (31, 5)
    if room == "vertical":
        assert 257 - 9 <= int(info["second_dot_min"]) and int(info["second_dot_max"]) + 12 < 321
    print(f"{info['case']}: worst NMI with a {'column' if room == 'horizontal' else 'row'} and a full generic queue:",
          {k: info[k] for k in ("nmi_cycles_max", "ppu_work_cycles_max", "sound_call_cycles_max", "update_cycles_max",
                                "update_cycles_min", "margin_min", "irq_due_after_nmi_start_min",
                                "irq_due_after_nmi_start_max", "stack_bytes_max", "window_first_dot_min",
                                "window_first_dot_max")})


def test_the_ppu_work_ends_inside_vblank_before_the_sound_update(timing):
    room, result = timing
    assert result.ok, result.failed
    assert int(result.info["ppu_work_cycles_max"]) < VBLANK_CYCLES
    # the sound call is the last thing the NMI does before its own bookkeeping, so it starts after the PPU work
    assert int(result.info["nmi_cycles_max"]) > int(result.info["ppu_work_cycles_max"]) + int(result.info["update_cycles_min"])


def test_the_nmi_with_sound_replays_identically(built):
    first, second = run_timing(built, "horizontal"), run_timing(built, "horizontal")
    for key in ("nmi_cycles_max", "update_cycles_max", "margin_min", "irq_due_after_nmi_start_min"):
        assert first.info[key] == second.info[key], key


# ---- negative controls ----

def test_a_sound_update_placed_before_the_ppu_flush_is_caught(tmp_path, monkeypatch):
    rom_sym = build_with(tmp_path, monkeypatch,
                         ("crt0.s", "nmi_audio_call:\n    jsr audio_nmi           ; Sound_Engine update, music bank mapped and restored (task 3.1)\nnmi_audio_done:\n", ""),
                         ("crt0.s", "    lda _main_waiting\n    beq nmi_lag",
                          "nmi_audio_call:\n    jsr audio_nmi\nnmi_audio_done:\n    lda _main_waiting\n    beq nmi_lag"))
    result = run_timing(rom_sym, "horizontal")
    assert not result.ok
    assert any("PPU writes and OAM DMA come before the sound update" in f for f in result.failed), result.failed


def test_an_nmi_that_unmasks_irqs_is_caught(tmp_path, monkeypatch):
    rom_sym = build_with(tmp_path, monkeypatch, ("audio.s", "audio_update_begin:\n", "audio_update_begin:\n    cli\n"))
    result = run_timing(rom_sym, "horizontal")
    assert not result.ok
    assert any("IRQs masked" in f for f in result.failed), result.failed


def test_a_sound_update_that_runs_twice_is_caught(tmp_path, monkeypatch):
    rom_sym = build_with(tmp_path, monkeypatch, ("audio.s", "    jsr famistudio_update\naudio_update_end:",
                                                 "    jsr famistudio_update\n    jsr famistudio_update\naudio_update_end:"))
    result = run_timing(rom_sym, "horizontal")
    assert not result.ok
    assert any("skipped or doubled" in f for f in result.failed), result.failed
