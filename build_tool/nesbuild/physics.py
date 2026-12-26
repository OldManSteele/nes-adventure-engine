"""Player physics in the Build_Tool (task 7.1; R15.1 to R15.13, R6.29, R6.30, R25.36; design 5.1, 5.15, 2.4 `physics/`, P7).

What is here:
1. Fixed_Point_8_8 conversion (`to_fixed`, `from_fixed`): a raw 16-bit two's-complement integer, value = raw / 256 (R15.4, R15.12).
2. The range table of every physics field and the defaults of R15.6 (`FIELDS`, `resolve_physics`), and the Config_Error checks of
   R15.5, R15.7, R15.8, R15.9 and R15.10 (`check_physics`, called from `validate_config`).
3. `PlayerModel`: the Python Physics_Step reference on a flat floor (R17.2, R17.3, R16.2 to R16.8). It is the model for P7. It uses
   integers only, in the same units as the Engine: velocities in 1/256 pixel per frame, positions in 1/256 pixel.
4. The Physics_Report (`physics_report`, `format_report`), computed by running that model (R15.11, R6.30).
5. The Hopper jump velocity (`hopper_velocity`, R25.36).

The Engine's own Physics_Step is written in task 8. Until then the model is checked against the formula of the requirements
and the Reference_Game value of 57.75 pixels (design 06-verification, Reference_Game sanity check). Task 8.3 adds the
comparison of the Engine's jump height with this model (P7)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .diagnostics import ErrorList, LDict

FIXED_MIN, FIXED_MAX = -32768, 32767     # the raw Fixed_Point_8_8 range, -128.0 to 127.99609375 (R15.8)
METATILE = 16
FULL_JUMP_MIN_PX, FULL_JUMP_MAX_PX = 16, 96          # R15.10
MAX_FRAMES = 20000                                    # a jump that has not landed by then is a bug in the model, not a game


# ------------------------------------------------------------------------------------------------ Fixed_Point_8_8

def to_fixed(value: float) -> int:
    """The raw Fixed_Point_8_8 number of `value`. The value must be an exact multiple of 1/256 inside the range (R15.8)."""
    scaled = value * 256
    if not float(scaled).is_integer():
        raise ValueError(f"{value} is not a multiple of 1/256")
    raw = int(scaled)
    if not FIXED_MIN <= raw <= FIXED_MAX:
        raise ValueError(f"{value} is outside the Fixed_Point_8_8 range")
    return raw


def from_fixed(raw: int) -> float:
    """The decimal value of a raw Fixed_Point_8_8 number. Exact, because a division by 256 is exact in binary floating point."""
    if not FIXED_MIN <= raw <= FIXED_MAX:
        raise ValueError(f"{raw} is outside the 16-bit range")
    return raw / 256


def fixed_text(raw: int) -> str:
    """The shortest exact decimal text of a raw value, for messages: 76 -> 0.296875, 2048 -> 8.0."""
    return repr(raw / 256)


def nearest_fixed(value: float) -> tuple[float, float]:
    """The two representable values on each side of `value` (R15.8)."""
    import math
    lo = math.floor(value * 256)
    return lo / 256, (lo + 1) / 256


# ------------------------------------------------------------------------------------------------ fields and defaults

@dataclass(frozen=True)
class Field:
    name: str
    lo: float
    hi: float
    default: float | None        # None: no default (required), "same as walking speed" is handled by `SAME_AS_WALKING`
    kind: str = "fixed"          # "fixed" (Fixed_Point_8_8) or "int" (frames or points)


SAME_AS_WALKING = ("ground_acceleration", "ground_deceleration", "air_acceleration")     # R15.6

FIELDS: tuple[Field, ...] = (
    Field("walking_speed", 0.25, 8.0, None),
    Field("terminal_fall_velocity", 1.0, 16.0, None),
    Field("gravity", 0.0625, 1.0, 0.25),
    Field("initial_jump_velocity", 1.0, 8.0, 5.0),
    Field("release_gravity_multiplier", 1.0, 8.0, 2.0),
    Field("ground_acceleration", 0.0625, 16.0, None),
    Field("ground_deceleration", 0.0625, 16.0, None),
    Field("air_acceleration", 0.0625, 16.0, None),
    Field("coyote_frames", 0, 15, 4, "int"),
    Field("jump_buffer_frames", 0, 15, 4, "int"),
    Field("drop_through_frames", 2, 30, 8, "int"),
    Field("knockback_x", 0.0, 16.0, 1.5),
    Field("knockback_y", 0.0, 16.0, 2.5),
    Field("knockback_frames", 0, 60, 12, "int"),
    Field("hazard_damage", 1, 255, 10, "int"),
    Field("climb_up_speed", 0.25, 8.0, 1.0),
    Field("climb_down_speed", 0.25, 8.0, 1.0),
)
FIELD_BY_NAME = {f.name: f for f in FIELDS}
REQUIRED = tuple(f.name for f in FIELDS if f.default is None and f.name not in SAME_AS_WALKING)
# R15.9: the Player velocities that may not exceed 16 pixels per frame. Every one has a range maximum of 16 or less in R15.5, so the
# range check already covers R15.9; the table lists them so that the test can check that fact.
VELOCITY_FIELDS = ("walking_speed", "terminal_fall_velocity", "initial_jump_velocity", "knockback_x", "knockback_y", "climb_up_speed",
                   "climb_down_speed")


def resolve_physics(values: dict[str, Any]) -> dict[str, Any]:
    """The physics values with the defaults of R15.6 applied. `values` holds the fields of the physics file that were given;
    `walking_speed` and `terminal_fall_velocity` are required. Fixed fields stay decimals; use `PhysicsParams.from_values` for raw."""
    out = dict(values)
    for f in FIELDS:
        if out.get(f.name) is not None:
            continue
        if f.name in SAME_AS_WALKING:
            out[f.name] = out["walking_speed"]          # instant start, stop and air control (R15.6)
        elif f.default is not None:
            out[f.name] = f.default
    return out


@dataclass(frozen=True)
class PhysicsParams:
    """The Player physics in the units of the Engine: raw Fixed_Point_8_8 for speeds and accelerations, frames as integers."""
    walking_speed: int
    terminal_fall_velocity: int
    gravity: int
    initial_jump_velocity: int
    release_gravity: int          # Gravity x Release_Gravity_Multiplier, the 8.8 constant the Build_Tool stores (design 5.15)
    ground_acceleration: int
    ground_deceleration: int
    air_acceleration: int

    @classmethod
    def from_values(cls, values: dict[str, Any]) -> "PhysicsParams":
        v = resolve_physics(values)
        g, mult = to_fixed(v["gravity"]), to_fixed(v["release_gravity_multiplier"])
        return cls(walking_speed=to_fixed(v["walking_speed"]), terminal_fall_velocity=to_fixed(v["terminal_fall_velocity"]),
                   gravity=g, initial_jump_velocity=to_fixed(v["initial_jump_velocity"]),
                   release_gravity=(g * mult) >> 8,      # the product is truncated toward negative infinity, like every position update
                   ground_acceleration=to_fixed(v["ground_acceleration"]), ground_deceleration=to_fixed(v["ground_deceleration"]),
                   air_acceleration=to_fixed(v["air_acceleration"]))


# ------------------------------------------------------------------------------------------------ the Physics_Step model

def approach(v: int, target: int, step: int) -> int:
    """Move `v` toward `target` by `step` without passing it (design 5.15, R16.2 to R16.5)."""
    if v < target:
        return min(v + step, target)
    return max(v - step, target)


@dataclass
class PlayerModel:
    """The Player on a flat floor whose surface is at y = 0. y is positive downward, so a jump has a negative y.
    x and y are in 1/256 pixel (the 8-bit fraction part plus the pixel part); vx and vy are raw Fixed_Point_8_8."""
    p: PhysicsParams
    x: int = 0
    y: int = 0
    vx: int = 0
    vy: int = 0
    on_ground: bool = True
    frames: int = 0
    apex: int = 0         # the greatest rise so far, in 1/256 pixel

    def step(self, direction: int = 0, jump_pressed: bool = False, jump_held: bool = False) -> None:
        """One Physics_Step: horizontal move, then vertical move (R17.1 to R17.3). `direction` is -1, 0 or 1."""
        p = self.p
        target = direction * p.walking_speed
        if self.on_ground:
            accel = p.ground_acceleration if direction else p.ground_deceleration
        else:
            accel = p.air_acceleration
        self.vx = approach(self.vx, target, accel)
        self.x += self.vx
        if jump_pressed and self.on_ground:               # a pending jump start comes first (R17.2)
            self.vy = -p.initial_jump_velocity
            self.on_ground = False
        if not self.on_ground:
            pull = p.release_gravity if (self.vy < 0 and not jump_held) else p.gravity       # R16.7
            self.vy = min(self.vy + pull, p.terminal_fall_velocity)                          # gravity, then the limit (R17.2)
            self.y += self.vy
            self.apex = max(self.apex, -self.y)
            if self.y >= 0 and self.vy >= 0:              # landing on the floor
                self.y, self.vy, self.on_ground = 0, 0, True
        self.frames += 1


def simulate_jump(p: PhysicsParams, held_frames: int | None = None, jump_velocity: int | None = None, direction: int = 0) -> PlayerModel:
    """Run a jump from a standing start on the flat floor until the Player lands. `held_frames` is how many frames the jump
    button is held, starting with the frame the jump starts (None: held for the whole jump, a Full_Jump; 1: a Tap_Jump).
    `jump_velocity` replaces the Initial_Jump_Velocity (an Ability jump). Returns the model after landing: `apex` is the height."""
    if jump_velocity is not None:
        p = PhysicsParams(**{**p.__dict__, "initial_jump_velocity": jump_velocity})
    m = PlayerModel(p)
    m.step(direction, jump_pressed=True, jump_held=held_frames is None or held_frames >= 1)
    while not m.on_ground:
        if m.frames > MAX_FRAMES:
            raise RuntimeError("the jump does not end; the physics values cannot lift the Player (model bug)")
        m.step(direction, jump_held=held_frames is None or m.frames < held_frames)
    return m


# ------------------------------------------------------------------------------------------------ the Physics_Report

@dataclass
class PhysicsReport:
    full_jump_px: float
    full_jump_metatiles: float
    tap_jump_px: float
    full_jump_distance_px: float
    extra_jumps: list[tuple[str, float]] = field(default_factory=list)       # (Ability name, extra height in pixels)
    slide: list[str] = field(default_factory=list)                          # task 13A.9: the line of the slide Ability (slide.report_lines), if the project has one
    levitate: list[str] = field(default_factory=list)                       # task 28.8: the line of the levitate Ability (levitate.report_lines), if the project has one
    drift: list[str] = field(default_factory=list)                          # task 13B.6: one line for each drifting Metatile (drift.report_lines)


def physics_report(values: dict[str, Any], extra_jump_abilities: list[tuple[str, float | None]] = ()) -> PhysicsReport:
    """R15.11. `extra_jump_abilities` lists (Ability name, jump velocity or None for the Initial_Jump_Velocity) of every Ability
    whose effect is extra_jump. An extra jump made at the apex of the previous jump starts from zero vertical velocity, so it adds
    the height of a Full_Jump with the Ability's jump velocity."""
    p = PhysicsParams.from_values(values)
    full = simulate_jump(p)
    tap = simulate_jump(p, held_frames=1)
    walk = simulate_jump(p, direction=1)          # held toward one side at the walking speed from the first frame
    report = PhysicsReport(full.apex / 256, full.apex / 256 / METATILE, tap.apex / 256, walk.x / 256)
    for name, velocity in extra_jump_abilities:
        jv = p.initial_jump_velocity if velocity is None else to_fixed(velocity)
        report.extra_jumps.append((name, simulate_jump(p, jump_velocity=jv).apex / 256))
    return report


def _px(value: float) -> str:
    return f"{value:.2f}"


def format_report(report: PhysicsReport) -> list[str]:
    """The lines printed by a successful build (R15.11, R6.30)."""
    lines = ["Physics_Report:",
             f"  Full_Jump height: {_px(report.full_jump_px)} pixels ({_px(report.full_jump_metatiles)} Metatiles)",
             f"  Tap_Jump height: {_px(report.tap_jump_px)} pixels",
             f"  Full_Jump distance at the walking speed: {_px(report.full_jump_distance_px)} pixels"]
    for name, height in report.extra_jumps:
        lines.append(f"  Extra jump of {name}: adds {_px(height)} pixels at the apex of the previous jump")
    return lines + list(report.slide) + list(report.levitate) + list(report.drift)


# ------------------------------------------------------------------------------------------------ Hopper (R25.36)

HOPPER_MAX_VELOCITY = 16 * 256


def hopper_apex(velocity: int, gravity: int) -> int:
    """The apex in 1/256 pixel of a jump that starts with the raw upward `velocity`, using the Enemy's vertical step: add
    gravity, then move (R25.36)."""
    v, rise = -velocity, 0
    while True:
        v += gravity
        if v >= 0:
            return rise
        rise -= v


def hopper_velocity(jump_height: int, gravity: int) -> tuple[int, int]:
    """The smallest raw velocity whose simulated apex is at least `jump_height` pixels, and that apex (1/256 pixel).
    The search goes up to the largest 16-bit velocity, so a height that needs more than 16 pixels per frame is still reported."""
    target = jump_height * 256
    lo, hi = 1, FIXED_MAX
    if hopper_apex(hi, gravity) < target:
        return hi, hopper_apex(hi, gravity)
    while lo < hi:                                     # the apex never decreases when the velocity grows
        mid = (lo + hi) // 2
        if hopper_apex(mid, gravity) >= target:
            hi = mid
        else:
            lo = mid + 1
    return lo, hopper_apex(lo, gravity)


# ------------------------------------------------------------------------------------------------ the Config_Error checks

def _stem_models(models: dict[str, LDict], stems: dict[str, str], stem: str):
    return [(name, models[name]) for name in sorted(models) if stems.get(name) == stem]


def _num(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _range_text(f: Field) -> str:
    if f.kind == "int":
        return f"an integer from {int(f.lo)} to {int(f.hi)}"
    return f"a number from {f.lo} to {f.hi} that is a multiple of 1/256"


def check_physics(models: dict[str, LDict], stems: dict[str, str], errors: ErrorList) -> None:
    """Range (R15.5, R15.7), 1/256 (R15.8), the 16-pixel bound (R15.9), Full_Jump height (R15.10) and the Hopper velocities (R25.36).
    The Schema has already checked the types; a field with the wrong type is skipped here."""
    for name, model in _stem_models(models, stems, "physics"):
        shown = f"config/{name}"
        valid: dict[str, Any] = {}
        for f in FIELDS:
            value = model.get(f.name)
            if not _num(value) or (f.kind == "int" and not isinstance(value, int)):
                continue
            line = model.key_lines.get(f.name, model.line)
            if not f.lo <= value <= f.hi:
                errors.add(shown, line, f.name, _range_text(f), value)
            elif f.kind == "fixed" and not float(value * 256).is_integer():
                lo, hi = nearest_fixed(value)
                errors.add_text(shown, line, f.name, _range_text(f), f"{value} (the nearest representable values are {lo} and {hi})")
            else:
                valid[f.name] = value
        # a jump field or a required speed that failed its own check stops the jump test: the numbers would be meaningless
        needed = ("walking_speed", "terminal_fall_velocity")
        jump_fields = ("gravity", "initial_jump_velocity", "release_gravity_multiplier")
        if any(k not in valid for k in needed) or any(k in model and k not in valid for k in jump_fields):
            continue
        given = valid
        params = PhysicsParams.from_values(given)
        height = simulate_jump(params).apex / 256
        if not FULL_JUMP_MIN_PX <= height <= FULL_JUMP_MAX_PX:
            resolved = resolve_physics(given)
            line = model.key_lines.get("initial_jump_velocity", model.key_lines.get("gravity", model.line))
            errors.add_text(shown, line, "initial_jump_velocity",
                            f"a Full_Jump height from {FULL_JUMP_MIN_PX} to {FULL_JUMP_MAX_PX} pixels from gravity and initial_jump_velocity",
                            f"{_px(height)} pixels (gravity {resolved['gravity']}, initial_jump_velocity {resolved['initial_jump_velocity']})")
        _check_hoppers(models, stems, shown, given, errors)


def _check_hoppers(models: dict[str, LDict], stems: dict[str, str], physics_file: str, physics: dict[str, Any], errors: ErrorList) -> None:
    for name, rec in hopper_records(models, stems):
        gravity = rec["gravity"] if _num(rec.get("gravity")) else physics.get("gravity", 0.25)
        try:
            g_raw = to_fixed(gravity)
        except ValueError:
            continue                                   # an invalid Enemy gravity is reported by the Schema
        height = rec["params"].get("jump_height")
        if not isinstance(height, int):
            continue
        velocity, apex = hopper_velocity(height, g_raw)
        line = rec["params"].key_lines.get("jump_height", rec.line)
        label = rec.get("name")
        if velocity > HOPPER_MAX_VELOCITY:
            errors.add_text(f"config/{name}", line, f"enemies[{label}].params.jump_height",
                            f"a jump height that needs an initial velocity of at most 16.0 pixels per frame at gravity {gravity}",
                            f"{height} (the simulated apex of the largest velocity is {_px(apex / 256)} pixels)")
        elif apex - height * 256 > 256:
            errors.add_text(f"config/{name}", line, f"enemies[{label}].params.jump_height",
                            f"a jump height that gravity {gravity} can reach within 1 pixel",
                            f"{height} (the simulated apex is {_px(apex / 256)} pixels)")


def hopper_records(models: dict[str, LDict], stems: dict[str, str]):
    """Yield (file name, record) of every Hopper Enemy."""
    for name, model in _stem_models(models, stems, "enemies"):
        for rec in model.get("enemies", ()):
            if rec.get("archetype") == "Hopper" and isinstance(rec.get("params"), LDict):
                yield name, rec


def hopper_velocities(models: dict[str, LDict], stems: dict[str, str], physics_gravity: float = 0.25) -> dict[str, int]:
    """The raw initial jump velocity of each Hopper Enemy by name, for the later pipeline stage (R25.36)."""
    result: dict[str, int] = {}
    for _name, rec in hopper_records(models, stems):
        gravity = rec["gravity"] if _num(rec.get("gravity")) else physics_gravity
        result[rec["name"]] = hopper_velocity(rec["params"]["jump_height"], to_fixed(gravity))[0]
    return result


def report_from_models(models: dict[str, LDict], stems: dict[str, str]) -> PhysicsReport | None:
    """The Physics_Report of a valid project, or None when there is no physics file."""
    found = _stem_models(models, stems, "physics")
    if not found:
        return None
    values = {f.name: found[0][1].get(f.name) for f in FIELDS if found[0][1].get(f.name) is not None}
    extras = []
    for _name, model in _stem_models(models, stems, "abilities"):
        for ability in model.get("abilities", ()):
            if ability.get("effect") == "extra_jump":
                extras.append((ability["name"], (ability.get("params") or {}).get("jump_velocity")))
    report = physics_report(values, extras)
    from .rooms import player_hitbox
    from .slide import report_lines
    report.slide = report_lines(models, player_hitbox(models, stems))
    from .levitate import report_lines as levitate_report_lines
    report.levitate = levitate_report_lines(models)
    from .drift import report_lines as drift_report_lines
    report.drift = drift_report_lines(models)
    return report
