"""`enemy_table` (task 10.2 part A; R24.2 to R24.6, R24.21, R26.1, R26.2; design 5.6 and 5.17).
Format: u8 row count N, then N rows of 24 bytes, in sorted Enemy name order (the Enemy definition index). 16-bit values are little endian.
Only the combat build packs this table (`SpriteBuild.combat_tables`); the other ROMs are unchanged. No Config_Errors here (tasks 16.3 and 17.2).
Row layout (byte offsets):
    0 Health, 1 contact damage, 2-3 speed (8.8: the YAML speed in 1/16 px/frame times 16),
    4 hitbox width, 5 hitbox height, 6 s8 hitbox x offset, 7 s8 hitbox y offset (the Sprite_Definition hitbox, facing right; the engine mirrors it for left, R3.15),
    8-9 gravity (8.8; the physics file value when the Enemy sets none; 0 for a flying Enemy), 10-11 terminal fall velocity (8.8; same rule),
    12 Movement_Class (0 grounded, 1 flying), 13 Solid_Collision_Flag, 14 Armor_Level, 15 Invulnerable_Flag,
    16 Hit_Reaction (0 none, 1 knockback, 2 stun, 3 both),
    17 Knockback frames (ceil(distance * 16 / speed); 0 when the reaction has no Knockback or the distance is 0; at most 255),
    18-19 Knockback speed per frame (8.8), 20 stun frames (0 when the reaction has no stun),
    21 deflect sound index (position in the `sounds` list of audio.yaml, 0xFF none),
    22 dying frames (the total duration of the sprite's `death` Animation, 16 if it has none; at most 255),
    23 Archetype index (0 = the test Archetype NONE, then the built-in Archetypes in Schema table order, so ARCH_<NAME> + 1)."""
from __future__ import annotations
import math
import struct
from dataclasses import dataclass
from typing import Any, Mapping
from .diagnostics import ErrorList
from .physics import resolve_physics
from .schema import load_schemas
from .sprites import _by_name, _files, _s8, _signed, read_sprite_defs
NONE = 0xFF
ROW = 24
MOVEMENT = {"grounded": 0, "flying": 1}
REACTION = {"none": 0, "knockback": 1, "stun": 2, "both": 3}
DEFAULT_DYING_FRAMES = 16
MAX_FRAMES = 255
def _fixed(value: float) -> int:
    return round(value * 256)
def knockback_frames(distance: int, speed_16ths: int) -> int:
    """ceil(distance / speed) with the distance in pixels and the speed in 1/16 px/frame, clamped to one byte."""
    return min(MAX_FRAMES, -(-distance * 16 // speed_16ths))
def archetype_slots() -> list[str | None]:
    """The built-in Archetype ids in order, None for a reserved id (a removed Archetype keeps its place, feature-removals.md decision 20)."""
    info = load_schemas().schemas["enemies"].builtins["enemy_archetype"]
    live, reserved = iter(info["names"]), info["reserved"]
    out: list[str | None] = []
    while True:
        if len(out) in reserved:
            out.append(None)
            continue
        n = next(live, None)
        if n is None:
            return out
        out.append(n)
def reserved_archetypes() -> dict[int, str]:
    return dict(load_schemas().schemas["enemies"].builtins["enemy_archetype"]["reserved"])
def enemy_names(models: Mapping[str, Any]) -> list[str]:
    return sorted(_by_name(models, "enemies", "enemies"))
def emit_enemy_table(models: Mapping[str, Any]) -> bytes:
    physics = resolve_physics(dict(models.get("physics.yaml") or {}))
    archetypes = load_schemas().table("enemy_archetypes", "enemies")
    arch_index = {n: i + 1 for i, n in enumerate(archetype_slots()) if n}
    sprites = {d.name: d for d in read_sprite_defs(models)}
    sounds = [s["name"] for _f, data in _files(models, "audio") for s in data.get("sounds", ())]
    enemies = _by_name(models, "enemies", "enemies")
    rows = []
    for name in sorted(enemies):
        e = enemies[name]
        arch = archetypes[e["archetype"]]
        movement = e.get("movement_class", arch["movement"]["default"])
        flying = movement == "flying"
        reaction = e.get("hit_reaction", arch.get("hit_reaction_default", "knockback"))
        box = sprites[e["sprite"]].hitbox
        death = next((a for a in sprites[e["sprite"]].animations if a.name == "death"), None)
        dying = min(MAX_FRAMES, sum(d for _f, d in death.steps)) if death else DEFAULT_DYING_FRAMES
        distance, kspeed = e.get("knockback_distance", 8), e.get("knockback_speed", 32)
        gravity = 0 if flying else _fixed(e.get("gravity", physics["gravity"]))
        terminal = 0 if flying else _fixed(e.get("terminal_fall_velocity", physics["terminal_fall_velocity"]))
        row = bytearray([e["health"], e["contact_damage"]])
        row += _fixed_bytes(e.get("speed", 16) * 16)
        row += bytes([box.width, box.height, _s8(box.offset_x), _s8(box.offset_y)])
        row += _fixed_bytes(gravity) + _fixed_bytes(terminal)
        row += bytes([MOVEMENT[movement], int(e.get("solid_collision", not flying)), e.get("armor", 0), int(e.get("invulnerable", False) or e["archetype"] in ("Fireball", "Platform")), REACTION[reaction],
                      knockback_frames(distance, kspeed) if reaction in ("knockback", "both") and distance else 0])
        row += _fixed_bytes(kspeed * 16)
        row += bytes([e.get("stun_frames", 30) if reaction in ("stun", "both") else 0,
                      sounds.index(e["deflect_sound"]) if e.get("deflect_sound") in sounds else NONE, dying, arch_index[e["archetype"]]])
        assert len(row) == ROW
        rows.append(bytes(row))
    return bytes([len(rows)]) + b"".join(rows)
def emit_enemy_sprite_table(models: Mapping[str, Any], sprite_index: Mapping[str, int]) -> bytes:
    """`enemy_sprite_table` (task 13.3 part F1, the arena ROM only): one byte an Enemy, in the order of `enemy_table`: the index of its Sprite_Definition in `sprite_table`. The OAM builder
    draws an Enemy from it (the `enemy_table` row holds the hitbox, not the Sprite index). No count byte: the table is read with the Enemy definition index."""
    enemies = _by_name(models, "enemies", "enemies")
    return bytes(sprite_index[enemies[name]["sprite"]] for name in sorted(enemies))
DEFAULT_SPAWN_GRACE = 25    # R29.1: the physics.yaml default of Spawn_Grace, in frames
def emit_enemy_grace_table(models: Mapping[str, Any]) -> bytes:
    """`enemy_grace_table` (task 10.8a item 15; R29.1, R29.3, R29.32): one byte an Enemy definition, in the order of `enemy_table`: the Spawn_Grace in frames, the Enemy's own `spawn_grace`
    or else the `spawn_grace` of physics.yaml (default 25). The range 0 to 255 is checked by the Schema (a Config_Error naming the file, the field and the range)."""
    default = (models.get("physics.yaml") or {}).get("spawn_grace", DEFAULT_SPAWN_GRACE)
    enemies = _by_name(models, "enemies", "enemies")
    return bytes(int(enemies[n].get("spawn_grace", default)) for n in sorted(enemies))
def _fixed_bytes(v: int) -> bytes:
    return bytes([v & 0xFF, v >> 8])
@dataclass(frozen=True)
class DecodedEnemy:
    health: int
    contact_damage: int
    speed: int                  # 8.8
    hitbox_width: int
    hitbox_height: int
    hitbox_x: int
    hitbox_y: int
    gravity: int                # 8.8
    terminal_fall_velocity: int # 8.8
    movement_class: int
    solid_collision: int
    armor: int
    invulnerable: int
    hit_reaction: int
    knockback_frames: int
    knockback_speed: int        # 8.8
    stun_frames: int
    deflect_sound: int
    dying_frames: int
    archetype: int
def decode_enemy_table(blob: bytes) -> list[DecodedEnemy]:
    if len(blob) != 1 + blob[0] * ROW:
        raise ValueError(f"an enemy table of {blob[0]} rows of {ROW} bytes is {1 + blob[0] * ROW} bytes long, not {len(blob)}")
    out = []
    for i in range(blob[0]):
        r = blob[1 + i * ROW: 1 + (i + 1) * ROW]
        w = lambda at: r[at] | r[at + 1] << 8      # noqa: E731
        out.append(DecodedEnemy(r[0], r[1], w(2), r[4], r[5], _signed(r[6]), _signed(r[7]), w(8), w(10), *r[12:17], r[17], w(18), *r[20:24]))
    return out

# Task 10.3 part A: Archetype parameters (R25.1, R25.5, R25.10; design 5.16; plan docs/maintainer-notes/task-10/10.3-plan.md Q5, Q6).
PARAM_ROW = 8
SINE_LEN = 64
SINE_TOLERANCE = 1.0
FLAG_PATROL = 1
ARCH_FIREBALL = 9        # the Archetype index byte of the Fireball (the slot after the 8 of the removed and the earlier ones, plus 1)
ARCH_PLATFORM = 10       # R65: the moving platform, the slot after the Fireball
PARAM_SPRITES = 7        # byte offset of the Sprite count in a parameter row
"""`enemy_param_table`: u8 count N, then N rows of 8 bytes in the order of `enemy_table` (the same Enemy index). The row is a union by Archetype:
    0 Shooter range in Tiles | Sine_Flyer amplitude in pixels, 1 Shooter fire interval in frames | Sine_Flyer period in frames,
    2 flags (bit 0 Shooter patrol), 3 Enemy_Weapon projectile index (position in `projectile_table`, 0xFF none), 4 Enemy_Weapon damage (0 none),
    5-6 Sine_Flyer phase step (u16 little endian, round(65536 / period)), 7 Sprite count of the Enemy's Sprite_Definition (frame width x frame height, task 10.4: the
spawn deferral of R29.18). Every other byte not used by the Enemy's Archetype is 0.
`sine_table`: SINE_LEN bytes, the first quarter wave sampled at the middle of 256 phase steps: entry i = round(255 * sin((i + 0.5) * 2 pi / 256)).
Sine_Flyer vertical offset at frame t (0 <= t < period; the frame count wraps at the period): phase = (t * phase_step) & 0xFFFF, index = phase >> 8
(0 to 255), quadrant = index >> 6, i = index & 63, entry = table[i] for quadrants 0 and 2 and table[63 - i] for 1 and 3, offset = (amplitude * entry + 127) // 255,
negative in quadrants 2 and 3 (`sine_offset`)."""
def sine_table() -> bytes:
    return bytes(round(255 * math.sin((i + 0.5) * 2 * math.pi / 256)) for i in range(SINE_LEN))
def sine_offset(amplitude: int, phase_step: int, t: int, table: bytes | None = None) -> int:
    """The Engine's integer model of the vertical offset of a Sine_Flyer `t` frames after spawn (t reduced to the period by the caller)."""
    table = table or sine_table()
    index = ((t * phase_step) & 0xFFFF) >> 8
    quadrant, i = index >> 6, index & 63
    mag = (amplitude * table[i if quadrant in (0, 2) else 63 - i] + 127) // 255
    return -mag if quadrant >= 2 else mag
def phase_step(period: int) -> int:
    return round(65536 / period) & 0xFFFF
def sine_error(amplitude: int, period: int) -> float:
    """The largest distance in pixels between `sine_offset` and A sin(2 pi t / T) over one period."""
    table, step = sine_table(), phase_step(period)
    return max(abs(sine_offset(amplitude, step, t, table) - amplitude * math.sin(2 * math.pi * t / period)) for t in range(period))
def _param(e: Mapping[str, Any], arch: dict, name: str):
    return (e.get("params") or {}).get(name, arch["fields"][name]["default"])
def _projectile_index(models: Mapping[str, Any]) -> dict[str, int]:
    return {n: i for i, n in enumerate(sorted(_by_name(models, "projectiles", "projectiles")))}
def emit_enemy_param_table(models: Mapping[str, Any]) -> bytes:
    archetypes = load_schemas().table("enemy_archetypes", "enemies")
    projectiles = _projectile_index(models)
    enemies = _by_name(models, "enemies", "enemies")
    sprites = {d.name: d for d in read_sprite_defs(models)}
    rows = []
    for name in sorted(enemies):
        e = enemies[name]
        row = bytearray(PARAM_ROW)
        row[PARAM_SPRITES] = sprites[e["sprite"]].sprite_count
        arch = archetypes[e["archetype"]]
        if e["archetype"] == "Shooter":
            row[0], row[1] = _param(e, arch, "range"), _param(e, arch, "fire_interval")
            row[2] = FLAG_PATROL if _param(e, arch, "patrol") else 0
        elif e["archetype"] == "Sine_Flyer":
            period = _param(e, arch, "period")
            row[0], row[1] = _param(e, arch, "amplitude"), period
            row[5], row[6] = phase_step(period) & 0xFF, phase_step(period) >> 8
        elif e["archetype"] == "Fireball":
            velocity = fireball_velocity(e, arch)[0]
            row[0], row[1], row[2] = velocity & 0xFF, velocity >> 8, _param(e, arch, "gravity")
            row[5], row[6] = (_param(e, arch, "wait") * FRAMES_PER_SECOND) & 0xFF, (_param(e, arch, "wait") * FRAMES_PER_SECOND) >> 8
        elif e["archetype"] == "Platform":
            flags, distance = platform_flags(e, arch), _param(e, arch, "distance") * 256
            row[0], row[1], row[2], row[5] = flags, distance & 0xFF, distance >> 8, _param(e, arch, "pause")
        weapon = e.get("weapon")
        row[3] = NONE
        if weapon and weapon.get("kind") == "ranged":
            row[3], row[4] = projectiles[weapon["projectile"]], weapon["damage"]
        rows.append(bytes(row))
    return bytes([len(rows)]) + b"".join(rows)
# ------------------------------------------------------------------------------------------------ Fireball (task 29.2; R61; design 5.26)
FRAMES_PER_SECOND = 60
FIREBALL_GRAVITY_UNIT = 16      # the gravity parameter is in 1/16 px/frame squared: 16 raw Fixed_Point_8_8 units
"""Fireball row of `enemy_param_table`: 0-1 the initial upward velocity (u16 little endian, Fixed_Point_8_8, positive = up), 2 the gravity (1 to 16, 1/16 px/frame squared), 5-6 the wait in frames (u16 little
endian, seconds * 60); bytes 3, 4 are the Enemy_Weapon bytes (none) and 7 the Sprite count as for every Archetype. The step per frame (enemy_a.s `fireball_update`): v += gravity, y += v, from v = -velocity."""
def fireball_in_use(models: Mapping[str, Any]) -> bool:
    return any(e.get("archetype") == "Fireball" for _f, data in _files(models, "enemies") for e in data.get("enemies", ()))
def fireball_velocity(e: Mapping[str, Any], arch: dict) -> tuple[int, int]:
    """(the smallest raw velocity whose simulated apex is at least the rise height, that apex in 1/256 pixel) of a Fireball Enemy (R61.2), as the Hopper (R25.36)."""
    from .physics import hopper_velocity
    return hopper_velocity(_param(e, arch, "rise_height"), _param(e, arch, "gravity") * FIREBALL_GRAVITY_UNIT)
def check_enemy_archetypes(models: Mapping[str, Any], errors: ErrorList) -> None:
    """Config_Error for a Sine_Flyer whose precomputed sine table would be more than 1 pixel from the ideal sine (Q6), and for a Fireball whose gravity cannot reach its rise height within 1 pixel
    (R61.2), naming the Enemy and the field."""
    archetypes = load_schemas().table("enemy_archetypes", "enemies")
    for file, data in _files(models, "enemies"):
        for e in data.get("enemies", ()):
            if e.get("archetype") == "Fireball":
                arch = archetypes["Fireball"]
                height = _param(e, arch, "rise_height")
                velocity, apex = fireball_velocity(e, arch)
                if apex - height * 256 > 256 or velocity > 0x7FFF or apex < height * 256:
                    line = getattr(e, "key_lines", {}).get("params", getattr(e, "line", 1))
                    errors.add_text(f"config/{file}", line, f"enemies[{e['name']}].params.rise_height",
                                    f"a rise height that gravity {_param(e, arch, 'gravity')} can reach within 1 pixel (R61.2)",
                                    f"{height} (the simulated apex is {apex / 256:.2f} pixels)")
                continue
            if e.get("archetype") != "Sine_Flyer":
                continue
            arch = archetypes["Sine_Flyer"]
            amplitude, period = _param(e, arch, "amplitude"), _param(e, arch, "period")
            err = sine_error(amplitude, period)
            if err > SINE_TOLERANCE:
                line = getattr(e, "key_lines", {}).get("params", getattr(e, "line", 1))
                errors.add_text(f"config/{file}", line, f"enemies[{e['name']}].params.amplitude",
                                f"an amplitude and period whose sine table is within {SINE_TOLERANCE:g} pixel of the ideal sine (R25.11)",
                                f"amplitude {amplitude} with period {period} is {err:.2f} pixels off")
# ------------------------------------------------------------------------------------------------ Moving platforms (R65; design 5.28)
"""Platform row of `enemy_param_table`: 0 flags (bit 0 the axis: 1 vertical; bit 1 the first move is toward smaller x or y: left or up), 1-2 the distance in 1/256 pixel (u16 little endian,
distance * 256), 5 the pause in frames; bytes 3, 4 are the Enemy_Weapon bytes (none) and 7 the Sprite count as for every Archetype. The speed is the `speed` of the Enemy (enemy_table bytes 2-3, 8.8).
The step per frame (platform_a.s `platform_update`): the Platform moves by the speed until the distance is reached exactly (the last step is cut short), stops for the pause, moves back by the same
distance and stops again; a pause of 0 skips the stop."""
PLATFORM_VERTICAL, PLATFORM_BACK = 1, 2
def platform_flags(e: Mapping[str, Any], arch: dict) -> int:
    d = _param(e, arch, "direction")
    return (PLATFORM_VERTICAL if d in ("up", "down") else 0) | (PLATFORM_BACK if d in ("left", "up") else 0)
def platform_in_use(models: Mapping[str, Any]) -> bool:
    return any(e.get("archetype") == "Platform" for _f, data in _files(models, "enemies") for e in data.get("enemies", ()))
def check_platforms(models: Mapping[str, Any], errors: ErrorList) -> None:
    """R65.6: a Platform deals no contact damage and moves (speed 1 to 64)."""
    for file, data in _files(models, "enemies"):
        for e in data.get("enemies", ()):
            if e.get("archetype") != "Platform":
                continue
            lines = getattr(e, "key_lines", {})
            if e.get("contact_damage", 0):
                errors.add_text(f"config/{file}", lines.get("contact_damage", getattr(e, "line", 1)), f"enemies[{e['name']}].contact_damage", "0 for a Platform (R65.6: a moving platform deals no contact damage)", str(e["contact_damage"]))
            if e.get("speed", 16) == 0:
                errors.add_text(f"config/{file}", lines.get("speed", getattr(e, "line", 1)), f"enemies[{e['name']}].speed", "1 to 64 for a Platform (R65.6: a moving platform moves)", "0")
def platform_path(e: Mapping[str, Any], box: Any, x: int, y: int) -> tuple[int, int, int, int]:
    """The rectangle (x0, y0, x1, y1, last pixels included) that the hitbox of a Platform placed at (x, y) sweeps over its whole path."""
    arch = load_schemas().table("enemy_archetypes", "enemies")["Platform"]
    d, dist = _param(e, arch, "direction"), _param(e, arch, "distance")
    x0, y0 = x + box.offset_x, y + box.offset_y
    x1, y1 = x0 + box.width - 1, y0 + box.height - 1
    dx = {"right": dist, "left": -dist}.get(d, 0)
    dy = {"down": dist, "up": -dist}.get(d, 0)
    return min(x0, x0 + dx), min(y0, y0 + dy), max(x1, x1 + dx), max(y1, y1 + dy)
def check_platform_paths(models: Mapping[str, Any], rooms: Mapping[str, Any], errors: ErrorList) -> None:
    """R65.7: the path of every Platform placement stays inside its Room and crosses no solid Metatile (a moving platform passes over the map, so a solid cell on the path would carry a rider
    into a wall); a Config_Error names the Tiled_Map file, the placement and the first solid cell."""
    enemies = _by_name(models, "enemies", "enemies")
    plats = {n for n, e in enemies.items() if e.get("archetype") == "Platform"}
    if not plats:
        return
    sprites = {d.name: d for d in read_sprite_defs(models)}
    table = (models.get("metatiles.yaml") or {}).get("metatiles") or []
    solid = {i for i, m in enumerate(table) if isinstance(m, Mapping) and m.get("collision") == "solid"}
    for room in rooms.values():
        for p in room.placements:
            if p.kind != "Enemy" or p.name not in plats:
                continue
            e = enemies[p.name]
            x0, y0, x1, y1 = platform_path(e, sprites[e["sprite"]].hitbox, p.x, p.y)
            if x0 < 0 or y0 < 0 or x1 >= room.width * 16 or y1 >= room.height * 16:
                errors.add_text(room.file, p.line, f"placements[{p.name}]", "a Platform path inside the Room (R65.7)", f"the path x {x0} to {x1}, y {y0} to {y1}")
                continue
            hit = next(((c, r) for r in range(y0 // 16, y1 // 16 + 1) for c in range(x0 // 16, x1 // 16 + 1) if room.metatiles[r * room.width + c] in solid), None)
            if hit:
                errors.add_text(room.file, p.line, f"placements[{p.name}]", "a Platform path that crosses no solid Metatile (R65.7)", f"the solid Metatile at column {hit[0]}, row {hit[1]}")
@dataclass(frozen=True)
class DecodedParams:
    range_tiles: int = 0
    fire_interval: int = 0
    patrol: int = 0
    weapon: int = NONE
    weapon_damage: int = 0
    amplitude: int = 0
    period: int = 0
    phase_step: int = 0
    sprites: int = 0
    velocity: int = 0           # Fireball: the raw upward velocity
    gravity: int = 0            # Fireball: 1/16 px/frame squared
    wait: int = 0               # Fireball: frames
    platform_flags: int = 0     # Platform: bit 0 vertical, bit 1 first move left or up
    distance: int = 0           # Platform: 1/256 pixel
    pause: int = 0              # Platform: frames
def decode_enemy_param_table(blob: bytes, archetypes: list[int]) -> list[DecodedParams]:
    """`archetypes` are the Archetype index bytes of the enemy_table rows (row byte 23): 2 Shooter and 3 Sine_Flyer, the Schema table order plus 1."""
    if len(blob) != 1 + blob[0] * PARAM_ROW or blob[0] != len(archetypes):
        raise ValueError(f"an enemy parameter table of {blob[0]} rows of {PARAM_ROW} bytes for {len(archetypes)} Enemies is not {len(blob)} bytes long")
    out = []
    for i, arch in enumerate(archetypes):
        r = blob[1 + i * PARAM_ROW: 1 + (i + 1) * PARAM_ROW]
        if arch == ARCH_FIREBALL:
            out.append(DecodedParams(velocity=r[0] | r[1] << 8, gravity=r[2], wait=r[5] | r[6] << 8, weapon=r[3], weapon_damage=r[4], sprites=r[PARAM_SPRITES]))
            continue
        if arch == ARCH_PLATFORM:
            out.append(DecodedParams(platform_flags=r[0], distance=r[1] | r[2] << 8, pause=r[5], weapon=r[3], weapon_damage=r[4], sprites=r[PARAM_SPRITES]))
            continue
        common = dict(patrol=r[2] & FLAG_PATROL, weapon=r[3], weapon_damage=r[4], sprites=r[PARAM_SPRITES])
        if arch == 2:
            out.append(DecodedParams(range_tiles=r[0], fire_interval=r[1], **common))
        elif arch == 3:
            out.append(DecodedParams(amplitude=r[0], period=r[1], phase_step=r[5] | r[6] << 8, **common))
        else:
            out.append(DecodedParams(**common))
    return out

# ------------------------------------------------------------------------------------------------ Enemy placements (task 10.4 part A)
PLACEMENT_SIZE = 5          # def u8 (index in `enemy_table`), x u16, y u16 (pixels, little endian)
MAX_PLACEMENTS_PER_ROOM = 255   # index 0xFF is reserved for Summoner Minions (design 5.6; R29.27 as changed in 10.4)
def check_enemy_placements(models: Mapping[str, Any], rooms: Mapping[str, Any], errors: ErrorList) -> None:
    """Config_Error for an Enemy placement that names no Enemy definition or lies outside 0 to 65535, and for a Room with more than 255 of them (R29.27)."""
    names = set(enemy_names(models))
    for room in rooms.values():
        enemy = [p for p in room.placements if p.kind == "Enemy"]
        for p in enemy:
            if p.name not in names:
                errors.add_text(room.file, p.line, f"placements[{p.name}]", "the name of an Enemy defined in config/enemies.yaml", f'"{p.name}"')
            elif not (0 <= p.x <= 0xFFFF and 0 <= p.y <= 0xFFFF):
                errors.add_text(room.file, p.line, f"placements[{p.name}]", "x and y from 0 to 65535 pixels", f"x {p.x}, y {p.y}")
        if len(enemy) > MAX_PLACEMENTS_PER_ROOM:
            errors.add_text(room.file, enemy[MAX_PLACEMENTS_PER_ROOM].line, f"room {room.name} placements",
                            f"at most {MAX_PLACEMENTS_PER_ROOM} Enemy placements in a Room (R29.27)", f"{len(enemy)} Enemy placements")
    check_platform_paths(models, rooms, errors)
def sorted_enemy_placements(room: Any) -> list[Any]:
    """The Enemy placements of a TiledRoom in blob order: by x in a Horizontal_Scrolling Room, by y in a Vertical_Scrolling Room, else Tiled order; ties keep Tiled order (R29.21)."""
    enemy = [p for p in room.placements if p.kind == "Enemy"]
    key = {"Horizontal_Scrolling": lambda p: p.x, "Vertical_Scrolling": lambda p: p.y}.get(room.room_type)
    return sorted(enemy, key=key) if key else enemy
def emit_enemy_placements(room: Any, index: Mapping[str, int]) -> bytes:
    return b"".join(struct.pack("<BHH", index[p.name], p.x, p.y) for p in sorted_enemy_placements(room))
def decode_enemy_placements(blob: bytes) -> list[tuple[int, int, int]]:
    if len(blob) % PLACEMENT_SIZE:
        raise ValueError(f"an Enemy placement section of {len(blob)} bytes is not a multiple of {PLACEMENT_SIZE}")
    return [struct.unpack_from("<BHH", blob, at) for at in range(0, len(blob), PLACEMENT_SIZE)]
# ------------------------------------------------------------------------------------------------ Freezing (task 29.2 part B; R60; design 5.26)
FREEZE_DEFAULT_SECONDS = 10
def freeze_in_use(models: Mapping[str, Any]) -> bool:
    """R60.8: -D FREEZE only when some Weapon has `freezes: true` or some Enemy has a `freeze` entry."""
    from .weapons import _sections
    mains, specials, temps = _sections(models)
    weapons = [w for _f, w in mains + temps] + [s.get("weapon") or {} for _f, s in specials]
    return any(w.get("freezes") is True for w in weapons) or any("freeze" in e for _f, data in _files(models, "enemies") for e in data.get("enemies", ()))
def emit_enemy_freeze_table(models: Mapping[str, Any]) -> bytes:
    """`enemy_freeze_table` (R60.1, R60.3; the --game ROM with -D FREEZE only): 2 bytes an Enemy definition, in the order of `enemy_table`. Byte 0 is the low byte and byte 1 the high byte of the frozen
    time in frames (seconds x 60, at most 3600 = $0E10, so the high byte uses bits 0 to 3). Byte 1 bit 7 = the Enemy is freezable (it has a `freeze` entry; the time is then at least 60 frames),
    bit 6 = the `frozen_palette` replaces the Sprite's palette, bits 5 and 4 = that palette (0 to 3). An Enemy without a `freeze` entry has 0, 0."""
    enemies = _by_name(models, "enemies", "enemies")
    out = bytearray()
    for name in sorted(enemies):
        f = enemies[name].get("freeze")
        if f is None:
            out += b"\0\0"
            continue
        frames = f.get("seconds", FREEZE_DEFAULT_SECONDS) * FRAMES_PER_SECOND
        hi = 0x80 | (frames >> 8)
        if f.get("frozen_palette") is not None:
            hi |= 0x40 | (f["frozen_palette"] << 4)
        out += bytes([frames & 0xFF, hi])
    return bytes(out)
