"""Task 9.5: the transition test suite, what 9.1 to 9.4 left open (R12.17, R45.14; design 8 P35, P36; docs/engineering-notes/task-09/9.5-transition-suite.md).

The table in the guide maps every criterion of 9.1 to 9.4 to the test that proves it. This file holds the tests that were missing:
  - P36 (R45.14, R14.6): the shared PPU scroll check (test_harness/lua/scroll_check.lua) runs on every frame of a recorded session of Transition_Scrolls
    (all four Transition_Speeds, both axes, every Room_Type) and of Fade_Transitions (Door, Area change with its Area_Intro, respawn). On the real PPU state of Mesen
    the HUD_Band must be unscrolled (scroll 0, 0, HUD bank in R0) and the Playfield must carry the Camera of the frame, once a frame, on the scanline and dot window of R45.11;
  - the frame-loop rule of task 9.4 (R14.3, R14.4, R14.5): a frame loop runs no gameplay on a frame where transition_frame does not return TF_GAMEPLAY. The stand-in
    gameplay counter and the 16 stand-in bytes are compared call by call over a whole scroll (both axes), a whole fade (Door and Doorway) and a fallback;
  - P35 (R12.17) at every Transition_Speed and for every Doorway direction is test_transition.py; the property here is the combination with the driver: the Player's
    position on the call that returns TF_COMPLETED of transition_frame is the Entry_Position at 1, 2, 4 and 8 pixels a frame."""
import random
from pathlib import Path

import pytest

from test_fade import CHAIN_TIMEOUT_S, FADE_READS, build_chain, door_record, rooms, two  # noqa: F401  (rooms and two are fixtures)
from test_rules import (DOORWAY_RIGHT, DOORWAY_UP, FADE_KEEP, FRZ, GROUNDED, SCROLL_KEEP, TF_COMPLETED, TF_FALLBACK, TF_GAMEPLAY, TF_RUNNING, TR_DOOR,
                        TR_DOORWAY, READS as READS_PLUS, Run, frz, get)
from test_transition import (CHAIN1_LEGS, READS, SEED, SPEEDS, Room, chain2_legs, chain_steps, doorway_case, fill_trigger_writes, record_bytes)
from test_world import HORIZONTAL, VERTICAL, Built, TEMPLATE, lua_steps, play
from harness import run_rom

emulator = pytest.mark.emulator
HARNESS_DIR = Path(__file__).resolve().parents[1]
SCROLL_CHECK = (HARNESS_DIR / "lua" / "scroll_check.lua").read_text()

# The scroll check: the HUD_Band on scanlines 0 to 47 (the IRQ on scanline 46), HUD bank in R0, the Area bank in R1. camera = "symbols" reads camera_x, camera_y,
# camera_nt and spl_d at the end of every NMI of the ROM, the values that the transition driver stages.
CHECK_HEAD = """
-- Task 13.8: the Area banks are the pair of the loaded Area's entry in the ROM's area_chr_table (4 bytes an Area since task 13A.13; rom_area_r0 / rom_area_r1 of scroll_check.lua): the check compares them with the MMC3 registers of the PPU.
local CFG = { irq_line = 46, last_hud_line = 47, hud_r0 = 0, area_r0 = rom_area_r0, area_r1 = rom_area_r1, camera = "symbols", active = function() return rd8("ppu_mask") == 0x1E and emu.getState()["ppu.mask.backgroundEnabled"] end }
local SC = scroll_check(CFG)
-- room_load switches the picture off (PPUMASK 0) at its first lines. A frame whose NMI ended with the picture on, followed in the main loop by a room_load, has no split IRQ: the frame
-- belongs to the black load, not to the check (the same rule as the SC.reset of a ROM reset). Since the Direct_Load waits for a vblank (2026-12) the NMI that follows a load is no longer a lag frame, so such a frame is now seen.
on_exec("_room_load", function() SC.reset() end)
"""
REPORT = 'SC.report(expect_true); info("sc_frames", SC.stats.frames); info("sc_second", SC.stats.second_irq + SC.stats.second_d1); info("sc_none", SC.stats.no_second)\n    expect_eq("steps played", k, #STEPS)'


def with_scroll_check(steps, reads):
    """The step player of test_world.py with the shared scroll check in front of it and its report at the end of the run."""
    body = lua_steps(steps, reads)
    assert body.count('expect_eq("steps played", k, #STEPS)') == 1
    return SCROLL_CHECK + CHECK_HEAD + body.replace('expect_eq("steps played", k, #STEPS)', REPORT)


@pytest.fixture(scope="module")
def tbuilt(tmp_path_factory):
    return Built(TEMPLATE, tmp_path_factory.mktemp("suite"))


@pytest.fixture(scope="module")
def trooms(tbuilt):
    return [Room(tbuilt, i) for i in range(len(tbuilt.rooms))]


def scroll_steps(b, rooms, start_room, start_pos, legs, speed):
    rng = random.Random(SEED + speed + 10 * start_room)
    here, resolved = start_room, []
    for direction, dest, entry in legs:
        if dest is None:
            d = doorway_case(rooms[here], direction)[4]
            resolved.append((direction, d["dest_room"], tuple(d["entry"]), True))
        else:
            resolved.append((direction, dest, tuple(entry), False))
        here = resolved[-1][1]
    steps, plan = chain_steps(b, rooms, start_room, start_pos, resolved, speed, rng)
    fill_trigger_writes(b, rooms, steps, plan, start_room)
    return steps, plan


@emulator
def test_p36_the_hud_band_stays_unscrolled_and_the_playfield_carries_the_camera_on_every_frame_of_scroll_transitions(tbuilt, trooms):
    out, seconds, nones = [], 0, 0
    for speed in SPEEDS:
        for start_room, start_pos, legs in ((0, (740, 168), CHAIN1_LEGS), (2, (100, 168), chain2_legs())):
            steps, plan = scroll_steps(tbuilt, trooms, start_room, start_pos, legs, speed)
            result = run_rom(tbuilt.rom, tbuilt.sym, with_scroll_check(steps, READS), timeout_s=280, allow_lag=True)
            assert result.ok, (speed, start_room, result.failed, result.output[-1200:])
            frames = sum(len(m["frames"]) for m in plan)
            assert int(result.info["sc_frames"]) >= frames, (int(result.info["sc_frames"]), frames)         # every transition frame was checked
            out.append((speed, start_room, int(result.info["sc_frames"]), frames))
            assert int(result.info["sram_writes"]) == 0, (speed, start_room)                              # a Transition_Scroll writes nothing at $6000 to $7FFF (the PRG-RAM holds only the Save_Slot, written by save_write of the --flow ROM alone, task 13A.4)
            seconds += int(result.info["sc_second"])
            nones += int(result.info["sc_none"])
    print("scroll check frames (speed, start Room, checked, transition frames)", out)
    assert seconds > 0 and nones > 0                    # frames with and without the second split (a Vertical_Scrolling Room is on the route)


@emulator
def test_p36_the_hud_band_stays_unscrolled_and_the_playfield_carries_the_camera_on_every_frame_of_fade_transitions(two, rooms):
    """The chain of test_fade.py (a Door, an Area change with its Area_Intro, a Door inside the new Area, a respawn, a Door back, New Game or Continue, a short fade), played
    with the scroll check: no frame of a fade moves the HUD_Band, and the Playfield carries the Camera that the Engine staged."""
    ch, spec = build_chain(two, rooms)
    result = run_rom(two.rom, two.sym, with_scroll_check(ch.steps, FADE_READS), timeout_s=CHAIN_TIMEOUT_S, allow_lag=True)
    assert result.ok, (result.failed, result.output[-1200:])
    frames = sum(len(f["f"]["calls"]) for f in spec)
    assert int(result.info["sc_frames"]) >= frames, (int(result.info["sc_frames"]), frames)
    print("fade chain: scroll check frames", result.info["sc_frames"], "fade calls", frames)


# ------------------------------------------------------------------------------------------------ the frame-loop rule (task 9.4 open item, R14.3 to R14.5)
@pytest.fixture(scope="module")
def rbuilt(tmp_path_factory):
    return Built(TEMPLATE, tmp_path_factory.mktemp("suite_rules"))


def check_frame_loop_rule(run, keep, expect_frames):
    """On every call of transition_frame of the run: the probe's frame loop ran the stand-in gameplay (counter + 1, the 16 stand-in bytes + 1) if and only if the result
    is TF_GAMEPLAY; on every other call (TF_RUNNING and the TF_COMPLETED call) the counter and the 16 bytes are those of the call before, and so are the Player's values
    of `keep` (Health, invincibility, Knockback, and in a scroll velocity, timers and, until the last call, position; the last call keeps only the first three). Returns the number of non-gameplay calls."""
    recs, calls = run.recs, run.calls_idx
    before = recs[run.at["trigger"]]
    prev, held = before, 0
    for k, i in enumerate(calls):
        r = recs[i]
        gameplay = r["wp_result"] == TF_GAMEPLAY
        assert r["wp_gameplay"] == prev["wp_gameplay"] + (1 if gameplay else 0), (k, r["wp_result"], prev["wp_gameplay"], r["wp_gameplay"])
        want = [prev["wp_gameplay"] + 1] * FRZ if gameplay else frz(prev)
        assert frz(r) == want, (k, r["wp_result"], frz(r), want)
        if not gameplay:
            held += 1
            assert held <= 64 or expect_frames > 64, (k, "R14.9: longer than the default maximum Room_Transition duration of 64 frames")
            assert r["wp_result"] in (TF_RUNNING, TF_COMPLETED), (k, r["wp_result"])
            assert r["ph_paused"] == 0, k
            last = r["wp_result"] == TF_COMPLETED
            kept = FADE_KEEP if last else keep                  # the last call hands back a standing Player at the Entry_Position (R14.23): velocity, timers, position change
            assert all(get(r, x) == get(before, x) for x in kept), (k, [x for x in kept if get(r, x) != get(before, x)])
        prev = r
    assert held == expect_frames, (held, expect_frames)
    assert [recs[i]["wp_result"] for i in calls[:held - 1]] == [TF_RUNNING] * (held - 1) and recs[calls[held - 1]]["wp_result"] == TF_COMPLETED
    return held


@emulator
@pytest.mark.parametrize("speed", SPEEDS)
def test_no_gameplay_runs_on_any_frame_of_a_whole_scroll_and_the_last_frame_is_the_entry_position(rbuilt, speed):
    """R14.3 to R14.5, R12.17 (P35) through the driver: the whole horizontal scroll (256 / speed calls) and the whole vertical one (192 / speed calls), at each
    Transition_Speed. The call that returns TF_COMPLETED leaves the Player at the Entry_Position."""
    entry_h, entry_v = (32, 168), (112, 592)
    horizontal = Run(rbuilt, 0, (740, 168), record_bytes(DOORWAY_RIGHT, 2, entry_h), TR_DOORWAY, GROUNDED, speed=speed, calls=256 // speed + 6, damage_at=(0, 5, 30)).run()
    vertical = Run(rbuilt, 2, (112, 40), record_bytes(DOORWAY_UP, 1, entry_v), TR_DOORWAY, GROUNDED, speed=speed, calls=192 // speed + 6, damage_at=(0, 5, 30)).run()
    for run, frames, entry in ((horizontal, 256 // speed, entry_h), (vertical, 192 // speed, entry_v)):
        check_frame_loop_rule(run, SCROLL_KEEP, frames)
        last = run.recs[run.calls_idx[run.done]]
        assert (get(last, "ph_x"), get(last, "ph_y")) == entry, (speed, get(last, "ph_x"), get(last, "ph_y"), entry)


@emulator
def test_no_gameplay_runs_on_any_frame_of_a_whole_fade_a_door_and_a_fallback(rbuilt):
    """The same rule over a whole Fade_Transition Doorway, a whole Door, and a Transition_Scroll Doorway that transition_begin refuses (speed 3) and that runs as a fade
    (the frame loop's fallback of task 9.4). All three have the length of the fade: 2 x 16 + the load frames, so the fallback must equal the Doorway fade."""
    entry = (32, 168)
    plain = bytearray(record_bytes(DOORWAY_RIGHT, 2, entry))
    plain[16] = 1                                                                                   # a Fade_Transition Doorway
    runs = {"doorway fade": Run(rbuilt, 0, (740, 168), bytes(plain), TR_DOORWAY, GROUNDED, calls=100).run(),
            "fallback": Run(rbuilt, 0, (740, 168), record_bytes(DOORWAY_RIGHT, 2, entry), TR_DOORWAY, GROUNDED, speed=3, calls=100).run(),
            "door": Run(rbuilt, 2, (112, 40), door_record(1, (112, 592)), TR_DOOR, GROUNDED, calls=100).run()}
    lengths = {}
    for name, run in runs.items():
        assert run.done is not None, name
        lengths[name] = check_frame_loop_rule(run, FADE_KEEP, run.done + 1)
        assert lengths[name] >= 2 * 16, (name, lengths[name])
    assert runs["fallback"].recs[runs["fallback"].calls_idx[0]]["tf_flags"] == TF_FALLBACK
    assert lengths["fallback"] == lengths["doorway fade"], lengths
    print("non-gameplay calls", lengths)


@emulator
def test_the_destination_keeps_its_room_type_and_the_camera_at_the_adjoining_bound_after_a_scroll(rbuilt):
    """R12.16, R14.11, R14.15 through the driver: after the call that returns TF_COMPLETED, on every following gameplay frame, the loaded Room is the destination, its Room_Type
    is the destination's, and the Camera is the bound that adjoins the destination Doorway (0 when the Player enters from the left or from above) and inside 0 to the maximum.
    Hub right into the Horizontal_Scrolling start Room, hub down into the Vertical_Scrolling climb Room, at 4 pixels a frame."""
    extra = [("rl_type", 0, 1), ("rl_cam", 0, 2)]
    for direction, dest, entry, pos, frames in ((DOORWAY_RIGHT, 0, (40, 168), (224, 168), 64), (3, 1, (112, 24), (112, 170), 48)):
        run = Run(rbuilt, 2, pos, record_bytes(direction, dest, entry), TR_DOORWAY, GROUNDED, speed=4, calls=frames + 8, damage_at=()).run()
        recs, _ = play(rbuilt, run.steps, READS_PLUS + extra)
        room = Room(rbuilt, dest)
        assert room.type in (HORIZONTAL, VERTICAL) and run.done + 1 == frames
        after = [recs[i] for i in run.calls_idx[run.done:]]
        assert len(after) >= 8
        for r in after:
            assert (r["rl_index"], r["rl_type"], r["rl_cam"]) == (dest, room.type, 0) and 0 <= r["rl_cam"] <= room.cam_max, (dest, r["rl_index"], r["rl_type"], r["rl_cam"])


# ------------------------------------------------------------------------------------------------ the criterion table of the guide (a host test: it runs on GitHub Actions too)
def test_every_criterion_table_test_exists():
    """Every test that the table of docs/engineering-notes/task-09/9.5-transition-suite.md names, in backticks, is defined in a test file, so the table cannot name a test that was
    renamed or removed. The table is checked for the five R-groups it covers."""
    import re
    repo = HARNESS_DIR.parent
    text = (repo / "docs" / "engineering-notes" / "task-09" / "9.5-transition-suite.md").read_text()
    sources = "\n".join(p.read_text() for d in ("test_harness/tests", "build_tool/tests") for p in (repo / d).glob("test_*.py"))
    names = set(re.findall(r"`(test_[a-z0-9_]+)`", text))
    assert len(names) >= 30, len(names)
    missing = sorted(n for n in names if not re.search(rf"^\s*def {n}\(", sources, re.M))
    assert missing == [], missing
    for criterion in ("R10.12", "R11.23", "R12.17", "R13.8", "R14.23", "R14.6", "R45.14"):
        assert criterion in text, criterion
