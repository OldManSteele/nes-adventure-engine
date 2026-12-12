"""Task 10.7 fix pass H1: the shots of the arena ROM (`nesbuild build games/arena --arena`) are drawn and a forward pistol shot from a standing Player hits a floor Enemy.
One emulator run (test_harness/lua/arena_shots.lua): in the yard the Player faces right (the walker is at x 170) and presses B once; then the cellar until an Enemy projectile is live; then the tower and back
to the yard, and the same shot again. Expected values come from projectiles.yaml and sprites.yaml (the bullet's `spark` Sprite: hitbox 2 by 2 at offset 3, 3, one Tile, palette 1; drawn with the arena's 2 by 2 dot Tile $05 of chr.s, engine fix list item 1) and
proj.s's rule (the centre of the hitbox on the centre of the projectile; OAM y = screen line - 1, the Playfield starts at line 32), not from an earlier run. Long tests: none."""
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
ARENA = HARNESS_DIR.parent / "games" / "arena"
emulator = pytest.mark.emulator
HIDDEN, PLAYFIELD_TOP = 0xFF, 32
PROJ_STANDIN_TILE = 0x05                       # chr.s, ARENA: the 2 by 2 dot in the stand-in sprite bank (until task 13.3 draws from the sprite_table)
SPRITES = {s["name"]: s for s in yaml.safe_load((ARENA / "config" / "sprites.yaml").read_text())["sprites"]}
BULLET = SPRITES[next(p for p in yaml.safe_load((ARENA / "config" / "projectiles.yaml").read_text())["projectiles"] if p["name"] == "bullet")["sprite"]]
HB = BULLET["hitbox"]
DX, DY = HB["offset_x"] + HB["width"] // 2, HB["offset_y"] + HB["height"] // 2       # the centre's distance from the Sprite origin
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("arena_shots")
    assert build_project(ARENA, root / "build", arena=True) == 0
    out = root / "build" / "arena-arena"
    result = run_rom(out / "arena-arena.nes", load_symbols(out / "arena-arena.lbl"), (HARNESS_DIR / "lua" / "arena_shots.lua").read_text(), timeout_s=120, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
def lines(run, tag):
    out, n = [], 0
    while f"{tag}_{n}" in run.info:
        out.append([int(v) for v in run.info[f"{tag}_{n}"].split(",")])
        n += 1
    return out
def oam_of(cx, cy, cam, vcam):
    return (cy - vcam - DY + PLAYFIELD_TOP - 1, cx - cam - DX)
def check_player_shot(rows):
    """Every frame with a live Player projectile in slot 0 shows it in OAM entry 8 (the dot Tile $05, palette 1) at the hitbox-centred place; a frame without one hides entry 8.
    The yard walker (pool entry 0) is hit: its Health falls or it leaves the active state while the bullet is live or on the frame it is freed."""
    live = 0
    for kind, cx, cy, cam, vcam, oy, ox, tile, attr, *_ in rows:
        if kind:
            live += 1
            assert (oy, ox) == oam_of(cx, cy, cam, vcam) and attr & 3 == BULLET["palette"] and tile == PROJ_STANDIN_TILE, (kind, cx, cy, cam, vcam, oy, ox, tile)
        else:
            assert oy == HIDDEN
    assert live >= 3
    first = rows[0]
    assert first[11] == 0                                                                    # the yard
    hit = [r for r in rows if r[9] != first[9] or r[10] != first[10]]
    assert hit, "the forward shot did not hit the walker"
    return live
@emulator
def test_a_forward_pistol_shot_is_drawn_and_hits_the_floor_walker_of_the_yard(run):
    x, y, _flags, ex, ey = (int(v) for v in run.info["start"].split(","))
    assert (x, y) == (96, 152) and ey == 176 - 16 and ex > x                                  # the walker stands on the floor (8 by 16), right of the Player (item 14 of task 10.8a: x 170)
    check_player_shot(lines(run, "y"))
@emulator
def test_after_the_tower_the_shot_is_drawn_with_vcam_y_0(run):
    """The tower's Camera is not 0 (it scrolls vertically); back in the yard vcam_y is 0 again, so the shot is drawn on the Player's line (it was left at the tower's value before)."""
    cam, _ = (int(v) for v in run.info["tower_cam"].split(","))
    assert cam > 0
    rows = lines(run, "t")
    assert all(r[4] == 0 for r in rows)
    check_player_shot(rows)
@emulator
def test_the_enemy_projectiles_are_drawn_in_oam_16_to_23(run):
    """In the cellar: the k-th live Enemy projectile (slots 4 to 7 in order) is in OAM entry 16 + k at the hitbox-centred place (the Room does not scroll); the rest are hidden."""
    n = 0
    while f"e_{n}" in run.info:
        head, *parts = run.info[f"e_{n}"].split(";")
        cam, vcam = (int(v) for v in head.split(","))
        slots = [tuple(int(v) for v in p.split(",")) for p in parts[:4]]
        oam = [tuple(int(v) for v in p.split(",")) for p in parts[4:]]
        want = [oam_of(cx, cy, cam, vcam) for kind, cx, cy in slots if kind]
        on = [w for w in want if 0 <= w[1] <= 255 and PLAYFIELD_TOP - 1 <= w[0] < 239]
        assert oam[:len(on)] == on, (n, slots, oam)
        assert all(o[0] == HIDDEN for o in oam[len(on):]), (n, oam)
        n += 1
    assert n == 30
