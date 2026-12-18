"""Task 10.2 part A: `enemy_table` of the Build_Tool (R24.2 to R24.6, R24.21, R26.1, R26.2; design 5.17). Rows are checked against values written
by hand from `games/combat_probe/config/enemies.yaml`; Build_Tool only, no emulator."""
from __future__ import annotations
import copy
import pytest
from hypothesis import given, settings, strategies as st
import math
from nesbuild.diagnostics import ErrorList
from nesbuild.enemies import (NONE, PARAM_ROW, ROW, SINE_LEN, check_enemy_archetypes, decode_enemy_param_table, decode_enemy_table, emit_enemy_param_table,
                              emit_enemy_table, knockback_frames, phase_step, sine_error, sine_offset, sine_table)
from test_sprites import BuildContext, stage_load
from pathlib import Path
REPO = Path(__file__).resolve().parents[2]
def _models(path=None):
    ctx = BuildContext(project=(path or REPO / "games" / "combat_probe").resolve(), out_dir=REPO / "build" / "enemy-test")
    stage_load(ctx)
    return ctx.models
@pytest.fixture(scope="module")
def models():
    return _models()
@pytest.fixture(scope="module")
def rows(models):
    return {n: r for n, r in zip(sorted(e["name"] for e in models["enemies.yaml"]["enemies"]), decode_enemy_table(emit_enemy_table(models)))}
def test_one_row_per_enemy_in_name_order(models):
    blob = emit_enemy_table(models)
    assert blob[0] == 12 and len(blob) == 1 + 12 * ROW
def test_grounded_row_decodes_to_the_yaml_values(rows):
    r = rows["grunt"]
    # physics: gravity 0.25 and terminal 4.0 (the probe's physics file); spark hitbox 4x4 at (2, 2); Patrol is archetype 0 + 1
    assert (r.health, r.contact_damage, r.speed) == (3, 2, 256)
    assert (r.hitbox_width, r.hitbox_height, r.hitbox_x, r.hitbox_y) == (4, 4, 2, 2)
    assert (r.gravity, r.terminal_fall_velocity, r.movement_class, r.solid_collision) == (64, 1024, 0, 1)
    assert (r.armor, r.invulnerable, r.hit_reaction, r.knockback_frames, r.knockback_speed, r.stun_frames) == (0, 0, 1, 4, 512, 0)
    assert (r.deflect_sound, r.dying_frames, r.archetype) == (NONE, 16, 1)
def test_flying_row_has_no_gravity_and_no_solid_collision_by_default(rows):
    r = rows["bat"]
    assert (r.movement_class, r.gravity, r.terminal_fall_velocity, r.solid_collision, r.speed) == (1, 0, 0, 0, 384)
    assert r.knockback_frames == 6 and r.knockback_speed == 256        # ceil(6 px / (16/16 px per frame))
def test_one_row_of_each_hit_reaction(rows):
    assert [rows[n].hit_reaction for n in ("sentry", "grunt", "dazed", "bruiser")] == [0, 1, 2, 3]
    assert (rows["dazed"].stun_frames, rows["dazed"].knockback_frames) == (40, 0)
    assert (rows["bruiser"].stun_frames, rows["bruiser"].knockback_frames) == (30, 7)       # ceil(10 / 1.5)
    assert (rows["sentry"].stun_frames, rows["sentry"].knockback_frames) == (0, 0)
def test_enemy_gravity_overrides_the_physics_file(rows):
    assert (rows["sentry"].gravity, rows["sentry"].terminal_fall_velocity) == (128, 1536)
def test_armored_and_invulnerable_rows(rows):
    assert (rows["plated"].armor, rows["plated"].invulnerable) == (2, 0)
    assert (rows["ghost"].armor, rows["ghost"].invulnerable) == (0, 1)
def test_default_gravity_follows_the_physics_file(models):
    m = copy.deepcopy(models)
    m["physics.yaml"]["gravity"], m["physics.yaml"]["terminal_fall_velocity"] = 0.5, 8.0
    r = {e.health: e for e in decode_enemy_table(emit_enemy_table(m))}[3]
    assert (r.gravity, r.terminal_fall_velocity) == (128, 2048)
def test_dying_frames_are_the_death_animation_length(models):
    m = copy.deepcopy(models)
    spark = next(s for s in m["sprites.yaml"]["sprites"] if s["name"] == "spark")
    spark["animations"].append({"name": "death", "steps": [{"frame": 0, "duration": 5}, {"frame": 0, "duration": 7}]})
    names = sorted(e["name"] for e in m["enemies.yaml"]["enemies"])
    by_name = dict(zip(names, decode_enemy_table(emit_enemy_table(m))))
    assert {r.dying_frames for n, r in by_name.items() if n != "titan"} == {12}          # titan uses the giant sprite, which has no death animation (default 16)
    assert by_name["titan"].dying_frames == 16
def test_deflect_sound_index_is_its_position_in_the_sounds_list(models):
    m = copy.deepcopy(models)
    m["audio.yaml"]["sounds"] = [{"name": "a", "file": "a", "priority": 1}, {"name": "clang", "file": "b", "priority": 1}]
    next(e for e in m["enemies.yaml"]["enemies"] if e["name"] == "ghost")["deflect_sound"] = "clang"
    assert decode_enemy_table(emit_enemy_table(m))[3].deflect_sound == 1
@given(st.integers(0, 64), st.integers(1, 64))
@settings(max_examples=200, deadline=None)
def test_knockback_frames_is_ceil_distance_over_speed(distance, speed):
    f = knockback_frames(distance, speed)
    assert f == min(255, -(-distance * 16 // speed))
    assert f * speed >= distance * 16 or f == 255
def test_round_trip_and_determinism(models):
    blob = emit_enemy_table(models)
    assert blob == emit_enemy_table(copy.deepcopy(models)) == emit_enemy_table(_models())
    dec = decode_enemy_table(blob)
    assert len(dec) == blob[0]
    with pytest.raises(ValueError):
        decode_enemy_table(blob[:-1])

# ---- task 10.3 part A: Archetype parameters, enemy_param_table and sine_table
NAMES = ["bat", "bruiser", "dazed", "ghost", "grunt", "gunner", "plated", "sentry", "titan", "walker", "wave", "zapper"]
def _row(models, name):
    return emit_enemy_param_table(models)[1 + NAMES.index(name) * PARAM_ROW: 1 + (NAMES.index(name) + 1) * PARAM_ROW]
def _params(models):
    archs = [r.archetype for r in decode_enemy_table(emit_enemy_table(models))]
    return dict(zip(NAMES, decode_enemy_param_table(emit_enemy_param_table(models), archs)))
def test_param_table_has_one_8_byte_row_per_enemy_in_enemy_table_order(models):
    blob = emit_enemy_param_table(models)
    assert PARAM_ROW == 8 and blob[0] == 12 == emit_enemy_table(models)[0] and len(blob) == 1 + 12 * PARAM_ROW
    assert sorted(e["name"] for e in models["enemies.yaml"]["enemies"]) == NAMES
def test_shooter_row_bytes(models):
    row = _row(models, "gunner")
    # range 10, fire interval 45, patrol flag, projectile bullet = sorted index 1 (task 13A.8: ap_shot is index 0), damage 2, rest 0
    assert row == bytes([10, 45, 1, 1, 2, 0, 0, 1])
    p = _params(models)["gunner"]
    assert (p.range_tiles, p.fire_interval, p.patrol, p.weapon, p.weapon_damage) == (10, 45, 1, 1, 2)
def test_sine_flyer_row_bytes(models):
    row = _row(models, "wave")
    assert phase_step(100) == 655 and row == bytes([24, 100, 0, NONE, 0, 655 & 255, 655 >> 8, 1])
    p = _params(models)["wave"]
    assert (p.amplitude, p.period, p.phase_step, p.weapon) == (24, 100, 655, NONE)
def test_patrol_and_other_rows_have_no_parameters_and_no_weapon(models):
    assert _row(models, "walker") == bytes([0, 0, 0, NONE, 0, 0, 0, 1])
    assert _row(models, "titan") == bytes([0, 0, 0, NONE, 0, 0, 0, 4])          # the giant sprite has 4 Sprites
    assert _params(models)["grunt"].weapon == NONE
def test_defaults_apply_when_params_are_missing(models):
    m = copy.deepcopy(models)
    for e in m["enemies.yaml"]["enemies"]:
        if e["name"] in ("gunner", "wave"):
            e.pop("params")
    p = _params(m)
    assert (p["gunner"].range_tiles, p["gunner"].fire_interval, p["gunner"].patrol) == (8, 60, 0)
    assert (p["wave"].amplitude, p["wave"].period, p["wave"].phase_step) == (16, 64, 1024)
def test_the_weapon_column_is_the_projectile_index(models):
    m = copy.deepcopy(models)
    next(e for e in m["enemies.yaml"]["enemies"] if e["name"] == "gunner")["weapon"]["projectile"] = "zap"
    assert _params(m)["gunner"].weapon == 3          # ap_shot 0, bullet 1, grenade 2, zap 3 (sorted names; task 13A.8 added ap_shot)
def test_sine_table_is_a_64_entry_quarter_wave():
    t = sine_table()
    assert len(t) == SINE_LEN == 64 and list(t) == sorted(t) and t[0] == 3 and t[63] == 255
    assert all(t[i] == round(255 * math.sin((i + 0.5) * 2 * math.pi / 256)) for i in range(64))
def test_sine_offset_signs_and_symmetry():
    step = phase_step(64)
    assert sine_offset(16, step, 0) in (0, 1) and sine_offset(16, step, 16) == 16 and sine_offset(16, step, 48) == -16
    assert [sine_offset(16, step, t) for t in (8, 24)] == [sine_offset(16, step, t) for t in (8, 24)]
    assert sine_offset(16, step, 8) == sine_offset(16, step, 24) and sine_offset(16, step, 40) == sine_offset(16, step, 56)
@pytest.mark.parametrize("amplitude,period", [(1, 16), (8, 16), (16, 64), (24, 100), (32, 128), (32, 255), (16, 255)])
def test_sine_is_within_one_pixel_of_the_ideal_over_three_periods(amplitude, period):
    t, step = sine_table(), phase_step(period)
    for n in range(3 * period):
        assert abs(sine_offset(amplitude, step, n % period, t) - amplitude * math.sin(2 * math.pi * n / period)) <= 1.0
    assert sine_error(amplitude, period) <= 1.0
def test_the_probe_sine_flyer_passes_the_check(models):
    errors = ErrorList()
    check_enemy_archetypes(models, errors)
    assert errors.errors == []
def test_a_sine_flyer_over_one_pixel_off_is_a_config_error_naming_the_enemy_and_field(models):
    m = copy.deepcopy(models)
    next(e for e in m["enemies.yaml"]["enemies"] if e["name"] == "wave")["params"] = {"amplitude": 64, "period": 232}
    errors = ErrorList()
    check_enemy_archetypes(m, errors)
    assert len(errors.errors) == 1
    e = errors.errors[0]
    assert "enemies[wave].params.amplitude" in e.field and "config/enemies.yaml" in e.file
def test_param_table_round_trip_and_determinism(models):
    blob = emit_enemy_param_table(models)
    assert blob == emit_enemy_param_table(copy.deepcopy(models)) == emit_enemy_param_table(_models())
    assert sine_table() == sine_table()
    with pytest.raises(ValueError):
        decode_enemy_param_table(blob[:-1], [0] * 10)
    with pytest.raises(ValueError):
        decode_enemy_param_table(blob, [0] * 9)
# ------------------------------------------------------------------------------------------------ task 10.8a item 15: Spawn_Grace (R29.1, R29.3, R29.32)
from nesbuild.enemies import DEFAULT_SPAWN_GRACE, emit_enemy_grace_table, enemy_names
def test_the_grace_table_is_one_byte_an_enemy_in_enemy_table_order_and_defaults_to_25(models):
    blob = emit_enemy_grace_table(models)
    assert DEFAULT_SPAWN_GRACE == 25 and models["physics.yaml"]["spawn_grace"] == 25                      # the probe's physics.yaml names none: the Schema supplies the default
    assert blob == bytes([25]) * len(enemy_names(models)) == bytes([25]) * emit_enemy_table(models)[0]
def test_the_physics_value_is_the_grace_of_every_enemy_without_one_of_its_own(models):
    for value in (0, 1, 60, 255):
        m = copy.deepcopy(models)
        m["physics.yaml"]["spawn_grace"] = value
        assert emit_enemy_grace_table(m) == bytes([value]) * len(enemy_names(m))
def test_an_enemys_own_spawn_grace_overrides_the_physics_value_for_that_enemy_only(models):
    m = copy.deepcopy(models)
    m["physics.yaml"]["spawn_grace"] = 40
    names = enemy_names(m)
    next(e for e in m["enemies.yaml"]["enemies"] if e["name"] == "bat")["spawn_grace"] = 0
    next(e for e in m["enemies.yaml"]["enemies"] if e["name"] == "grunt")["spawn_grace"] = 255
    got = dict(zip(names, emit_enemy_grace_table(m)))
    assert got["bat"] == 0 and got["grunt"] == 255
    assert {v for n, v in got.items() if n not in ("bat", "grunt")} == {40}
def test_the_grace_table_is_deterministic(models):
    assert emit_enemy_grace_table(models) == emit_enemy_grace_table(copy.deepcopy(models)) == emit_enemy_grace_table(_models())
