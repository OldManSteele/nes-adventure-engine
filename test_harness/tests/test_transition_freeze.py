"""Task 10.5 part E: the freeze check (R14.2 to R14.5) on the real Enemy, projectile and timer RAM of the combined ROM (`nesbuild build games/combat_world --combat-world`).
The region is the BSS of enemy.o (Enemy_Pool, Spawn_Queue, armed bits, window), weapon.o (Temporary_Weapon, Item_Ammo, fire timer, Swing, SELECT position, Ability_Mask), proj.o (Player and
Enemy projectile slots), combat.o and enemy_a.o (Enemy_Random), plus the 13 zero-page bytes of proj.o. Addresses are the segment start plus the module offset of the map file, read as
symbol plus offset (the same sources as test_enemy.py::test_the_pool_is_100_bytes_of_engine_ram_and_the_code_is_in_bank_4_only).
Scenario: live Enemies (spawned by gameplay frames), two live Player projectiles, a live Enemy projectile, a timed Temporary_Weapon, a Swing in progress, the attack button (B) and SELECT held
through every transition frame. Checks: every byte of the region on every running transition frame equals the byte before the first transition frame (R14.3, R14.4, and R14.2 for the held
input); it changes on gameplay frames. Excluded: the Room load, where the Engine reseeds Enemy_Random, clears the pool and the Enemy projectiles, arms the placements and spawns the
entry wave by design (docs/maintainer-notes/task-10/10.5-plan.md section 12; task 10.8a, decisions 41 and 43, R29.24, R29.31): in a Transition_Scroll the arrival call (the TF_COMPLETED one),
in a Fade_Transition the first load frame (fd_phase FP_LOAD, the playfield black), after which the region is frozen again at its new value until the first gameplay frame; and the gameplay
frames after the arrival. Nothing else is excluded. damage_player (probe operation 14) on transition frames returns
PH_DAMAGE_NONE and changes neither Health, invincibility nor Knockback (R14.5). Long tests: none."""
from __future__ import annotations
import re
import pytest
from test_combat_world_probe import built, emulator   # noqa: F401  (built is the module fixture)
from test_transition_enemies import Crossing, HUB, POOL, RIGHT, START, UP, Seq, live
from test_world import Step, play
B_BTN, SELECT_BTN = 0x40, 0x20
HELD = B_BTN | SELECT_BTN
PH_FULL = 5
SW_RECOVERY = 3
TIMED_TEMP = 0x8000 | 1200                                       # rapid_fire, a timed Temporary_Weapon: bit 15 marks the time limit
MODULES = ("enemy.o", "weapon.o", "proj.o", "combat.o", "enemy_a.o")
GP_INDEX = 3                                                     # the Grapple_Point index byte (ph_gp_index, task 10.6 decision 7) joins the region: set before the transition, equal on every running frame
GAMEPLAY_BEFORE = 2                                              # gameplay frames between the setup and the trigger
SINGLE = [("wp_result", 0, 1), ("tf_mode", 0, 1), ("ph_state", 0, 1), ("ph_health", 0, 1), ("ph_inv", 0, 1), ("ph_kb", 0, 1), ("ph_gp_index", 0, 1), ("wpn_sel", 0, 1), ("wpn_since_shot", 0, 1),
          ("wpn_swing_phase", 0, 1), ("wpn_tmp_val", 0, 2), ("proj_kind", 0, 8), ("rl_index", 0, 1), ("enemy_state", 0, POOL), ("fd_phase", 0, 1)]
FP_LOAD = 4                                                      # fade.h fd_phase
def regions(built):
    """[(anchor symbol, offset, size)] of the BSS of each module and of the zero page of proj.o, from the map file."""
    text = (built.rom.parent / "combat_world-combatworld.map").read_text()
    start = {m.group(1): int(m.group(2), 16) for m in re.finditer(r"^(ZEROPAGE|BSS)\s+([0-9A-F]{6})\s", text.split("Segment list:")[1], re.M)}
    mods, cur = {}, None
    for line in text.split("Segment list:")[0].splitlines():
        if re.match(r"^\S+\.o:$", line):
            cur = line[:-1]
        elif cur and (m := re.match(r"^\s+(ZEROPAGE|BSS)\s+Offs=(\w+)\s+Size=(\w+)", line)):
            mods.setdefault(cur, []).append((m.group(1), start[m.group(1)] + int(m.group(2), 16), int(m.group(3), 16)))
    out = []
    for mod in MODULES:
        for seg, addr, size in mods[mod]:
            if seg == "ZEROPAGE":
                out.append(("pj_ptr", addr - built.sym["pj_ptr"], size))
            else:
                out.append(("enemy_def", addr - built.sym["enemy_def"], size))
    assert sum(s for _, _, s in out) >= 24 * POOL + 11 + 17 + 80 + 13 + 10 + 2 - 1, out
    return out
def region(r, regs):
    """The whole region of one record as bytes."""
    return b"".join(r[(n, o) if o else n].to_bytes(c, "little") for n, o, c in regs)
def run_scenario(b, kind):
    """kind: scroll (start.east to hub) or fade (hub.up to climb). Returns (Seq, Crossing, regs, the indices of the op 14 steps, the setup step)."""
    regs = regions(b)
    s = Seq(b, START if kind == "scroll" else HUB, 756 if kind == "scroll" else 120, 152 if kind == "scroll" else 100)
    s.frames(8, pad=0)
    live_state = [("ph_health", 0, PH_FULL, 1), ("ph_inv", 0, 0, 1), ("ph_kb", 0, 0, 1)]
    s.add(Step(14, live_state))                                  # the control: on a gameplay frame the damage is taken
    s.add(Step(8))
    control = len(s.steps) - 2
    setup = s.add(Step(0, live_state + [
                                        ("wpn_tmp_type", 0, 0, 1), ("wpn_tmp_val", 0, TIMED_TEMP, 2), ("wpn_ammo", 0, 3, 1), ("ability_mask", 0, 0x08, 1), ("wpn_sel", 0, 0, 1),
                                        ("wpn_fire_id", 0, 1, 1), ("wpn_swing_phase", 0, SW_RECOVERY, 1), ("wpn_swing_timer", 0, 100, 1),
                                        ("ph_gp_index", 0, GP_INDEX, 1)]
                       + [(n, i, v, 1) for i, (x, y) in enumerate((((740 * 16, 150 * 16), (730 * 16, 140 * 16)) if kind == "scroll" else ((130 * 16, 100 * 16), (140 * 16, 90 * 16)))) for n, v in (("proj_kind", 1), ("proj_age", 0), ("proj_xlo", x & 255), ("proj_xhi", x >> 8),
                                                                                                                    ("proj_ylo", y & 255), ("proj_yhi", y >> 8), ("proj_vx", 8), ("proj_vy", 0), ("proj_owner", 0))]))
    for e in range(5):                                           # an Enemy projectile from each live Enemy that has one to shoot
        s.add(Step(18, [("wp_a", 0, e, 1), ("wp_b", 0, 0, 1)]))
        s.add(Step(8))
    s.frames(GAMEPLAY_BEFORE, pad=0)
    s.add(Step(0, [("ph_health", 0, PH_FULL, 1), ("ph_inv", 0, 0, 1), ("ph_kb", 0, 0, 1)]))      # the control damage left invincibility: clear it
    s.trigger(756 if kind == "scroll" else 116, 152 if kind == "scroll" else 0, HELD | (RIGHT if kind == "scroll" else UP), vy=0 if kind == "scroll" else 0xFF00)
    first = len(s.steps)
    dmg = []
    for i in range(600 if kind == "fade" else 220):
        if i in (0, 5, 30):
            dmg.append(s.add(Step(14)))
        s.add(Step(12, pad=HELD))
        s.add(Step(8))
    s.recs, _ = play(b, s.steps, SINGLE + [(n, o, c) for n, o, c in regs] + [("sp_armed", 0, 1)])
    return s, Crossing(s, first, 3), regs, dmg, control
@pytest.fixture(scope="module")
def runs(built):
    cache = {}
    def get(kind):
        if kind not in cache:
            cache[kind] = run_scenario(built, kind)
        return cache[kind]
    return get
@emulator
@pytest.mark.parametrize("kind", ["scroll", "fade"])
def test_the_enemy_projectile_and_timer_ram_is_unchanged_on_every_transition_frame_and_changes_on_gameplay_frames(runs, kind):
    """R14.3, R14.4, R14.2: the real region (about 234 bytes with the default pool of 4, 258 with 5, since task 10.8 decision 37) on every running frame of the transition equals the region before the first one, with B and SELECT held; it changes on gameplay frames."""
    s, cr, regs, dmg, control = runs(kind)
    before = s.recs[cr.before]
    frozen = region(before, regs)
    assert len(frozen) >= 248 - 24 * (5 - POOL)      # 24 bytes less for each pool entry under the 5 of before decision 40
    # the state the test sets up is live when the transition starts
    assert len(live(before)) >= 3
    kinds = before["proj_kind"].to_bytes(8, "little")
    assert kinds[0] and kinds[1] and any(kinds[4:]), f"two Player projectiles and an Enemy projectile are live: {kinds.hex()}"
    assert before["wpn_tmp_val"] & 0x8000 and 0 < before["wpn_tmp_val"] & 0x7FFF < 1200 and before["wpn_swing_phase"] == SW_RECOVERY
    # gameplay frames change the region (the Enemies move, the timers count)
    gp = [i for i, st in enumerate(s.steps) if st.op == 12 and i < cr.run[0]][-GAMEPLAY_BEFORE - 2:]
    states = [region(s.recs[i], regs) for i in gp]
    assert all(a != b for a, b in zip(states, states[1:])), "every gameplay frame changes the region"
    # transition frames do not, except the Room load of a Fade_Transition (task 10.8a): one frame, after which the new region is frozen in turn
    assert len(cr.run) >= 50
    load = next((i for i in cr.run if region(s.recs[i], regs) != frozen), None)
    if kind == "scroll":
        assert load is None, "a Transition_Scroll has no Room load before the arrival"
    else:
        assert load is not None and s.recs[load]["fd_phase"] == FP_LOAD, "the region changes in the fade's Room load and nowhere before it"
        at = s.recs[load]
        assert at["proj_kind"].to_bytes(8, "little")[:4] == kinds[:4] and not any(at["proj_kind"].to_bytes(8, "little")[4:]), "the load clears the Enemy projectiles only (decision 43)"
        assert (at["wpn_tmp_val"], at["wpn_swing_phase"], at["wpn_sel"], at["ph_gp_index"]) == (before["wpn_tmp_val"], before["wpn_swing_phase"], before["wpn_sel"], before["ph_gp_index"])
    for i in cr.run:
        want = frozen if load is None or i < load else region(s.recs[load], regs)
        r = region(s.recs[i], regs)
        assert r == want, f"step {i}: bytes {[k for k in range(len(r)) if r[k] != want[k]]} of the region changed in a transition frame"
        assert s.recs[i]["ph_gp_index"] == GP_INDEX, f"step {i}: the Grapple_Point index changed in a transition frame"
    # arrival (excluded): the pool is cleared by design, so the region differs there
    assert region(s.recs[cr.done], regs) != frozen
@emulator
@pytest.mark.parametrize("kind", ["scroll", "fade"])
def test_damage_on_a_transition_frame_changes_neither_health_nor_invincibility_and_returns_none(runs, kind):
    """R14.5: damage_player(1, 0, 0), the call that an Enemy contact and an Enemy projectile make, on three transition frames with Enemies and projectiles live: PH_DAMAGE_NONE, Health, invincibility
    and Knockback as before, the region unchanged. The same call on a gameplay frame (the control) takes 1 Health."""
    s, cr, regs, dmg, control = runs(kind)
    c = s.recs[control]
    assert c["wp_result"] != 0 and c["ph_health"] == PH_FULL - 1 and c["ph_inv"] != 0, "the control damage works on a gameplay frame"
    before = s.recs[cr.before]
    assert (before["ph_health"], before["ph_inv"], before["ph_kb"]) == (PH_FULL, 0, 0)
    frozen = region(before, regs)
    for i in dmg:
        assert i > cr.before and i + 1 < cr.done, i             # inside the running transition
        r = s.recs[i]
        assert (r["wp_result"], r["ph_health"], r["ph_inv"], r["ph_kb"]) == (0, PH_FULL, 0, 0), (i, r["wp_result"])
        assert region(r, regs) == frozen
@emulator
def test_the_attack_button_and_select_held_through_a_transition_fire_no_shot_and_cycle_nothing(runs):
    """R14.2 on a Transition_Scroll: B and SELECT held on every transition call. No projectile slot changes, SELECT leaves the cycle position (a Special_Item is held, so a cycle would move it), the
    fire timer and the Swing, and no shot is fired."""
    s, cr, regs, dmg, control = runs("scroll")
    before = s.recs[cr.before]
    for i in cr.run:
        r = s.recs[i]
        assert r["proj_kind"] == before["proj_kind"] and r["wpn_sel"] == before["wpn_sel"] == 0
        assert r["wpn_since_shot"] == before["wpn_since_shot"] and r["wpn_swing_phase"] == before["wpn_swing_phase"] and r["wpn_tmp_val"] == before["wpn_tmp_val"]
