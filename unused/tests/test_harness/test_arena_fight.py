"""Task 10.8 part 5: the Verify item of the group check, "a 5-minute scripted fight with the Max_Active_Enemies cap reached; check pool RAM, cycles". One emulator run
(test_harness/lua/arena_fight.lua) of the arena ROM (`nesbuild build games/arena --arena`): the Player enters the cap Room (`cellar`, 7 placements, 4 live Enemies at most) and fights there for
FIGHT_FRAMES = 18,000 NTSC frames (5 minutes). The scripted input: B in bursts (8 frames held, 4 released), walking left and right every 45 frames, a jump every 90, SELECT every 120 frames (the
Special_Item cycle dynamite, melee_special, lasso, main; the Temporary_Weapon rapid_fire is carried in every other 600 frames, else the Main_Weapon); Health and Item_Ammo are topped up. The Enemies are not
kept alive: they die, the queue fills the entries again (7 placements for a pool of 4), and when the pool is empty (all defeated) or the cycle has run LEAVE_AFTER frames from its first full pool, or the pool is below the cap with no placement queued (7 placements: the third defeat),
the Player leaves through the Door and enters again (all placements armed again). Per main-loop pass (frame_end; a Room load pass is skipped), the Lua checks and the test asserts:
 (1) the Enemy pool holds at most Max_Active_Enemies live entries, and the pool was full (4) in at least CAP_SHARE of the cellar passes;
 (2) at most 4 live Enemy projectiles (slots 4 to 7) and at most 4 live Player projectiles (slots 0 to 3);
 (3) pool RAM integrity: a state byte has a Lifecycle_State of 0 to 5 and a free entry's state byte is exactly 0; the bytes of a free Enemy entry and of a free projectile slot do not change while
     the entry is free (the engine writes them only when it spawns there, so a stray write into a free entry shows); every live Enemy's placement index is valid (below the 7 placements) and no two
     live Enemies own the same one; sp_queue holds 0xFF or a valid placement index, no duplicates, none owned by a live Enemy; projectile kinds are 0 to the projectile_table count;
     RAM that no linker segment owns (read from the map file: zero page gaps, the stack page below the hardware stack, the bytes after the last segment) is 0 in every pass, and the unused part
     of the software stack (below its measured peak) is still 0 at the end; the software stack peak is inside its limit (a margin of at least 16 of 128; the arena measured 63) and the
     hardware stack peak inside 64 minus 16 (run_rom checks both as well);
 (4) cycles: a pass over 29,780 cycles (NMI to frame_end, as test_arena_cycles.py) outside a Room load is allowed only in the cellar, at the rate of decision 38 (at most 40 over in
     11,000 passes, rounded up) and at most 35,000 cycles; none in another Room;
 (5) no BRK, no emulator reset, nmi_frames advances in every frame, nmi_errors stays 0, the Player is never dead, the run ends at the planned frame.
The figures print with -s, with the routine costs of the dearest pass of three classes (dynamite selected, a spawn pass, other) and the passes over the limit by event.
Measured (task 10.8 part 5): 18,000 frames, 77 cellar entries, cap share 0.832, at most 5 live Enemies, 3 Enemy and 4 Player projectiles, software stack 55 of 128, hardware stack 37 of 64,
no pool, RAM or run failure. Cycles: 749 of 9,498 cellar passes over 29,780 (decision 38's rate allows 444), max 42,390; 677 of them run explode_frame (the dynamite's explosion, about
10,000 cycles a pass with 5 Enemies; not measured by test_arena_cycles.py), the other 72 reach 37,334. So the last test fails until the user decides (a question in the task report).
Run time about 85 s (not a long test); run with --timeout=180."""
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
FIGHT_FRAMES = 18_000                                                     # 5 minutes of NTSC frames at 60 Hz
LIMIT = 29780                                                             # cycles of one frame (engine/docs/cpu-budget.md)
# Decision 38 (docs/spec-proposals/combat-10-7.md, user-approved): the arena cellar, with Max_Active_Enemies capped at 4, may lag in a few passes. Measured: 18 of 11,390 cellar passes over 29,780,
# max 34,535 (a pass with no spawn: enemy_frame 9,265, combat_frame 6,896, swing_draw 2,949). Allowed: at most 40 passes in 11,000 (the measured rate with a margin) and none above 35,000.
# Task 15 removes this allowance.
OVER_RATE = (40, 11000)
CEILING = 35000
CAP_SHARE = 0.75                                                          # measured 0.832 (7,901 of 9,498 cellar passes)
LEAVE_AFTER = 900                                                         # frames of a cycle (from its first full pool) after which the Player leaves although Enemies are alive
LEAVE_AT = 3                                                              # leave when at most this many Enemies are live and no placement is queued (the pool is below the cap for good this cycle)
POOL = 4                                                                  # Max_Active_Enemies of the arena (physics.yaml; also the default since decision 40)
HW_STACK = 64
ENEMIES = sorted(e["name"] for e in yaml.safe_load((ARENA / "config" / "enemies.yaml").read_text())["enemies"])
WEAPONS = yaml.safe_load((ARENA / "config" / "weapons.yaml").read_text())
TEMPS = sorted(WEAPONS["temporary_weapons"], key=lambda w: w["name"])
START_HEALTH = int(re.search(r"max_health:\s*(\d+)", (ARENA / "config" / "starting_state.yaml").read_text()).group(1))
def placements():
    things = [o for l in json.loads((ARENA / "maps" / "cellar.json").read_text())["layers"] if l["type"] == "objectgroup" for o in l["objects"]]
    return sum(1 for o in things if o["name"] in ENEMIES)
def unowned(map_text: str) -> list[int]:
    """RAM addresses ($00 to $77F) that no linker segment owns and that are not the hardware stack ($1C0 to $1FF); the software stack ($780 to $7FF) is checked at the end."""
    owned = set()
    for m in re.finditer(r"^(ZEROPAGE|TESTZP|OAM|DATA|BSS|TESTBSS)\s+([0-9A-F]{6})\s+([0-9A-F]{6})\s", map_text, re.M):
        owned.update(range(int(m.group(2), 16), int(m.group(3), 16) + 1))
    return [a for a in range(0x780) if a not in owned and not (0x200 - HW_STACK <= a < 0x200)]
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("arena_fight")
    assert build_project(ARENA, root / "build", arena=True) == 0
    out = root / "build" / "arena-arena"
    symbols = load_symbols(out / "arena-arena.lbl")
    guard = unowned((out / "arena-arena.map").read_text())
    lua = (f"local FIGHT_FRAMES = {FIGHT_FRAMES}\nlocal PLACEMENTS = {placements()}\nlocal RAPID_ROW = {[w['name'] for w in TEMPS].index('rapid_fire')}\nlocal START_HEALTH = {START_HEALTH}\n"
           f"local LEAVE_AFTER = {LEAVE_AFTER}\nlocal LEAVE_AT = {LEAVE_AT}\nlocal POOL = {POOL}\nlocal ASTATE_SIZE = 8\nlocal UNOWNED = {{{','.join(str(a) for a in guard)}}}\n"
           + (HARNESS_DIR / "lua" / "arena_fight.lua").read_text())
    result = run_rom(out / "arena-arena.nes", symbols, lua, timeout_s=900, allow_lag=True)         # the passes over the limit are checked against decision 38 below
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    result.map_guard = len(guard)
    return result
def figures(run):
    i = run.info
    n = {k: int(i[k]) for k in ("frames_fight", "passes", "load_passes", "cell_passes", "cell_cap_passes", "max_live", "max_eproj", "max_pproj", "over_cell", "over_other",
                                   "max_t", "max_t_cell", "max_t_other", "entries", "queue_passes", "leave_empty", "leave_timeout", "leave_few", "leave_other", "digest")}
    n["soft"] = int(i["measure_soft_stack_peak"]); n["hw"] = int(i["measure_hw_stack_peak"])
    return n
@emulator
def test_the_fight_runs_five_minutes_and_reports(run):
    n = figures(run)
    share = n["cell_cap_passes"] / n["cell_passes"]
    allowed = -(-OVER_RATE[0] * n["cell_passes"] // OVER_RATE[1])
    print(f"FIGHT frames {n['frames_fight']}, passes {n['passes']} (Room loads {n['load_passes']}), cellar passes {n['cell_passes']}, entries {n['entries']}, leave: empty {n['leave_empty']} "
          f"timeout {n['leave_timeout']} few {n['leave_few']} other {n['leave_other']}")
    print(f"FIGHT cap share {share:.3f} ({n['cell_cap_passes']} of {n['cell_passes']}); live histogram {run.info['cell_hist']}; max live Enemies {n['max_live']}, Enemy projectiles {n['max_eproj']}, "
          f"Player projectiles {n['max_pproj']}; passes with a queued placement {n['queue_passes']}")
    print(f"FIGHT stacks: software peak {n['soft']} of 128, hardware peak {n['hw']} of {HW_STACK}; guarded unowned RAM bytes {run.map_guard}")
    print(f"FIGHT cycles: passes over {LIMIT} in the cellar {n['over_cell']} of {n['cell_passes']} (allowed {allowed}, {n['over_cell'] / n['cell_passes']:.4f}), max {n['max_t_cell']}; other Rooms {n['over_other']} (max {n['max_t_other']}); "
          f"max of all {n['max_t']}; digest {n['digest']}")
    [print('FIGHT dearest', k, run.info[k]) for k in sorted(run.info) if k.startswith('dear_')]
    print("FIGHT passes over the limit by event (explode_frame ran or not; the pool grew or not; the Main_Weapon or the Temporary_Weapon):", run.info["over_keys"])
    assert n["frames_fight"] == FIGHT_FRAMES
    assert n["passes"] >= 0.95 * FIGHT_FRAMES
@emulator
def test_the_pool_holds_at_most_the_cap_and_reaches_it_in_most_passes(run):
    n = figures(run)
    assert n["max_live"] == POOL and n["entries"] >= 2
    assert n["cell_cap_passes"] / n["cell_passes"] >= CAP_SHARE
@emulator
def test_the_projectile_pools_never_hold_more_than_four(run):
    n = figures(run)
    assert n["max_eproj"] <= 4 and n["max_pproj"] <= 4 and n["max_eproj"] >= 1 and n["max_pproj"] >= 1
@emulator
def test_no_pool_or_ram_check_failed_and_the_game_kept_running(run):
    assert run.info["violations"] == "", run.info["violations"]
@emulator
def test_the_stacks_stay_inside_their_limits_and_the_unused_stack_is_untouched(run):
    n = figures(run)
    assert n["soft"] <= 128 - 16 and n["hw"] <= HW_STACK - 16
    ram = run.ram["cpu_end"]
    assert all(b == 0 for b in ram[0x780: 0x800 - n["soft"] - 1]), "a byte below the measured software stack peak was written"
@emulator
def test_the_passes_over_the_limit_are_only_the_cellar_ones_inside_decision_38(run):
    n = figures(run)
    allowed = -(-OVER_RATE[0] * n["cell_passes"] // OVER_RATE[1])
    assert n["over_other"] == 0, run.info["over_list"]
    assert n["over_cell"] <= allowed and n["max_t"] <= CEILING
