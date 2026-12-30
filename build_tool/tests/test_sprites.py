"""Task 7.8: Sprite_Definition converter, sprite CHR placement, `sprite_table` and `projectile_table` (R3.9 to R3.13, R3.15, R5.12 to R5.14,
R23.24, R23.35, R30.24). The sprite sheets are generated into a temporary copy of the fixture game; no emulator."""
from __future__ import annotations
import json
import random
import shutil
from pathlib import Path
import pytest
from hypothesis import given, settings, strategies as st
from PIL import Image
from nesbuild.build import BuildContext, stage_load
from nesbuild.chrconv import read_indexed_png
from nesbuild.diagnostics import ConfigErrors, ErrorList
from nesbuild.sprites import (AREA_TILE_BASE, AREA_TILES, SHARED_TILES, Hitbox, SpriteDef, animation_ids, build_sprites, chr_bank_for_area,
                              decode_frame_pixels, decode_projectile_table, decode_sprite_table, emit_projectile_table, place_tiles,
                              read_sprite_defs, room_scanlines, shot_headings, shot_velocities, AIM_HEADINGS, AIM_NAMES)
FIXTURE = Path(__file__).parent / "fixtures" / "schema" / "valid_game"


def write_png(path: Path, width: int, height: int, indices) -> None:
    im = Image.new("P", (width, height))
    im.putdata(list(indices))
    im.putpalette([c for i in range(256) for c in ((i * 16) % 256,) * 3])
    im.save(path)


def make_sheets(project: Path) -> None:
    """One sheet per Sprite_Definition of `config/sprites.yaml`, with random pixels (so Tiles differ), from the file as it is."""
    ctx = BuildContext(project=project, out_dir=Path("."))
    stage_load(ctx)
    for d in read_sprite_defs(ctx.models):
        rnd = random.Random(d.name)
        w, h = d.frame_width * 8 * d.frames, d.frame_height * 8
        write_png(project / d.sheet, w, h, [rnd.randrange(4) for _ in range(w * h)])


def edit(project: Path, name: str, old: str, new: str) -> None:
    p = project / "config" / name
    text = p.read_text()
    assert old in text, (name, old)
    p.write_text(text.replace(old, new, 1))


def add_placements(project: Path, room: str, objects: list[tuple[str, str, int, int]]) -> None:
    p = project / "maps" / f"{room}.json"
    data = json.loads(p.read_text())
    layer = data["layers"][1]
    for i, (kind, name, x, y) in enumerate(objects):
        layer["objects"].append({"id": 100 + i, "class": kind, "name": name, "x": x, "y": y, "width": 16, "height": 16, "properties": []})
    p.write_text(json.dumps(data))


@pytest.fixture
def project(tmp_path):
    proj = tmp_path / "game"
    shutil.copytree(FIXTURE, proj)
    edit(proj, "sprites.yaml", "frame_width: 4\n    frame_height: 4", "frame_width: 3\n    frame_height: 3")     # a Boss of 9 Sprites fits the budget of 12
    add_placements(proj, "start", [("Enemy", "rattlesnake", 64, 16), ("Enemy", "outlaw", 100, 16)])
    add_placements(proj, "hall", [("Boss", "stone_giant", 64, 16), ("Item", "heart", 20, 20)])
    make_sheets(proj)
    return proj


def load(proj: Path):
    ctx = BuildContext(project=proj.resolve(), out_dir=Path("."))
    stage_load(ctx)
    return ctx


def build(proj: Path):
    ctx = load(proj)
    errs = ErrorList()
    return build_sprites(proj, ctx.models, ctx.rooms, errs), errs, ctx


def msgs(errs: ErrorList) -> list[str]:
    return [e.format() for e in errs.errors]


# ------------------------------------------------------------------------------------------------ the valid fixture

def test_the_fixture_game_builds_and_counts_tiles_per_bank(project):
    sb, errs, _ = build(project)
    assert sb is not None and not errs.items
    assert sb.placement.shared_used == 24 + 1               # hero 2x3x4 and spark 1x1x1, every Tile different
    assert sb.placement.area_used == [("Frontier Town", 4 + 18 + 1)]      # snake 2x1x2, giant 3x3x2, coin 1x1x1
    assert len(sb.placement.shared_chr) == 64 * 16 and len(sb.placement.area_chr[0]) == 192 * 16
    assert [d.name for d in sb.defs] == ["coin", "giant", "hero", "snake", "spark"]


def test_identical_tiles_are_stored_once_per_bank(project):
    # coin and spark are the same picture: the Shared bank holds the Tile once, the Area bank (coin) its own copy
    write = lambda n, idx: write_png(project / "graphics" / f"{n}.png", 8, 8, idx)       # noqa: E731
    idx = [(x + y) % 4 for y in range(8) for x in range(8)]
    write("spark", idx)
    write("coin", idx)
    sb, errs, _ = build(project)
    assert not errs.items
    assert sb.placement.shared_used == 24 + 1
    assert sb.placement.area_used[0][1] == 4 + 18 + 1


def test_sprite_count_is_frame_width_times_frame_height(project):
    sb, _e, _c = build(project)
    assert {d.name: d.sprite_count for d in sb.defs} == {"coin": 1, "giant": 9, "hero": 6, "snake": 2, "spark": 1}


# ------------------------------------------------------------------------------------------------ the exact Config_Errors

def test_a_sheet_of_the_wrong_size_names_the_png_and_the_sprite_definition(project):
    write_png(project / "graphics" / "snake.png", 24, 8, [0] * 192)
    _sb, errs, _ = build(project)
    assert msgs(errs) == ["graphics/snake.png:1: sprites[snake].size: expected 32 x 8 pixels (frame width 2 x 8 x 2 frames, frame height 1 x 8), "
                          "found 24 x 8 pixels"]


def test_a_color_index_above_3_names_the_frame_tile_column_and_row(project):
    d = [d for d in read_sprite_defs(load(project).models) if d.name == "giant"][0]
    w, h = 3 * 8 * 2, 3 * 8
    img = Image.open(project / "graphics" / "giant.png")
    px = list(img.tobytes())
    px[(2 * 8 + 3) * w + (1 * 3 + 2) * 8 + 5] = 4         # frame 1, tile column 2, tile row 2, pixel (21+... ) below
    write_png(project / "graphics" / "giant.png", w, h, px)
    _sb, errs, _ = build(project)
    assert msgs(errs) == ["graphics/giant.png:1: sprites[giant].frame[1].tile[column 2, row 2]: expected pixel color indices 0 to 3, "
                          "found color index 4 at pixel (45, 19)"]
    assert d.frames == 2


def test_a_missing_sheet_names_the_png_and_the_sprite_definition(project):
    (project / "graphics" / "coin.png").unlink()
    _sb, errs, _ = build(project)
    assert len(errs.errors) == 1 and errs.errors[0].file == "graphics/coin.png" and errs.errors[0].field == "sprites[coin].file"


def test_a_sheet_that_is_not_indexed_color_is_refused(project):
    Image.new("RGB", (8, 8)).save(project / "graphics" / "coin.png")
    _sb, errs, _ = build(project)
    assert msgs(errs) == ["graphics/coin.png:1: sprites[coin].color_type: expected an indexed-color PNG (palette type), found mode RGB"]


def test_a_sheet_path_outside_the_project_is_refused(project):
    edit(project, "sprites.yaml", "sheet: graphics/coin.png", "sheet: ../coin.png")
    _sb, errs, _ = build(project)
    assert msgs(errs) == ["config/sprites.yaml:%d: sprites[coin].sheet: expected a path inside the Game_Project, found ../coin.png"
                          % errs.errors[0].line]


def test_an_unknown_sprite_reference_names_the_file_the_field_and_the_name(project):
    edit(project, "enemies.yaml", "sprite: snake", "sprite: lizard")
    with pytest.raises(ConfigErrors) as e:
        load(project)
    assert [x.format() for x in e.value.errors] == [
        'config/enemies.yaml:6: enemies[rattlesnake].sprite: expected the name of a Sprite_Definition defined in sprites.yaml, found "lizard"']


def test_a_sprite_definition_without_idle_is_refused(project):
    edit(project, "sprites.yaml", "      - name: idle\n        steps:\n          - {frame: 0, duration: 10}",
         "      - name: sit\n        steps:\n          - {frame: 0, duration: 10}")
    with pytest.raises(ConfigErrors) as e:
        load(project)
    assert [x.format() for x in e.value.errors] == [
        "config/sprites.yaml:49: sprites[snake].animations: expected an Animation named idle, found 1 entry, none with name idle"]


def test_a_step_with_a_missing_frame_is_refused(project):
    edit(project, "sprites.yaml", "- {frame: 0, duration: 10}\n          - {frame: 1, duration: 10}", "- {frame: 0, duration: 10}\n          - {frame: 2, duration: 10}")
    with pytest.raises(ConfigErrors) as e:
        load(project)
    assert [x.format() for x in e.value.errors] == [
        "config/sprites.yaml:53: sprites[snake].animations[idle].steps[1].frame: expected a frame index from 0 to 1 "
        "(this Sprite_Definition has 2 frames), found 2"]


def test_a_player_sprite_that_is_not_shared_is_refused(project):
    edit(project, "sprites.yaml", "placement: shared\n    hitbox: {width: 10", "placement: area\n    hitbox: {width: 10")
    _sb, errs, _ = build(project)
    assert msgs(errs) == ["config/sprites.yaml:%d: sprites[hero].placement: expected shared (the the Player (game.yaml player_sprite) uses this "
                          "Sprite_Definition, R5.13), found area" % errs.errors[0].line]


def test_a_weapon_projectile_sprite_that_is_not_shared_is_refused(project):
    edit(project, "sprites.yaml", "placement: shared\n    hitbox: {width: 4", "placement: area\n    hitbox: {width: 4")
    _sb, errs, _ = build(project)
    assert [e.field for e in errs.errors] == ["sprites[spark].placement"]
    assert "the Weapon" in errs.errors[0].expected


def test_a_player_hitbox_outside_the_ranges_is_refused_by_the_schema_check(project):
    edit(project, "sprites.yaml", "hitbox: {width: 10, height: 24", "hitbox: {width: 17, height: 24")
    with pytest.raises(ConfigErrors) as e:
        load(project)
    assert any("sprites[hero].hitbox.width" in x.field for x in e.value.errors)


# ------------------------------------------------------------------------------------------------ bank limits (synthetic Tiles)

def synthetic(name: str, tiles: int, placement: str) -> tuple[SpriteDef, list]:
    d = SpriteDef(name, "config/sprites.yaml", 1, f"graphics/{name}.png", 1, 1, tiles, 0, 0, 0, placement, Hitbox(8, 8, 0, 0), ())
    rnd = random.Random(name)
    return d, [[[bytes(rnd.randrange(256) for _ in range(16))]] for _ in range(tiles)]


def test_a_shared_bank_of_65_tiles_names_the_bank_the_count_the_limit_and_the_three_largest():
    parts = [synthetic("a", 30, "shared"), synthetic("b", 20, "shared"), synthetic("c", 10, "shared"), synthetic("d", 5, "shared")]
    errs = ErrorList()
    assert place_tiles([p[0] for p in parts], {p[0].name: p[1] for p in parts}, [], errs) is None
    assert msgs(errs) == ["config/sprites.yaml:1: Shared_Sprite_Bank: expected at most 64 Tiles, found 65 Tiles. "
                          "Largest Sprite_Definitions: a (30 Tiles), b (20 Tiles), c (10 Tiles)"]


def test_64_shared_tiles_fit():
    parts = [synthetic("a", 64, "shared")]
    assert place_tiles([parts[0][0]], {"a": parts[0][1]}, [], ErrorList()).shared_used == 64


def test_an_area_of_193_tiles_names_the_area_the_count_the_limit_and_the_three_largest():
    parts = [synthetic("a", 64, "area"), synthetic("b", 64, "area"), synthetic("c", 40, "area"), synthetic("d", 25, "area")]
    names = {p[0].name for p in parts}
    errs = ErrorList()
    assert place_tiles([p[0] for p in parts], {p[0].name: p[1] for p in parts}, [("Cave", 7, names)], errs) is None
    assert msgs(errs) == ["config/areas.yaml:7: areas[Cave]: expected at most 192 Tiles in the Area windows, found 193 Tiles. "
                          "Largest Sprite_Definitions: a (64 Tiles), b (64 Tiles), c (40 Tiles)"]


def test_an_area_tile_has_the_same_tile_number_in_every_area_that_shows_it():
    a, b, c = synthetic("a", 3, "area"), synthetic("b", 2, "area"), synthetic("c", 2, "area")
    areas = [("One", 1, {"a", "b"}), ("Two", 2, {"b", "c"}), ("Three", 3, {"c"})]
    res = place_tiles([a[0], b[0], c[0]], {"a": a[1], "b": b[1], "c": c[1]}, areas, ErrorList())
    num = res.tile_numbers
    assert num["b"] == [[[AREA_TILE_BASE + 3]], [[AREA_TILE_BASE + 4]]]          # b follows a in the order of names; a is only in Area One
    for area, names in enumerate(n for _a, _l, n in areas):
        bank = chr_bank_for_area(res, area)
        for name, src in (("a", a), ("b", b), ("c", c)):
            if name in names:
                for f, fr in enumerate(src[1]):
                    assert bank[num[name][f][0][0]] == fr[0][0]


def test_a_sprite_that_no_area_shows_gets_a_warning_and_no_tiles():
    a = synthetic("a", 2, "area")
    errs = ErrorList()
    res = place_tiles([a[0]], {"a": a[1]}, [("One", 1, set())], errs)
    assert res is not None and [e.severity for e in errs.items] == ["warning"] and res.area_used == [("One", 0)]


# ------------------------------------------------------------------------------------------------ the round trip (R5.14)

def test_the_chr_and_the_sprite_table_decode_to_the_sheet_pixels_offsets_and_animation_steps(project):
    edit(project, "sprites.yaml", "origin_x: 0\n    origin_y: 0\n    palette: 2", "origin_x: 3\n    origin_y: 5\n    palette: 2")    # snake
    sb, errs, ctx = build(project)
    assert not errs.items
    table = decode_sprite_table(sb.sprite_table)
    ids = animation_ids(sb.defs)
    for i, d in enumerate(sb.defs):
        e = table[i]
        assert (e.sprite_count, e.frame_width, e.frame_height, e.palette) == (d.sprite_count, d.frame_width, d.frame_height, d.palette)
        assert e.hitbox == d.hitbox
        assert e.animations == tuple((ids[a.name], a.loop, a.steps) for a in d.animations)
        area = 0 if d.placement == "area" else None
        bank = chr_bank_for_area(sb.placement, area)
        img = read_indexed_png(project / d.sheet, project, ErrorList())
        for f in range(d.frames):
            pix = decode_frame_pixels(e, f, bank)
            for y, row in enumerate(pix):
                for x, v in enumerate(row):
                    assert v == img.indices[y * img.width + f * d.frame_width * 8 + x]
            offsets = [(x, y) for _t, x, y in e.frames[f]]
            assert offsets == [(c * 8 - d.origin_x, r * 8 - d.origin_y) for r in range(d.frame_height) for c in range(d.frame_width)]
    snake = [d for d in sb.defs if d.name == "snake"][0]
    assert table[sb.sprite_index["snake"]].frames[0][0][1:] == (-3, -5)
    assert snake.origin_x == 3


def test_the_build_is_byte_identical_when_the_entries_of_sprites_yaml_are_listed_in_another_order(project, tmp_path):
    first, e1, _c = build(project)
    p = project / "config" / "sprites.yaml"
    text = p.read_text()
    chunks = text.split("\n  - name: ")
    head, rest = chunks[0], chunks[1:]
    assert len(rest) == 5
    p.write_text("\n  - name: ".join([head] + rest[::-1]))
    second, e2, _c2 = build(project)
    assert not e1.items and not e2.items
    assert (first.sprite_table, first.projectile_table, first.placement.shared_chr, first.placement.area_chr) == \
           (second.sprite_table, second.projectile_table, second.placement.shared_chr, second.placement.area_chr)
    assert [t.data for t in first.tables()] == [t.data for t in second.tables()]


# ------------------------------------------------------------------------------------------------ projectiles

def test_the_projectile_table_decodes_to_the_definitions(project):
    sb, _e, ctx = build(project)
    table = decode_projectile_table(sb.projectile_table)
    assert len(table) == 3                              # bullet, grenade, zap in the order of their names
    bullet, grenade, zap = table
    assert (bullet.motion, bullet.speed, bullet.sprite, bullet.lifetime) == (0, 48, sb.sprite_index["spark"], 120)
    assert (grenade.motion, grenade.gravity, grenade.lift, grenade.fuse, grenade.radius) == (1, 4, 20, 60, 2)
    assert (zap.motion, zap.turn_rate, zap.radius) == (0, 0, 255)       # Minibosses and homing removed: was the homing seeker (2, 3, 255); the turn rate byte is reserved 0
    assert bullet.patterns[0][0] == 1 and bullet.patterns[0][1][0] == ((48, 0),)          # forward: straight right at the speed
    assert [p[0] for p in bullet.patterns] == [1, 3]       # the buckshot Weapon of the fixture fires 3 shots of bullet


@settings(max_examples=200, deadline=None)
@given(st.integers(1, 127), st.integers(1, 5), st.integers(1, 8))
def test_velocities_keep_the_speed_within_one_sixteenth_and_never_point_straight_down(speed, count, step):
    import math
    for row in shot_velocities(speed, count, step):
        for vx, vy in row:
            assert abs(math.hypot(vx, vy) - speed) <= 1.0
            assert not (vx == 0 and vy > 0)
            assert -127 <= vx <= 127 and -127 <= vy <= 127


def test_a_shot_pattern_that_heads_straight_down_is_refused(project):
    edit(project, "weapons.yaml", "shot_pattern: {count: 3, angle_step: 2}", "shot_pattern: {count: 5, angle_step: 8}")
    _sb, errs, _ = build(project)
    assert len(errs.errors) == 1 and errs.errors[0].field == "temporary_weapons[buckshot].shot_pattern"
    assert "straight down" in errs.errors[0].found and "aiming forward" in errs.errors[0].found


def test_the_player_aim_table_has_two_entries_forward_and_up(project):
    """Task 13A.2 (R4.8, R4.21): per pattern, 2 Aim_Directions (forward, up); no up-forward and no down-forward rows."""
    sb, _e, _ctx = build(project)
    assert AIM_NAMES == ("forward", "up") and AIM_HEADINGS == (0, 32)
    for e in decode_projectile_table(sb.projectile_table):
        for count, aims in e.patterns:
            assert len(aims) == 2 and all(len(a) == count for a in aims)
    bullet = decode_projectile_table(sb.projectile_table)[0]
    assert bullet.patterns[0][1] == (((48, 0),), ((0, -48),))              # single shot: forward, then straight up
    for count, step in ((1, 0), (3, 2), (5, 8)):
        assert len(shot_velocities(48, count, step)) == 2 and len(shot_headings(count, step)) == 2
    # the entry's size: 10 header bytes, then per pattern 1 + 2 aims x count shots x 2 bytes
    from nesbuild.sprites import _entries
    for raw, dec in zip(_entries(sb.projectile_table), decode_projectile_table(sb.projectile_table)):
        assert len(raw) == 10 + sum(1 + 2 * 2 * c for c, _a in dec.patterns)
@settings(max_examples=200, deadline=None)
@given(st.integers(1, 127), st.integers(1, 5), st.integers(1, 8))
def test_no_aim_direction_of_a_ranged_weapon_has_a_downward_component_without_a_horizontal_one(speed, count, step):
    """R4.21 (13A.2): on both Aim_Directions and any shot pattern, no shot has a downward velocity with no horizontal one, and the fan stays around the aim: the mean heading of
    each aim's shots is the aim itself (forward 0, up 32 half steps)."""
    rows = shot_velocities(speed, count, step)
    heads = shot_headings(count, step)
    assert len(rows) == len(heads) == len(AIM_HEADINGS) == 2
    for base, row, hs in zip(AIM_HEADINGS, rows, heads):
        assert sum(hs) == base * count
        for vx, vy in row:
            assert not (vx == 0 and vy > 0)
# ------------------------------------------------------------------------------------------------ Sprite_Budget and scanlines

def test_a_boss_with_more_sprites_than_the_bosses_budget_is_refused(project):
    edit(project, "sprites.yaml", "frame_width: 3\n    frame_height: 3", "frame_width: 4\n    frame_height: 4")
    make_sheets(project)
    _sb, errs, _ = build(project)
    assert [e.format() for e in errs.errors] == [
        "config/bosses.yaml:%d: bosses[stone_giant].sprite: expected a Sprite count (times the part count) of at most sprite_budget.bosses (12) (R32.14), "
        "found giant: 16 x 1 = 16" % errs.errors[0].line]


def test_projectiles_times_sprite_count_over_the_player_projectiles_budget_is_refused(project):
    edit(project, "physics.yaml", "  enemies: 20\n", "  enemies: 20\n  player_projectiles: 4\n")
    _sb, errs, _ = build(project)
    assert msgs(errs) == ["config/weapons.yaml:34: temporary_weapons[buckshot].max_projectiles: expected max_projectiles times the Sprite count of "
                          "the projectile at most sprite_budget.player_projectiles (4) (R23.35), found 5 x 1 = 5"]


def test_the_sprite_count_of_the_player_over_the_player_budget_is_refused(project):
    edit(project, "physics.yaml", "  enemies: 20\n", "  enemies: 20\n  player: 5\n")
    _sb, errs, _ = build(project)
    assert [e.field for e in errs.errors] == ["sprite_budget.player"] and "hero" in errs.errors[0].expected


def test_the_scanline_figure_of_a_room(project):
    sb, _e, ctx = build(project)
    by = {d.name: d for d in sb.defs}
    start = room_scanlines(ctx.rooms["start"], ctx.models, by)
    # Player hero is 2 Sprites wide; player projectiles: the largest max_projectiles (5) x 1 = 5 (budget 8); the Room has a ranged Enemy
    # (outlaw, bullet: 1 Sprite wide). Both Enemies (2 wide, at y 16 and 8 tall) are in the window: 2 + 2 on one scanline.  The scanline is a screen scanline: the HUD_Band is 48 pixels, so y 16 of the Playfield is scanline 64.
    assert start.count == 2 + 5 + 1 + 2 + 2
    assert start.scanline == 48 + 16
    hall = room_scanlines(ctx.rooms["hall"], ctx.models, by)
    assert hall.count == 2 + 5 + 0 + 3            # Boss: giant 3 Sprites wide, no Enemies


def test_the_scanline_figure_is_none_without_a_player_sprite():
    assert room_scanlines(None, {}, {}) is None


# ------------------------------------------------------------------------------------------------ the Limit_Report (task 7.5)

def test_the_limit_report_shows_tile_use_per_bank_and_the_scanline_figure_of_each_room(project):
    from nesbuild.limits import limit_report_for_project
    rep, text = limit_report_for_project(project)
    joined = "\n".join(text)
    assert "Shared_Sprite_Bank Tiles" in joined and "25 /       64" in joined
    assert "Area Frontier Town sprite Tiles" in joined and "23 /      192" in joined
    assert "  start: 12 of 8 Sprites at scanline 64, Camera position 0" in text
    assert "  hall: 10 of 8 Sprites at scanline 64, Camera position 0" in text
    assert [(w.file, w.field) for w in rep.errors.warnings if w.field == "sprites per scanline"] == [
        ("maps/start.json", "sprites per scanline"), ("maps/hall.json", "sprites per scanline")]
    assert not rep.errors.errors


def test_a_sprite_error_reaches_the_limit_report(project):
    from nesbuild.limits import limit_report_for_project
    write_png(project / "graphics" / "snake.png", 24, 8, [0] * 192)
    rep, text = limit_report_for_project(project)
    assert [e.field for e in rep.errors.errors] == ["sprites[snake].size"]
    assert any("Shared_Sprite_Bank Tiles" in t and "fix the Config_Errors of the sprites" in t for t in text)

# ------------------------------------------------------------------------------------------------ task 13.3 part B: Enemy projectiles (R27.2) and the Boss category cap (R30.18)
def test_an_enemy_projectile_sprite_count_times_4_slots_over_the_enemy_projectiles_budget_is_refused(project):
    edit(project, "physics.yaml", "  enemies: 20\n", "  enemies: 20\n  enemy_projectiles: 3\n")
    _sb, errs, _ = build(project)
    assert msgs(errs) == ["config/enemies.yaml:%d: enemies[outlaw].weapon.projectile: expected a projectile Sprite count times the 4 Enemy projectile slots of at most "
                          "sprite_budget.enemy_projectiles (3) (R27.2), found bullet: 1 x 4 = 4" % errs.errors[0].line]
def test_an_enemy_projectile_budget_of_4_accepts_a_one_sprite_projectile(project):
    edit(project, "physics.yaml", "  enemies: 20\n", "  enemies: 20\n  enemy_projectiles: 4\n")
    _sb, errs, _ = build(project)
    assert not errs.errors
def test_bosses_on_one_scanline_count_at_most_the_bosses_category(project):
    edit(project, "physics.yaml", "  bosses: 12\n", "  bosses: 9\n")     # a Boss of 9 Sprites fits; each is 3 wide
    add_placements(project, "hall", [("Boss", "stone_giant", 100, 16), ("Boss", "stone_giant", 136, 16), ("Boss", "stone_giant", 172, 16)])
    sb, errs, ctx = build(project)
    assert not errs.errors
    by = {d.name: d for d in sb.defs}
    assert room_scanlines(ctx.rooms["hall"], ctx.models, by).count == 2 + 5 + 0 + 9        # 4 Bosses x 3 = 12 wide, cut to the category maximum 9 (R30.18)
