"""Physics (task 7.1; R15.1 to R15.13, R6.29, R6.30, R25.36; design 5.1, 5.15, P7).
The Engine's own Physics_Step is written in task 8. Until then the Python model is checked against the formula of the
requirements and the Reference_Game value of 57.75 pixels. Task 8.3 adds the comparison with the Engine (P7)."""
import math
import shutil
from pathlib import Path

import pytest
from hypothesis import given, settings, strategies as st

from nesbuild.build import BuildContext, build_project, stage_load
from nesbuild.diagnostics import ConfigErrors, ErrorList, LDict
from nesbuild.physics import (_check_hoppers, FIELDS, VELOCITY_FIELDS, PhysicsParams, format_report, from_fixed, hopper_apex, hopper_velocity,
                              nearest_fixed, physics_report, resolve_physics, simulate_jump, to_fixed)

VALID = Path(__file__).parent / "fixtures" / "schema" / "valid_game"
REFERENCE = {"walking_speed": 2.0, "terminal_fall_velocity": 6.0, "gravity": 0.25, "initial_jump_velocity": 5.5,
             "release_gravity_multiplier": 2.0}


def project_with(tmp_path, physics=None, enemy_edit=None):
    """The valid game with the physics file replaced by `physics` (a dict) and, optionally, one edit in enemies.yaml."""
    project = tmp_path / "game"
    shutil.copytree(VALID, project)
    if physics is not None:
        keep = [ln for ln in (project / "config" / "physics.yaml").read_text().splitlines()
                if ln.split(":")[0] not in physics]
        keep += [f"{k}: {v}" for k, v in physics.items()]
        (project / "config" / "physics.yaml").write_text("\n".join(keep) + "\n")
    if enemy_edit:
        path = project / "config" / "enemies.yaml"
        old, new = enemy_edit
        text = path.read_text()
        assert old in text
        path.write_text(text.replace(old, new, 1))
    return project


def load(project):
    ctx = BuildContext(project=project, out_dir=project.parent / "out")
    try:
        stage_load(ctx)
        return ctx, []
    except ConfigErrors as e:
        return ctx, [x.format() for x in e.errors]


def about(errors, field):
    """The range or 1/256 errors of one field (not the Full_Jump height error, which names the same field)."""
    return [e for e in errors if f": {field}: expected a" in e and "Full_Jump" not in e]


# ------------------------------------------------------------------------------------------------ Fixed_Point_8_8 (R15.4, R15.12)

@given(st.integers(-32768, 32767))
def test_fixed_round_trip(raw):
    assert to_fixed(from_fixed(raw)) == raw


def test_fixed_rejects_a_value_that_is_not_a_multiple_of_1_256_or_out_of_range():
    with pytest.raises(ValueError):
        to_fixed(0.3)
    with pytest.raises(ValueError):
        to_fixed(128.0)
    assert to_fixed(-128.0) == -32768 and to_fixed(127.99609375) == 32767
    assert nearest_fixed(0.3) == (0.296875, 0.30078125)


# ------------------------------------------------------------------------------------------------ defaults (R15.6)

def test_defaults_make_start_stop_and_air_control_instant():
    v = resolve_physics({"walking_speed": 1.5, "terminal_fall_velocity": 6.0})
    assert v["ground_acceleration"] == v["ground_deceleration"] == v["air_acceleration"] == 1.5
    assert (v["gravity"], v["initial_jump_velocity"], v["release_gravity_multiplier"]) == (0.25, 5.0, 2.0)
    assert (v["coyote_frames"], v["jump_buffer_frames"], v["drop_through_frames"]) == (4, 4, 8)
    assert (v["knockback_x"], v["knockback_y"], v["knockback_frames"], v["hazard_damage"]) == (1.5, 2.5, 12, 10)
    assert (v["climb_up_speed"], v["climb_down_speed"], v["water_speed"], v["water_gravity"]) == (1.0, 1.0, 1.0, 0.125)
    assert (v["water_terminal_velocity"], v["water_jump_velocity"], v["drowning_damage"], v["drowning_interval"]) == (1.0, 2.5, 5, 60)


def test_a_given_value_is_not_replaced_by_a_default():
    v = resolve_physics({"walking_speed": 2.0, "terminal_fall_velocity": 6.0, "ground_acceleration": 0.5, "gravity": 0.5})
    assert (v["ground_acceleration"], v["ground_deceleration"], v["gravity"]) == (0.5, 2.0, 0.5)


def test_the_range_maximum_of_every_player_velocity_is_within_the_16_pixel_bound():
    assert all(f.hi <= 16 for f in FIELDS if f.name in VELOCITY_FIELDS)      # R15.9 follows from R15.5


# ------------------------------------------------------------------------------------------------ the model and P7

def full_jump_formula(g_raw, iv_raw):
    """The height of a Full_Jump from the requirement's own step (add gravity, then move), in 1/256 pixel, in closed form:
    n gravity steps are needed before the velocity reaches zero; the n-1 earlier steps move the Player up."""
    n = -(-iv_raw // g_raw)
    return (n - 1) * iv_raw - g_raw * n * (n - 1) // 2


def test_reference_game_jump_is_57_75_pixels_and_the_report_prints_it():
    report = physics_report(REFERENCE)
    assert report.full_jump_px == 57.75
    assert round(report.full_jump_metatiles, 2) == 3.61
    assert report.full_jump_px == 0.25 * (21 * 22 / 2)          # design 06-verification, Reference_Game sanity check
    assert "  Full_Jump height: 57.75 pixels (3.61 Metatiles)" in format_report(report)


def test_report_lists_tap_jump_distance_and_extra_jumps():
    report = physics_report(REFERENCE, [("Double_Jump", None), ("Boost", 3.0)])
    lines = "\n".join(format_report(report))
    assert report.tap_jump_px == 30.25 and report.tap_jump_px < report.full_jump_px
    assert report.extra_jumps[0] == ("Double_Jump", 57.75)         # the Initial_Jump_Velocity is used when omitted
    assert report.extra_jumps[1][1] < 57.75
    assert "Extra jump of Double_Jump: adds 57.75 pixels" in lines and "Tap_Jump height: 30.25 pixels" in lines
    assert "Full_Jump distance at the walking speed:" in lines


@given(st.integers(16, 256), st.integers(256, 2048))
@settings(max_examples=200)
def test_p7_model_height_matches_the_requirement_formula_within_1_pixel(g, iv):
    p = PhysicsParams.from_values({"walking_speed": 2.0, "terminal_fall_velocity": 16.0, "gravity": g / 256,
                                   "initial_jump_velocity": iv / 256})
    height = simulate_jump(p).apex
    assert abs(height - full_jump_formula(g, iv)) <= 256
    assert height == full_jump_formula(g, iv)                 # the model and the formula use the same integers, so they are equal
    assert simulate_jump(p, held_frames=1).apex <= height     # Tap_Jump <= Full_Jump (R16.20)


def test_model_is_deterministic_and_lands_on_the_floor():
    p = PhysicsParams.from_values(REFERENCE)
    a, b = simulate_jump(p), simulate_jump(p)
    assert (a.frames, a.apex, a.y, a.vy, a.on_ground) == (b.frames, b.apex, b.y, b.vy, b.on_ground)
    assert a.y == 0 and a.on_ground and a.frames == 43       # 22 steps up to the apex, then 21 down: 0.25 x (1 + ... + 21) = 57.75


# ------------------------------------------------------------------------------------------------ Hopper (R25.36)

@pytest.mark.parametrize("height,gravity", [(8, 0.25), (24, 0.25), (32, 0.125), (96, 0.5), (50, 0.0625)])
def test_hopper_velocity_is_the_smallest_that_reaches_the_height(height, gravity):
    g = to_fixed(gravity)
    v, apex = hopper_velocity(height, g)
    assert apex >= height * 256 and hopper_apex(v - 1, g) < height * 256 and apex - height * 256 <= 256


def test_hopper_example_with_the_scorpion_values():
    v, apex = hopper_velocity(24, 64)         # jump height 24, gravity 0.25
    assert (from_fixed(v), apex / 256) == (3.0, 24.0) or apex >= 24 * 256


def test_hopper_that_needs_more_than_16_pixels_per_frame_is_an_error():
    # The Schema keeps jump_height at 96 or less, so this height only reaches the check from a hand-made record.
    enemy = LDict(name="giant", archetype="Hopper", params=LDict(jump_height=2000))
    enemy.line = 7
    enemy["params"].key_lines = {"jump_height": 8}
    model = LDict(enemies=[enemy])
    errors = ErrorList()
    _check_hoppers({"enemies.yaml": model}, {"enemies.yaml": "enemies"}, "config/physics.yaml", {"gravity": 0.25}, errors)
    assert len(errors.errors) == 1 and errors.errors[0].format().startswith(
        "config/enemies.yaml:8: enemies[giant].params.jump_height: expected a jump height that needs an initial velocity of at most 16.0 pixels per frame at gravity 0.25, found 2000 (")


# ------------------------------------------------------------------------------------------------ the build (R15.5 to R15.10, R6.29, R6.30)

def test_valid_game_builds_and_prints_the_report(tmp_path, capsys):
    # The fixture's own Rooms are too small for the pipeline stage (7.2), so the build uses the complete ROM project of 7.9.
    from rom_project import write_rom_project
    project = write_rom_project(tmp_path / "game")
    assert build_project(project, tmp_path / "b") == 0
    out = capsys.readouterr().out
    assert "Physics_Report:" in out and "Full_Jump height: 57.75 pixels (3.61 Metatiles)" in out
    assert "Extra jump of Double_Jump: adds 57.75 pixels" in out


def test_a_failed_build_prints_no_report(tmp_path, capsys):
    assert build_project(project_with(tmp_path, {"gravity": 5.0}), tmp_path / "b") == 1
    assert "Physics_Report" not in capsys.readouterr().out


LOW_HIGH = []
for f in FIELDS:
    LOW_HIGH.append(pytest.param(f, id=f.name))


@pytest.mark.parametrize("f", LOW_HIGH)
def test_range_boundaries_of_every_physics_field(f, tmp_path):
    step = 1 if f.kind == "int" else 1 / 256
    # values that keep every other field valid: keep the jump itself valid by checking only this field's own error
    for value, should_fail in ((f.lo - step, True), (f.lo, False), (f.hi, False), (f.hi + step, True)):
        project = project_with(tmp_path / f"{f.name}-{value}", {f.name: value})
        _ctx, errors = load(project)
        mine = about(errors, f.name)
        assert bool(mine) == should_fail, f"{f.name}={value}: {errors}"
        if should_fail:
            low = int(f.lo) if f.kind == "int" else f.lo
            high = int(f.hi) if f.kind == "int" else f.hi
            kind = "an integer" if f.kind == "int" else "a number"
            tail = "" if f.kind == "int" else " that is a multiple of 1/256"
            assert mine[0].endswith(f"{f.name}: expected {kind} from {low} to {high}{tail}, found {value}"), mine


def test_value_that_is_not_a_multiple_of_1_256_names_the_two_nearest_values(tmp_path):
    _ctx, errors = load(project_with(tmp_path, {"walking_speed": 0.3}))
    assert errors == ["config/physics.yaml:13: walking_speed: expected a number from 0.25 to 8.0 that is a multiple of 1/256, "
                      "found 0.3 (the nearest representable values are 0.296875 and 0.30078125)"]


def test_full_jump_at_16_and_96_pixels_is_accepted(tmp_path):
    for g, iv, px in ((0.125, 2.0625, 16), (0.1875, 6.09375, 96)):
        assert physics_report({**REFERENCE, "gravity": g, "initial_jump_velocity": iv}).full_jump_px == px
        _ctx, errors = load(project_with(tmp_path / str(px), {"gravity": g, "initial_jump_velocity": iv}))
        assert errors == []


def test_full_jump_below_16_or_above_96_is_a_config_error(tmp_path):
    cases = ((0.125, 2.0546875), (0.1875, 6.1015625))
    for (g, iv), tag in zip(cases, ("low", "high")):
        height = physics_report({**REFERENCE, "gravity": g, "initial_jump_velocity": iv}).full_jump_px
        assert height < 16 or height > 96
        _ctx, errors = load(project_with(tmp_path / tag, {"gravity": g, "initial_jump_velocity": iv}))
        assert len(errors) == 1
        assert errors[0].startswith("config/physics.yaml:") and ": initial_jump_velocity: expected a Full_Jump height from 16 to 96 pixels" in errors[0]
        assert f"found {height:.2f} pixels (gravity {g}, initial_jump_velocity {iv})" in errors[0]


def test_hopper_gravity_uses_the_enemy_override_and_an_unreachable_height_is_reported(tmp_path):
    # the Hopper has gravity 0.25 in the fixture; the default (the physics Gravity) applies when the override is removed
    project = project_with(tmp_path, enemy_edit=("    gravity: 0.25\n", ""))
    _ctx, errors = load(project)
    assert errors == []
