"""Task 10.7 fix pass H1: the shots of the arena ROM (`nesbuild build games/arena --arena`) are drawn and a forward shot of rapid_fire (given by RAM writes: the Main_Weapon is melee) from a standing Player hits a floor Enemy.
One emulator run (test_harness/lua/arena_shots.lua): in the yard the Player faces right (the walker is at x 170) and presses B once; then the cellar until an Enemy projectile is live; then the tower and back
to the yard, and the same shot again. Expected values come from projectiles.yaml and sprites.yaml (the bullet's `spark` Sprite: hitbox 2 by 2 at offset 3, 3, one Tile, palette 1) and the sprite_table of the
build (task 13.3 part F1: the OAM builder draws the shot with the Tile of the `spark` frame in the Shared_Sprite_Bank, not the stand-in dot Tile $05 of chr.s) and the rule of proj.s (the centre of the
hitbox on the centre of the projectile; OAM y = screen line - 1, the Playfield starts at line 32), not from an earlier run. Since part F1 the shots are in the builder's entries after the Player's
(6 to 39, compact, in the order of R30.6 and the flicker rotation of R30.11), so a shot is found by its Tile there. Long tests: none."""
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
from nesbuild.sprites import decode_sprite_table
HARNESS_DIR = Path(__file__).resolve().parents[1]
ARENA = HARNESS_DIR.parent / "games" / "arena"
emulator = pytest.mark.emulator
HIDDEN, PLAYFIELD_TOP = 0xFF, 32
OLD_STANDIN_TILE = 0x05                        # chr.s, ARENA until task 13.3 part F1: the 2 by 2 dot of the stand-in sprite bank
SPRITES = {s["name"]: s for s in yaml.safe_load((ARENA / "config" / "sprites.yaml").read_text())["sprites"]}
BULLET = SPRITES[next(p for p in yaml.safe_load((ARENA / "config" / "projectiles.yaml").read_text())["projectiles"] if p["name"] == "bullet")["sprite"]]
RAPID_ROW = sorted(w["name"] for w in yaml.safe_load((ARENA / "config" / "weapons.yaml").read_text())["temporary_weapons"]).index("rapid_fire")
HB = BULLET["hitbox"]
DX, DY = HB["offset_x"] + HB["width"] // 2, HB["offset_y"] + HB["height"] // 2       # the centre's distance from the Sprite origin
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("arena_shots")
    assert build_project(ARENA, root / "build", arena=True) == 0
    out = root / "build" / "arena-arena"
    result = run_rom(out / "arena-arena.nes", load_symbols(out / "arena-arena.lbl"), f"local RAPID_ROW = {RAPID_ROW}\n" + (HARNESS_DIR / "lua" / "arena_shots.lua").read_text(), timeout_s=120, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    names = sorted(SPRITES)
    frame0 = decode_sprite_table((out / "data" / "sprite_table.bin").read_bytes())[names.index(BULLET["name"])].frames[0]
    assert len(frame0) == 1
    result.spark_tile = frame0[0][0]                                                           # the Tile of the spark frame in the sprite_table (Shared_Sprite_Bank)
    return result
def entries(text):
    return [tuple(int(v) for v in e.split("/")) for e in text.split()]                       # (y, tile, attr, x) of OAM entries 6 to 39
def sparks(run, ents):
    return [e for e in ents if e[0] != HIDDEN and e[1] == run.spark_tile]
def lines(run, tag):
    out, n = [], 0
    while f"{tag}_{n}" in run.info:
        head, ents = run.info[f"{tag}_{n}"].split(";")
        out.append(([int(v) for v in head.split(",")], entries(ents)))
        n += 1
    return out
def oam_of(cx, cy, cam, vcam):
    return (cy - vcam - DY + PLAYFIELD_TOP - 1, cx - cam - DX)
def check_player_shot(run, rows):
    """Every frame with a live Player projectile in slot 0 shows it once among the builder's entries, with the Tile of the `spark` frame of the sprite_table and its palette 1, at the hitbox-centred
    place; a frame without one shows no spark Tile (the yard's walker does not shoot). The yard walker (pool entry 0) is hit: its Health falls or it leaves the active state while the bullet is live
    or on the frame it is freed."""
    assert run.spark_tile != OLD_STANDIN_TILE
    live = 0
    for (kind, cx, cy, cam, vcam, *_), ents in rows:
        shown = sparks(run, ents)
        if kind:
            live += 1
            oy, ox = oam_of(cx, cy, cam, vcam)
            assert shown == [(oy, run.spark_tile, BULLET["palette"], ox)], (kind, cx, cy, cam, vcam, shown)
        else:
            assert shown == []
    assert live >= 3
    first = rows[0][0]
    assert first[7] == 0                                                                     # the yard
    hit = [r for r, _ in rows if r[5] != first[5] or r[6] != first[6]]
    assert hit, "the forward shot did not hit the walker"
    return live
@emulator
def test_a_forward_rapid_fire_shot_is_drawn_and_hits_the_floor_walker_of_the_yard(run):
    x, y, _flags, ex, ey = (int(v) for v in run.info["start"].split(","))
    assert (x, y) == (96, 152) and ey == 176 - 16 and ex > x                                  # the walker stands on the floor (8 by 16), right of the Player (item 14 of task 10.8a: x 170)
    check_player_shot(run, lines(run, "y"))
@emulator
def test_after_the_tower_the_shot_is_drawn_with_vcam_y_0(run):
    """The tower's Camera is not 0 (it scrolls vertically); back in the yard vcam_y is 0 again, so the shot is drawn on the Player's line (it was left at the tower's value before)."""
    cam, _ = (int(v) for v in run.info["tower_cam"].split(","))
    assert cam > 0
    rows = lines(run, "t")
    assert all(r[4] == 0 for r, _ in rows)
    check_player_shot(run, rows)
@emulator
def test_the_enemy_projectiles_are_drawn_from_the_sprite_table_in_their_flicker_order(run):
    """In the cellar (the Player does not shoot): the live Enemy projectiles (slots 4 to 7) are drawn with the spark Tile and palette at the hitbox-centred place (the Room does not scroll), starting
    with the live slot `counter mod n` (R30.11; the counter of that build is oam_flicker - 1) and wrapping; one off the screen takes no entry."""
    n = 0
    while f"e_{n}" in run.info:
        head, *parts = run.info[f"e_{n}"].split(";")
        cam, vcam, after = (int(v) for v in head.split(","))
        slots = [tuple(int(v) for v in p.split(",")) for p in parts[:4]]
        live = [s for s in slots if s[0]]
        start = (after - 1) % 256 % len(live) if live else 0
        want = [oam_of(cx, cy, cam, vcam) for kind, cx, cy in live[start:] + live[:start]]
        on = [(y, run.spark_tile, BULLET["palette"], x) for y, x in want if 0 <= x <= 255 and PLAYFIELD_TOP - 1 <= y < 239]
        assert sparks(run, entries(parts[4])) == on, (n, slots, parts[4])
        n += 1
    assert n == 30
