"""Task 10.1 part A: the weapon data of the Build_Tool (R23.1, R23.10, R23.18, R23.24, R23.35, R23.36, R23.40).
Covers `weapon_table` and `temp_weapon_table` (expected bytes written by hand from `fixtures/schema/valid_game/config/weapons.yaml`, not
taken from a run), their decoders (a round trip over generated Weapons), the order rules, and the Config_Errors that task 10.1 added
(a fuse longer than the lifetime, a use or time limit above the maximum, a pickup amount above the maximum, the row limit) next to the
ones that the Schemas already gave (one check each for the clauses of R23.18 that had no test yet). Fast; no emulator."""
from __future__ import annotations

import shutil

import pytest
from hypothesis import given, settings, strategies as st

from nesbuild.diagnostics import ConfigErrors, ErrorList
from nesbuild.sprites import _by_name, projectile_patterns
from nesbuild.weapons import (CORE_SIZE, NONE, TEMP_ROW, WEAPON_ROW, check_weapons, decode_temp_weapon_table, decode_weapon_table,
                              emit_temp_weapon_table, emit_weapon_table)

from test_sprites import FIXTURE, add_placements, build, edit, load, make_sheets, msgs

N = NONE


@pytest.fixture
def project(tmp_path):
    proj = tmp_path / "game"
    shutil.copytree(FIXTURE, proj)
    edit(proj, "sprites.yaml", "frame_width: 4\n    frame_height: 4", "frame_width: 3\n    frame_height: 3")
    add_placements(proj, "start", [("Enemy", "rattlesnake", 64, 16), ("Enemy", "outlaw", 100, 16)])
    add_placements(proj, "hall", [("Boss", "stone_giant", 64, 16), ("Item", "heart", 20, 20)])
    make_sheets(proj)
    return proj


def load_errors(proj) -> list[str]:
    with pytest.raises(ConfigErrors) as caught:
        load(proj)
    return [e.format() for e in caught.value.errors]


# ------------------------------------------------------------------------------------------------ table bytes
# Projectile indexes of the fixture (sorted names): bullet 0, grenade 1, zap 2. Abilities: Triple_Jump 1, Dynamite 3, Lasso 4.
# The only shot pattern with more than one shot is buckshot's 3 shots of bullet, so it is pattern 1 of bullet.
PISTOL = [0, 2, 0, N, 0, 0, 3, 15] + [0] * 4 + [0, 0, 0] + [N, 0, N] + [0, 0]
DYNAMITE = [0, 8, 1, 3, 1, 0, 1, 15] + [0] * 4 + [0, 0, 0] + [N, 0, N] + [9, 3]
MELEE_ITEM = [1, 4, 2, 1, N, 0, 0, 0] + [20, 16, 8, 4] + [2, 6, 8] + [0, 0, N] + [0, 0]
LASSO = [2, 32, 0, 4, N, 0, 0, 64] + [0] * 4 + [0, 0, 0] + [N, 0, N] + [0, 0]     # range 64 / 2, pull speed 4.0 in 1/16 pixel, miss_sfx 0 (byte 16)
BUCKSHOT = [0, 3, 1, N, 0, 1, 5, 15] + [0] * 4 + [0, 0, 0] + [N, 0, N] + [0, 10, 30]       # a use limit of 10, maximum 30
RAPID_FIRE = [0, 1, 0, N, 0, 0, 4, 6] + [0] * 4 + [0, 0, 0] + [N, 0, N] + [0, 30, 60]       # a use limit of 30 rounds, maximum 60
TIMED_BURST = [0, 1, 0, N, 0, 0, 4, 6] + [0] * 4 + [0, 0, 0] + [N, 0, N] + [1, 20, 60]       # a time limit of 20 seconds, maximum 60
SHORT_BLADE = [1, 3, 0, N, N, 0, 0, 0] + [12, 10, 6, 2] + [2, 6, 8] + [N, 0, N] + [0, 0]       # a melee Main_Weapon, no Ability, no swing projectile


def test_the_weapon_table_bytes_are_the_main_weapons_then_the_special_items_in_file_order(project):
    sb, errs, _ = build(project)
    assert not errs.errors
    expected = bytes([5] + PISTOL + SHORT_BLADE + DYNAMITE + MELEE_ITEM + LASSO)
    assert len(PISTOL) == len(SHORT_BLADE) == len(DYNAMITE) == len(MELEE_ITEM) == len(LASSO) == WEAPON_ROW
    assert sb.weapon_table == expected


def test_the_temp_weapon_table_bytes_are_the_temporary_weapons_in_name_order(project):
    sb, _e, _ = build(project)
    assert len(BUCKSHOT) == len(RAPID_FIRE) == len(TIMED_BURST) == TEMP_ROW
    assert sb.temp_weapon_table == bytes([3] + BUCKSHOT + RAPID_FIRE + TIMED_BURST)


def test_a_swing_sprite_and_a_swing_pattern_are_in_the_row(project):
    edit(project, "weapons.yaml", "swing_projectile: {projectile: bullet}",
         "swing_projectile: {projectile: bullet, shot_pattern: {count: 3, angle_step: 2}}\n      swing_sprite: spark")
    sb, errs, _ = build(project)
    assert not errs.errors
    row = list(sb.weapon_table[1 + 3 * WEAPON_ROW: 1 + 4 * WEAPON_ROW])
    assert row[15:18] == [0, 1, sb.sprite_index["spark"]]            # bullet, pattern 1 (the same 3 shots as buckshot), the spark sprite


def test_melee_defaults_and_a_negative_offset(project):
    edit(project, "weapons.yaml", "offset_x: 8, offset_y: 4", "offset_x: -12, offset_y: -3")
    sb, _e, _ = build(project)
    row = decode_weapon_table(sb.weapon_table)[3]
    assert (row.melee_x, row.melee_y) == (-12, -3)
    assert sb.weapon_table[1 + 3 * WEAPON_ROW + 10: 1 + 3 * WEAPON_ROW + 12] == bytes([244, 253])
    assert (row.startup, row.active, row.recovery) == (2, 6, 8)      # the defaults of R23.10


def test_the_decoders_read_the_fixture_back(project):
    sb, _e, _ = build(project)
    weapons = decode_weapon_table(sb.weapon_table)
    assert [(w.kind, w.damage, w.armor_piercing, w.ability) for w in weapons] == [(0, 2, 0, N), (1, 3, 0, N), (0, 8, 1, 3), (1, 4, 2, 1), (2, 32, 0, 4)]
    assert weapons[2].extra == (9, 3) and weapons[2].projectile == 1
    temps = decode_temp_weapon_table(sb.temp_weapon_table)
    assert [(t.damage, t.pattern, t.max_projectiles, t.fire_interval, t.extra) for t in temps] == [(3, 1, 5, 15, (0, 10, 30)), (1, 0, 4, 6, (0, 30, 60)), (1, 0, 4, 6, (1, 20, 60))]


def test_a_table_of_the_wrong_length_is_refused_by_the_decoder():
    with pytest.raises(ValueError):
        decode_weapon_table(bytes([1]) + bytes(WEAPON_ROW - 1))


def test_the_tables_are_the_same_when_main_and_temporary_weapons_are_listed_in_another_order(project):
    first, _e, _ = build(project)
    text = (project / "config" / "weapons.yaml").read_text()
    head, rest = text.split("temporary_weapons:\n", 1)
    temps, specials = rest.split("special_items:\n", 1)
    pistol = head.split("main_weapons:\n", 1)[1]
    extra_main = "  - name: a_blaster\n    kind: ranged\n    damage: 1\n    projectile: bullet\n    max_projectiles: 2\n"
    (project / "config" / "weapons.yaml").write_text(
        "main_weapons:\n" + pistol + extra_main + "temporary_weapons:\n" + temps
        + "special_items:\n" + specials)
    a, _e, _ = build(project)
    assert [w.damage for w in decode_weapon_table(a.weapon_table)][:2] == [1, 2]       # a_blaster sorts before pistol
    (project / "config" / "weapons.yaml").write_text(
        "main_weapons:\n" + extra_main + pistol + "temporary_weapons:\n" + temps + "special_items:\n" + specials)
    b, _e, _ = build(project)
    assert a.weapon_table == b.weapon_table and a.temp_weapon_table == b.temp_weapon_table == first.temp_weapon_table


def test_a_rebuild_gives_the_same_bytes(project):
    one, _e, _ = build(project)
    two, _e, _ = build(project)
    assert (one.weapon_table, one.temp_weapon_table) == (two.weapon_table, two.temp_weapon_table)


def test_the_combat_tables_are_not_in_the_tables_of_an_existing_build(project):
    sb, _e, _ = build(project)
    assert not {"weapon_table", "temp_weapon_table", "projectile_box_table", "enemy_table", "enemy_param_table", "sine_table", "enemy_grace_table", "boss_table"} & {t.name for t in sb.tables()}
    assert [(t.name, t.data) for t in sb.combat_tables()] == ([("weapon_table", sb.weapon_table), ("temp_weapon_table", sb.temp_weapon_table),
                                                              ("projectile_box_table", sb.projectile_box_table),       # part C added the hitbox table of the projectiles
                                                              ("enemy_table", sb.enemy_table),            # task 10.2 part A
                                                                  ("enemy_param_table", sb.enemy_param_table), ("sine_table", sb.sine_table),     # task 10.3 part A
                                                              ("enemy_grace_table", sb.enemy_grace_table)]     # task 10.8a item 15
                                                              + ([("boss_table", sb.boss_table)] if sb.boss_table else [])  # task 11.1 part A: only a project with a Boss
                                                              + ([("boss_phase_table", sb.boss_phase_table)] if sb.boss_table else [])     # task 11.2 part A: with a Boss
                                                              + ([("boss_param_pool", sb.boss_param_pool)] if sb.boss_table else [])     # task 11.2 part A: with a Boss (empty without a phase)
                                                                  + ([("boss_block_table", sb.boss_block_table)] if sb.boss_table else [])      # task 11.2 part C
                                                                  + ([("item_table", sb.item_table)] if sb.item_table else [])      # task 11.3 part A: only with Items
                                                                  + ([("enemy_drop_table", sb.enemy_drop_table)] if sb.enemy_drop_table else [])   # task 11.3 part A: only with a drop
                                                                  + ([("ability_table", sb.ability_table)] if sb.ability_table else []))   # task 11.4 part A: only with Items


# ------------------------------------------------------------------------------------------------ round trip over generated Weapons
shot = st.one_of(st.none(), st.fixed_dictionaries({"count": st.integers(1, 5), "angle_step": st.integers(1, 8)}))


@st.composite
def a_weapon(draw, name):
    if draw(st.booleans()):
        w = {"name": name, "kind": "ranged", "damage": draw(st.integers(1, 255)), "armor_piercing": draw(st.integers(0, 3)),
             "projectile": draw(st.sampled_from(["bullet", "grenade"])), "max_projectiles": draw(st.integers(1, 8)),
             "fire_interval": draw(st.integers(1, 255))}
        s = draw(shot)
        if s:
            w["shot_pattern"] = s
        return w
    return {"name": name, "kind": "melee", "damage": draw(st.integers(1, 255)), "armor_piercing": draw(st.integers(0, 3)),
            "melee_hitbox": {"width": draw(st.integers(1, 64)), "height": draw(st.integers(1, 64)), "offset_x": draw(st.integers(-64, 64)),
                             "offset_y": draw(st.integers(-64, 64))},
            "startup_frames": draw(st.integers(0, 60)), "active_frames": draw(st.integers(1, 60)), "recovery_frames": draw(st.integers(0, 60))}


@settings(max_examples=200, deadline=None)
@given(st.data())
def test_the_weapon_tables_round_trip_the_config(data):
    mains = [data.draw(a_weapon(f"m{i}")) for i in range(data.draw(st.integers(1, 4)))]
    temps = [dict(data.draw(a_weapon(f"t{i}")), **data.draw(st.sampled_from([{"uses": 5, "max": 9}, {"seconds": 7, "max": 99}])))
             for i in range(data.draw(st.integers(0, 3)))]
    models = {"weapons.yaml": {"main_weapons": mains, "temporary_weapons": temps, "special_items": []},
              "projectiles.yaml": {"projectiles": [{"name": "bullet", "motion": "straight"}, {"name": "grenade", "motion": "arc"}]}}
    decoded = decode_weapon_table(emit_weapon_table(models, {}))
    assert len(decoded) == len(mains)
    for w, d in zip(sorted(mains, key=lambda m: m["name"]), decoded):
        assert (d.kind, d.damage, d.armor_piercing, d.ability) == (0 if w["kind"] == "ranged" else 1, w["damage"], w["armor_piercing"], N)
        if w["kind"] == "ranged":
            assert (d.projectile, d.max_projectiles, d.fire_interval) == (["bullet", "grenade"].index(w["projectile"]), w["max_projectiles"], w["fire_interval"])
            s = w.get("shot_pattern")
            count, step = (s["count"], s["angle_step"]) if s else (1, 0)
            pats = projectile_patterns(models).get(w["projectile"], [(1, 0)])
            assert pats[d.pattern] == ((count, step) if count > 1 else (1, 0))
        else:
            box = w["melee_hitbox"]
            assert (d.melee_width, d.melee_height, d.melee_x, d.melee_y) == (box["width"], box["height"], box["offset_x"], box["offset_y"])
            assert (d.startup, d.active, d.recovery) == (w["startup_frames"], w["active_frames"], w["recovery_frames"])
    for w, d in zip(sorted(temps, key=lambda m: m["name"]), decode_temp_weapon_table(emit_temp_weapon_table(models, {}))):
        assert d.extra == ((0, w["uses"], w["max"]) if "uses" in w else (1, w["seconds"], w["max"]))


# ------------------------------------------------------------------------------------------------ Config_Errors added in task 10.1
def test_a_fuse_longer_than_the_lifetime_names_the_file_the_projectile_and_both_values(project):
    edit(project, "projectiles.yaml", "detonation: {fuse: 60, radius: 2}", "lifetime: 50\n    detonation: {fuse: 60, radius: 2}")
    assert load_errors(project) == [
        "config/projectiles.yaml:13: projectiles[grenade].detonation.fuse: expected a fuse of at most 50 frames (the lifetime of the projectile, R23.40), "
        "found 60 (lifetime 50)"]


def test_a_default_fuse_longer_than_a_short_lifetime_is_refused(project):
    edit(project, "projectiles.yaml", "detonation: {radius: screen}", "lifetime: 20\n    detonation: {radius: screen}")
    errs = load_errors(project)
    assert len(errs) == 1 and "projectiles[zap].detonation.fuse" in errs[0] and "found 60 (lifetime 20)" in errs[0]


def test_a_fuse_equal_to_the_lifetime_is_accepted(project):
    edit(project, "projectiles.yaml", "detonation: {fuse: 60, radius: 2}", "lifetime: 60\n    detonation: {fuse: 60, radius: 2}")
    load(project)


def test_a_use_limit_above_the_maximum_is_refused(project):
    edit(project, "weapons.yaml", "    uses: 10\n    max: 30", "    uses: 31\n    max: 30")
    errs = load_errors(project)
    assert len(errs) == 1 and errs[0].endswith("temporary_weapons[buckshot].uses: expected an integer from 1 to 30 (max), found 31")


def test_a_time_limit_above_the_maximum_is_refused(project):
    edit(project, "weapons.yaml", "    seconds: 20\n    max: 60", "    seconds: 20\n    max: 19")
    errs = load_errors(project)
    assert len(errs) == 1 and "temporary_weapons[timed_burst].seconds: expected an integer from 1 to 19 (max), found 20" in errs[0]


def test_a_use_limit_equal_to_the_maximum_is_accepted(project):
    edit(project, "weapons.yaml", "    uses: 10\n    max: 30", "    uses: 30\n    max: 30")
    load(project)


def test_a_temporary_weapon_pickup_above_its_maximum_is_refused(project):
    edit(project, "items.yaml", "amount: 15", "amount: 61")
    assert load_errors(project) == ["config/items.yaml:14: items[rapid_fire_pickup].amount: expected an integer from 1 to 60 (max of the Temporary_Weapon rapid_fire), found 61"]


def test_an_item_ammo_pickup_above_the_maximum_is_refused(project):
    edit(project, "items.yaml", "    amount: 3", "    amount: 10")
    assert load_errors(project) == [
        "config/items.yaml:19: items[dynamite_pack].amount: expected an integer from 1 to 9 (item_ammo_max of the Special_Item dynamite_blast), found 10"]


def test_pickups_at_the_maximum_are_accepted(project):
    edit(project, "items.yaml", "amount: 15", "amount: 60")
    edit(project, "items.yaml", "    amount: 3", "    amount: 9")
    load(project)


def test_more_than_255_main_weapons_and_special_items_are_refused():
    models = {"weapons.yaml": {"main_weapons": [{"name": f"m{i}"} for i in range(256)], "temporary_weapons": [], "special_items": []}}
    errs = ErrorList()
    check_weapons(models, errs)
    assert msgs(errs) == ["config/weapons.yaml:1: main_weapons: expected at most 255 Main_Weapons and Special_Items together (a Weapon index is one byte), found 256"]


def test_more_than_255_temporary_weapons_are_refused():
    models = {"weapons.yaml": {"main_weapons": [], "temporary_weapons": [{"name": f"t{i}", "max": 1} for i in range(256)], "special_items": []}}
    errs = ErrorList()
    check_weapons(models, errs)
    assert [e.field for e in errs.errors] == ["temporary_weapons"]


def test_more_than_255_weapons_of_the_three_kinds_together_are_refused():
    # Each part is within its own limit (R23.1: a table index is one byte), but a Weapon id is one byte for all three, so the sum counts (task 10.1 part C).
    text = ("config/weapons.yaml:1: main_weapons: expected at most 255 Main_Weapons, Special_Items and Temporary_Weapons together (a Weapon id is one byte: "
            "a weapon_table row, or the weapon_table row count plus a temp_weapon_table row), found 256")
    models = {"weapons.yaml": {"main_weapons": [{"name": f"m{i}"} for i in range(200)], "special_items": [{"name": f"s{i}"} for i in range(5)],
                               "temporary_weapons": [{"name": f"t{i}", "max": 1} for i in range(51)]}}
    errs = ErrorList()
    check_weapons(models, errs)
    assert msgs(errs) == [text]


def test_exactly_255_weapons_of_the_three_kinds_together_are_accepted():
    models = {"weapons.yaml": {"main_weapons": [{"name": f"m{i}"} for i in range(200)], "special_items": [{"name": f"s{i}"} for i in range(5)],
                               "temporary_weapons": [{"name": f"t{i}", "max": 1} for i in range(50)]}}
    errs = ErrorList()
    check_weapons(models, errs)
    assert msgs(errs) == []


# ------------------------------------------------------------------------------------------------ R23.18 clauses (one test each)
def test_a_starting_state_with_a_temporary_weapon_is_refused(project):
    edit(project, "starting_state.yaml", "main_weapon: short_blade", "main_weapon: short_blade\ntemporary_weapon: rapid_fire")
    errs = load_errors(project)
    assert len(errs) == 1 and errs[0].startswith("config/starting_state.yaml:") and "temporary_weapon" in errs[0]


def test_a_starting_state_with_a_special_item_is_refused(project):
    edit(project, "starting_state.yaml", "main_weapon: short_blade", "main_weapon: short_blade\nspecial_items: [dynamite_blast]")
    errs = load_errors(project)
    assert len(errs) == 1 and errs[0].startswith("config/starting_state.yaml:") and "special_items" in errs[0]


def test_a_starting_main_weapon_that_is_a_special_item_is_refused(project):
    edit(project, "starting_state.yaml", "main_weapon: short_blade", "main_weapon: melee_item")
    assert load_errors(project) == ["config/starting_state.yaml:7: main_weapon: expected the name of a Main_Weapon defined in weapons.yaml, found \"melee_item\""]


def test_a_starting_main_weapon_that_does_not_exist_is_refused(project):
    edit(project, "starting_state.yaml", "main_weapon: short_blade", "main_weapon: laser")
    assert load_errors(project) == ["config/starting_state.yaml:7: main_weapon: expected the name of a Main_Weapon defined in weapons.yaml, found \"laser\""]


def test_a_ranged_weapon_with_a_swing_projectile_is_refused(project):
    edit(project, "weapons.yaml", "    max_projectiles: 3\n", "    max_projectiles: 3\n    swing_projectile: {projectile: bullet}\n")
    errs = load_errors(project)
    assert len(errs) == 1 and "main_weapons[pistol].swing_projectile: expected no field 'swing_projectile' (it applies only when kind is melee)" in errs[0]


def test_a_melee_weapon_with_a_fire_interval_is_refused(project):
    edit(project, "weapons.yaml", "      armor_piercing: 2\n", "      armor_piercing: 2\n      fire_interval: 5\n")
    errs = load_errors(project)
    assert len(errs) == 1 and "special_items[melee_item].weapon.fire_interval: expected no field 'fire_interval'" in errs[0]


def test_a_ranged_weapon_with_a_melee_hitbox_is_refused(project):
    edit(project, "weapons.yaml", "    max_projectiles: 3\n", "    max_projectiles: 3\n    melee_hitbox: {width: 1, height: 1, offset_x: 0, offset_y: 0}\n")
    errs = load_errors(project)
    assert len(errs) == 1 and "main_weapons[pistol].melee_hitbox: expected no field 'melee_hitbox'" in errs[0]


def test_a_missing_damage_is_refused(project):
    edit(project, "weapons.yaml", "    damage: 2\n    projectile: bullet", "    projectile: bullet")
    assert load_errors(project) == ["config/weapons.yaml:2: main_weapons[pistol].damage: expected an integer from 1 to 255, found missing"]


def test_a_melee_offset_outside_the_range_is_refused(project):
    edit(project, "weapons.yaml", "offset_x: 8", "offset_x: 65")
    errs = load_errors(project)
    assert len(errs) == 1 and "special_items[melee_item].weapon.melee_hitbox.offset_x: expected an integer from -64 to 64, found 65" in errs[0]


def test_a_projectile_speed_and_lifetime_outside_the_ranges_are_refused(project):
    edit(project, "projectiles.yaml", "speed: 48", "speed: 128\n    lifetime: 0")
    errs = load_errors(project)
    assert len(errs) == 2 and "projectiles[bullet].speed: expected an integer from 1 to 127, found 128" in errs[0]
    assert "projectiles[bullet].lifetime: expected an integer from 1 to 255, found 0" in errs[1]


def test_a_fuse_and_radius_outside_the_ranges_are_refused(project):
    edit(project, "projectiles.yaml", "detonation: {fuse: 60, radius: 2}", "detonation: {fuse: 0, radius: 5}")
    errs = load_errors(project)
    assert len(errs) == 2 and "projectiles[grenade].detonation.fuse" in errs[0] and "projectiles[grenade].detonation.radius" in errs[1]


def test_a_gravity_on_a_straight_projectile_is_refused(project):
    edit(project, "projectiles.yaml", "speed: 48", "speed: 48\n    gravity: 4")
    errs = load_errors(project)
    assert len(errs) == 1 and "projectiles[bullet].gravity: expected no field 'gravity' (it applies only when motion is arc)" in errs[0]


def test_an_unknown_projectile_sprite_is_refused(project):
    edit(project, "projectiles.yaml", "sprite: spark\n    gravity", "sprite: flash\n    gravity")
    errs = load_errors(project)
    assert len(errs) == 1 and "projectiles[grenade].sprite" in errs[0] and '"flash"' in errs[0]


def test_the_projectile_table_still_sorts_by_name_for_the_weapon_projectile_index(project):
    sb, _e, ctx = build(project)
    names = sorted(_by_name(ctx.models, "projectiles", "projectiles"))
    assert names == ["bullet", "grenade", "zap"]
    assert decode_weapon_table(sb.weapon_table)[2].projectile == names.index("grenade")
    assert CORE_SIZE == 18
# ------------------------------------------------------------------------------------------------ utility (grapple) data, task 10.6 part A
UTIL = "    utility: {archetype: grapple, range: 64, pull_speed: 4.0}"
def lasso_row(proj, utility: str | None = None):
    if utility is not None:
        edit(proj, "weapons.yaml", UTIL, f"    utility: {utility}")
    sb, _e, _ = build(proj)
    return decode_weapon_table(sb.weapon_table)[4], sb.weapon_table[1 + 4 * WEAPON_ROW: 1 + 5 * WEAPON_ROW]
def test_the_utility_row_carries_range_pull_speed_and_miss_sfx_in_three_zero_bytes(project):
    row, raw = lasso_row(project, "{archetype: grapple, range: 100, pull_speed: 2.5, miss_sfx: 1}")
    assert raw == bytes([2, 50, 0, 4, N, 0, 0, 40] + [0] * 4 + [0, 0, 0] + [N, 1, N] + [0, 0])
    assert len(raw) == WEAPON_ROW
    assert (row.kind, row.grapple_range, row.pull_speed_16, row.miss_sfx) == (2, 100, 40, 1)
def test_the_utility_defaults_are_range_64_pull_speed_4_and_miss_sfx_0(project):
    edit(project, "weapons.yaml", UTIL, "    utility: {archetype: grapple}")
    sb, _e, _ = build(project)
    raw = sb.weapon_table[1 + 4 * WEAPON_ROW: 1 + 5 * WEAPON_ROW]
    assert raw == bytes(LASSO)
    row = decode_weapon_table(sb.weapon_table)[4]
    assert (row.grapple_range, row.pull_speed_16, row.miss_sfx) == (64, 64, 0)
@pytest.mark.parametrize("rng", [16, 17, 128])
def test_the_utility_range_limits_round_trip(project, rng):
    row, _raw = lasso_row(project, f"{{archetype: grapple, range: {rng}}}")
    assert row.damage == rng // 2 and row.grapple_range == rng - rng % 2      # an odd range is rounded down to an even number of pixels
@pytest.mark.parametrize("speed", [1.0, 1.0625, 7.9375, 8.0])
def test_the_utility_pull_speed_limits_round_trip(project, speed):
    row, _raw = lasso_row(project, f"{{archetype: grapple, pull_speed: {speed}}}")
    assert row.pull_speed_16 == round(speed * 16)
@pytest.mark.parametrize("miss", [0, 1])
def test_the_miss_sfx_is_the_swing_pattern_byte_of_the_row(project, miss):
    row, raw = lasso_row(project, f"{{archetype: grapple, miss_sfx: {miss}}}")
    assert raw[16] == miss and row.miss_sfx == miss
def test_a_miss_sfx_beyond_the_sound_effects_is_refused(project):
    edit(project, "weapons.yaml", UTIL, "    utility: {archetype: grapple, miss_sfx: 2}")
    errs = load_errors(project)
    assert errs == ["config/weapons.yaml:60: special_items[lasso].utility.miss_sfx: expected an index of a sound effect of audio.yaml (0 to 1), found 2"]
def test_a_miss_sfx_above_255_is_refused(project):
    edit(project, "weapons.yaml", UTIL, "    utility: {archetype: grapple, miss_sfx: 256}")
    errs = load_errors(project)
    assert len(errs) == 1 and "special_items[lasso].utility.miss_sfx" in errs[0] and errs[0].endswith("found 256")
@pytest.mark.parametrize("field,value,expected", [("range", "15", "an integer from 16 to 128"), ("range", "129", "an integer from 16 to 128"),
                                                   ("pull_speed", "0.9", "a number from 1.0 to 8.0"), ("pull_speed", "8.1", "a number from 1.0 to 8.0")])
def test_a_utility_range_or_pull_speed_out_of_range_is_refused(project, field, value, expected):
    old = {"range": "range: 64", "pull_speed": "pull_speed: 4.0"}[field]
    edit(project, "weapons.yaml", old, f"{field}: {value}")
    errs = load_errors(project)
    assert len(errs) == 1 and errs[0].startswith("config/weapons.yaml:") and f"special_items[lasso].utility.{field}: expected {expected}, found {value}" in errs[0]
def test_an_unknown_utility_archetype_is_refused(project):
    edit(project, "weapons.yaml", "archetype: grapple", "archetype: rope")
    errs = load_errors(project)
    assert len(errs) == 1 and "special_items[lasso].utility.archetype: expected one of grapple, light, found" in errs[0] and "rope" in errs[0]
def test_a_utility_block_on_a_weapon_item_is_refused(project):
    edit(project, "weapons.yaml", "    utility: {archetype: grapple", "    weapon: {kind: melee}\n    utility: {archetype: grapple")
    errs = load_errors(project)
    assert errs and all("lasso" in e for e in errs)
def test_the_other_rows_do_not_change_with_the_utility_values(project):
    sb0, _e, _ = build(project)
    edit(project, "weapons.yaml", UTIL, "    utility: {archetype: grapple, range: 128, pull_speed: 8.0, miss_sfx: 1}")
    sb1, _e, _ = build(project)
    assert sb0.weapon_table[:1 + 4 * WEAPON_ROW] == sb1.weapon_table[:1 + 4 * WEAPON_ROW] and sb0.temp_weapon_table == sb1.temp_weapon_table
# ------------------------------------------------------------------------------------------------ task 13A.7: the start Main_Weapon is melee; removed Items and Abilities
def test_a_ranged_starting_main_weapon_is_refused_naming_the_file_and_the_field(project):
    edit(project, "starting_state.yaml", "main_weapon: short_blade", "main_weapon: pistol")
    assert load_errors(project) == ["config/starting_state.yaml:7: main_weapon: expected the name of a melee Main_Weapon (the Player starts with a melee Weapon, R23.22), found pistol, a ranged Main_Weapon"]
def test_a_melee_starting_main_weapon_is_accepted(project):
    load(project)                                               # the fixture starts with the melee short_blade
def test_a_ranged_main_weapon_that_no_starting_state_names_is_accepted(project):
    sb, errs, _ = build(project)
    assert not errs.errors and decode_weapon_table(sb.weapon_table)[0].kind == 0       # the pistol stays a ranged row (an Engine path that the probes use)
@pytest.mark.parametrize("old, new, shown", [("ability: Triple_Jump", "ability: Pickaxe_Skill", "special_items[melee_item].ability"),
                                             ("ability: Dynamite", "ability: Torch", "special_items[dynamite_blast].ability")])
def test_a_weapons_file_that_names_a_removed_ability_is_refused_naming_the_file_and_the_key(project, old, new, shown):
    edit(project, "weapons.yaml", old, new)
    errs = load_errors(project)
    assert len(errs) == 1 and errs[0].startswith("config/weapons.yaml:") and f"{shown}: expected the name of an Ability defined in abilities.yaml, found \"{new.split(': ')[1]}\"" in errs[0]
@pytest.mark.parametrize("field, name, kind", [("temporary_weapon", "spear", "Temporary_Weapon"), ("special_item", "pickaxe", "Special_Item"), ("special_item", "flare", "Special_Item")])
def test_an_item_that_names_a_removed_weapon_is_refused_naming_the_file_and_the_key(project, field, name, kind):
    edit(project, "items.yaml", "name: rapid_fire_pickup", "name: gone_pickup")
    items = (project / "config" / "items.yaml").read_text()
    assert "temporary_weapon: rapid_fire" in items
    edit(project, "items.yaml", "temporary_weapon: rapid_fire", f"{field}: {name}")
    errs = load_errors(project)
    assert errs and all(e.startswith("config/items.yaml:") for e in errs) and any(f"{field}" in e and f"found \"{name}\"" in e for e in errs)
def test_rapid_fire_of_the_fixture_counts_rounds_up_to_the_cap(project):
    sb, _e, _ = build(project)
    row = decode_temp_weapon_table(sb.temp_weapon_table)[1]            # buckshot, rapid_fire, timed_burst
    assert row.extra == (0, 30, 60)                                       # a use limit (0), 30 rounds a pickup, at most 60 held
def test_a_melee_temporary_weapon_is_refused_naming_the_file_and_the_key(project):
    edit(project, "weapons.yaml", "  - name: timed_burst\n    kind: ranged\n    damage: 1\n    projectile: bullet\n    max_projectiles: 4\n    fire_interval: 6\n",
         "  - name: timed_burst\n    kind: melee\n    damage: 1\n    melee_hitbox: {width: 8, height: 8, offset_x: 4, offset_y: 0}\n")
    errs = load_errors(project)
    assert len(errs) == 1 and errs[0].startswith("config/weapons.yaml:") and "temporary_weapons[timed_burst].kind: expected ranged (a Temporary_Weapon is a ranged Weapon, R23.1), found melee" in errs[0]
# ------------------------------------------------------------------------------------------------ R23.47 range of a Temporary_Weapon projectile (task 13A.8)
def test_a_temporary_weapon_projectile_with_a_range_under_256_pixels_names_the_file_the_projectile_and_the_range(project):
    edit(project, "projectiles.yaml", "    speed: 48\n", "    speed: 48\n    lifetime: 80\n")
    errs = load_errors(project)
    assert len(errs) == 1 and errs[0].startswith("config/projectiles.yaml:") and "projectiles[bullet]" in errs[0]
    assert "at least 256 pixels" in errs[0] and "240 pixels (speed 48, lifetime 80)" in errs[0]


def test_a_range_of_exactly_256_pixels_is_accepted(project):
    edit(project, "projectiles.yaml", "    speed: 48\n", "    speed: 64\n    lifetime: 64\n")
    load(project)


def test_a_short_range_projectile_of_a_special_item_is_accepted(project):
    edit(project, "projectiles.yaml", "    sprite: spark\n    detonation: {radius: screen}", "    sprite: spark\n    lifetime: 60\n    detonation: {radius: screen}")
    load(project)
