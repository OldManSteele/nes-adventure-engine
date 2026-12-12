"""Task 10.7 part D1: the Enemy and Swing stand-ins of the arena ROM (`nesbuild build games/arena --arena`, engine/src/arena_draw.c; decisions 2 and 9 of docs/spec-proposals/combat-10-7.md).
One emulator run (test_harness/lua/arena_draw.lua) fills the Enemy_Pool by RAM writes (the arena Rooms have no placements yet), reads OAM entries 24 to 39 and, after walking into the armory, giving the spear by RAM writes
and pressing B once, OAM entries 40 to 47 on every frame. Expected values are computed here from the pool bytes, the enemy_table row (read from the ROM by the script) and weapons.yaml
(spear Melee_Hitbox 24 by 8, offset 8, 6), not from an earlier run. Needs cc65 and Mesen like the other harness tests."""
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
ARENA = HARNESS_DIR.parent / "games" / "arena"
emulator = pytest.mark.emulator
HIDDEN, TOP, TILE, ENEMY_ATTR, SWING_ATTR, PICKUP_ATTR = 0xFF, 31, 1, 1, 3, 2
TEMPS = sorted(yaml.safe_load((ARENA / "config" / "weapons.yaml").read_text())["temporary_weapons"], key=lambda w: w["name"])
SPEAR = next(w for w in TEMPS if w["name"] == "spear")["melee_hitbox"]
LUA = f"local SPEAR_ROW = {[w['name'] for w in TEMPS].index('spear')}\n" + (HARNESS_DIR / "lua" / "arena_draw.lua").read_text()
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("arena_draw")
    assert build_project(ARENA, root / "build", arena=True) == 0
    out = root / "build" / "arena-arena"
    result = run_rom(out / "arena-arena.nes", load_symbols(out / "arena-arena.lbl"), LUA, timeout_s=250, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
def s8(v):
    return v - 256 if v > 127 else v
def rows(run):
    return [tuple(int(v) for v in r.split(",")) for r in run.info["rows"].split(";")]       # ER_W, ER_H, ER_OX, ER_OY
def snap(run, name):
    cam, typ = (int(v) for v in run.info["cam_" + name].split(","))
    assert typ != 2                                                                           # the armory does not scroll vertically
    entries = []
    for part in run.info["snap_" + name].split(";"):
        pool, o = part.split("|")
        entries.append((tuple(int(v) for v in pool.split(",")) if pool else None, tuple(int(v) for v in o.split(","))))
    return cam, entries
def expected(pool, cam, row):
    state, xl, xyhi, yl, flags, _ = pool
    w, _h, ox, oy = row
    x = xl + ((xyhi & 15) << 8) + (-s8(ox) - w if flags & 1 else s8(ox))
    y = yl + ((xyhi >> 4) << 8) + s8(oy)
    sx, sy = x - cam, y + TOP
    if state == 0 or sx < 0 or sx > 248 or sy < TOP or sy > 231:
        return HIDDEN
    return (sy, sx, TILE, ENEMY_ATTR)
@emulator
@pytest.mark.parametrize("name", ["a", "cap"])
def test_each_live_enemy_has_a_sprite_at_its_hitbox_minus_the_camera_and_the_rest_are_hidden(run, name):
    """Fix pass H1: an Enemy is 1 by 2 Tiles (the `figure` Sprite), so pool entry i uses OAM entries 24 + 2i (the top tile) and 25 + 2i (8 lines below); both are hidden for a free
    or off-screen entry, and the entries behind the pool (32 to 39 with a pool of 4) are hidden."""
    cam, entries = snap(run, name)
    table = rows(run)
    oam = [o for _, o in entries]                                                             # OAM entries 24 to 39
    pools = [pool for pool, _ in entries if pool is not None]
    assert len(pools) == 4 and len(oam) == 16
    shown = 0
    for i, pool in enumerate(pools):
        top, low = oam[2 * i], oam[2 * i + 1]
        want = expected(pool, cam, table[pool[5]]) if pool[0] else HIDDEN
        if want == HIDDEN:
            assert top[0] == HIDDEN and low[0] == HIDDEN, (i, pool, top, low)
        else:
            assert top == want, (i, pool, top, want)
            assert low == (want[0] + 8, *want[1:]), (i, pool, low, want)
            shown += 1
    assert all(o[0] == HIDDEN for o in oam[2 * len(pools):])                                   # entries 32 to 39: no pool entry behind them (pool of 4)
    assert shown >= (2 if name == "a" else 4)                                                 # pool of 4 (task 10.8): `a` has entries 0 and 1 on screen (entry 2 is free, entry 3 far to the right)
@emulator
def test_a_free_pool_hides_every_enemy_sprite(run):
    _, entries = snap(run, "free")
    assert all(o[0] == HIDDEN for _, o in entries) and all(pool[0] == 0 for pool, _ in entries if pool)
@emulator
def test_the_swing_rectangle_shows_for_twice_the_active_frames_in_the_entries_the_pickups_leave_free(run):
    """The Swing is drawn at the Player's place of each frame in the active phase and for as many frames again after it (the hit test stays in the active phase)."""
    active = drawn = after = 0
    for n in range(20):  # one record per pass of the main loop
        v = [int(x) for x in run.info[f"sw_{n}"].split(",")]
        _f, phase, _wid, flags, px, py, hbx, hby, hbw, hbh, cam = v[:11]
        ents = [v[11 + 3 * k: 14 + 3 * k] for k in range(8)]                                  # y, x, attr of entries 40 to 47
        swing = sorted((k, y, x) for k, (y, x, attr) in enumerate(ents) if attr == SWING_ATTR and y != HIDDEN)
        if phase != 2:
            if active == 3 and after < 3:                                                      # the frames after the last active frame
                after += 1
            else:
                assert swing == [], (n, phase)
                continue
        else:
            active += 1
        drawn += 1
        cx, cy = px + hbx + hbw // 2, py + hby + hbh // 2 + SPEAR["offset_y"]
        x0 = cx - SPEAR["offset_x"] - SPEAR["width"] if flags & 2 else cx + SPEAR["offset_x"]
        want = sorted((x0 + dx - cam, cy + dy + TOP) for dx in range(0, SPEAR["width"], 8) for dy in range(0, SPEAR["height"], 8))
        assert sorted((x, y) for _, y, x in swing) == want, (n, swing, want)
        assert [k for k, _, _ in swing] == [5, 6, 7]                                          # the unused entries, from the last one down: pickups draw first from entry 40
        assert all(attr == PICKUP_ATTR or y == HIDDEN for y, _x, attr in ents[:3])            # the three pickups of the Room `armory` are untouched
    assert drawn == 6 and after == 3                                                          # twice the active frames
    assert active == 3                                                                        # the spear's active frames (weapons.yaml active_frames 3)
@emulator
def test_the_cost_of_the_draw_routines_is_measured(run):
    """Not a limit: the cycles of the calls (entry to return) and of the whole loop pass are written for the part report (plan section 11, run with -s). The pool holds
    Max_Active_Enemies = 4 entries, so 16 live Enemies cannot be set up; the loop hides the other 12 of the 16 OAM entries."""
    for key in ("free", "cap"):
        for part in run.info["cost_" + key].split(","):
            name, v = part.split("=")
            total, n, last = (int(x) for x in v.split("/"))
            print("COST", key, name, "mean", total // max(n, 1), "last", last)
            assert name == "swing_draw" or n > 0                                  # the Swing routine returns at once when no Swing is active
    print("LOOP empty pool", run.info["loop_empty"], "cap Enemies", run.info["loop_cap"])
