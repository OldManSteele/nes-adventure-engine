"""Slice Enemies and Boss of games/dust_and_iron: a left-facing entity is drawn mirrored about its origin (oam_build.s: x' = -x - 8 per Sprite offset), so a Sprite_Definition whose origin is not the middle
of the frame jumps by a frame width when the Enemy turns. One emulator run (lua/dust_enemy_oam.lua) pokes each Enemy facing right and then left in the street and reads its OAM Sprites: the same pixel
columns (no gap, no overlap), centered on the position, each row's Tiles in reverse order. The Boss (Parts of one Sprite_Definition drawn by the same builder) is checked on its definition: origin
at the middle of the frame and a hitbox centered on it. Needs cc65 and Mesen. Long tests: none."""
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "dust_and_iron"
CONF = PROJECT / "config"
ENEMIES = sorted(yaml.safe_load((CONF / "enemies.yaml").read_text())["enemies"], key=lambda e: e["name"])      # the Enemy definition index is the sorted name order
SPRITES = {s["name"]: s for s in yaml.safe_load((CONF / "sprites.yaml").read_text())["sprites"]}
BOSS_SPRITES = [b["sprite"] for b in yaml.safe_load((CONF / "bosses.yaml").read_text())["bosses"]]
LUA = (HARNESS_DIR / "lua" / "dust_enemy_oam.lua").read_text()
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("dust_enemy_oam")
    assert build_project(PROJECT, root / "build", game=True) == 0
    out = root / "build" / "dust_and_iron-game"
    ys = ", ".join(str(100 if e["archetype"] == "Sine_Flyer" else 176 - 8 * SPRITES[e["sprite"]]["frame_height"]) for e in ENEMIES)      # on the street floor (176), the flyer in the air
    result = run_rom(out / "dust_and_iron-game.nes", load_symbols(out / "dust_and_iron-game.lbl"), f"NDEFS = {len(ENEMIES)}\nYS = {{{ys}}}\n" + LUA, timeout_s=250, allow_lag=True, save_ram=bytes(8192))      # an erased Save_Slot: a Save_Record left by an earlier test would make the title CONTINUE
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    assert int(result.info['pstate_max']) < 6, result.info['pstate_max']      # no death (6) and no Room transition (8)
    return result
def read(run, i, facing):
    state, oam = run.info[f"e{i}_{facing}"].split("|")
    _st, x, _y, flags, cam = (int(v) for v in state.split(","))
    ents = [tuple(int(v) for v in e.split("/")) for e in oam.split()]            # (y, tile, attr, x)
    return x - cam, flags, [e for e in ents if e[0] != 0xFF and e[2] & 3 == 2 and abs(e[3] - (x - cam)) <= 16]      # the Enemy's own Sprites (the AI may move it a few pixels in the 5 frames)
@pytest.mark.emulator
@pytest.mark.parametrize("i", range(len(ENEMIES)), ids=[e["name"] for e in ENEMIES])
def test_an_enemy_covers_the_same_columns_facing_left_and_right_with_its_tiles_mirrored(run, i):
    d = SPRITES[ENEMIES[i]["sprite"]]
    w, h = d["frame_width"], d["frame_height"]
    sx_r, fr, right = read(run, i, 0)
    sx_l, fl, left = read(run, i, 1)
    assert fr & 1 == 0 and fl & 1 == 1, (fr, fl)
    right = sorted((y - min(e[0] for e in right), t, a, x - sx_r) for y, t, a, x in right)             # x relative to the position, y to the top row (the Enemy may sit a pixel apart)
    left = sorted((y - min(e[0] for e in left), t, a, x - sx_l) for y, t, a, x in left)
    assert right and len(right) == len(left) <= w * h, (right, left)                  # blank Tiles of a frame are not Sprites
    assert all(-4 * w <= x < 4 * w and x % 8 == (-4 * w) % 8 for _, _, _, x in right + left), (right, left)      # inside the frame's span, on its column grid
    mirror = sorted((y, t, -x - 8) for y, t, _, x in right)                                              # the column c Tile faces the column w-1-c
    assert mirror == sorted((y, t, x) for y, t, _, x in left), (ENEMIES[i]["name"], right, left)
    assert all(a & 0x40 for _, _, a, _ in left) and not any(a & 0x40 for _, _, a, _ in right)
    assert len({(y, x) for y, _, _, x in left}) == len(left)                                             # no overlap

@pytest.mark.parametrize("name", sorted({e["sprite"] for e in ENEMIES} | set(BOSS_SPRITES)))
def test_an_enemy_or_boss_sprite_definition_is_centered_on_its_origin(name):
    d = SPRITES[name]
    assert d["origin_x"] * 2 == d["frame_width"] * 8, (name, d["origin_x"], d["frame_width"])                  # mirrored about the origin = the frame's middle
    box = d["hitbox"]
    assert abs(2 * box["offset_x"] + box["width"]) <= 2, (name, box)                                           # the box is centered on the origin too
