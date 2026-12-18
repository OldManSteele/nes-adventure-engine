"""Task 10.5 part C2c smoke test: the probe operations of the combined ROM (`nesbuild build games/combat_world --combat-world`, engine/src/world_probe.c under -D COMBAT).
Operation 3 loads the start Room; the Room load spawns the entry wave in one pass, nearest first (Spawn_Margin 8; task 10.8a, decision 41), before the first gameplay frame (operation 12); operation 12 runs a
Transition_Scroll across the east Doorway into hub, completes it and the gameplay frames resume (enemy_frame, spawn_frame and combat_frame run). The full tests are parts D and E.
Task 10.6 part E adds operation 21 (wp_n frames of physics_step then combat_frame with the B press), the project Room `grapple` (index 3, four Grapple_Points) and the helpers below that
part F drives it with (`grapple_steps`, `GP`, `grapple_points`)."""
from pathlib import Path
import pytest
import yaml
from harness import load_symbols
from nesbuild.build import build_project
from nesbuild.rooms import decode_room_blob
from test_world import REPO, Step, play
emulator = pytest.mark.emulator
PROJECT = REPO / "games" / "combat_world"
START, HUB = 0, 1
TF_GAMEPLAY, TF_RUNNING, TF_COMPLETED = 0, 1, 2
RIGHT = 1
POOLREAD = 3
READS = [("wp_result", 0, 1), ("wp_gameplay", 0, 1), ("rl_index", 0, 1)] + [(n, i, 1) for n in ("enemy_state", "enemy_def") for i in range(POOLREAD)]
class Built:
    def __init__(self, root: Path):
        assert build_project(PROJECT, root / "build", combat_world=True) == 0
        out = root / "build" / "combat_world-combatworld"
        self.rom, self.sym = out / "combat_world-combatworld.nes", load_symbols(out / "combat_world-combatworld.lbl")
        self.start = decode_room_blob((out / "data" / "room_start.bin").read_bytes())["placements"]
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return Built(tmp_path_factory.mktemp("cworld"))
def hitbox():
    sprites = yaml.safe_load((PROJECT / "config" / "sprites.yaml").read_text())["sprites"]
    hb = next(s for s in sprites if s["name"] == "hero")["hitbox"]
    return hb["offset_x"], hb["offset_y"], hb["width"], hb["height"]
# ------------------------------------------------------------------------------------------------ the grapple probe (task 10.6 part E)
OP_GRAPPLE, GRAPPLE_ROOM = 21, 3
GROUNDED, AIRBORNE, GRAPPLING = 0, 1, 9
PAD_RIGHT, PAD_LEFT, PAD_B = 1, 2, 0x40
STANDING, FACING_LEFT = 1, 2
_weapons = yaml.safe_load((PROJECT / "config" / "weapons.yaml").read_text())
_abilities = {a["name"]: a["id"] for a in yaml.safe_load((PROJECT / "config" / "abilities.yaml").read_text())["abilities"]}
LASSO_SEL = 1 + [s["name"] for s in _weapons["special_items"]].index("lasso")             # the SELECT cycle position of the Lasso (wpn_sel)
LASSO, OTHER_SKILL = _abilities["Lasso"], _abilities["Dynamite"]                         # the point `dynamite_point` belongs to the Dynamite Ability, not to the Lasso
GP_READS = [("ph_x", 0, 3), ("ph_y", 0, 3), ("ph_vx", 0, 2), ("ph_vy", 0, 2), ("ph_state", 0, 1), ("ph_flags", 0, 1), ("ph_kb", 0, 1), ("ph_gp_index", 0, 1), ("ph_health", 0, 1),
            ("wp_result", 0, 1), ("audio_sfx_req", 0, 1), ("wpn_sel", 0, 1)]
# Grapple_Points of the Room `grapple` (maps/grapple.json), in blob order (by x). Engine fix list item 7: each is the top corner of a ledge end, the Lasso reaches it when the hitbox centre
# is within 16 px of it in x (GP_REACH_X) and within the range (64) in y, and the landing is computed: the hitbox (10 by 22 at offset 3, 2) centred on the point, its bottom on the point's y,
# so the landing is (x - 8, y - 24). The Player stands at y 152 on the floor (top y 176), the hitbox centre is (x + 8, y + 13).
#   doorway       (16, 160)   right end of the plank at row 10, column 0 (in the west Doorway's opening; the wall ends at row 7)
#   in_range      (128, 128)  left end of the brick ledge, row 8, columns 8 to 10
#   behind        (304, 160)  left end of the plank at row 10, columns 19 and 20: level with the hitbox, so it counts only on the side the Player faces
#   out_of_range  (480, 96)   left end of the plank at row 6, columns 30 and 31: 69 px above the hitbox centre of a Player on the floor
#   dynamite_point (672, 128) left end of the plank at row 8, columns 42 and 43 (the Dynamite Ability: a point of another Ability)
#   tie_a, tie_b  (704, 160), (720, 160): both ends of the one plank at row 10, column 44
def _gp(index, x, y, ability):
    return dict(index=index, x=x, y=y, landing=(x - 8, y - 24), ability=ability)
GP = {"doorway": _gp(0, 16, 160, LASSO), "in_range": _gp(1, 128, 128, LASSO), "behind": _gp(2, 304, 160, LASSO), "out_of_range": _gp(3, 480, 96, LASSO),
      "dynamite_point": _gp(4, 672, 128, OTHER_SKILL), "tie_a": _gp(5, 704, 160, LASSO), "tie_b": _gp(6, 720, 160, LASSO)}
REACH_X = 16                    # engine fix list item 7 (grapple.s GP_REACH_X)
FLOOR_Y = 152                   # the Player's y when standing on the floor of the Room; an airborne start 40 pixels above it is y 112
def px(r, axis="ph_x"):
    """The pixel part of a position read as ("ph_x", 0, 3) or ("ph_y", 0, 3): fraction, then the 16 bit pixel."""
    return r[axis] >> 8
def fx(r, axis="ph_x"):
    return r[axis] & 255
def vel(r, name="ph_vx"):
    """A Fixed_Point_8_8 velocity read as (name, 0, 2), signed."""
    v = r[name]
    return v - 65536 if v >= 32768 else v
def grapple_points(b: Built):
    """The Grapple_Points of the Room `grapple` as the blob has them: (x, y, landing_x, landing_y, ability) in blob order."""
    return decode_room_blob((b.rom.parent / "data" / "room_grapple.bin").read_bytes())["grapple_points"]
def grapple_steps(x, y, frames, *, airborne=False, left=False, pad=PAD_B, sel=LASSO_SEL, abilities=1 << LASSO, health=50, extra=(), first_pad=None):
    """The Steps that load the Room `grapple`, put the Player at (x, y) (pixels, fraction 0, velocity 0), equip a Special_Item, and then run `frames` frames of operation 21 one Step each
    (wp_n = 1 so that every frame is recorded; the first frame has `first_pad` (default `pad`: the B press), later frames have `pad & ~PAD_B`, the other buttons held). Returns (steps, first),
    `first` being the index of the first operation 21 Step. `extra` are more (symbol, offset, value, bytes) writes made before the first frame."""
    ox, oy, w, h = hitbox()
    cfg = [("ph_hbx", 0, ox, 1), ("ph_hby", 0, oy, 1), ("ph_hbw", 0, w, 1), ("ph_hbh", 0, h, 1), ("tf_speed", 0, 0, 1), ("tf_mode", 0, 0, 1), ("ph_paused", 0, 0, 1),
           ("ph_state", 0, GROUNDED, 1), ("wp_n", 0, 1, 1), ("cam_x", 0, 0, 2), ("vcam_y", 0, 0, 2)]
    put = [("ph_x", 0, 0, 1), ("ph_x", 1, x, 2), ("ph_y", 0, 0, 1), ("ph_y", 1, y, 2), ("ph_vx", 0, 0, 2), ("ph_vy", 0, 0, 2), ("ph_prev", 0, 0, 1), ("ph_kb", 0, 0, 1), ("ph_inv", 0, 0, 1),
           ("ph_health", 0, health, 1), ("ph_coyote", 0, 0, 1), ("ph_buffer", 0, 0, 1), ("ph_ev", 0, 0, 1), ("ph_state", 0, AIRBORNE if airborne else GROUNDED, 1),
           ("ph_flags", 0, (FACING_LEFT if left else 0) | (0 if airborne else STANDING), 1), ("ability_mask", 0, abilities & 0xFF, 1), ("ability_mask", 1, abilities >> 8, 1),
           ("wpn_sel", 0, sel, 1), ("audio_sfx_req", 0, 0, 1)] + list(extra)
    steps = [Step(0, cfg), Step(3, [], room=GRAPPLE_ROOM), Step(8), Step(4)]
    first = len(steps)
    for i in range(frames):
        steps.append(Step(OP_GRAPPLE, put if i == 0 else [], pad=(pad if first_pad is None else first_pad) if i == 0 else pad & ~PAD_B))
    return steps, first
def n_live(r):
    return sum(1 for i in range(POOLREAD) if (r[("enemy_state", i) if i else "enemy_state"] >> 5) != 0)
@emulator
def test_the_room_load_spawns_the_entry_wave_before_the_first_gameplay_frame_nearest_first_and_a_doorway_transition_completes(built):
    ox, oy, w, h = hitbox()
    cfg = [("ph_hbx", 0, ox, 1), ("ph_hby", 0, oy, 1), ("ph_hbw", 0, w, 1), ("ph_hbh", 0, h, 1), ("tf_speed", 0, 0, 1), ("tf_mode", 0, 0, 1), ("ph_paused", 0, 0, 1),
           ("ph_state", 0, 0, 1), ("wp_margin", 0, 8, 1), ("wp_max", 0, 1, 1), ("wp_gameplay", 0, 0, 1)]
    st = [Step(0, cfg), Step(3, [("ph_x", 1, 24, 2), ("ph_y", 1, 152, 2)], room=START), Step(8)]
    gameplay = []
    for _ in range(4):
        gameplay.append(len(st))
        st += [Step(12), Step(8)]
    st += [Step(3, [("ph_x", 1, 756, 2), ("ph_y", 1, 152, 2)], room=START), Step(8), Step(4), Step(2, [("tr_prev", 0, 0, 1), ("ph_state", 0, 0, 1)], pad=RIGHT)]      # the Player at the east Doorway: triggers_test starts the transition
    first = len(st)
    for _ in range(80):
        st += [Step(12), Step(8)]
    for _ in range(2):
        st += [Step(12), Step(8)]
    recs, _ = play(built, st, READS)
    # the start Room (task 10.8a, decision 41): the Room load spawned the placements inside the view plus the margin, nearest first, in one pass; every gameplay frame sees all of them
    live = [n_live(recs[i]) for i in gameplay]
    assert live[:3] == [3, 3, 3], live
    near = sorted(range(len(built.start)), key=lambda k: (max(0, built.start[k][1] - 255, 0 - built.start[k][1]), k))[:3]
    assert [recs[gameplay[2]][("enemy_def", i) if i else "enemy_def"] for i in range(3)] == [built.start[k][0] for k in near]
    # the transition: running frames, one completed frame, then gameplay frames again in hub
    res = [recs[i]["wp_result"] for i in range(first, len(st), 2)]
    assert res[0] == TF_RUNNING and TF_COMPLETED in res, res
    done = res.index(TF_COMPLETED)
    assert all(r == TF_RUNNING for r in res[:done]) and res[done + 1:done + 3] == [TF_GAMEPLAY, TF_GAMEPLAY], res
    after = recs[first + 2 * (done + 1)]
    assert after["rl_index"] == HUB and after["wp_gameplay"] == recs[first + 2 * done]["wp_gameplay"] + 1
@emulator
def test_a_press_in_range_pulls_the_player_to_the_landing(built):
    """Smoke test of operation 21 (task 10.6 part E, engine fix list item 7): the Player stands at (112, 152) facing right with the Lasso, the hitbox centre (120, 165) 8 px from the
    Grapple_Point `in_range` (128, 128) in x and 37 in y; the B press starts the pull, the Player is GRAPPLING with its index and then stands on the ledge end at the landing (120, 104),
    the hitbox (123 to 132) half over the drop, GROUNDED and standing, and stays there."""
    assert grapple_points(built) == [(g["x"], g["y"], *g["landing"], g["ability"]) for g in GP.values()]
    steps, first = grapple_steps(112, FLOOR_Y, 40)
    recs, _ = play(built, steps, GP_READS)
    press = recs[first]
    assert press["wp_result"] == 4 and press["ph_state"] == GRAPPLING and press["ph_gp_index"] == GP["in_range"]["index"] and press["ph_kb"] > 0 and press["audio_sfx_req"] == 0
    after = [recs[first + i] for i in range(40)]
    done = next(i for i, r in enumerate(after) if r["ph_state"] == GROUNDED)
    assert 8 <= done <= 20 and all(r["ph_state"] == GRAPPLING for r in after[:done])
    end = after[done]
    assert (px(end), px(end, "ph_y")) == GP["in_range"]["landing"] and end["ph_flags"] & STANDING
    assert (px(after[-1]), px(after[-1], "ph_y")) == GP["in_range"]["landing"] and after[-1]["ph_state"] == GROUNDED
    assert vel(end) == 0 and vel(end, "ph_vy") == 0 and fx(end) == 0
