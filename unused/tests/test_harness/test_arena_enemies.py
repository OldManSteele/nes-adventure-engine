"""Task 10.7 part E2: the Enemies in the Rooms of the arena ROM (`nesbuild build games/arena --arena`, games/arena/maps and config/enemies.yaml, written by build_tool/scripts/make_arena.py).
One emulator run (test_harness/lua/arena_enemies.lua) enters each Room by RAM writes of the position and a held direction (the route of test_arena_rooms) and records, every frame, the number of
live Enemy_Pool entries and the Camera. Expected values come from the map files and enemies.yaml with a model of the spawn scan (design 5.6, R29.8: a placement joins the queue when its distance to the
view on the scroll axis is at most the Spawn_Margin, 2 Metatiles; a Non_Scrolling Room scans every placement; at most Max_Active_Enemies = 4 live; nothing despawns in the arena loop):
 - the pool count after the arrival settles equals the number of placements the views of the Room reached, capped at 4;
 - the count never falls (nothing is defeated) and grows by at most Max_Spawns_Per_Frame (tour.c ARENA_MAX_SPAWNS) a frame;
 - the cap Room (`cellar`, 7 placements, single screen) holds 4 and no more, filled by the entry wave in the Room load (all 4 on the first recorded frame); two entries freed (a defeat only frees the entry) are not filled again while the Player stays
   (task 10.8a, R29.8, R29.31: no Enemy appears on screen after the Room has appeared);
 - leaving and entering a Room again spawns its Enemies again (spawn_room_enter), also the one that was shot;
 - a Main_Weapon (thin_blade) Swing kills a walker (Patrol).
Part of the report: the cycles of the main loop with 4 live Enemies (printed with -s; not a limit, part D3 optimises). Needs cc65 and Mesen like the other harness tests. Long tests: none."""
import json
import re
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
ARENA = REPO / "games" / "arena"
emulator = pytest.mark.emulator
POOL = 4                                                                  # Max_Active_Enemies of the arena (physics.yaml; also the default since decision 40)
MARGIN = 16 * int(re.search(r"#define ARENA_SPAWN_MARGIN\s+(\d+)", (REPO / "engine" / "src" / "tour.c").read_text()).group(1))
MAX_SPAWNS = int(re.search(r"#define ARENA_MAX_SPAWNS\s+(\d+)", (REPO / "engine" / "src" / "tour.c").read_text()).group(1))
VIEW = {"Horizontal_Scrolling": 256, "Vertical_Scrolling": 208}
LAG = 29780                                                               # cycles of one frame (engine/docs/cpu-budget.md)
NAMES = sorted(e["name"] for e in yaml.safe_load((ARENA / "config" / "enemies.yaml").read_text())["enemies"])
ARCH = {e["name"]: e["archetype"] for e in yaml.safe_load((ARENA / "config" / "enemies.yaml").read_text())["enemies"]}
LUA = f"local WALKER = {NAMES.index('walker')}\n" + (HARNESS_DIR / "lua" / "arena_enemies.lua").read_text()
def room(name):
    doc = json.loads((ARENA / "maps" / f"{name}.json").read_text())
    kind = next(p["value"] for p in doc["properties"] if p["name"] == "room_type")
    return kind, [(o["name"], o["x"], o["y"]) for o in doc["layers"][1]["objects"] if o["class"] == "Enemy"]
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("arena_enemies")
    assert build_project(ARENA, root / "build", arena=True) == 0
    out = root / "build" / "arena-arena"
    result = run_rom(out / "arena-arena.nes", load_symbols(out / "arena-arena.lbl"), LUA, timeout_s=290, allow_lag=True)           # Room loads and the full pool lag by design
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
def trace(run, *phases):
    return [tuple(int(v) for v in s.split(",")) for p in phases for s in run.info["t_" + p].split(";")]
SCAN_EVERY = 1 + int(re.search(r"#define ARENA_SPAWN_MASK\s+(\d+)", (REPO / "engine" / "src" / "tour.c").read_text()).group(1))      # the arena loop calls spawn_frame every 4th frame (task 10.7 part D3)
def model(name, samples):
    """How many placements of Room `name` the scan reaches: at most the pool. Non_Scrolling: all of them (the entry wave). Scrolling: task 10.8a (R29.8, R29.31) the entry wave (the first scan) takes the
    placements whose distance to the view is at most the margin, on screen or not; every later scan spawns a placement only while it lies outside the view and inside the margin. The arena calls
    spawn_frame every 4th frame, and the test does not know which frame that is: the result is the set of counts over the four phases (the camera of the tower moves 16 pixels a frame, 64 between two scans,
    more than the margin of 32, so a placement can pass from outside the margin to on screen between two scans and never spawn)."""
    kind, placed = room(name)
    if kind == "Non_Scrolling":
        return {min(POOL, len(placed))}
    axis = 1 if kind == "Horizontal_Scrolling" else 2
    out = set()
    for phase in range(SCAN_EVERY):
        scans = samples[phase::SCAN_EVERY]
        reached = 0
        for p in placed:
            pos = p[axis]                                                             # x or y of the placement
            def gap(cam):
                return cam - pos if pos < cam else pos - (cam + VIEW[kind] - 1) if pos >= cam + VIEW[kind] else 0
            if gap(scans[0][1]) <= MARGIN or any(0 < gap(cam) <= MARGIN for _, cam in scans[1:]):
                reached += 1
        out.add(min(POOL, reached))
    return out
def counts(samples):
    return [n for n, _ in samples]
def check_growth(samples):
    c = counts(samples)
    assert all(b >= a for a, b in zip(c, c[1:])), c                               # nothing is defeated, nothing despawns
    assert all(b - a <= MAX_SPAWNS for a, b in zip(c, c[1:])), c                  # at most Max_Spawns_Per_Frame a frame
    assert max(c) <= POOL
@emulator
@pytest.mark.parametrize("name, phases", [("yard", ["yard"]), ("range", ["range"]), ("range", ["range", "range2"]), ("tower", ["tower"]), ("tower", ["tower", "tower2"]),
                                          ("armory", ["armory"]), ("lasso", ["lasso"]), ("lasso", ["lasso", "lasso2"])])
def test_the_pool_count_after_the_arrival_settles_is_the_number_of_placements_the_scan_reaches(run, name, phases):
    samples = trace(run, *phases)
    check_growth(samples)
    assert counts(samples)[-1] in model(name, samples), (name, phases, counts(samples)[-1], model(name, samples))
@emulator
def test_the_expected_enemies_of_each_room_are_the_placements_of_the_maps(run):
    """The yard holds the walker; the armory none; the last recordings of range, tower and lasso hold Enemies of the Room's placements only."""
    assert run.info["d_yard"] == str(NAMES.index("walker")) and run.info["d_armory"] == ""
    for phase, name in (("range2", "range"), ("tower2", "tower"), ("lasso2", "lasso")):
        want = [NAMES.index(n) for n, _, _ in room(name)[1]]
        got = [int(v) for v in run.info["d_" + phase].split(",") if v]
        assert got and all(g in want for g in got), (phase, got, want)
    assert {ARCH[n] for r in ("range", "tower", "lasso") for n, _, _ in room(r)[1]} == {"Patrol", "Shooter", "Sine_Flyer"}
@emulator
def test_a_main_weapon_swing_kills_a_walker_and_the_room_entered_again_brings_it_back(run):
    state, frames, health = (int(v) for v in run.info["shot"].split(","))
    assert state == 0 and frames <= 40, (state, frames)                          # dying, then a free pool entry
    assert run.info["after_shot"].split(",")[0] == "0"                              # the yard's only Enemy is gone
    samples = trace(run, "yard2")
    assert counts(samples)[-1] == 1 and run.info["d_yard2"] == str(NAMES.index("walker"))        # respawned on re-entry (R29.13)
@emulator
def test_the_cap_room_reaches_the_cap_and_no_more_and_the_freed_entries_are_not_filled_again_on_screen(run):
    room_kind, placed = room("cellar")
    assert room_kind == "Non_Scrolling" and len(placed) == 7 and POOL == 4
    first = trace(run, "cellar")
    check_growth(first)
    assert counts(first) == [POOL] * len(first)                                     # task 10.8a (decision 41): the entry wave filled it in the Room load, before the first visible frame; the other 3 placements are disarmed
    freed = counts(trace(run, "cellar_freed"))
    assert run.info["freed_now"] == "2" and max(freed) <= POOL - 2 and freed[-1] == POOL - 2                        # no refill on screen: the two freed entries stay free (decision 41)
    assert NAMES.index("zapper") not in [int(v) for v in run.info["d_cellar_freed"].split(",") if v] and NAMES.index("zapper") not in [int(v) for v in run.info["d_cellar"].split(",")]
    again = trace(run, "cellar2")                                                  # leave through the Door, enter again
    check_growth(again)
    assert counts(again) == [POOL] * len(again)
@emulator
def test_the_cycles_of_the_main_loop_with_cap_live_enemies_are_measured(run):
    """Not a limit (part D3 optimises): frame_begin to frame_end of 60 passes in the cap Room (run with -s). Lag passes are those above 29,780 cycles."""
    passes = [tuple(int(v) for v in s.split(":")) for s in run.info["loop_cap"].split(",")]
    cap = [c for c, n in passes if n == POOL]
    assert len(cap) >= 30
    print("LOOP cap Enemies: passes", len(cap), "min", min(cap), "mean", sum(cap) // len(cap), "max", max(cap), "over", LAG, ":", sum(1 for c in cap if c > LAG))
