"""Task 9, part B: the recorded walks of the three random tours (test_harness/recordings/tour_r1.txt, tour_r2.txt, tour_r3.txt; made by test_harness/record_random_tour.py). Each recording
walks a route that uses every Doorway, every Door and the Area join in both directions, from Room 0 back to Room 0, with controller input only (no position was ever written to the ROM).
Each is replayed twice (test_harness/lua/tour_session.lua); the per-frame state hashes of the two runs must be equal (P21). After every transition the test checks the Room, the Area, the
Player at the Entry_Position of the Doorway or Door, standing with zero velocity, not overlapping a solid Metatile, the Area_Intro and the Area name on an Area change only, and the music
request changing only on an Area change. Expected values come from the project files (maps and connections of games/tour_rN) through test_harness/random_tour_plan.py, not from an earlier
run. A Transition_Scroll that the Engine refused (TF_FALLBACK, run as a fade) is allowed only where the generator's static list names it; the observed list is printed (use `pytest -s`).
Needs cc65 and Mesen like the other harness tests."""
import re
import sys
from pathlib import Path
import pytest
from harness import load_symbols, parse_recording, run_rom
from harness.statehash import compare, record_from_info
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
sys.path.insert(0, str(HARNESS_DIR))
from random_tour_plan import Tour       # noqa: E402
import make_random_tour as gen          # noqa: E402
LUA = (HARNESS_DIR / "lua" / "tour_session.lua").read_text()
emulator = pytest.mark.emulator
FIELDS = ("pad room area rtype state x y vx vy cam hp tf tfflags phase fdt museq rsroom rsx rsy song plays stops mirror pal3 lag").split()
GROUNDED, DEAD, IN_TRANSITION = 0, 6, 8
SCROLL, FADEMODE = 1, 2
FALLBACK = 2                            # tf_flags: a Transition_Scroll that was refused and runs as a Fade_Transition
FP_INTRO = 2
INTRO = 180
MAX_FRAMES = 12000                      # a replay of 5,000 frames takes about 5 seconds; far below 5 minutes
TOURS = [1, 2, 3]
def recording_of(n):
    return HARNESS_DIR / "recordings" / f"tour_r{n}.txt"
def read_marks(path):
    frames, marks, n = parse_recording(path), {}, 0
    for line in path.read_text().splitlines():
        text = line.strip()
        m = re.fullmatch(r"#\s*mark:\s*(\w+)", text)
        if m:
            marks[m.group(1)] = n
        elif text and not text.startswith("#"):
            n += 1
    return frames, marks
class Session:
    def __init__(self, result):
        self.record = record_from_info(result.info)
        assert self.record.names == FIELDS
        self.rows = [dict(zip(FIELDS, row)) for row in self.record.frames]
        self.info = result.info
    def at(self, frame):
        return self.rows[frame - 1]
def transitions(rows):
    """(first frame with a transition mode, the frame that ends it, mode, flags) of every transition of the run."""
    out, start = [], None
    for f, r in enumerate(rows, start=1):
        if r["tf"] != 0 and start is None:
            start = f
        elif r["tf"] == 0 and start is not None:
            out.append((start, f, rows[start - 1]["tf"], max(rows[g - 1]["tfflags"] for g in range(start, f))))
            start = None
    assert start is None, "the run ends inside a transition"
    return out
@pytest.fixture(scope="module", params=TOURS, ids=[f"tour_r{n}" for n in TOURS])
def walk(request, tmp_path_factory):
    n = request.param
    name = f"tour_r{n}"
    project = REPO / "games" / name
    root = tmp_path_factory.mktemp(name)
    assert build_project(project, root / "build", tour=True) == 0
    out = root / "build" / f"{name}-tour"
    rom, sym = out / f"{name}-tour.nes", load_symbols(out / f"{name}-tour.lbl")
    frames, marks = read_marks(recording_of(n))
    assert len(frames) < MAX_FRAMES
    def play():
        r = run_rom(rom, sym, f"RUN_FRAMES = {len(frames) + 3}\n" + LUA, recording=frames + [0, 0, 0], timeout_s=270, allow_lag=True)
        assert r.exit_code == 0 and not r.failed, (r.failed, r.output[-800:])
        return Session(r)
    a, b = play(), play()
    tour = Tour(project)
    legs = tour.route()
    return {"n": n, "name": name, "tour": tour, "legs": legs, "a": a, "b": b, "marks": marks, "frames": frames, "project": project}
def mark_name(leg):
    return f"t{leg['n']:02d}_{leg['room_name']}_{leg['exit']}"
def found(w):
    ts = transitions(w["a"].rows)
    assert len(ts) == len(w["legs"]), [(t[0], t[1]) for t in ts]
    return ts
@emulator
def test_the_recording_replays_twice_with_equal_per_frame_state_hashes(walk):
    a, b = walk["a"], walk["b"]
    assert len(a.rows) == len(walk["frames"]) + 3
    assert compare(a.record, b.record) is None
    assert a.record.final_hash == b.record.final_hash
    print(walk["name"], "frames", len(a.rows), "final hash", f"{a.record.final_hash:08X}")
@emulator
def test_the_recording_has_a_mark_for_every_leg_of_the_planned_route_and_only_buttons(walk):
    marks = walk["marks"]
    assert list(marks) == ["boot"] + [mark_name(l) for l in walk["legs"]] + ["end"]
    assert list(marks.values()) == sorted(marks.values())
    text = recording_of(walk["n"]).read_text()
    assert "poke" not in text.lower() and all(not l.strip().startswith("ph_") for l in text.splitlines())
    assert "Every leg passed" in text
@emulator
def test_the_route_uses_every_doorway_every_door_and_the_area_join_in_both_directions_and_ends_in_room_0(walk):
    legs, tour = walk["legs"], walk["tour"]
    used = {(l["room_name"], l["exit"]) for l in legs}
    every = {(r.name, o["name"]) for r in tour.rooms for o in r.objs.values()}
    assert used == every and len(legs) == len(every)                          # each exit once: a depth-first walk of the tree, each Door there and back
    assert legs[-1]["to"] == 0 and legs[0]["room"] == 0
    joins = [l for l in legs if l["area_change"]]
    assert len(joins) == 2 and joins[0]["to_area"] != joins[1]["to_area"]      # the one Doorway pair that joins the Areas, once each way
    for a, b in zip(legs, legs[1:]):                                          # each leg starts in the Room the one before arrived in
        assert b["room"] == a["to"]
@emulator
def test_boot_and_every_arrival_is_the_room_area_and_entry_position_standing_with_zero_velocity_not_in_a_solid_metatile(walk):
    a, marks, tour = walk["a"], walk["marks"], walk["tour"]
    boot = a.at(marks["boot"])
    room0 = tour.rooms[0]
    assert (boot["room"], boot["area"], boot["x"], boot["y"], boot["state"]) == (0, room0.area, *room0.start, GROUNDED)
    ts = found(walk)
    for leg, (s, e, mode, flags) in zip(walk["legs"], ts):
        name = mark_name(leg)
        assert marks[name] == e, name                                         # the mark is the frame that ends the transition
        r = a.at(e)
        dest = tour.rooms[leg["to"]]
        assert (r["room"], r["area"]) == (leg["to"], dest.area), name
        if mode == SCROLL:                                                    # a Transition_Scroll: the Entry_Position on the Transition_Axis, the position at the Doorway on the other (R12.10), the state and the velocity kept (R14.23)
            trig = a.rows[s - 2]                                              # the frame that asked for IN_TRANSITION: its Physics_Step has run
            assert trig["state"] == IN_TRANSITION, name
            was = next(a.rows[f - 1]["state"] for f in range(s - 1, 0, -1) if a.rows[f - 1]["state"] != IN_TRANSITION)
            vertical = leg["exit"] in ("up", "down")
            want = (trig["x"], leg["entry"][1]) if vertical else (leg["entry"][0], trig["y"])
            assert (r["x"], r["y"]) == want, (name, (r["x"], r["y"]), want)
            assert (r["state"], r["vx"], r["vy"], r["tf"]) == (was, trig["vx"], trig["vy"], 0), name
        else:                                                                 # a Fade_Transition: the Entry_Position, standing, zero velocity (R14.16, R14.23)
            assert (r["x"], r["y"]) == tuple(leg["entry"]), name
            assert (r["state"], r["vx"], r["vy"], r["tf"]) == (GROUNDED, 0, 0, 0), name
        m = dest.model
        for row in range(r["y"] // 16, (r["y"] + 23) // 16 + 1):               # the 16 by 24 hitbox covers these Metatile cells
            for col in range(r["x"] // 16, (r["x"] + 15) // 16 + 1):
                assert m.kind(row, col) not in gen.SOLID_KINDS, (name, row, col)
    assert a.at(marks["end"])["room"] == 0
    assert all(r["state"] != DEAD for r in a.rows)                             # the route never dies
@emulator
def test_the_area_intro_and_the_area_name_appear_only_on_an_area_change(walk):
    a, tour = walk["a"], walk["tour"]
    ts = found(walk)
    intro = [f for f, r in enumerate(a.rows, start=1) if r["phase"] == FP_INTRO]
    names = {int(k): v for k, v in (item.split(":", 1) for item in a.info["intro_text"].split(";") if item)}
    for leg, (s, e, mode, flags) in zip(walk["legs"], ts):
        inside = [f for f in intro if s <= f <= e]
        if leg["area_change"]:
            assert len(inside) == INTRO, mark_name(leg)
            assert [t for f, t in names.items() if s <= f <= e] == [tour.area_names[leg["to_area"]].upper()], mark_name(leg)
            assert mode == FADEMODE
        else:
            assert inside == [] and not [f for f in names if s <= f <= e], mark_name(leg)
    assert len(intro) == 2 * INTRO
@emulator
def test_the_music_request_changes_only_on_the_area_change(walk):
    a = walk["a"]
    ts = found(walk)
    change_frames = [f for f in range(2, len(a.rows) + 1) if a.at(f)["museq"] != a.at(f - 1)["museq"]]
    area_spans = [(s, e) for leg, (s, e, _, _) in zip(walk["legs"], ts) if leg["area_change"]]
    assert change_frames and all(any(s <= f <= e for s, e in area_spans) for f in change_frames)
    for s, e in area_spans:
        assert any(s <= f <= e for f in change_frames)                         # and each Area change makes its request
    other = [(s, e) for leg, (s, e, _, _) in zip(walk["legs"], ts) if not leg["area_change"]]
    for s, e in other:
        assert a.at(s - 1)["museq"] == a.at(e)["museq"]
@emulator
def test_doors_and_the_area_join_are_fades_and_every_other_doorway_scrolls_unless_the_engine_refused_it_as_the_static_list_says(walk, capsys):
    a, tour = walk["a"], walk["tour"]
    ts = found(walk)
    static = set(gen.scroll_refusal_candidates(walk["project"]))
    observed, scrolls, fades = [], 0, 0
    for leg, (s, e, mode, flags) in zip(walk["legs"], ts):
        if leg["kind"] == "door" or leg["area_change"]:
            assert mode == FADEMODE and not flags & FALLBACK, mark_name(leg)
        elif flags & FALLBACK:
            assert mode == FADEMODE
            observed.append(f"{leg['room_name']}: in by {leg['arrived_by'][0]} from {leg['arrived_by'][1]}, out by {leg['exit']}")
            fades += 1
        else:
            assert mode == SCROLL, mark_name(leg)
            scrolls += 1
    with capsys.disabled():
        print(f"\n{walk['name']}: {scrolls} scrolls, {fades} refused Doorways; observed refusals: {observed}; static list: {sorted(static)}")
    assert set(observed) <= static, sorted(set(observed) - static)
