"""Task 10.7 part D1: the Enemy and Swing stand-ins of the arena ROM (since task 13.3 part F1 the Enemies are drawn by the OAM builder, oam_build.s, from their sprite_table Sprite; since part F2 the Swing and the pickups too) (`nesbuild build games/arena --arena`, engine/src/arena_draw.c; decisions 2 and 9 of docs/spec-proposals/combat-10-7.md).
One emulator run (test_harness/lua/arena_draw.lua) fills the Enemy_Pool by RAM writes (the arena Rooms have no placements yet), reads the OAM entries behind the Player's and, after walking into the armory, giving the spear by RAM writes
and pressing B once, the whole OAM on every frame. Expected values are computed here from the pool bytes, the enemy_table row (read from the ROM by the script) and weapons.yaml
(spear Melee_Hitbox 24 by 8, offset 8, 6), not from an earlier run. Needs cc65 and Mesen like the other harness tests."""
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
ARENA = HARNESS_DIR.parent / "games" / "arena"
emulator = pytest.mark.emulator
HIDDEN, TOP, SWING_ATTR, PICKUP_ATTR = 0xFF, 31, 3, 2
PLAYER_BUDGET, ENEMY_BUDGET, PLAYFIELD_ROWS = 6, 8, 208      # games/arena physics.yaml sprite_budget.player and enemies
SWING_TILES = (0x5B, 0x5C)                                   # chr.s: the solid Tile and the bar Tile of the Swing
LETTERS = range(0x41, 0x5B)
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
    from nesbuild.sprites import decode_sprite_table
    result.sprites = decode_sprite_table((out / "data" / "sprite_table.bin").read_bytes())
    result.enemy_sprite = list((out / "data" / "enemy_sprite_table.bin").read_bytes())
    box = (out / "data" / "projectile_box_table.bin").read_bytes()
    result.shot_tiles = {t for k in range(box[0]) for t, _dx, _dy in result.sprites[box[1 + 16 * k + 10]].frames[0]}
    return result
def s8(v):
    return v - 256 if v > 127 else v
def snap(run, name):
    cam, typ = (int(v) for v in run.info["cam_" + name].split(","))
    assert typ != 2                                                                           # the armory does not scroll vertically
    pools, oam, after = run.info["snap_" + name].split("|")
    pools = [tuple(int(v) for v in p.split(",")) for p in pools.split(";")]
    oam = [tuple(int(v) for v in e.split("/")) for e in oam.split()]                        # (y, tile, attr, x) of entries 6 to 63
    return cam, pools, oam, int(after)
def expected(run, pools, cam, after):
    """The builder's Enemy entries (R30.11, R30.26, decision 2): the live pool entries in pool order, from the one at `counter mod n` (the counter of the build is the one after it, less 1), each its
    Sprite's frame 0 at the Enemy position minus the Camera (the origin), mirrored about the origin when it faces left (x - dx - 8 and the flip bit); a Sprite outside the screen or the Playfield
    takes no entry. The armory has no shots, so the Enemies follow the Player's entries."""
    live = [p for p in pools if p[0]]
    if not live:
        return []
    start = (after - 1) % 256 % len(live)
    out = []
    for state, xl, xyhi, yl, flags, d in live[start:] + live[:start]:
        sd = run.sprites[run.enemy_sprite[d]]
        x, y = xl + ((xyhi & 15) << 8) - cam, yl + ((xyhi >> 4) << 8)
        for tile, dx, dy in sd.frames[0]:
            sx = x - dx - 8 if flags & 1 else x + dx
            if 0 <= sx <= 255 and 0 <= y + dy < PLAYFIELD_ROWS:
                out.append((y + dy + TOP, tile, sd.palette | (0x40 if flags & 1 else 0), sx))
    return out[:ENEMY_BUDGET]
@emulator
@pytest.mark.parametrize("name", ["a", "cap"])
def test_each_live_enemy_has_its_sprite_at_its_position_minus_the_camera_and_the_rest_are_hidden(run, name):
    """Since task 13.3 part F1: an Enemy is its `figure` Sprite (1 by 2 Tiles, from the sprite_table) at its origin, drawn by the OAM builder in the entries after the Player's (6 on), in the order
    of the flicker rotation; a free or off-screen entry takes no entry and the entries behind the drawn ones (up to 39) are hidden, but for the Enemy projectiles (the Shooters placed here fire;
    category 4 follows the Enemies, test_sprites_arena.py checks it)."""
    cam, pools, oam, after = snap(run, name)
    assert len(pools) == 4 and len(oam) == 64 - PLAYER_BUDGET
    want = expected(run, pools, cam, after)
    assert oam[:len(want)] == want, (name, pools, oam[:len(want)], want)
    assert all(o[0] == HIDDEN or o[1] in run.shot_tiles or (o[2] == PICKUP_ATTR and o[1] in LETTERS) for o in oam[len(want):]), (name, oam[len(want):])      # the Enemy shots, the armory's pickups
    assert len(want) >= (4 if name == "a" else 8)                                            # pool of 4 (task 10.8): `a` has entries 0 and 1 on screen (entry 2 is free, entry 3 far to the right)
@emulator
def test_a_free_pool_hides_every_enemy_sprite(run):
    _, pools, oam, _ = snap(run, "free")
    assert all(o[0] == HIDDEN or o[1] in run.shot_tiles or (o[2] == PICKUP_ATTR and o[1] in LETTERS) for o in oam) and all(p[0] == 0 for p in pools)     # the shots of the Shooters freed just before may still fly; the armory's pickups
@emulator
def test_the_swing_rectangle_shows_for_twice_the_active_frames_as_entries_of_the_projectiles_and_weapons_category(run):
    """The Swing is drawn at the Player's place of each frame in the active phase and for as many frames again after it (the hit test stays in the active phase). Task 13.3 part F2: its Tiles are entries of
    the Player projectiles and weapons category (the Tile $5C bar for the spear's height of 4, palette 3), not the entries 40 to 47; each Tile once, and the three pickups of the Room are drawn as before."""
    active = drawn = after = 0
    for n in range(20):  # one record per pass of the main loop
        v = [int(x) for x in run.info[f"sw_{n}"].split(",")]
        _f, phase, _wid, flags, px, py, hbx, hby, hbw, hbh, cam = v[:11]
        ents = [v[11 + 4 * k: 15 + 4 * k] for k in range(64)]                                 # y, x, attr, tile of the 64 entries
        swing = sorted((y, x) for y, x, attr, tile in ents if attr == SWING_ATTR and tile in SWING_TILES and y != HIDDEN)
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
        want = sorted((cy + dy + TOP, x0 + dx - cam) for dx in range(0, SPEAR["width"], 8) for dy in range(0, SPEAR["height"], 8))
        assert swing == want, (n, swing, want)
        assert {tile for y, x, attr, tile in ents if attr == SWING_ATTR and y != HIDDEN} == {0x5C}      # a box of height 4: the bar Tile
        pickups = [tile for y, x, attr, tile in ents if attr == PICKUP_ATTR and tile in LETTERS and y != HIDDEN]
        assert len(pickups) == 3, (n, pickups)                                                 # the three pickups of the Room `armory` are drawn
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
