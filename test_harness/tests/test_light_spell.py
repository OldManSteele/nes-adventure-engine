"""Task 28.5 part 2A: the projectile Lights and the light spell on the screen (R58.3, R58.6; engine/src/light_a.s, weapon.s, popup.c). games/light_spell_world is games/light_world (one unlit Room, `lights` with
max 3, 1 byte a frame, player_radius 1) with `mana: {max: 50, start: 30}` and two Special_Items: `torch` (the light spell: 90 frames, 10 Mana) and `fireball` (a shot with light_radius 2, 5 Mana, a shot lives 40
frames). The ROM is `nesbuild build games/light_spell_world --game`; lua/light_spell_world.lua plays the route; the expectation is built from the Tiled map and metatiles.yaml (as test_light_world.py).
  spell      SELECT, B: the Mana goes 30 to 20, the Player's Light is on for exactly 90 frames (the radius of slot 0 per frame), the nametables show the 3 x 3 cells lit while it is on and every cell dim after it
  refused    with 5 Mana the cast gives the Ammo_Warning: Mana unchanged, no Light, the Main_Weapon equipped
  pause      the timer holds while ph_paused (light_frame still runs: its call count shows it), and runs on after the pause
  popup      the Ability message of an Item (the Player frozen): the timer does not count (the drop of lt_pt equals the calls of light_frame, the frames of the popup are not among them) and the Light is back
             and exact after the popup has queued the Room's columns dim again (light_force)
  death      the Light ends with the death; the respawn load shows no lit cell and no Light (a fade load needs no burst: nothing is lit at the load)
  fire/wall/two   a shot of the fireball carries a Light of radius 2 at its cell (the Light list follows the projectile one frame late: light_frame runs before the combat frame); it ends with the shot
             (lifetime, wall), the Room is dim again; two shots light two slots, and with lights.max 2 only the newest shot keeps the one projectile slot
  no lag frame in either run.
Long tests: none (about 2 minutes: two builds, two runs)."""
from __future__ import annotations
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
from test_light_world import DIM, OFF, check, settled, snapshot, visible  # noqa: F401
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
PROJECT = REPO / "games" / "light_spell_world"
pytestmark = pytest.mark.emulator
LIGHT_FRAMES = 90
def build(tmp_path_factory, name, lights_max):
    root = tmp_path_factory.mktemp(name)
    dst = root / "light_spell_world"
    shutil.copytree(PROJECT, dst)
    g = dst / "config" / "game.yaml"
    g.write_text(g.read_text().replace("lights: {max: 3,", f"lights: {{max: {lights_max},"))
    assert build_project(dst, root / "build", game=True) == 0
    return root / "build" / "light_spell_world-game"
def go(built):
    script = (HARNESS_DIR / "lua" / "light_spell_world.lua").read_text()
    result = run_rom(built / "light_spell_world-game.nes", load_symbols(built / "light_spell_world-game.lbl"), script, save_ram=bytes(8192), timeout_s=290, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    info = result.info
    snaps = []
    for i in range(1, int(info["n"]) + 1):
        f = info[f"s{i}"].split(",")
        name, room, orig, cam, x, y, lag, pending, scroll, fs, force, w0 = f[0], *(int(v) for v in f[1:12])
        vals = [int(v) for v in f[12:12 + 18]]
        snaps.append({"name": name, "room": room, "orig": orig, "cam": cam, "x": x, "y": y, "lag": lag, "pending": pending, "scroll": scroll, "fs": fs, "force": force, "w0": w0,
                      "cur": list(zip(vals[0:3], vals[3:6], vals[6:9])), "app": list(zip(vals[9:12], vals[12:15], vals[15:18])), "pt": int(f[30]), "nt": bytes.fromhex(f[31])})
    traces = {}
    for k, v in info.items():
        if k.startswith("tr") and k[2:].isdigit():
            label, _, body = v.partition(";")
            frames = []
            for part in body.split("/"):
                projs, lights, pt, calls = part.split("|")
                p = [tuple(int(n) for n in q.split(",")) for q in projs.split(";")]
                nums = [int(n) for n in lights.split(",")]
                frames.append({"proj": p, "x": nums[0:3], "y": nums[3:6], "r": nums[6:9], "pt": int(pt), "calls": int(calls)})
            traces[label] = frames
    return {"snaps": snaps, "traces": traces, "info": info, "lag": int(info["lag"])}
@pytest.fixture(scope="module")
def built3(tmp_path_factory):
    return build(tmp_path_factory, "light_spell3", 3)
@pytest.fixture(scope="module")
def built2(tmp_path_factory):
    return build(tmp_path_factory, "light_spell2", 2)
@pytest.fixture(scope="module")
def run(built3):
    return go(built3)
@pytest.fixture(scope="module")
def run2(built2):
    return go(built2)
def lit_expected(frames, i, slots):
    """The cells of the Lights that frame i must hold in slots 1 and up: the newest live shots of frame i - 1 (their cell, radius 2), at most `slots` of them."""
    live = [(age, x, y) for k, x, y, age in frames[i - 1]["proj"] if k != 0]
    live.sort(key=lambda t: t[0])
    return sorted((x, y) for _a, x, y in live[:slots])
def lit_got(frames, i, slots=2):
    f = frames[i]
    got = [(f["x"][s], f["y"][s]) for s in range(1, slots + 1) if f["r"][s] != OFF]
    assert all(f["r"][s] in (2, OFF) for s in range(1, slots + 1)), f
    return sorted(got)
def follows(frames, slots):
    n_lit = 0
    for i in range(1, len(frames)):
        want = lit_expected(frames, i, slots)
        assert lit_got(frames, i, slots) == want, (i, want, frames[i])
        n_lit += bool(want)
    return n_lit
def test_the_spell_costs_mana_and_lights_the_player_for_exactly_light_frames(run):
    i = run["info"]
    assert (i["mana0"], i["sel0"], i["sel_torch"]) == ("30", "0", "1")
    assert (i["spell_before"], i["spell_after"]) == ("30", "20"), "the torch costs 10 Mana"
    spell = run["traces"]["spell"]
    on = [k for k, f in enumerate(spell) if f["r"][0] != OFF]
    assert len(on) == LIGHT_FRAMES, len(on)
    assert on == list(range(on[0], on[0] + LIGHT_FRAMES)), "one run of frames"
    assert all(f["r"][0] == 1 for f in (spell[k] for k in on)), "radius player_radius (1)"
    pts = [spell[k]["pt"] for k in range(on[0] - 1, on[-1] + 2)]
    assert pts == list(range(LIGHT_FRAMES, -1, -1)) + [0], pts
    s = snapshot(run, "spell_on")
    assert settled(s) and s["cur"][0][2] == 1 and check(s, [], exact=True) == 9
    for name in ("spell_off_early", "spell_off"):
        s = snapshot(run, name)
        assert settled(s) and s["pt"] == 0 and check(s, [], exact=True) == 0, name
def test_a_cast_with_too_little_mana_is_refused(run):
    i = run["info"]
    assert (i["ref_before"], i["ref_after"]) == ("5", "5")
    assert i["ref_pt"] == "0" and i["ref_sel_before"] == "1" and i["ref_sel"] == "0" and int(i["ref_warn"]) > 0
    s = snapshot(run, "refused")
    assert all(a[2] == OFF for a in s["cur"]) and check(s, [], exact=True) == 0
def test_the_timer_holds_in_a_pause_and_runs_on_after_it(run):
    i = run["info"]
    assert i["pause_flag"] == "1" and i["pause_flag2"] == "0"
    assert int(i["pause_calls"]) >= 50, "light_frame must keep running in the pause"
    assert i["pause_p0"] == i["pause_pt1"] and int(i["pause_p0"]) > 0
    assert i["pause_r0"] != str(OFF), "the Light stays on in the pause"
    assert int(i["pause_q0"]) - int(i["pause_q1"]) >= 8
def test_the_timer_holds_in_a_popup_and_the_light_is_back_after_it(run):
    i = run["info"]
    assert i["popup_frozen_seen"] == "1"
    assert int(i["popup_frames"]) - int(i["popup_calls"]) >= 100, (i["popup_frames"], i["popup_calls"])
    assert i["popup_dpt"] == i["popup_calls"], "lt_pt counts only the frames in which light_frame ran"
    for name in ("popup_before", "popup_after"):
        s = snapshot(run, name)
        assert settled(s) and s["pt"] > 0 and check(s, [], exact=True) == 9, name
    s = snapshot(run, "popup_end")
    assert settled(s) and check(s, [], exact=True) == 0
def test_the_death_ends_the_light_and_the_respawn_load_is_dim(run):
    i = run["info"]
    assert int(i["death_pt_before"]) > 0 and int(i["death_pt"]) >= int(i["death_pt_before"]) - 3, "the timer stops with the death (no gameplay frame runs)"
    assert i["respawn_pt"] == "0", "the Room load of the respawn ends the Player's Light"
    assert check(snapshot(run, "death_lit"), [], exact=True) == 9
    s = snapshot(run, "play_again")
    assert all(a[2] == OFF for a in s["cur"]) and check(s, [], exact=False) == 0, "the first picture of the play shows no lit cell"
    later = snapshot(run, "reloaded_later")
    assert settled(later) and check(later, [], exact=True) == 0
def pictures(run, name, end):
    shots = [s for s in run["snaps"] if s["name"] == name]
    assert len(shots) >= 8, name
    history, lit = [], 0
    for s in run["snaps"]:
        if s["name"] == name:
            lit += check(s, history, exact=settled(s)) > 0
        history.append(s)
    assert lit >= 3, (name, lit)
    e = snapshot(run, end)
    assert settled(e) and all(a[2] == OFF for a in e["cur"]) and check(e, [], exact=True) == 0, end
def test_a_projectile_light_follows_the_shot_and_ends_with_it(run):
    i = run["info"]
    assert (i["fire_sel"], i["fire_before"], i["fire_after"]) == ("2", "50", "45")
    fire = run["traces"]["fire"]
    assert follows(fire, 2) >= 30, "the shot lives 40 frames"
    assert all(f["r"][0] == OFF for f in fire), "the Player's own Light is off"
    pictures(run, "fire", "fire_end")
def test_a_shot_that_dies_at_the_wall_gives_the_dim_palette_back(run):
    wall = run["traces"]["wall"]
    n = follows(wall, 2)
    assert 15 <= n < 35, n      # the shot dies at the wall before its lifetime of 40 frames
    pictures(run, "wall", "wall_end")
def test_two_shots_light_two_slots(run):
    two = run["traces"]["two"]
    follows(two, 2)
    assert any(len(lit_got(two, i)) == 2 for i in range(len(two))), "both shots lit at once"
    e = snapshot(run, "two_end")
    assert settled(e) and check(e, [], exact=True) == 0
def test_lights_max_2_keeps_the_newest_shot(run2):
    two = run2["traces"]["two"]
    follows(two, 1)
    both = [i for i in range(1, len(two)) if sum(1 for k, *_ in two[i - 1]["proj"] if k != 0) == 2]
    assert both, "two shots alive at once"
    for i in both:
        ages = sorted((age, x, y) for k, x, y, age in two[i - 1]["proj"] if k != 0)
        assert lit_got(two, i, 1) == [(ages[0][1], ages[0][2])], (i, ages, two[i])
def test_no_lag_frame(run, run2):
    assert run["lag"] == 0 and run2["lag"] == 0, (run["lag"], run2["lag"])
