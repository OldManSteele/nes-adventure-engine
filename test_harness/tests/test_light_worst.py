"""Task 28.5 part 2B-2: the worst-case frame of the Lights (R58.8; engine/src/light_a.s light_frame and its quiet frames, game.c). games/light_worst (generator build_tool/scripts/make_light_worst.py) is
games/light_vworld with the full load of the slice's worst frame (task 15: 2 live Enemies, 3 shots, scrolling): the Enemy_Pool of 2 (a Patrol and a Sine_Flyer), the light spell `torch` (the Player's Light,
90 frames), the `fireball` (2 shots at once, each a Light of radius 2) and the `pistol` (1 shot, no Light). lua/light_worst.lua plays FRAMES frames of load: the Player walks over the Horizontal_Scrolling
Room `start` (the Camera streams columns) or is moved up and down the Vertical_Scrolling Room `climb` (rows), casts the torch and fires 2 fireballs and pistol shots in every 150 frames, with the Health and
the Mana written full. The ROM is `nesbuild build games/light_worst --game` (with `lights.max_bytes_per_frame` 1 or 2 in a copy).
  - zero lag frames in each run: horizontal and vertical, at max_bytes_per_frame 1 (the default) and 2, with all three Lights on at the same time, 2 live Enemies and 3 Player shots, while the Camera streams;
  - the quiet frames: no Light byte is built on a frame of the spawn scan or the despawn test while an Enemy is live (light_frame gets A not 0);
  - the generic PPU buffer: at most max_bytes_per_frame Light entries (4 bytes each) and one Mana bar entry of the HUD wait at an NMI, and none is left after the flush (no deferral).
Correctness while scrolling is test_light_world.py, test_light_spell.py and test_light_vworld.py (both nametables cell for cell); they run with the quiet frames.
The figures (worst frame, spare cycles, Light cycles, 7,707 frames a run) are measure_light_worst.py's, in docs/maintainer-notes/task-28/28.5-plan.md.
Long tests: none (about 2 minutes: four builds, four runs of 3,000 frames)."""
from __future__ import annotations
import re
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
PROJECT = REPO / "games" / "light_worst"
pytestmark = pytest.mark.emulator
FRAMES = 3000
def go(tmp_path_factory, room, nbytes):
    root = tmp_path_factory.mktemp(f"light_worst_{room}_{nbytes}")
    dst = root / "light_worst"
    shutil.copytree(PROJECT, dst)
    g = dst / "config" / "game.yaml"
    g.write_text(re.sub(r"^lights:.*$", f"lights: {{max: 3, max_bytes_per_frame: {nbytes}, player_radius: 1}}", g.read_text(), flags=re.M))
    if room == "start":
        (dst / "config" / "starting_state.yaml").write_text("room: start\nentry_x: 24\nentry_y: 152\nmax_health: 50\nmain_weapon: short_blade\nabilities: [Pistol, Torch, Fireball]\n")
    assert build_project(dst, root / "build", game=True) == 0
    built = root / "build" / "light_worst-game"
    script = f"ROOM = '{room}'\nFRAMES = {FRAMES}\nPOOL = 2\nSEL_TORCH = 2\nSEL_FIRE = 3\n" + (HARNESS_DIR / "lua" / "light_worst.lua").read_text()
    result = run_rom(built / "light_worst-game.nes", load_symbols(built / "light_worst-game.lbl"), script, save_ram=bytes(8192), timeout_s=290, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return {k: v for k, v in result.info.items() if not k.startswith("rows_")}
@pytest.fixture(scope="module", params=[("start", 1), ("start", 2), ("climb", 1), ("climb", 2)], ids=lambda p: f"{p[0]}-{p[1]}byte")
def run(request, tmp_path_factory):
    room, nbytes = request.param
    return room, nbytes, go(tmp_path_factory, room, nbytes)
def num(i, k):
    return int(i[k])
def test_the_worst_case_frame_has_zero_lag_frames(run):
    room, nbytes, i = run
    assert num(i, "n_frames") >= FRAMES
    assert num(i, "lag") == 0, (room, nbytes, i.get("w_max"), i.get("slack_min"))
    assert num(i, "w_over") == 0
    assert num(i, "slack_min") > 0
def test_the_load_is_the_full_one(run):
    """Three Lights at once (the Player's spell and two fireballs of radius 2), 2 live Enemies, 3 Player shots, the Camera streaming, the Light bytes queued."""
    room, nbytes, i = run
    assert num(i, "three") >= 200, i["three"]
    assert num(i, "enemies_max") == 2 and num(i, "proj_max") == 3
    assert num(i, "torch") >= FRAMES // 150 - 1, "every cast of the torch lit the Player"
    assert num(i, "moved") >= FRAMES // 2 and num(i, "streamed") >= 100, (i["moved"], i["streamed"])
    hist = dict(tuple(int(v) for v in kv.split(":")) for kv in i["emit_hist"].split(","))
    assert max(hist) <= nbytes and hist.get(nbytes, 0) >= 500, hist
    assert num(i, "deaths") == 0 and num(i, "room") == (0 if room == "start" else 2)
def test_no_light_byte_is_built_on_a_frame_of_the_spawn_scan(run):
    _room, _nbytes, i = run
    """A frame of the spawn scan or the despawn test (light_frame gets A not 0) with an Enemy live builds no byte; such frames are many in every run (in `climb` the Enemies despawn while the Player is
    high up, and the frames with no live Enemy build bytes in every frame)."""
    assert num(i, "quiet_emits") == 0
    assert num(i, "quiet_frames") >= 1000, (i["quiet_frames"], i["loud_frames"])
def test_the_generic_ppu_buffer_never_defers_a_light_byte(run):
    _room, nbytes, i = run
    """At an NMI the buffer holds at most the frame's Light entries (4 bytes each) and a HUD entry of the Mana bar (it shares the buffer, hud_a.s), and the flush leaves nothing behind."""
    assert num(i, "q_after") == 0
    assert 4 <= num(i, "q_max") <= 4 * nbytes + 4
