"""Task 13A.13 part C2: the Tile_Animation in a running ROM (R10.27 to R10.29; engine/src/rload.c `anim_tick`, `set_area_banks`), games/anim_demo built with `nesbuild build games/anim_demo --anim-tiles`
(the tour code base: `tour_run` calls `anim_tick` once per main-loop pass).
Two Areas: Harbor (Rooms dock and quay; 4 frames, frame_time 8) and Forge (Room forge; 3 frames, frame_time 20). One recording drives the animated ROM: the Player walks east out of the dock
(Transition_Scroll into the quay), straight back (Transition_Scroll into the dock), pauses with START and resumes, walks to the Door `gate` and presses up (Fade_Transition with the Area_Intro into Forge),
then stands in Forge. A Lua script logs every frame (area_r1, anim_timer, ph_paused, the Room, the Area, the fade phase, the lag flag at the end of the frame's logic) and, from two hooks at the
end of the Playfield bank write (`irq_window_end`) and at the HUD bank write (`split_nmi_done`), the MMC3 registers R0 and R1 as the PPU sees them, and the 2,048 bytes the PPU reads at $0800 to $0FFF
(pattern Tiles 128 to 255, through R1) at every change of R1. A third hook measures the cycles of each call of `anim_tick` (entry to the instruction after the `jsr`, plus the 6 cycles of the `jsr`).
Expected values come from the project files: the Tile bytes are encoded here from the PNG indices (`encode` of test_area_chr_banks.py, the pixel value & 3), the banks from the build's `area_chr_table`.
The Area without animation: the same recording on a copy of games/anim_demo whose Area Forge has no `tile_animation` (written in the test's temporary directory; anim_demo itself is not changed).
Message_Screen (the last test): anim_demo has no Message_Screen, so a copy of games/message_demo (temporary directory) gets a tile_animation in its Area and is built with `--message`; the hold is checked there.
Long tests: none (three runs, a few seconds each)."""
from __future__ import annotations
import re
import shutil
import statistics
from pathlib import Path
import pytest
import yaml
from PIL import Image
from harness import load_symbols, run_rom
from nesbuild.build import build_project
from test_area_chr_banks import encode
REPO = Path(__file__).resolve().parents[2]
DEMO = REPO / "games" / "anim_demo"
emulator = pytest.mark.emulator
RIGHT, LEFT, UP, START = 0x01, 0x02, 0x08, 0x10
BOOT = 40                                   # frames before the first input
EAST, BACK, PAUSE_ON, PAUSE_LEN, GATE_WALK, FORGE_FRAMES = 190, 112, 1, 40, 20, 520
PADS = ([0] * BOOT + [RIGHT] * EAST + [LEFT] * BACK + [0] * 6 + [START] * PAUSE_ON + [0] * PAUSE_LEN + [START] + [0] * GATE_WALK + [UP] * 3 + [0] * FORGE_FRAMES)
HARBOR, FORGE = 0, 1
NMI_INTERVAL = 29780
TICK_PAUSED, TICK_WAIT, TICK_STEP = 19, 37, 69          # the counted cycles of engine/docs/cpu-budget.md, "Tile_Animation tick" (+1 for a table read across a page)
LUA = r"""
local log, regs, hud, lagl, ticks, fcyc = {}, {}, {}, {}, {}, {}
local prev1, npat = nil, 0
local tick_t, tick_in, ret_hooked, began = nil, nil, false, nil
local function key() return frame_number() + 1 end                    -- the frame in progress, numbered like the on_frame argument
on_exec("frame_begin", function() began = cycles() end)
on_exec("frame_end", function()
  lagl[#lagl + 1] = key() .. ":" .. ((emu.read(sym("lag_flag"), CPU) ~= 0) and "1" or "0")
  if began then fcyc[#fcyc + 1] = key() .. ":" .. (cycles() - began); began = nil end
end)
on_exec("irq_window_end", function()
  local st = emu.getState()
  local r0, r1 = st["mapper.registers0"], st["mapper.registers1"]
  regs[#regs + 1] = key() .. ":" .. r0 .. ":" .. r1
  if r1 ~= prev1 then
    local t = {}
    for a = 0x0800, 0x0FFF do t[#t + 1] = string.format("%02x", ppu_read(a)) end
    npat = npat + 1
    info("pat" .. npat, key() .. "," .. r0 .. "," .. r1 .. "," .. table.concat(t))
  end
  prev1 = r1
end)
on_exec("split_nmi_done", function() hud[#hud + 1] = key() .. ":" .. emu.getState()["mapper.registers0"] end)
on_exec("anim_tick", function()
  local sp = emu.getState()["cpu.sp"]
  tick_t, tick_in = cycles(), rd8("anim_timer") .. ":" .. rd8("area_r1") .. ":" .. rd8("ph_paused")
  if not ret_hooked then                                                -- the one caller (tour_run): hook the instruction after its jsr
    ret_hooked = true
    local ret = emu.read(0x100 + sp + 1, CPU) + emu.read(0x100 + sp + 2, CPU) * 256 + 1
    emu.addMemoryCallback(function()
      if tick_t then
        ticks[#ticks + 1] = key() .. ":" .. (cycles() - tick_t + 6) .. ":" .. tick_in .. ":" .. rd8("anim_timer") .. ":" .. rd8("area_r1")
        tick_t = nil
      end
    end, emu.callbackType.exec, ret)
  end
end)
on_frame(function(f)
  log[#log + 1] = string.format("%d,%d,%d,%d,%d,%d,%d,%d,%d", rd8("area_r1"), rd8("anim_timer"), rd8("ph_paused"), rd8("rl_index"), rd8("rl_area"), rd8("fd_phase"), rd8("tf_mode"), rd8("ph_state"), rd16(sym("ph_x") + 1))
  if f == #REC then
    info("log", table.concat(log, ";"))
    info("regs", table.concat(regs, ";"))
    info("hud", table.concat(hud, ";"))
    info("lag", table.concat(lagl, ";"))
    info("ticks", table.concat(ticks, ";"))
    info("fcyc", table.concat(fcyc, ";"))
    info("npat", npat)
    finish()
    return true
  end
end)
"""
def png_tiles(path, rows=None):
    """The CHR bytes of the Tiles of an indexed PNG (16 Tiles a row, in row order, the pixel value & 3), `rows` = (first Tile row, count)."""
    im = Image.open(path)
    assert im.mode == "P", (path, im.mode)
    px = im.load()
    cols = im.width // 8
    first, count = rows or (0, im.height // 8)
    return encode(count * cols, lambda t, x, y: px[(t % cols) * 8 + x, (first + t // cols) * 8 + y] & 3)
def area_frames(project, area):
    """The 2,048 bytes of every frame of an Area: frame 0 is Tiles 128 to 255 of the tileset (Tile rows 8 to 15), then the PNG of each listed frame (128 x 64 pixels)."""
    a = {a["name"]: a for a in yaml.safe_load((project / "config" / "areas.yaml").read_text())["areas"]}[area]
    frames = [png_tiles(project / a["tileset"], (8, 8))] + [png_tiles(project / f) for f in a["tile_animation"]["frames"]]
    assert all(len(f) == 2048 for f in frames)
    return frames
def chr_rows(out):
    """The rows of the build's area_chr_table: (R0 bank, sprite window base, frame count, frame_time) per Area."""
    t = (out / "data" / "area_chr_table.bin").read_bytes()
    return [tuple(t[i:i + 4]) for i in range(0, len(t), 4)]
def keyed(text, parts=1):
    """'f:a:b;f:a:b' -> {f: (a, b)} (a single value when parts is 1)."""
    out = {}
    for item in text.split(";"):
        f, *rest = (int(v) for v in item.split(":"))
        out[f] = rest[0] if parts == 1 else tuple(rest)
    return out
def play(out, name):
    rom, sym = out / f"{name}.nes", load_symbols(out / f"{name}.lbl")
    result = run_rom(rom, sym, LUA, recording=PADS, timeout_s=200, allow_lag=True)      # the lag is checked below, from the boot frames on (the boot frames load the Room)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-800:])
    keys = ("r1", "timer", "paused", "room", "area", "phase", "tf", "state", "x")
    frames = {i + 1: dict(zip(keys, map(int, row.split(",")))) for i, row in enumerate(result.info["log"].split(";"))}
    pats = []
    for i in range(1, int(result.info["npat"]) + 1):
        n, r0, r1, data = result.info[f"pat{i}"].split(",")
        pats.append(dict(n=int(n), r0=int(r0), r1=int(r1), data=bytes.fromhex(data)))
    ticks = [tuple(int(v) for v in t.split(":")) for t in result.info["ticks"].split(";")]         # frame, cycles, timer in, R1 in, paused, timer out, R1 out
    return dict(frames=frames, regs=keyed(result.info["regs"], 2), hud=keyed(result.info["hud"]), lag=keyed(result.info["lag"]), fcyc=keyed(result.info["fcyc"]), pats=pats, ticks=ticks)
def build_and_play(game, root):
    assert build_project(game, root / "build", anim_tiles=True) == 0
    out = root / "build" / f"{game.name}-animtiles"
    run = play(out, f"{game.name}-animtiles")
    run["rows"] = chr_rows(out)
    return run
@pytest.fixture(scope="module")
def anim(tmp_path_factory):
    return build_and_play(DEMO, tmp_path_factory.mktemp("anim_tiles"))
@pytest.fixture(scope="module")
def plain(tmp_path_factory):
    """The same recording on a copy of anim_demo whose Forge has no tile_animation (Harbor unchanged)."""
    root = tmp_path_factory.mktemp("anim_tiles_plain")
    game = root / "anim_demo"
    shutil.copytree(DEMO, game)
    text = (game / "config" / "areas.yaml").read_text()
    stripped = re.sub(r"(  - name: Forge\n(?:    (?!tile_animation)[^\n]*\n)*)    tile_animation:\n      frames:[^\n]*\n      frame_time:[^\n]*\n", r"\1", text)
    assert stripped != text and stripped.count("tile_animation:") == text.count("tile_animation:") - 1
    (game / "config" / "areas.yaml").write_text(stripped)
    return build_and_play(game, root)
def runs(values):
    """[(value, length)] of consecutive equal values."""
    out = []
    for v in values:
        if out and out[-1][0] == v:
            out[-1][1] += 1
        else:
            out.append([v, 1])
    return [(v, n) for v, n in out]
def steady(run, area):
    """The frames after the boot in the Area with the fade phase 0 (a Transition_Scroll frame is steady; the Area_Intro and the fades are not)."""
    return [f for f, v in sorted(run["frames"].items()) if f > BOOT and v["area"] == area and v["phase"] == 0]
def paused_frames(run):
    return [f for f, v in sorted(run["frames"].items()) if v["paused"]]
def check_sequence(values, first_r1, count, frame_time, loops=2, from_zero=True):
    """values: the R1 of consecutive frames. The first run is frame 0, every complete run lasts frame_time frames, the frames come in order and wrap to 0, for at least `loops` loops."""
    rs = runs(values)
    seq = [(v - first_r1) // 2 for v, _ in rs]
    assert all((v - first_r1) % 2 == 0 for v, _ in rs) and (seq[0] == 0 or not from_zero), (rs, seq)
    assert all(seq[i + 1] == (seq[i] + 1) % count for i in range(len(seq) - 1)), seq
    assert len(rs) >= loops * count, (len(rs), seq)                                   # two loops of frames shown (the last run may be cut short by the end of the span)
    assert all(n == frame_time for _, n in rs[1:-1]) and rs[0][1] <= frame_time and rs[-1][1] <= frame_time, rs
def harbor_before_pause(run):
    p0 = paused_frames(run)[0]
    return [f for f in steady(run, HARBOR) if f < p0]
@emulator
def test_the_area_chr_table_rows_of_the_demo_hold_the_frame_counts_and_times(anim):
    (h_r0, _, h_n, h_t), (f_r0, _, f_n, f_t) = anim["rows"]
    assert (h_n, h_t, f_n, f_t) == (4, 8, 3, 20) and h_r0 % 2 == 0 and f_r0 % 2 == 0 and f_r0 >= h_r0 + 2 + 2 * h_n
@emulator
def test_r1_follows_the_frames_0_1_2_3_for_at_least_two_loops_at_frame_time_8_in_harbor(anim):
    (h_r0, _, h_n, h_t), _ = anim["rows"]
    span = harbor_before_pause(anim)
    assert len(span) >= 4 * h_n * h_t and span == list(range(span[0], span[-1] + 1))      # contiguous: the walk through dock, quay and dock again
    check_sequence([anim["regs"][f][1] for f in span], h_r0 + 2, h_n, h_t, from_zero=False)      # R1 as the PPU sees it at the end of the Playfield bank write (the span starts after the boot, mid-sequence)
    loaded = next(f for f in sorted(anim["frames"]) if anim["frames"][f]["r1"])           # the frame of the Direct_Load (area_r1 is 0 before it)
    check_sequence([anim["frames"][f]["r1"] for f in range(loaded, span[-1] + 1)], h_r0 + 2, h_n, h_t)  # area_r1, the Engine's shadow, from the first frame of the Area (frame 0) on
    assert len(runs([anim["regs"][f][1] for f in span])) >= 2 * h_n + 1
@emulator
def test_r0_and_the_hud_bank_never_change_in_the_playfield_part_of_a_steady_frame(anim):
    (h_r0, *_), (f_r0, *_) = anim["rows"]
    harbor, forge = steady(anim, HARBOR), steady(anim, FORGE)
    assert len(harbor) > 340 and len(forge) > 150
    assert {anim["regs"][f][0] for f in harbor} == {h_r0} and {anim["regs"][f][0] for f in forge} == {f_r0}
    assert len(anim["hud"]) > 700 and set(anim["hud"].values()) == {0}                   # the HUD bank (bank 0) at split_nmi_done of every frame, the Area_Intro and the fades included
@emulator
def test_the_playfield_tiles_128_to_255_read_through_the_ppu_equal_each_frames_png_data(anim):
    (h_r0, _, h_n, _), (f_r0, _, f_n, _) = anim["rows"]
    harbor, forge = area_frames(DEMO, "Harbor"), area_frames(DEMO, "Forge")
    assert len(harbor) == h_n and len(forge) == f_n and len(set(harbor)) == h_n and len(set(forge)) == f_n     # the frames differ, so a wrong bank cannot pass
    seen = {HARBOR: set(), FORGE: set()}
    for p in anim["pats"]:
        for area, r0, frames in ((HARBOR, h_r0, harbor), (FORGE, f_r0, forge)):
            k = (p["r1"] - r0 - 2) // 2
            if p["r0"] == r0 and 0 <= k < len(frames):
                assert p["data"] == frames[k], (area, k, p["n"])
                seen[area].add(k)
    assert seen[HARBOR] == set(range(h_n)) and seen[FORGE] == set(range(f_n)), seen
    assert all(p["r0"] in (0, h_r0, f_r0) for p in anim["pats"])
@emulator
def test_a_transition_scroll_inside_harbor_keeps_the_animation_running(anim):
    (h_r0, _, h_n, h_t), _ = anim["rows"]
    fr = anim["frames"]
    scroll = [f for f, v in sorted(fr.items()) if v["tf"] == 1 and v["area"] == HARBOR]
    groups = [list(g) for g in _groups(scroll)]
    assert len(groups) == 2 and all(len(g) >= 56 for g in groups), [len(g) for g in groups]      # dock to quay, and quay to dock
    assert {fr[g[0]]["room"] for g in groups} == {1, 0}
    for g in groups:
        values = [anim["regs"][f][1] for f in g]
        assert len(runs(values)) - 1 >= len(g) // h_t - 1, (len(g), runs(values))                # a step every frame_time frames while the Rooms scroll
def _groups(frames):
    group = []
    for f in frames:
        if group and f != group[-1] + 1:
            yield group
            group = []
        group.append(f)
    if group:
        yield group
@emulator
def test_pause_holds_the_frame_and_the_timer_and_the_animation_goes_on_after_it(anim):
    (h_r0, _, h_n, h_t), _ = anim["rows"]
    fr = anim["frames"]
    paused = paused_frames(anim)
    p0, p1 = paused[0], paused[-1]
    assert paused == list(range(p0, p1 + 1)) and len(paused) >= PAUSE_LEN
    assert len({(fr[f]["r1"], fr[f]["timer"]) for f in paused}) == 1, "area_r1 and the timer hold"
    assert len({anim["regs"][f][1] for f in range(p0 + 1, p1 + 1)}) == 1, "R1 as the PPU sees it holds"
    held = fr[p0]["r1"]
    nxt = h_r0 + 2 + 2 * (((held - h_r0 - 2) // 2 + 1) % h_n)
    after = [fr[f]["r1"] for f in range(p1 + 1, p1 + 1 + 2 * h_t)]
    assert after[0] == held and nxt in after[:h_t], after                               # the timer goes on from where it stopped: the next frame comes within frame_time frames
    assert fr[p1 + 1]["timer"] == fr[p0]["timer"] - 1 or fr[p1 + 1]["timer"] == h_t
    resumed = [fr[f]["r1"] for f in range(p1 + 1, p1 + 1 + 3 * h_t + 1)]
    assert [n for _, n in runs(resumed)[1:-1]] == [h_t, h_t], resumed                  # the steps after the pause are frame_time apart again
@emulator
def test_a_fade_transition_into_forge_restarts_at_frame_0_with_forges_frame_time_and_3_frames(anim):
    (h_r0, *_), (f_r0, _, f_n, f_t) = anim["rows"]
    fr = anim["frames"]
    forge = [f for f, v in sorted(fr.items()) if v["area"] == FORGE]
    assert forge == list(range(forge[0], forge[-1] + 1)) and fr[forge[0] - 1]["area"] == HARBOR
    check_sequence([fr[f]["r1"] for f in forge], f_r0 + 2, f_n, f_t, loops=2)         # from the first frame of the Area: frame 0, then 1, 2, 0 ... every 20 frames
    assert fr[forge[0]]["r1"] == f_r0 + 2 and fr[forge[0]]["timer"] == f_t - 1       # the load reloads the timer; the same pass ticks once
    steady_forge = steady(anim, FORGE)
    check_sequence([anim["regs"][f][1] for f in steady_forge], f_r0 + 2, f_n, f_t, loops=2, from_zero=False)   # as the PPU sees it (steady frames start after the Area_Intro)
@emulator
def test_an_area_without_animation_keeps_r1_fixed(plain):
    (h_r0, _, h_n, h_t), (f_r0, _, f_n, f_t) = plain["rows"]
    assert (h_n, h_t, f_n, f_t) == (4, 8, 1, 0)
    idx = steady(plain, FORGE)
    assert len(idx) > 256                                                            # more than the 256 passes after which the tick rewrites R1 (the timer of an Area without animation wraps)
    assert {plain["regs"][f][1] for f in idx} == {f_r0 + 2} and {plain["frames"][f]["r1"] for f in idx} == {f_r0 + 2}
    assert {v["r1"] for f, v in plain["frames"].items() if v["area"] == FORGE} == {f_r0 + 2}
    assert {plain["regs"][f][0] for f in idx} == {f_r0}
    check_sequence([plain["regs"][f][1] for f in harbor_before_pause(plain)], h_r0 + 2, h_n, h_t, from_zero=False)    # Harbor still runs in this build
@emulator
def test_no_frame_lags_and_the_tick_costs_the_counted_cycles(anim):
    late = {f: v for f, v in anim["lag"].items() if f > BOOT}
    assert len(late) > 850 and not any(late.values()), [f for f, v in late.items() if v][:5]               # the lag flag at the end of every frame's logic, from the boot on
    kinds = {"paused": set(), "wait": set(), "step": set()}
    steps = []
    for f, cyc, t_in, r1_in, paused, t_out, r1_out in anim["ticks"]:
        kind = "paused" if paused else "step" if t_out > t_in else "wait"
        kinds[kind].add(cyc)
        if kind == "step":
            steps.append(f)
    assert len(anim["ticks"]) > 900
    assert kinds["paused"] <= {TICK_PAUSED, TICK_PAUSED + 1} and kinds["wait"] <= {TICK_WAIT, TICK_WAIT + 1} and kinds["step"] <= {TICK_STEP, TICK_STEP + 1, TICK_STEP + 2}, kinds
    assert len(steps) >= 40                                                          # the Harbor steps (about 40 before the pause) and the Forge steps
    assert max(anim["fcyc"][f] for f in steps if f > BOOT) < NMI_INTERVAL
    # a frame with the Player standing (no transition, no input effect): the whole frame's logic costs the 32 cycles more that the step costs over a pass without one (69 - 37)
    fr = anim["frames"]
    idle = {"step": [], "wait": []}
    for f, cyc, t_in, r1_in, paused, t_out, r1_out in anim["ticks"]:
        v = fr[f]
        if not paused and f > BOOT and v["state"] == 0 and v["tf"] == 0 and v["phase"] == 0 and fr[f - 1]["x"] == v["x"] and fr[f - 1]["state"] == 0:
            idle["step" if t_out > t_in else "wait"].append(anim["fcyc"][f])
    assert len(idle["step"]) >= 10 and len(idle["wait"]) >= 100
    assert statistics.median(idle["step"]) - statistics.median(idle["wait"]) == TICK_STEP - TICK_WAIT, (statistics.median(idle["step"]), statistics.median(idle["wait"]))
MESSAGE_DEMO = REPO / "games" / "message_demo"
MSG_ABILITY_ID = 3                                                        # the Dynamite of abilities.yaml (test_message_screen.py)
MESSAGE_LUA = r"""
local rows, regs, ticks, hold = {}, {}, {}, {}
local real_finish, prev1, tick_count = finish, nil, 0
on_exec("irq_window_end", function()
  local r1 = emu.getState()["mapper.registers1"]
  regs[frame_number() + 1] = r1
  if r1 ~= prev1 then
    local t = {}
    for a = 0x0800, 0x0FFF do t[#t + 1] = string.format("%02x", ppu_read(a)) end
    hold[#hold + 1] = (frame_number() + 1) .. "," .. r1 .. "," .. table.concat(t)
  end
  prev1 = r1
end)
on_exec("anim_tick", function() tick_count = tick_count + 1 end)
on_frame(function(f)
  rows[#rows + 1] = table.concat({ rd8("ph_state"), rd8("area_r1"), rd8("anim_timer"), regs[f] or -1, tick_count }, ":")
end)
function finish()
  info("rows", table.concat(rows, ";"))
  info("pats", table.concat(hold, ";"))
  real_finish()
end
"""
def message_project(root):
    """A copy of games/message_demo with a tile_animation (3 frames of 128 x 64, frame_time 8) in its Area Meadow (Rooms annex and yard: the card and the Ability message of the run show in annex).
    The tileset of the demo has 24 Tiles in 8 columns; the copy lays the same Tiles out in 16 columns (the same Tile numbers) and pads it to 256 Tiles, so that Tiles 128 to 255 exist."""
    game = root / "message_demo"
    shutil.copytree(MESSAGE_DEMO, game)
    tiles = Image.open(game / "graphics" / "tiles.png")
    assert tiles.mode == "P" and tiles.width == 64
    n = (tiles.width // 8) * (tiles.height // 8)
    assert n <= 128
    padded = Image.new("P", (128, 128), 0)
    padded.putpalette(tiles.getpalette())
    for t in range(n):
        padded.paste(tiles.crop(((t % 8) * 8, (t // 8) * 8, (t % 8) * 8 + 8, (t // 8) * 8 + 8)), ((t % 16) * 8, (t // 16) * 8))
    for y in range(64, 128):                                    # Tile rows 8 to 15 (Tiles 128 to 255) are frame 0
        for x in range(128):
            padded.putpixel((x, y), (x + 2 * y) % 4 if x % 5 else 1)
    padded.save(game / "graphics" / "tiles.png")
    for k in (1, 2, 3):
        im = Image.new("P", (128, 64), 0)
        im.putpalette(tiles.getpalette())
        for y in range(64):
            for x in range(128):
                im.putpixel((x, y), (x * k + y + k) % 4 if (x + y * k) % 3 else k % 4)
        im.save(game / "graphics" / f"anim_meadow_{k}.png")
    path = game / "config" / "areas.yaml"
    text = path.read_text()
    anchor = "    backdrop: 17                  # blue sky\n"
    assert text.count(anchor) == 1
    path.write_text(text.replace(anchor, anchor + "    tile_animation:\n      frames: [graphics/anim_meadow_1.png, graphics/anim_meadow_2.png, graphics/anim_meadow_3.png]\n      frame_time: 8\n"))
    return game
@pytest.fixture(scope="module")
def message_run(tmp_path_factory):
    root = tmp_path_factory.mktemp("anim_message")
    game = message_project(root)
    assert build_project(game, root / "build", message=True) == 0
    out = root / "build" / "message_demo-message"
    prelude = f"local FROZEN, DURING_AT, LATE_AT_CARD, LATE_AT_ABILITY, AFTER_WAIT, ABILITY_ID = 7, 12, 20, 170, 4, {MSG_ABILITY_ID}\n"
    lua = prelude + MESSAGE_LUA + (REPO / "test_harness" / "lua" / "message_screen.lua").read_text()
    result = run_rom(out / "message_demo-message.nes", load_symbols(out / "message_demo-message.lbl"), lua, timeout_s=280, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    keys = ("state", "r1", "timer", "reg", "ticks")
    rows = [dict(zip(keys, map(int, r.split(":")))) for r in result.info["rows"].split(";")]
    pats = []
    for item in result.info["pats"].split(";"):
        f, r1, data = item.split(",")
        pats.append((int(f), int(r1), bytes.fromhex(data)))
    return dict(rows=rows, pats=pats, chr=chr_rows(out), game=game)
def windows_of(rows):
    """(first, after-last) index of each run of frozen frames (the Message_Screens: PH_ST_FROZEN, physics.h)."""
    out, start = [], None
    for i, r in enumerate(rows + [{"state": 0}]):
        if r["state"] == 7 and start is None:
            start = i
        elif r["state"] != 7 and start is not None:
            out.append((start, i))
            start = None
    return out
@emulator
def test_a_message_screen_holds_the_animation_frame_and_its_timer_and_the_animation_goes_on_after_it(message_run):
    """R10.29 in the --message ROM (the --hud --boss-probe code base, which runs `anim_tick` once per pass in tour_run) built from a copy of games/message_demo whose Area Meadow has 3 animation frames and frame_time 8.
    Two Message_Screens happen (the Boss title card and the Ability message, as in test_message_screen.py). Position of the animation = frame * frame_time + (frame_time - anim_timer), counted from the Direct_Load.
    Every frame of each screen has the same area_r1, anim_timer, R1 register (as the PPU sees it at irq_window_end) and anim_tick call count, equal to the values before the screen. From the Direct_Load on, the position
    equals the number of anim_tick calls modulo 4 * 8 on every frame, so the animation goes on after a screen from the frame and timer it held, not from 0 and not skipping passes. The PPU reads each frame's own Tiles."""
    r0, _, count, frame_time = message_run["chr"][0]
    assert (count, frame_time) == (4, 8)
    rows = message_run["rows"]
    wins = windows_of(rows)
    assert len(wins) == 2, wins
    loaded = next(i for i, r in enumerate(rows) if r["r1"])                      # the frame of the Direct_Load (area_r1 is 0 before it); the title card is on screen from it
    assert loaded + 1 >= wins[0][0]
    def position(r):
        assert r["r1"] >= r0 + 2 and (r["r1"] - r0) % 2 == 0 and 1 <= r["timer"] <= frame_time, r
        return ((r["r1"] - r0 - 2) // 2) * frame_time + frame_time - r["timer"]
    for a, b in wins:
        held = rows[a:b]
        assert b - a >= 30 and len({(r["r1"], r["timer"], r["reg"], r["ticks"]) for r in held[1:]}) == 1, (a, b)       # the first frame of a window can lack the R1 sample (the Direct_Load frame)
        assert (held[1]["r1"], held[1]["timer"], held[1]["ticks"]) == (rows[a - 1]["r1"], rows[a - 1]["timer"], rows[a - 1]["ticks"]) or a == loaded
    assert rows[wins[1][0]]["ticks"] > frame_time and rows[wins[1][0]]["r1"] != r0 + 2          # the second screen comes after the animation has stepped (it holds a frame other than 0)
    for i in range(loaded, len(rows)):
        assert (position(rows[i]) - (rows[i]["ticks"] - rows[loaded]["ticks"])) % (count * frame_time) == 0, (i, rows[i])
    after = rows[wins[1][1]:]
    assert len({r["r1"] for r in after}) >= 2 and rows[-1]["ticks"] > rows[wins[1][0]]["ticks"] + frame_time          # the animation steps after the screen
    k_of = {r0 + 2 + 2 * k: k for k in range(count)}
    frames = area_frames(message_run["game"], "Meadow")
    assert len(set(frames)) == count
    seen = set()
    for f, r1, data in message_run["pats"]:
        if f > loaded:
            assert data == frames[k_of[r1]], (f, r1)
            seen.add(k_of[r1])
    assert len(seen) >= 3
