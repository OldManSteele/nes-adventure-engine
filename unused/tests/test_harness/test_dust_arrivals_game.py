"""Task 14.2 (arrival cost of the Doorways): every Transition_Scroll of games/dust_and_iron in the game ROM (`nesbuild build games/dust_and_iron --game`) in the emulator, in both directions.
The pass in which a Transition_Scroll ends creates the Items of the arrival Room, runs its Enemy entry wave and builds its Sprites in one main-loop pass, next to the scroll's own work; a pass above 29,780
cycles is a lag frame (lag_flag). The slice keeps every such pass at least MARGIN cycles under the frame, by content (task 14.2 part C3): at most 2 Items a Room (test_dust_and_iron_build.py,
and one in the Rooms entered by a Doorway), the Enemies away from the entry. Each Doorway pair is walked in both directions: the Player starts a few steps from the Doorway of the Room, holds the direction (A pulses as
in lua/dust_save.lua MODE 'walk', every Ability set, Health kept full) and the run goes on 150 frames after the Room change. lua/dust_arrivals_probe.lua records the cycles of every pass of the walk
(Room changes, every tf_mode frame, every pass above 29,780). Asserted: the Room changes to the expected Room; no lag frame (`lag_flag`) in any frame; no pass above 29,780 - MARGIN cycles in any frame of the
transition (the scroll frames and the arrival pass).
Task 15 part B1 adds the three Doors of the mine: desert to mine_entrance (32,581 cycles in one pass while the B1 split ran the Enemies and the Items together), mine_entrance to mine_tunnel (the Red_Key gate open, every Ability set: 31,296 cycles in one pass
before B1, a lag frame) and mine_tunnel to the Boss Room. The game ROM's fade opens the Room and its gates on one pass, runs the entry wave on the next and the Boss and the Items on the one after (game.c game_run);
every pass of the fade is held to the same margin.
Long tests: none (about 2 minutes: nine builds, thirteen runs)."""
from __future__ import annotations
import io
import shutil
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild import save
from nesbuild.build import BuildContext, build_project, stage_load
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "dust_and_iron"
SAVE_LUA = (HARNESS_DIR / "lua" / "dust_save.lua").read_text()
PROBE_LUA = (HARNESS_DIR / "lua" / "dust_arrivals_probe.lua").read_text()
pytestmark = pytest.mark.emulator
FRAME, MARGIN = 29780, 1000
ROOMS = ["street", "store", "stream", "square", "well", "cache", "desert", "mine_entrance", "mine_tunnel", "powder", "lockbox", "boss"]     # config/areas.yaml order: the Room index
UP, DOWN, LEFT, RIGHT = 0x08, 0x04, 0x02, 0x01
# (room, entry x, entry y, pad bits held, expected arrival Room): the Doorways of config/connections.yaml, both directions. The vertical ones start on the plank next to the Doorway hole.
WALKS = [("street", 960, 144, RIGHT, "store"), ("store", 24, 144, LEFT, "street"), ("store", 200, 144, RIGHT, "stream"), ("stream", 24, 144, LEFT, "store"),
         ("stream", 960, 144, RIGHT, "square"), ("square", 24, 144, LEFT, "stream"), ("square", 112, 0, UP, "well"), ("well", 112, 416, DOWN, "square"),
         ("well", 112, 32, UP, "cache"), ("cache", 112, 144, DOWN, "well")]
MAINS = [w["name"] for w in yaml.safe_load((PROJECT / "config" / "weapons.yaml").read_text())["main_weapons"]]
def connections():
    return yaml.safe_load((PROJECT / "config" / "connections.yaml").read_text())["connections"]
@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    root = tmp_path_factory.mktemp("dust_arrivals")
    ctx = BuildContext(project=PROJECT.resolve(), out_dir=root / "ctx")
    stage_load(ctx)
    slot = save.layout_of(ctx.models, ctx.rooms).slot_size
    out = {}
    for room, x, y, pad, _to in WALKS:
        key = (room, x, y)
        if key in out:
            continue
        dst = root / f"{room}_{x}_{y}" / "dust_and_iron"
        shutil.copytree(PROJECT, dst)
        (dst / "config" / "starting_state.yaml").write_text(f"room: {room}\nentry_x: {x}\nentry_y: {y}\nmax_health: 20\nmain_weapon: pocketknife\n")
        err = io.StringIO()
        assert build_project(dst, root / f"{room}_{x}_{y}" / "build", game=True, out=io.StringIO(), err=err) == 0, err.getvalue()[-1500:]
        built = root / f"{room}_{x}_{y}" / "build" / "dust_and_iron-game"
        prelude = {"MODE": "'walk'", "SETTLE": 20, "SLOT_SIZE": slot, "BOWIE_ROW": MAINS.index("bowie_knife"), "TARGET": 99, "WALK_FRAMES": 200, "WALK_DIR": pad}
        script = "".join(f"{k} = {v}\n" for k, v in prelude.items()) + PROBE_LUA + SAVE_LUA
        res = run_rom(built / "dust_and_iron-game.nes", load_symbols(built / "dust_and_iron-game.lbl"), script, save_ram=bytes(8192), timeout_s=300, allow_lag=True)
        assert res.exit_code == 0 and not res.failed, (res.failed, res.output[-1500:])
        out[key] = res.info
    return out
def records(info):
    return [tuple(int(v) for v in rec.split("|")) for rec in info["arr"].split(";") if rec]
@pytest.mark.parametrize("room, x, y, pad, to", WALKS, ids=[f"{w[0]}-to-{w[4]}" for w in WALKS])
def test_a_transition_scroll_has_no_lag_frame_and_keeps_the_margin(runs, room, x, y, pad, to):
    info = runs[(room, x, y)]
    changes = [r for r in records(info) if r[1] == ROOMS.index(to)]
    assert changes, ("no Room change to " + to, info.get("rooms"))
    worst = max(r[3] for r in records(info))
    print(f"ARRIVAL {room} -> {to}: {worst} (lag frames {info['lag']})")
    assert info["lag"] == "0" and "lagf" not in info, info                      # lag_flag never set in the walk
    assert worst <= FRAME - MARGIN, (room, to, worst, records(info))
# Task 15 part B1, the Door arrivals: (room, entry x, entry y, the x range of the Door to take, expected arrival Room, walk frames). UP_DOORS of lua/dust_save.lua presses up in the range.
DOOR_WALKS = [("desert", 900, 144, (970, 982), "mine_entrance", 300), ("mine_entrance", 24, 144, (458, 470), "mine_tunnel", 600), ("mine_tunnel", 24, 144, (714, 726), "boss", 750)]
@pytest.fixture(scope="module")
def door_runs(tmp_path_factory):
    root = tmp_path_factory.mktemp("dust_door_arrivals")
    ctx = BuildContext(project=PROJECT.resolve(), out_dir=root / "ctx")
    stage_load(ctx)
    slot = save.layout_of(ctx.models, ctx.rooms).slot_size
    out = {}
    for room, x, y, (lo, hi), _to, frames in DOOR_WALKS:
        dst = root / room / "dust_and_iron"
        shutil.copytree(PROJECT, dst)
        (dst / "config" / "starting_state.yaml").write_text(f"room: {room}\nentry_x: {x}\nentry_y: {y}\nmax_health: 20\nmain_weapon: pocketknife\n")
        err = io.StringIO()
        assert build_project(dst, root / room / "build", game=True, out=io.StringIO(), err=err) == 0, err.getvalue()[-1500:]
        built = root / room / "build" / "dust_and_iron-game"
        prelude = {"MODE": "'walk'", "SETTLE": 20, "SLOT_SIZE": slot, "BOWIE_ROW": MAINS.index("bowie_knife"), "TARGET": 99, "WALK_FRAMES": frames, "WALK_DIR": RIGHT,
                   "UP_DOORS": f"{{[{ROOMS.index(room)}] = {{{lo}, {hi}}}}}"}
        script = "".join(f"{k} = {v}\n" for k, v in prelude.items()) + PROBE_LUA + SAVE_LUA
        res = run_rom(built / "dust_and_iron-game.nes", load_symbols(built / "dust_and_iron-game.lbl"), script, save_ram=bytes(8192), timeout_s=300, allow_lag=True)
        assert res.exit_code == 0 and not res.failed, (res.failed, res.output[-1500:])
        out[room] = res.info
    return out
@pytest.mark.parametrize("room, to", [(w[0], w[4]) for w in DOOR_WALKS], ids=[f"{w[0]}-to-{w[4]}" for w in DOOR_WALKS])
def test_a_door_arrival_has_no_lag_frame_and_keeps_the_margin(door_runs, room, to):
    info = door_runs[room]
    recs = records(info)
    arrived = [r for r in recs if r[1] == ROOMS.index(to)]
    assert arrived, ("no Room change to " + to, recs)
    fade = [r for r in recs if r[2] == 2]                                           # tf_mode 2: the passes of the Fade_Transition (TF_M_FADE), the open and the load passes among them
    assert len(fade) >= 10, fade
    worst = max(r[3] for r in recs)
    print(f"DOOR ARRIVAL {room} -> {to}: {worst} (lag frames {info['lag']})")
    assert info["lag"] == "0" and "lagf" not in info, info
    assert worst <= FRAME - MARGIN, (room, to, worst, recs)
def test_the_walks_cover_every_doorway_pair_in_both_directions():
    links = {(c["room"], c["to_room"]) for c in connections()}
    assert links == {(a, b) for a, _x, _y, _p, b in WALKS}, links ^ {(a, b) for a, _x, _y, _p, b in WALKS}
