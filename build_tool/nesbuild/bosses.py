"""`boss_table` and the Boss section of the Room blob (task 11.1 part A; R32.1, R32.9, R6.17; design 5.7 and 6.2).
`boss_table`: u8 row count N, then N rows of 16 bytes, in sorted Boss name order (the Boss definition index; at most 16 Bosses, MAX_BOSS_DEFS). Empty (no bytes) when the project has no Boss.
Only the combat build packs this table, and only when there is a Boss; the other ROMs stay byte-identical. Row layout (task 11.2 part A grew it from 7 to 16 bytes):
    0 Health, 1 contact damage, 2 title card text index (position of the `title_card` key in the `strings` map of text.yaml, 0xFF if the key is not there),
    3 title card frames (default 120), 4 music (position in the `tracks` list of audio.yaml, 0xFF none), 5 deflect sound (position in the `sounds` list, 0xFF none),
    6 Armor_Level (0 to 3, default 0), 7 Boss_Archetype id (position in the `boss_archetypes` table, 0xFF if the record names none), 8 phase count (0 for an Archetype with no phase list),
    9 hitbox width, 10 hitbox height (the sprite's hitbox size in pixels, 16 x 16 when the sprite is not found; Q1), 11 Hit_Reaction (0 none, 1 knockback, 2 stun, 3 both; default none),
    12 Hit_Reaction frames (knockback frames for knockback, stun frames for stun, their sum up to 255 for both, 0 for none), 13 gravity (1/256 px per frame squared, at most 255; the physics.yaml value),
    14 terminal fall velocity (1/16 px per frame, at most 255; the physics.yaml value), 15 index of the Boss's first entry in `boss_phase_table`.
`boss_phase_table`: 4 bytes an entry, the phases of each Boss one after the other in the order of the rows: threshold u8 (Health at or below which the phase starts), building-block Enemy_Archetype id u8
(the `enemy_table` Archetype index, ARCH_<NAME> + 1; 0 when the phase has no attack), speed u8 (1/16 px per frame, 0 to 64), offset u8 of the phase's block parameters in `boss_param_pool`.
`boss_param_pool`: per phase with an attack, the block's parameters in the order of the Schema table (a bool is 0 or 1, a choice its position in `choices`, an int its value), then the Enemy_Weapon
projectile index (0xFF when the block has no ranged weapon) and its damage. Both tables are empty without a Phase_Runner Boss. Phase_Runner checks (R33.6, R33.9, R33.16: the Schema; R34.2: `check_boss_phases`).
Boss section of the Room blob: nothing for a Room without a Boss placement, else 6 bytes: Boss definition index u8, x u16, y u16 (pixels, little endian),
Defeated_Flag index u8 (`flags.assign_flags`: the position of the Room among the Rooms that hold a Boss, in Room index order). The length of the section is
the difference of the `boss` and `map` offsets (the header has no count for it). Task 11.3 part A: a project with `items.yaml` and a Boss `reward` grows the section to 12 bytes (SECTION_SIZE_REWARD):
reward Item id u8, reward Collected_Flag u8, Reward_Position x u16, y u16 (0xFFFF: none, the defeat position); see `items.py`. The first 6 bytes are unchanged, so `boss_room_load` reads both."""
from __future__ import annotations
import struct
from collections import defaultdict
from typing import Any, Mapping
from .diagnostics import ErrorList
from .enemies import REACTION, archetype_slots, knockback_frames, _param, _projectile_index
from .physics import resolve_physics
from .schema import load_schemas
from .sprites import _by_name, _files, read_sprite_defs
NONE = 0xFF
ROW = 16
PHASE_ROW = 4
MAX_POOL = 256
DEFAULT_BOX = 16
DEFAULT_STUN_FRAMES = 30
SECTION_SIZE = 6
SECTION_SIZE_REWARD = 12
MAX_BOSSES = 16
DEFAULT_TITLE_CARD_FRAMES = 120
EXCLUDED_WITH_BOSS = ("Enemy", "Item", "Checkpoint")      # R32.9: Hazard_Markers and the Reward_Marker are allowed


def boss_names(models: Mapping[str, Any]) -> list[str]:
    return sorted(_by_name(models, "bosses", "bosses"))


def _archetype_ids() -> dict[str, int]:
    return {n: i for i, n in enumerate(load_schemas().table("boss_archetypes", "bosses"))}


def _hit_reaction(b: Mapping[str, Any]) -> tuple[int, int]:
    mode = b.get("hit_reaction", "none")
    knock = knockback_frames(b.get("knockback_distance", 8), b.get("knockback_speed", 32)) if mode in ("knockback", "both") and b.get("knockback_distance", 8) else 0
    stun = b.get("stun_frames", DEFAULT_STUN_FRAMES) if mode in ("stun", "both") else 0
    return REACTION[mode], min(255, knock + stun)


def _block_params(models: Mapping[str, Any], attack: Mapping[str, Any], projectiles: Mapping[str, int]) -> bytes:
    arch = load_schemas().table("enemy_archetypes", "enemies").get(attack["archetype"])
    if arch is None:        # a Custom_Enemy_Archetype: the hooks stage (task 7.6) owns it
        return b""
    out = bytearray()
    for name, field in arch["fields"].items():
        v = _param(attack, arch, name)
        out.append(field["choices"].index(v) if "choices" in field else int(v))
    weapon = attack.get("weapon")
    if weapon and weapon.get("kind") == "ranged":
        out += bytes([projectiles[weapon["projectile"]], weapon["damage"]])
    else:
        out += bytes([NONE, 0])
    return bytes(out)


def emit_boss_phases(models: Mapping[str, Any]) -> tuple[bytes, bytes]:
    """(`boss_phase_table`, `boss_param_pool`) for the Bosses of `models` in name order; both empty without a Phase_Runner phase."""
    bosses = _by_name(models, "bosses", "bosses")
    arch_index = {n: i + 1 for i, n in enumerate(archetype_slots()) if n}
    projectiles = _projectile_index(models)
    phases, pool = bytearray(), bytearray()
    for name in sorted(bosses):
        for ph in (bosses[name].get("params") or {}).get("phases", ()) if bosses[name].get("archetype") == "Phase_Runner" else ():
            attack = ph.get("attack")
            offset = len(pool)
            if attack:
                pool += _block_params(models, attack, projectiles)
            phases += bytes([ph["health_threshold"], arch_index.get(attack["archetype"], 0) if attack else 0, ph.get("speed", 16), offset & 0xFF])
    return bytes(phases), bytes(pool)


BLOCK_ARCHETYPES = ("Shooter",)     # task 11.2 part C: the building blocks with an Engine update (enemy_a.s); Hopper, Dropper and Turret have none before task 17.1, Sine_Flyer waits for its init
MAX_BLOCK_DEFS = 32                 # the row address table enemy_row_lo/hi of combat.s has 32 entries: the Enemy definitions and the block rows share it
def emit_boss_blocks(models: Mapping[str, Any]) -> tuple[bytes, bytes, bytes]:
    """Task 11.2 part C (R33.8, R33.11): the block rows of the Boss's scratch Enemy entry (engine/src/boss_a.s boss_block). The Engine runs a phase's attack by calling the Enemy Archetype
    update on pool entry ENEMY_COUNT with Enemy definition number N + k (N the Enemies of enemies.yaml, k the block in this order), so the block needs an `enemy_table` row and an
    `enemy_param_table` row right after the N rows of the Enemies. Returns (enemy rows, parameter rows, `boss_block_table`):
      enemy row (24 bytes): Health and contact damage of the Boss, speed 0, a box centered on the entry's origin (the Boss hitbox width rounded down to even, its height, x offset
        -width // 2, y offset 0: boss_a.s puts the origin at the center of the Boss's box, so the center is the Boss's on both facings), no gravity, flying, no solid collision, no
        Hit_Reaction, no deflect sound, 16 dying frames, the block's Archetype index: the Boss moves by its phase speed (boss_walk) and its own physics, never by the block's;
      parameter row (8 bytes): the phase's `boss_param_pool` bytes in the layout of `enemy_param_table` (Shooter: range, fire interval, flags bit 0 patrol, projectile, damage; 0 Sprites);
      `boss_block_table`: u8 count K, then one byte a `boss_phase_table` entry: the block's Enemy definition number N + k, or 0xFF for a phase without an attack or with a block that has
        no Engine update yet (BLOCK_ARCHETYPES). Empty without a Boss."""
    bosses = _by_name(models, "bosses", "bosses")
    if not bosses:
        return b"", b"", b""
    n = len(_by_name(models, "enemies", "enemies"))
    arch_index = {nm: i + 1 for i, nm in enumerate(archetype_slots()) if nm}
    projectiles = _projectile_index(models)
    sprites = {d.name: d for d in read_sprite_defs(models)}
    erows, prows, defs = bytearray(), bytearray(), bytearray()
    for name in sorted(bosses):
        b = bosses[name]
        sprite = sprites.get(b.get("sprite"))
        w, h = (sprite.hitbox.width, sprite.hitbox.height) if sprite else (DEFAULT_BOX, DEFAULT_BOX)
        for ph in (b.get("params") or {}).get("phases", ()) if b.get("archetype") == "Phase_Runner" else ():
            attack = ph.get("attack")
            if not attack or attack["archetype"] not in BLOCK_ARCHETYPES:
                defs.append(NONE)
                continue
            defs.append(n + len(erows) // 24)
            erows += bytes([b["health"], b["contact_damage"], 0, 0, w & ~1, h, (-(w // 2)) & 0xFF, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, NONE, 16, arch_index[attack["archetype"]]])
            prows += (_block_params(models, attack, projectiles) + bytes(8))[:8]
    return bytes(erows), bytes(prows), bytes([len(erows) // 24]) + bytes(defs)
def emit_boss_table(models: Mapping[str, Any]) -> bytes:
    bosses = _by_name(models, "bosses", "bosses")
    if not bosses:
        return b""
    strings = list((models.get("text.yaml") or {}).get("strings", {}))
    tracks = [t["name"] for _f, data in _files(models, "audio") for t in data.get("tracks", ())]
    sounds = [s["name"] for _f, data in _files(models, "audio") for s in data.get("sounds", ())]
    sprites = {d.name: d for d in read_sprite_defs(models)}
    physics = resolve_physics(dict(models.get("physics.yaml") or {}))
    arch_ids = _archetype_ids()
    rows = []
    first = 0
    for name in sorted(bosses):
        b = bosses[name]
        phase_list = (b.get("params") or {}).get("phases", ()) if b.get("archetype") == "Phase_Runner" else ()
        sprite = sprites.get(b.get("sprite"))
        w, h = (sprite.hitbox.width, sprite.hitbox.height) if sprite else (DEFAULT_BOX, DEFAULT_BOX)
        mode, frames = _hit_reaction(b)
        row = bytes([b["health"], b["contact_damage"],
                     strings.index(b["title_card"]) if b["title_card"] in strings else NONE,
                     b.get("title_card_frames", DEFAULT_TITLE_CARD_FRAMES),
                     tracks.index(b["music"]) if b.get("music") in tracks else NONE,
                     sounds.index(b["deflect_sound"]) if b.get("deflect_sound") in sounds else NONE,
                     b.get("armor", 0), arch_ids.get(b.get("archetype"), NONE), len(phase_list), w, h, mode, frames,
                     min(255, round(b.get("gravity", physics["gravity"]) * 256)), min(255, round(b.get("terminal_fall_velocity", physics["terminal_fall_velocity"]) * 16)),
                     first])
        assert len(row) == ROW
        first += len(phase_list)
        rows.append(row)
    return bytes([len(rows)]) + b"".join(rows)


def emit_boss_sprite_table(models: Mapping[str, Any], sprite_index: Mapping[str, int], game: bool = False) -> bytes:
    """`boss_sprite_table` (task 13.3 part E2, the boss sprite ROM only): one byte a Boss, in the order of `boss_table`: the index of its Sprite_Definition in `sprite_table` (the boss_table row holds the hitbox,
    not the Sprite index). The OAM builder draws a Boss and every part of a Segmented Boss from it. No count byte: the table is read with the Boss definition index."""
    bosses = _by_name(models, "bosses", "bosses")
    if game:        # the game ROM: 3 bytes a Boss, the Sprite_Definition index and the draw offset x, y (s8: minus the hitbox offset, boss_box_offsets): the Sprite origin is boss_x, boss_y plus these
        offsets = boss_box_offsets(models)
        return b"".join(bytes([sprite_index[bosses[n]["sprite"]], (-offsets[n][0]) & 0xFF, (-offsets[n][1]) & 0xFF]) for n in sorted(bosses))
    return bytes(sprite_index[bosses[name]["sprite"]] for name in sorted(bosses))


def decode_boss_table(blob: bytes) -> list[tuple[int, ...]]:
    if not blob:
        return []
    if len(blob) != 1 + blob[0] * ROW:
        raise ValueError(f"a boss table of {blob[0]} rows of {ROW} bytes is {1 + blob[0] * ROW} bytes long, not {len(blob)}")
    return [tuple(blob[1 + i * ROW: 1 + (i + 1) * ROW]) for i in range(blob[0])]


def check_boss_phases(models: Mapping[str, Any], errors: ErrorList) -> None:
    """Config_Errors for a Phase_Runner phase list (R34.2): the first threshold equals the Boss's Health and the thresholds fall strictly; and the size limits of the emitted tables
    (16 Bosses, a parameter pool of at most 256 bytes). The other Phase_Runner rules are the Schema's: 1 to 8 phases, speed 0 to 64 (R33.9), the block's parameters and weapon (R33.6, R33.9, R33.16)."""
    pool = blocks = 0
    enemies = len(_by_name(models, "enemies", "enemies"))
    for file, data in _files(models, "bosses"):
        for b in data.get("bosses", ()):
            if b.get("archetype") != "Phase_Runner":
                continue
            phases = (b.get("params") or {}).get("phases") or ()
            keys = getattr(b, "key_lines", {})
            for i, ph in enumerate(phases):
                at = f"bosses[{b['name']}].params.phases[{i}]"
                t = ph.get("health_threshold")
                line = getattr(ph, "key_lines", {}).get("health_threshold", getattr(ph, "line", 1))
                if i == 0 and t != b.get("health"):
                    errors.add_text(f"config/{file}", line, f"{at}.health_threshold", f"the Boss's health, {b.get('health')} (the first phase starts at full Health, R34.2)", str(t))
                elif i > 0 and isinstance(phases[i - 1].get("health_threshold"), int) and t >= phases[i - 1]["health_threshold"]:
                    errors.add_text(f"config/{file}", line, f"{at}.health_threshold",
                                    f"a threshold below the {phases[i - 1]['health_threshold']} of the phase before (strictly descending, R34.2)", str(t))
                if ph.get("attack"):
                    pool += len(_block_params(models, ph["attack"], defaultdict(int, _projectile_index(models))))      # only the length: a Config_Error in config/projectiles.yaml leaves the index short, and that error is the one to show (a KeyError hid it)
                    if ph["attack"].get("archetype") in BLOCK_ARCHETYPES:
                        blocks += 1
                        if enemies + blocks == MAX_BLOCK_DEFS + 1:      # task 11.2 part C: each block row takes an Enemy definition number (emit_boss_blocks)
                            errors.add_text(f"config/{file}", getattr(ph, "key_lines", {}).get("attack", getattr(ph, "line", 1)), f"{at}.attack",
                                            f"at most {MAX_BLOCK_DEFS} Enemy definitions and {', '.join(BLOCK_ARCHETYPES)} phase attacks together (the Enemy row address table)",
                                            f"{enemies} Enemies and {blocks} attacks")
            if pool > MAX_POOL:
                errors.add_text(f"config/{file}", keys.get("params", getattr(b, "line", 1)), f"bosses[{b['name']}].params.phases",
                                f"building-block parameters of at most {MAX_POOL} bytes over all Bosses", f"{pool} bytes")
    names = boss_names(models)
    if len(names) > MAX_BOSSES:
        errors.add_text("config/bosses.yaml", 1, "bosses", f"at most {MAX_BOSSES} Boss definitions (a table offset is one byte)", str(len(names)))


def check_boss_placements(models: Mapping[str, Any], rooms: Mapping[str, Any], errors: ErrorList) -> None:
    """Config_Errors for a Boss placement that names no Boss definition or lies outside 0 to 65535, and R32.9: a Room with a Boss placement and an
    Enemy, Item (Placed_Item) or Checkpoint placement. The message names the Tiled_Map file and the placement. Two Bosses in a Room are rejected by `flags.assign_flags`."""
    names = set(boss_names(models))
    for room in rooms.values():
        boss = [p for p in room.placements if p.kind == "Boss"]
        if not boss:
            continue
        for p in boss:
            if p.name not in names:
                errors.add_text(room.file, p.line, f"placements[{p.name}]", "the name of a Boss defined in config/bosses.yaml", f'"{p.name}"')
            elif not (0 <= p.x <= 0xFFFF and 0 <= p.y <= 0xFFFF):
                errors.add_text(room.file, p.line, f"placements[{p.name}]", "x and y from 0 to 65535 pixels", f"x {p.x}, y {p.y}")
        for p in room.placements:
            if p.kind in EXCLUDED_WITH_BOSS:
                errors.add_text(room.file, p.line, f"placements[{p.name}]",
                                "no Enemy, Item or Checkpoint placement in a Room with a Boss placement (R32.9; Hazard_Markers and the Reward_Marker are allowed)",
                                f"{p.kind} {p.name} in the same Room as Boss {boss[0].name}")


def boss_box_offsets(models: Mapping[str, Any]) -> dict[str, tuple[int, int]]:
    """The game ROM: Boss name -> the hitbox offset (x, y) of its Sprite_Definition (0, 0 when the sprite is not found). The Boss code (boss_a.s, combat.s) works with the top left corner of the hitbox
    as boss_x, boss_y and the OAM builder draws the Sprite_Definition at that corner minus the offset (boss_sprite_table), so a Tiled placement, which is the Sprite origin as for an Enemy, is moved by the offset."""
    sprites = {d.name: d for d in read_sprite_defs(models)}
    out = {}
    for name, b in _by_name(models, "bosses", "bosses").items():
        sp = sprites.get(b.get("sprite"))
        out[name] = (sp.hitbox.offset_x, sp.hitbox.offset_y) if sp else (0, 0)
    return out
def warn_boss_boxes(models: Mapping[str, Any], errors: ErrorList) -> None:
    """The game ROM: a Boss that faces left is drawn mirrored about its Sprite origin (oam_build.s) while its hitbox is not mirrored, so the box covers the picture both ways only when it is centered
    on the origin (hitbox offset_x = -width / 2, rounded down). A warning names a Boss whose box is not."""
    sprites = {d.name: d for d in read_sprite_defs(models)}
    for name, b in sorted(_by_name(models, "bosses", "bosses").items()):
        sp = sprites.get(b.get("sprite"))
        if sp and sp.hitbox.offset_x != -(sp.hitbox.width // 2):
            errors.add_text(sp.file, sp.line, f"sprites[{sp.name}].hitbox.offset_x", f"{-(sp.hitbox.width // 2)} (the hitbox of Boss {name} centered on the Sprite origin, so that it covers the picture facing left too)",
                            str(sp.hitbox.offset_x), severity="warning")
def emit_boss_section(room: Any, boss_index: Mapping[str, int], defeated_index: int, reward: bytes = b"", shift: Mapping[str, tuple[int, int]] | None = None) -> bytes:
    boss = [p for p in room.placements if p.kind == "Boss"][:1]
    def at(p):
        dx, dy = (shift or {}).get(p.name, (0, 0))
        return (p.x + dx) & 0xFFFF, (p.y + dy) & 0xFFFF
    return b"".join(struct.pack("<BHHB", boss_index[p.name], *at(p), defeated_index) + reward for p in boss)


def decode_boss_section(blob: bytes) -> list[tuple[int, ...]]:
    """[] for no Boss, else one tuple: (Boss, x, y, Defeated_Flag) for 6 bytes, plus (reward Item, reward flag, reward x, reward y) for 12."""
    if len(blob) not in (0, SECTION_SIZE, SECTION_SIZE_REWARD):
        raise ValueError(f"a Boss section of {len(blob)} bytes is not {SECTION_SIZE} or {SECTION_SIZE_REWARD}")
    if not blob:
        return []
    return [struct.unpack_from("<BHHB", blob, 0) + (struct.unpack_from("<BBHH", blob, SECTION_SIZE) if len(blob) == SECTION_SIZE_REWARD else ())]
