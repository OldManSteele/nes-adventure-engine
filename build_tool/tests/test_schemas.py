"""Schema loading and validation (task 6.3; R3.1, R3.2, R3.6, R3.9 to R3.15, R23.1, R23.24, R23.35, R23.36, R23.39, R4.1, R4.4,
R4.5, R7.5, R7.7, R7.8, R7.9).

`fixtures/schema/valid_game` is a small complete game with one valid file of every Schema. Each invalid case below edits
that game (replace one piece of text, or add a file) and checks that the build reports exactly one Config_Error with the
exact text, file and line. Boundary cases check that the lowest and highest allowed values pass."""
import re
import shutil
from pathlib import Path

import pytest

from nesbuild.build import STAGES, BuildContext, build_project, stage_load
from nesbuild.diagnostics import ConfigErrors, ErrorList
from nesbuild.schema import SCHEMA_DIR, load_schemas
from nesbuild.tools import REPO_ROOT
from nesbuild.validate import FILES_WITHOUT_SCHEMA, validate_config
from nesbuild.yamlload import load_yaml_text

VALID = Path(__file__).parent / "fixtures" / "schema" / "valid_game"
STEMS = ["abilities", "areas", "audio", "bosses", "charmap", "connections", "enemies", "game", "hud", "items", "metatiles", "physics", "projectiles",
         "sprites", "starting_state", "text", "weapons"]


# ------------------------------------------------------------------------------------------------ helpers

def make_project(tmp_path, edits=(), add=None, remove=()):
    """Copy the valid game, apply the edits, return (project path, {file name: text of every config file})."""
    project = tmp_path / "game"
    shutil.copytree(VALID, project)
    for rel, old, new in edits:
        path = project / "config" / rel
        text = path.read_text()
        if old is None:
            text = text.rstrip("\n") + "\n" + new
        else:
            assert old in text, f"{rel}: {old!r} is not in the file"
            text = text.replace(old, new, 1)
        path.write_text(text)
    for rel, text in (add or {}).items():
        (project / "config" / rel).write_text(text)
    for rel in remove:
        (project / "config" / rel).unlink()
    texts = {p.name: p.read_text() for p in sorted((project / "config").glob("*.yaml"))}
    return project, texts


def run_load(project):
    ctx = BuildContext(project=project, out_dir=project.parent / "out")
    try:
        stage_load(ctx)
        return ctx, []
    except ConfigErrors as e:
        return ctx, [x.format() for x in e.errors]


def line_of(text, marker):
    needle, nth = marker if isinstance(marker, tuple) else (marker, 1)
    hits = [i for i, ln in enumerate(text.splitlines(), 1) if needle in ln]
    assert len(hits) >= nth, f"{needle!r} (occurrence {nth}) is not in the text"
    return hits[nth - 1]


def message(texts, file, marker, path, expected, found):
    """The expected Config_Error text. `{L:needle}` inside `found` becomes the line of `needle` in the same file, and
    `{L:other.yaml|needle}` the line in another file."""
    def where(m):
        target, _, needle = m.group(1).rpartition("|")
        return str(line_of(texts[target or file], needle))
    found = re.sub(r"\{L:([^}]*)\}", where, found)
    return f"config/{file}:{line_of(texts[file], marker)}: {path}: expected {expected}, found {found}"


# a case: (id, edits, [(file, marker, path, expected, found), ...]); an edit is (file, old text or None to append, new text)
SPRITE = "the name of a Sprite_Definition defined in sprites.yaml"
CASES: list[tuple] = []


def case(cid, edits, *expected, add=None):
    CASES.append(pytest.param(edits, add, expected, id=cid))


# ---- game.yaml
case("game-title-missing", [("game.yaml", "title: Sample Game\n", "")], ("game.yaml", "id:", "title", "a non-empty string", "missing"))
case("game-id-pattern", [("game.yaml", "id: sample_game", "id: Sample-Game")],
     ("game.yaml", "id:", "id", "a lower-case identifier of letters, digits and underscores that starts with a letter", '"Sample-Game"'))
case("game-version", [("game.yaml", "config_version: 1", "config_version: 2")], ("game.yaml", "config_version", "config_version", "one of 1", "2"))
case("game-player-sprite-unknown", [("game.yaml", "player_sprite: hero", "player_sprite: heroo")],
     ("game.yaml", "player_sprite", "player_sprite", SPRITE, '"heroo"'))
case("game-unknown-key", [("game.yaml", None, "colour: red\n")],
     ("game.yaml", "colour", "colour", "a field that this record declares (id, config_version, title, player_sprite, saves, studies, win, mana)", 'the key "colour"'))

# ---- starting_state.yaml
case("start-lives-high", [("starting_state.yaml", "lives: 3", "lives: 10")], ("starting_state.yaml", "lives", "lives", "an integer from 1 to 9", "10"))
case("start-lives-low", [("starting_state.yaml", "lives: 3", "lives: 0")], ("starting_state.yaml", "lives", "lives", "an integer from 1 to 9", "0"))
case("start-health-zero", [("starting_state.yaml", "max_health: 50", "max_health: 0")],
     ("starting_state.yaml", "max_health", "max_health", "an integer from 1 to 255", "0"))
case("start-entry-negative", [("starting_state.yaml", "entry_x: 24", "entry_x: -1")],
     ("starting_state.yaml", "entry_x", "entry_x", "an integer from 0 to 65535", "-1"))
case("start-main-weapon-is-temporary", [("starting_state.yaml", "main_weapon: short_blade", "main_weapon: rapid_fire")],
     ("starting_state.yaml", "main_weapon", "main_weapon", "the name of a Main_Weapon defined in weapons.yaml", '"rapid_fire"'))
case("start-room-unknown", [("starting_state.yaml", "room: start", "room: nowhere")],
     ("starting_state.yaml", "room:", "room", "the name of a Room (a file in maps/ without .json)", '"nowhere"'))
case("start-ability-unknown", [("starting_state.yaml", "abilities: []", "abilities: [Flying]")],
     ("starting_state.yaml", "abilities", "abilities[0]", "the name of an Ability defined in abilities.yaml", '"Flying"'))

# ---- physics.yaml
case("physics-required-missing", [("physics.yaml", "walking_speed: 2.0\n", "")], ("physics.yaml", "terminal_fall_velocity", "walking_speed", "a number", "missing"))
case("physics-wrong-type", [("physics.yaml", "gravity: 0.25", "gravity: fast")], ("physics.yaml", "gravity", "gravity", "a number", '"fast"'))
case("physics-bool-is-not-a-number", [("physics.yaml", "gravity: 0.25", "gravity: true")], ("physics.yaml", "gravity", "gravity", "a number", "true"))
case("physics-seed-zero", [("physics.yaml", "random_seed: 44257", "random_seed: 0")], ("physics.yaml", "random_seed", "random_seed", "an integer from 1 to 65535", "0"))
case("physics-idle-low", [("physics.yaml", None, "title_idle_frames: 299\n")], ("physics.yaml", "title_idle", "title_idle_frames", "an integer from 300 to 3600", "299"))
case("physics-budget-high", [("physics.yaml", "bosses: 12", "bosses: 65")], ("physics.yaml", "bosses", "sprite_budget.bosses", "an integer from 0 to 64", "65"))
case("physics-ready-high", [("physics.yaml", None, "ready_frames: 601\n")], ("physics.yaml", "ready_frames", "ready_frames", "an integer from 60 to 600", "601"))
case("physics-spawn-grace-high", [("physics.yaml", None, "spawn_grace: 256\n")], ("physics.yaml", "spawn_grace", "spawn_grace", "an integer from 0 to 255", "256"))      # R29.3 (task 10.8a item 15)
case("physics-spawn-grace-negative", [("physics.yaml", None, "spawn_grace: -1\n")], ("physics.yaml", "spawn_grace", "spawn_grace", "an integer from 0 to 255", "-1"))
case("physics-spawn-grace-not-a-number", [("physics.yaml", None, "spawn_grace: long\n")], ("physics.yaml", "spawn_grace", "spawn_grace", "an integer from 0 to 255", '"long"'))

# ---- abilities.yaml
case("ability-id-high", [("abilities.yaml", "    id: 4\n", "    id: 16\n")], ("abilities.yaml", "id: 16", "abilities[Lasso].id", "an integer from 0 to 15", "16"))
case("ability-id-duplicate-same-file", [("abilities.yaml", "    id: 4\n", "    id: 3\n")],
     ("abilities.yaml", ("id: 3", 2), "abilities[Lasso].id", "an Ability_ID that appears once", "3, already defined in config/abilities.yaml:{L:id: 3}"))
case("ability-name-duplicate-same-file",
     [("abilities.yaml", None, "  - name: Dynamite\n    id: 9\n    effect: weapon_unlock\n    message: msg.dynamite\n")],
     ("abilities.yaml", ("name: Dynamite", 2), "abilities[Dynamite].name", "an Ability name that appears once",
      '"Dynamite", already defined in config/abilities.yaml:{L:name: Dynamite}'))
case("ability-name-and-id-duplicate-in-two-files", [],
     ("abilities.more.yaml", "name: Extra_Skill", "abilities[Extra_Skill].name", "an Ability name that appears once", '"Extra_Skill", already defined in config/abilities.yaml:{L:abilities.yaml|name: Extra_Skill}'),
     ("abilities.more.yaml", "id: 2", "abilities[Extra_Skill].id", "an Ability_ID that appears once", "2, already defined in config/abilities.yaml:{L:abilities.yaml|id: 2}"),
     add={"abilities.more.yaml": "abilities:\n  - name: Extra_Skill\n    id: 2\n    effect: weapon_unlock\n    message: msg.extra_skill\n"})
case("ability-effect-unknown", [("abilities.yaml", "name: Extra_Skill\n    id: 2\n    effect: weapon_unlock", "name: Extra_Skill\n    id: 2\n    effect: fly")],
     ("abilities.yaml", "effect: fly", "abilities[Extra_Skill].effect",
      "one of extra_jump, weapon_unlock, slide, key, levitate, or a custom Ability_Effect_Archetype registered in archetypes.yaml", '"fly"'))     # task 13A.9 added slide, 13A.10 key
case("ability-undeclared-param", [("abilities.yaml", "    effect: weapon_unlock\n    message: msg.dynamite", "    effect: weapon_unlock\n    params: {x: 1}\n    message: msg.dynamite")],
     ("abilities.yaml", "params: {x", "abilities[Dynamite].params.x", "a parameter that weapon_unlock declares (none)", 'the key "x"'))
case("ability-message-unknown", [("abilities.yaml", "message: msg.extra_skill", "message: msg.extra_skillx")],
     ("abilities.yaml", "msg.extra_skillx", "abilities[Extra_Skill].message", "the name of a text string defined in text.yaml", '"msg.extra_skillx"'))
case("ability-jump-count-high", [("abilities.yaml", "count: 1", "count: 5")],
     ("abilities.yaml", "count: 5", "abilities[Double_Jump].params.count", "an integer from 1 to 4", "5"))

# ---- sprites.yaml
case("sprite-no-idle", [("sprites.yaml", "      - name: idle\n        steps:\n          - {frame: 0, duration: 30}", "      - name: stand\n        steps:\n          - {frame: 0, duration: 30}")],
     ("sprites.yaml", "    animations:", "sprites[hero].animations", "an Animation named idle", "3 entries, none with name idle"))
case("sprite-frame-index-too-high", [("sprites.yaml", "{frame: 3, duration: 6}", "{frame: 4, duration: 6}")],
     ("sprites.yaml", "frame: 4", "sprites[hero].animations[walk].steps[2].frame", "a frame index from 0 to 3 (this Sprite_Definition has 4 frames)", "4"))
case("sprite-hitbox-missing", [("sprites.yaml", "    hitbox: {width: 10, height: 24, offset_x: 3, offset_y: 8}\n", "")],
     ("sprites.yaml", "- name: hero", "sprites[hero].hitbox", "a mapping", "missing"))
case("sprite-hitbox-field-missing", [("sprites.yaml", "hitbox: {width: 14, height: 8, offset_x: 1, offset_y: 0}", "hitbox: {width: 14, height: 8, offset_x: 1}")],
     ("sprites.yaml", "hitbox: {width: 14", "sprites[snake].hitbox.offset_y", "an integer from -64 to 64", "missing"))
case("sprite-hitbox-width-high", [("sprites.yaml", "width: 14, height: 8", "width: 65, height: 8")],
     ("sprites.yaml", "width: 65", "sprites[snake].hitbox.width", "an integer from 1 to 64", "65"))
case("sprite-hitbox-offset-low", [("sprites.yaml", "offset_x: 1, offset_y: 0", "offset_x: -65, offset_y: 0")],
     ("sprites.yaml", "offset_x: -65", "sprites[snake].hitbox.offset_x", "an integer from -64 to 64", "-65"))
case("sprite-frame-width-high", [("sprites.yaml", "frame_width: 4", "frame_width: 9")], ("sprites.yaml", "frame_width: 9", "sprites[giant].frame_width", "an integer from 1 to 8", "9"))
case("sprite-frame-count-high", [("sprites.yaml", "frames: 2\n    origin_x: 0\n    origin_y: 0\n    palette: 3", "frames: 65\n    origin_x: 0\n    origin_y: 0\n    palette: 3")],
     ("sprites.yaml", "frames: 65", "sprites[giant].frames", "an integer from 1 to 64", "65"))
case("sprite-palette-high", [("sprites.yaml", "palette: 3", "palette: 4")], ("sprites.yaml", "palette: 4", "sprites[giant].palette", "an integer from 0 to 3", "4"))
case("sprite-placement-unknown", [("sprites.yaml", "placement: area", "placement: both")],
     ("sprites.yaml", "placement: both", "sprites[snake].placement", "one of shared, area", '"both"'))
case("sprite-animation-names-repeat", [("sprites.yaml", "      - name: walk\n", "      - name: idle\n")],
     ("sprites.yaml", ("name: idle", 2), "sprites[hero].animations[idle].name", "a name that appears once in this list", '"idle" again (first at line {L:name: idle})'))
case("sprite-step-duration-zero", [("sprites.yaml", "{frame: 0, duration: 30}", "{frame: 0, duration: 0}")],
     ("sprites.yaml", "duration: 0}", "sprites[hero].animations[idle].steps[0].duration", "an integer from 1 to 255", "0"))
case("sprite-step-count-high", [("sprites.yaml", "    animations:\n      - name: idle\n        steps:\n          - {frame: 0, duration: 1}\n  - name: snake",
                                 "    animations:\n      - name: idle\n        steps: [" + ", ".join(["{frame: 0, duration: 1}"] * 33) + "]\n  - name: snake")],
     ("sprites.yaml", "steps: [", "sprites[spark].animations[idle].steps", "a list of 1 to 32 entries", "33 entries"))
case("sprite-loop-not-bool", [("sprites.yaml", "loop: false", "loop: 0")], ("sprites.yaml", "loop: 0", "sprites[hero].animations[death].loop", "true or false", "0"))
case("sprite-name-duplicate-two-files", [],
     ("sprites.more.yaml", "name: coin", "sprites[coin].name", "a Sprite_Definition name that appears once", '"coin", already defined in config/sprites.yaml:{L:sprites.yaml|name: coin}'),
     add={"sprites.more.yaml": "sprites:\n  - name: coin\n    sheet: graphics/c.png\n    frame_width: 1\n    frame_height: 1\n    frames: 1\n    origin_x: 0\n    origin_y: 0\n"
                               "    palette: 0\n    placement: area\n    hitbox: {width: 1, height: 1, offset_x: 0, offset_y: 0}\n    animations:\n      - name: idle\n        steps:\n          - {frame: 0, duration: 1}\n"})
for cid, old, new, key, lo_hi, found in [
        ("width-low", "width: 10", "width: 3", "width", (4, 16), "3"), ("width-high", "width: 10", "width: 17", "width", (4, 16), "17"),
        ("height-low", "height: 24", "height: 7", "height", (8, 32), "7"), ("height-high", "height: 24", "height: 33", "height", (8, 32), "33"),
        ("offset-x-high", "offset_x: 3", "offset_x: 17", "offset_x", (0, 16), "17"), ("offset-x-negative", "offset_x: 3", "offset_x: -1", "offset_x", (0, 16), "-1"),
        ("offset-y-high", "offset_y: 8", "offset_y: 33", "offset_y", (0, 32), "33")]:
    case(f"player-hitbox-{cid}", [("sprites.yaml", old, new)],
         ("sprites.yaml", new, f"sprites[hero].hitbox.{key}", f"an integer from {lo_hi[0]} to {lo_hi[1]} (the Player_Hitbox {key.replace('_', ' ')})", found))

# ---- areas.yaml
case("area-palette-value-high", [("areas.yaml", "- [1, 17, 33]", "- [1, 17, 64]")],
     ("areas.yaml", "17, 64", "areas[Frontier Town].background_palettes[0][2]", "an integer from 0 to 63", "64"))
case("area-sprite-palette-value-negative", [("areas.yaml", "- [12, 28, 44]", "- [12, -1, 44]")],
     ("areas.yaml", "12, -1", "areas[Frontier Town].sprite_palettes[3][1]", "an integer from 0 to 63", "-1"))
case("area-palette-too-short", [("areas.yaml", "- [7, 23, 39]", "- [7, 23]")],
     ("areas.yaml", "[7, 23]", "areas[Frontier Town].background_palettes[1]", "a list of 3 entries", "2 entries"))
case("area-four-background-palettes", [("areas.yaml", "      - [9, 25, 41]\n", "      - [9, 25, 41]\n      - [1, 2, 3]\n")],
     ("areas.yaml", "background_palettes", "areas[Frontier Town].background_palettes", "a list of 3 entries", "4 entries"))
case("area-three-sprite-palettes", [("areas.yaml", "      - [12, 28, 44]\n", "")],
     ("areas.yaml", "sprite_palettes", "areas[Frontier Town].sprite_palettes", "a list of 4 entries", "3 entries"))
case("area-backdrop-high", [("areas.yaml", "backdrop: 15", "backdrop: 64")], ("areas.yaml", "backdrop", "areas[Frontier Town].backdrop", "an integer from 0 to 63", "64"))
case("area-music-unknown", [("areas.yaml", "music: town_theme", "music: tune")],
     ("areas.yaml", "music:", "areas[Frontier Town].music", "the name of a music or jingle track defined in audio.yaml", '"tune"'))
case("area-room-unknown", [("areas.yaml", "rooms: [start, hall]", "rooms: [start, cellar]")],
     ("areas.yaml", "rooms:", "areas[Frontier Town].rooms[1]", "the name of a Room (a file in maps/ without .json)", '"cellar"'))
case("area-room-in-two-areas", [("text.yaml", "  Frontier Town: FRONTIER TOWN\n", "  Frontier Town: FRONTIER TOWN\n  Mine: MINE\n")],
     ("areas.more.yaml", "rooms:", "areas[Mine].rooms[0]", "a Room name in the rooms of all Areas that appears once", '"start", already defined in config/areas.yaml:{L:areas.yaml|rooms:}'),
     add={"areas.more.yaml": "areas:\n  - name: Mine\n    tileset: graphics/mine.png\n    backdrop: 1\n    background_palettes: [[1, 2, 3], [1, 2, 3], [1, 2, 3]]\n"
                              "    sprite_palettes: [[1, 2, 3], [1, 2, 3], [1, 2, 3], [1, 2, 3]]\n    music: town_theme\n    rooms: [start]\n"})
case("area-has-no-text-name", [], ("areas.more.yaml", "name: Mine", "areas[Mine].name", "an Area name that has an entry under areas in text.yaml", '"Mine"'),
     add={"areas.more.yaml": "areas:\n  - name: Mine\n    tileset: graphics/mine.png\n    backdrop: 1\n    background_palettes: [[1, 2, 3], [1, 2, 3], [1, 2, 3]]\n"
                              "    sprite_palettes: [[1, 2, 3], [1, 2, 3], [1, 2, 3], [1, 2, 3]]\n    music: town_theme\n    rooms: []\n"})

# ---- projectiles.yaml
case("projectile-speed-zero", [("projectiles.yaml", "speed: 48", "speed: 0")], ("projectiles.yaml", "speed: 0", "projectiles[bullet].speed", "an integer from 1 to 127", "0"))
case("projectile-speed-high", [("projectiles.yaml", "speed: 48", "speed: 128")], ("projectiles.yaml", "speed: 128", "projectiles[bullet].speed", "an integer from 1 to 127", "128"))
case("projectile-motion-unknown", [("projectiles.yaml", "motion: straight", "motion: spin")],
     ("projectiles.yaml", "motion: spin", "projectiles[bullet].motion", "one of straight, arc, burst, or a custom motion registered in hooks.yaml", '"spin"'))
case("projectile-burst-without-detonation", [("projectiles.yaml", "motion: straight", "motion: burst")], ("projectiles.yaml", "- name: bullet", "projectiles[bullet].detonation", "a detonation (a burst projectile only explodes, R64.2)", "none"))
case("projectile-gravity-on-straight", [("projectiles.yaml", "    speed: 48\n", "    speed: 48\n    gravity: 4\n")],
     ("projectiles.yaml", "gravity: 4", "projectiles[bullet].gravity", "no field 'gravity' (it applies only when motion is arc)", "4"))
case("projectile-radius-high", [("projectiles.yaml", "radius: 2", "radius: 5")], ("projectiles.yaml", "radius: 5", "projectiles[grenade].detonation.radius", "an integer from 1 to 4 or screen", "5"))
case("projectile-radius-word", [("projectiles.yaml", "radius: screen", "radius: huge")], ("projectiles.yaml", "radius: huge", "projectiles[zap].detonation.radius", "an integer from 1 to 4 or screen", '"huge"'))
case("projectile-fuse-zero", [("projectiles.yaml", "fuse: 60", "fuse: 0")], ("projectiles.yaml", "fuse: 0", "projectiles[grenade].detonation.fuse", "an integer from 1 to 255", "0"))
case("projectile-lifetime-high", [("projectiles.yaml", "    speed: 48\n", "    speed: 48\n    lifetime: 256\n")],
     ("projectiles.yaml", "lifetime", "projectiles[bullet].lifetime", "an integer from 1 to 255", "256"))
case("projectile-gravity-high", [("projectiles.yaml", "gravity: 4", "gravity: 17")], ("projectiles.yaml", "gravity: 17", "projectiles[grenade].gravity", "an integer from 0 to 16", "17"))
case("projectile-lift-high", [("projectiles.yaml", "lift: 20", "lift: 128")], ("projectiles.yaml", "lift: 128", "projectiles[grenade].lift", "an integer from 0 to 127", "128"))
case("projectile-sprite-unknown", [("projectiles.yaml", "sprite: spark", "sprite: sparkle")], ("projectiles.yaml", "sprite: sparkle", "projectiles[bullet].sprite", SPRITE, '"sparkle"'))
case("projectile-sprite-missing", [("projectiles.yaml", "    sprite: spark\n", "")], ("projectiles.yaml", "name: bullet", "projectiles[bullet].sprite", "a non-empty string", "missing"))

# ---- weapons.yaml
case("weapon-damage-zero", [("weapons.yaml", "damage: 2", "damage: 0")], ("weapons.yaml", "damage: 0", "main_weapons[pistol].damage", "an integer from 1 to 255", "0"))
case("weapon-damage-high", [("weapons.yaml", "damage: 2", "damage: 256")], ("weapons.yaml", "damage: 256", "main_weapons[pistol].damage", "an integer from 1 to 255", "256"))
case("weapon-stuns-zero", [("weapons.yaml", "    projectile: bullet\n    max_projectiles: 3\n", "    projectile: bullet\n    max_projectiles: 3\n    stuns: 0\n")],
     ("weapons.yaml", "stuns: 0", "main_weapons[pistol].stuns", "an integer from 1 to 255", "0"))
case("weapon-stuns-high", [("weapons.yaml", "    projectile: bullet\n    max_projectiles: 3\n", "    projectile: bullet\n    max_projectiles: 3\n    stuns: 256\n")],
     ("weapons.yaml", "stuns: 256", "main_weapons[pistol].stuns", "an integer from 1 to 255", "256"))
case("weapon-stuns-bosses-without-stuns", [("weapons.yaml", "    projectile: bullet\n    max_projectiles: 3\n", "    projectile: bullet\n    max_projectiles: 3\n    stuns_bosses: true\n")],
     ("weapons.yaml", "stuns_bosses: true", "main_weapons[pistol].stuns_bosses", "no value unless the Weapon has `stuns` (R64.1)", "true"))
case("weapon-armor-piercing-high", [("weapons.yaml", "armor_piercing: 1\n    projectile: bullet", "armor_piercing: 4\n    projectile: bullet")],
     ("weapons.yaml", "armor_piercing: 4", "temporary_weapons[buckshot].armor_piercing", "an integer from 0 to 3", "4"))
case("weapon-kind-unknown", [("weapons.yaml", "kind: ranged\n    damage: 2", "kind: thrown\n    damage: 2")],
     ("weapons.yaml", "kind: thrown", "main_weapons[pistol].kind", "one of ranged, melee", '"thrown"'))
case("weapon-ranged-without-projectile", [("weapons.yaml", "    projectile: bullet\n    max_projectiles: 3\n", "    max_projectiles: 3\n")],
     ("weapons.yaml", "- name: pistol", "main_weapons[pistol].projectile", "a non-empty string", "missing"))
case("weapon-ranged-without-max-projectiles", [("weapons.yaml", "    max_projectiles: 3\n", "")],
     ("weapons.yaml", "- name: pistol", "main_weapons[pistol].max_projectiles", "an integer from 1 to 8", "missing"))
case("weapon-projectile-unknown", [("weapons.yaml", "projectile: bullet\n    max_projectiles: 3", "projectile: rocket\n    max_projectiles: 3")],
     ("weapons.yaml", "projectile: rocket", "main_weapons[pistol].projectile", "the name of a projectile defined in projectiles.yaml", '"rocket"'))
case("weapon-melee-with-projectile", [("weapons.yaml", "      kind: melee\n", "      kind: melee\n      projectile: bullet\n")],
     ("weapons.yaml", "      projectile: bullet", "special_items[melee_item].weapon.projectile", "no field 'projectile' (it applies only when kind is ranged)", '"bullet"'))
case("weapon-melee-without-hitbox", [("weapons.yaml", "      melee_hitbox: {width: 20, height: 16, offset_x: 8, offset_y: 4}\n", "")],
     ("weapons.yaml", ("    weapon:", 2), "special_items[melee_item].weapon.melee_hitbox", "a mapping", "missing"))
case("weapon-ranged-with-melee-field", [("weapons.yaml", "    max_projectiles: 3\n", "    max_projectiles: 3\n    active_frames: 6\n")],
     ("weapons.yaml", "active_frames: 6", "main_weapons[pistol].active_frames", "no field 'active_frames' (it applies only when kind is melee)", "6"))
case("weapon-melee-hitbox-width-high", [("weapons.yaml", "width: 20", "width: 65")],
     ("weapons.yaml", "width: 65", "special_items[melee_item].weapon.melee_hitbox.width", "an integer from 1 to 64", "65"))
case("weapon-melee-startup-high", [("weapons.yaml", "      armor_piercing: 2\n", "      armor_piercing: 2\n      startup_frames: 61\n")],
     ("weapons.yaml", "startup_frames", "special_items[melee_item].weapon.startup_frames", "an integer from 0 to 60", "61"))
case("weapon-melee-active-zero", [("weapons.yaml", "      armor_piercing: 2\n", "      armor_piercing: 2\n      active_frames: 0\n")],
     ("weapons.yaml", "active_frames", "special_items[melee_item].weapon.active_frames", "an integer from 1 to 60", "0"))
case("weapon-swing-projectile-unknown", [("weapons.yaml", "swing_projectile: {projectile: bullet}", "swing_projectile: {projectile: wave}")],
     ("weapons.yaml", "projectile: wave", "special_items[melee_item].weapon.swing_projectile.projectile", "the name of a projectile defined in projectiles.yaml", '"wave"'))
case("weapon-swing-sprite-unknown", [("weapons.yaml", "      armor_piercing: 2\n", "      armor_piercing: 2\n      swing_sprite: slash\n")],
     ("weapons.yaml", "swing_sprite", "special_items[melee_item].weapon.swing_sprite", SPRITE, '"slash"'))
case("weapon-fire-interval-zero", [("weapons.yaml", "    fire_interval: 6", "    fire_interval: 0")],
     ("weapons.yaml", "fire_interval: 0", "temporary_weapons[rapid_fire].fire_interval", "an integer from 1 to 255", "0"))
case("weapon-shot-count-high", [("weapons.yaml", "count: 3", "count: 6")], ("weapons.yaml", "count: 6", "temporary_weapons[buckshot].shot_pattern.count", "an integer from 1 to 5", "6"))
case("weapon-shot-angle-high", [("weapons.yaml", "angle_step: 2", "angle_step: 9")],
     ("weapons.yaml", "angle_step: 9", "temporary_weapons[buckshot].shot_pattern.angle_step", "an integer from 1 to 8", "9"))
case("weapon-temporary-no-limit", [("weapons.yaml", "    seconds: 20\n", "")],
     ("weapons.yaml", "- name: timed_burst", "temporary_weapons[timed_burst]", "exactly one of uses, seconds", "none of them"))
case("weapon-temporary-both-limits", [("weapons.yaml", "    seconds: 20\n", "    seconds: 20\n    uses: 5\n")],
     ("weapons.yaml", "- name: timed_burst", "temporary_weapons[timed_burst]", "exactly one of uses, seconds", "all of them"))
case("weapon-temporary-uses-high", [("weapons.yaml", "    uses: 10\n", "    uses: 256\n")],
     ("weapons.yaml", "uses: 256", "temporary_weapons[buckshot].uses", "an integer from 1 to 255", "256"))
case("weapon-temporary-seconds-high", [("weapons.yaml", "    seconds: 20\n", "    seconds: 100\n")],
     ("weapons.yaml", "seconds: 100", "temporary_weapons[timed_burst].seconds", "an integer from 1 to 99", "100"))
case("weapon-temporary-max-missing", [("weapons.yaml", "    max: 60\n", "")],
     ("weapons.yaml", "- name: rapid_fire", "temporary_weapons[rapid_fire].max", "an integer from 1 to 255", "missing"))
case("weapon-name-duplicate-across-sections", [("weapons.yaml", "- name: buckshot", "- name: pistol"), ("hud.yaml", "  - {weapon: buckshot, tile: 24}\n", "")],
     ("weapons.yaml", ("name: pistol", 2), "temporary_weapons[pistol].name", "a Weapon name that appears once", '"pistol", already defined in config/weapons.yaml:{L:name: pistol}'))
case("weapon-special-ability-shared", [("weapons.yaml", "ability: Triple_Jump", "ability: Dynamite")],
     ("weapons.yaml", ("ability: Dynamite", 2), "special_items[melee_item].ability", "an ability that appears once in this list", '"Dynamite" again (first at line {L:ability: Dynamite})'))
case("weapon-special-ability-unknown", [("weapons.yaml", "ability: Lasso", "ability: Rope")],
     ("weapons.yaml", "ability: Rope", "special_items[lasso].ability", "the name of an Ability defined in abilities.yaml", '"Rope"'))
case("weapon-ammo-start-above-max", [("weapons.yaml", "item_ammo_start: 3", "item_ammo_start: 10")],
     ("weapons.yaml", "item_ammo_start: 10", "special_items[dynamite_blast].item_ammo_start", "an integer from 0 to 9 (item_ammo_max)", "10"))
case("weapon-ammo-start-without-max", [("weapons.yaml", "    item_ammo_max: 9\n", "")],
     ("weapons.yaml", "item_ammo_start: 3", "special_items[dynamite_blast].item_ammo_start", "no value (a Special_Item with no item_ammo_max has infinite ammo)", "3"))
case("weapon-ammo-max-zero", [("weapons.yaml", "item_ammo_max: 9", "item_ammo_max: 0")],
     ("weapons.yaml", "item_ammo_max: 0", "special_items[dynamite_blast].item_ammo_max", "an integer from 1 to 255", "0"))
case("weapon-action-unknown", [("weapons.yaml", "action: utility", "action: both")], ("weapons.yaml", "action: both", "special_items[lasso].action", "one of weapon, utility", '"both"'))
case("weapon-utility-range-low", [("weapons.yaml", "range: 64", "range: 15")], ("weapons.yaml", "range: 15", "special_items[lasso].utility.range", "an integer from 16 to 128", "15"))
case("weapon-utility-pull-speed-high", [("weapons.yaml", "pull_speed: 4.0", "pull_speed: 8.5")],
     ("weapons.yaml", "pull_speed: 8.5", "special_items[lasso].utility.pull_speed", "a number from 1.0 to 8.0", "8.5"))
case("weapon-utility-archetype-unknown", [("weapons.yaml", "archetype: grapple", "archetype: rope")],
     ("weapons.yaml", "archetype: rope", "special_items[lasso].utility.archetype", "one of grapple", '"rope"'))
case("weapon-utility-with-weapon-fields", [("weapons.yaml", "    utility: {archetype: grapple", "    weapon: {kind: melee}\n    utility: {archetype: grapple")],
     ("weapons.yaml", "weapon: {kind: melee}", "special_items[lasso].weapon", "no field 'weapon' (it applies only when action is weapon)", "a mapping"))
case("weapon-utility-missing", [("weapons.yaml", "    utility: {archetype: grapple, range: 64, pull_speed: 4.0}\n", "")],
     ("weapons.yaml", "- name: lasso", "special_items[lasso].utility", "a mapping", "missing"))
_seven = "".join(f"  - name: extra{i}\n    ability: Extra{i}\n    weapon: {{kind: melee, damage: 1, melee_hitbox: {{width: 1, height: 1, offset_x: 0, offset_y: 0}}}}\n" for i in range(6))
_abilities = "".join(f"  - name: Extra{i}\n    id: {5 + i}\n    effect: weapon_unlock\n    message: msg.lasso\n" for i in range(6))
case("weapon-nine-special-items", [("weapons.yaml", None, _seven), ("abilities.yaml", None, _abilities)],
     ("weapons.yaml", "special_items:", "special_items", "a list of at most 8 entries", "9 entries"))   # task 28.7: 8 (D5); 7 and 8 without a `mana` entry are mana.py's Config_Error (test_spell_select_build.py)

# ---- items.yaml
case("item-effect-unknown", [("items.yaml", "effect: restore_health", "effect: heal")],
     ("items.yaml", "effect: heal", "items[heart].effect",
      "one of restore_health, add_temporary_weapon, add_item_ammo, raise_max_health, grant_ability, extra_life, upgrade_main_weapon, mana, raise_max_mana", '"heal"'))
case("item-amount-missing", [("items.yaml", "    amount: 10\n", "")], ("items.yaml", "- name: heart", "items[heart].amount", "an integer from 1 to 255", "missing"))
case("item-amount-high", [("items.yaml", "amount: 10", "amount: 256")], ("items.yaml", "amount: 256", "items[heart].amount", "an integer from 1 to 255", "256"))
case("item-extra-life-with-amount", [("items.yaml", "    effect: extra_life\n", "    effect: extra_life\n    amount: 1\n")],
     ("items.yaml", ("amount: 1", 3), "items[extra_life].amount",
      "no field 'amount' (it applies only when effect is restore_health or add_temporary_weapon or add_item_ammo or raise_max_health or mana or raise_max_mana)", "1"))
case("item-grant-without-ability", [("items.yaml", "    ability: Double_Jump\n", "")],
     ("items.yaml", "- name: double_jump_boots", "items[double_jump_boots].ability", "a non-empty string", "missing"))
case("item-ability-unknown", [("items.yaml", "ability: Double_Jump", "ability: Flying")],
     ("items.yaml", "ability: Flying", "items[double_jump_boots].ability", "the name of an Ability defined in abilities.yaml", '"Flying"'))
case("item-temporary-weapon-is-special-item", [("items.yaml", "temporary_weapon: rapid_fire", "temporary_weapon: dynamite_blast")],
     ("items.yaml", "temporary_weapon:", "items[rapid_fire_pickup].temporary_weapon", "the name of a Temporary_Weapon defined in weapons.yaml", '"dynamite_blast"'))
case("item-special-item-unknown", [("items.yaml", "special_item: dynamite_blast", "special_item: bazooka")],
     ("items.yaml", "special_item:", "items[dynamite_pack].special_item", "the name of a Special_Item defined in weapons.yaml", '"bazooka"'))
case("item-requires-ability-unknown", [("items.yaml", "requires_ability: Dynamite", "requires_ability: Magic")],
     ("items.yaml", "requires_ability", "items[dynamite_pack].requires_ability", "the name of an Ability defined in abilities.yaml", '"Magic"'))
case("item-sprite-unknown", [("items.yaml", "    amount: 10\n    sprite: coin", "    amount: 10\n    sprite: gem")],
     ("items.yaml", "sprite: gem", "items[heart].sprite", SPRITE, '"gem"'))
case("item-jingle-unknown", [("items.yaml", "jingle: item_jingle", "jingle: fanfare")],
     ("items.yaml", "jingle:", "items[double_jump_boots].jingle", "the name of a music or jingle track defined in audio.yaml", '"fanfare"'))
case("item-name-duplicate-two-files", [],
     ("items.more.yaml", "name: heart", "items[heart].name", "an Item name that appears once", '"heart", already defined in config/items.yaml:{L:items.yaml|name: heart}'),
     add={"items.more.yaml": "items:\n  - name: heart\n    effect: extra_life\n    sprite: coin\n"})

# ---- enemies.yaml
_ARCHETYPES = "Patrol, Shooter, Sine_Flyer, Hopper, Dropper, Turret, Fireball, Platform"      # R65 (2026-12): Platform
case("enemy-archetype-unknown", [("enemies.yaml", "archetype: Patrol", "archetype: Walker")],
     ("enemies.yaml", "archetype: Walker", "enemies[rattlesnake].archetype", f"one of {_ARCHETYPES}, or a Custom_Enemy_Archetype registered in archetypes.yaml", '"Walker"'))
case("enemy-health-zero", [("enemies.yaml", "health: 3", "health: 0")], ("enemies.yaml", "health: 0", "enemies[rattlesnake].health", "an integer from 1 to 255", "0"))
case("enemy-health-high", [("enemies.yaml", "health: 3", "health: 256")], ("enemies.yaml", "health: 256", "enemies[rattlesnake].health", "an integer from 1 to 255", "256"))
case("enemy-spawn-grace-high", [("enemies.yaml", "health: 3", "health: 3\n    spawn_grace: 256")], ("enemies.yaml", "spawn_grace: 256", "enemies[rattlesnake].spawn_grace", "an integer from 0 to 255", "256"))
case("enemy-spawn-grace-negative", [("enemies.yaml", "health: 3", "health: 3\n    spawn_grace: -1")], ("enemies.yaml", "spawn_grace: -1", "enemies[rattlesnake].spawn_grace", "an integer from 0 to 255", "-1"))
case("enemy-contact-damage-negative", [("enemies.yaml", "contact_damage: 5", "contact_damage: -1")],
     ("enemies.yaml", "contact_damage: -1", "enemies[rattlesnake].contact_damage", "an integer from 0 to 255", "-1"))
case("enemy-speed-high", [("enemies.yaml", "    health: 3\n", "    health: 3\n    speed: 65\n")], ("enemies.yaml", "speed: 65", "enemies[rattlesnake].speed", "an integer from 0 to 64", "65"))
case("enemy-health-missing", [("enemies.yaml", "    health: 3\n", "")], ("enemies.yaml", "- name: rattlesnake", "enemies[rattlesnake].health", "an integer from 1 to 255", "missing"))
case("enemy-parameter-not-declared", [("enemies.yaml", "    health: 3\n", "    params: {range: 5}\n    health: 3\n")],
     ("enemies.yaml", "params: {range", "enemies[rattlesnake].params.range", "a parameter that Patrol declares (none)", 'the key "range"'))
case("enemy-parameter-out-of-range", [("enemies.yaml", "range: 10", "range: 33")], ("enemies.yaml", "range: 33", "enemies[outlaw].params.range", "an integer from 1 to 32", "33"))
case("enemy-parameter-wrong-type", [("enemies.yaml", "jump_height: 24", "jump_height: high")], ("enemies.yaml", "jump_height", "enemies[scorpion].params.jump_height", "an integer from 8 to 96", '"high"'))
case("enemy-patrol-cannot-fly", [("enemies.yaml", "    health: 3\n", "    movement_class: flying\n    health: 3\n")],
     ("enemies.yaml", "movement_class", "enemies[rattlesnake].movement_class", "grounded (the Patrol archetype allows only that)", '"flying"'))
case("enemy-sine-flyer-cannot-walk", [], ("enemies.more.yaml", "movement_class", "enemies[bat].movement_class", "flying (the Sine_Flyer archetype allows only that)", '"grounded"'),
     add={"enemies.more.yaml": "enemies:\n  - name: bat\n    archetype: Sine_Flyer\n    movement_class: grounded\n    health: 1\n    contact_damage: 1\n    sprite: snake\n"})
case("enemy-flying-with-gravity", [], ("enemies.more.yaml", "gravity", "enemies[bat].gravity", "no value (a flying Enemy has no gravity)", "0.25"),
     add={"enemies.more.yaml": "enemies:\n  - name: bat\n    archetype: Sine_Flyer\n    gravity: 0.25\n    health: 1\n    contact_damage: 1\n    sprite: snake\n"})
case("enemy-shooter-without-weapon", [("enemies.yaml", "    weapon: {kind: ranged, damage: 4, projectile: bullet}\n", "")],
     ("enemies.yaml", "- name: outlaw", "enemies[outlaw].weapon", "a weapon of kind ranged (the Shooter archetype requires one)", "missing"))
case("enemy-shooter-with-melee-weapon", [("enemies.yaml", "weapon: {kind: ranged, damage: 4, projectile: bullet}",
                                           "weapon: {kind: melee, damage: 4, melee_hitbox: {width: 8, height: 8, offset_x: 0, offset_y: 0}}")],
     ("enemies.yaml", "weapon: {kind: melee", "enemies[outlaw].weapon", "a weapon of kind ranged (the Shooter archetype requires one)", "a melee weapon"))
case("enemy-patrol-with-ranged-weapon", [("enemies.yaml", "    health: 3\n", "    weapon: {kind: ranged, damage: 1, projectile: bullet}\n    health: 3\n")],
     ("enemies.yaml", "weapon: {kind: ranged, damage: 1", "enemies[rattlesnake].weapon",
      "no weapon or a melee weapon (the Patrol archetype accepts no ranged weapon)", "a ranged weapon"))
case("enemy-two-weapons", [("enemies.yaml", "weapon: {kind: ranged, damage: 4, projectile: bullet}", "weapon:\n      - {kind: ranged, damage: 4, projectile: bullet}\n      - {kind: ranged, damage: 4, projectile: bullet}")],
     ("enemies.yaml", "    weapon:", "enemies[outlaw].weapon", "a mapping", "a list"))
case("enemy-weapon-damage-zero", [("enemies.yaml", "damage: 4", "damage: 0")], ("enemies.yaml", "damage: 0", "enemies[outlaw].weapon.damage", "an integer from 1 to 255", "0"))
case("enemy-weapon-projectile-unknown", [("enemies.yaml", "projectile: bullet", "projectile: arrow")],
     ("enemies.yaml", "projectile: arrow", "enemies[outlaw].weapon.projectile", "the name of a projectile defined in projectiles.yaml", '"arrow"'))
case("enemy-melee-weapon-reach-high", [("enemies.yaml", "    health: 3\n", "    weapon: {kind: melee, damage: 2, reach: 33, melee_hitbox: {width: 8, height: 8, offset_x: 0, offset_y: 0}}\n    health: 3\n")],
     ("enemies.yaml", "reach: 33", "enemies[rattlesnake].weapon.reach", "an integer from 0 to 32", "33"))
case("enemy-melee-weapon-startup-low", [("enemies.yaml", "    health: 3\n", "    weapon: {kind: melee, damage: 2, startup_frames: 4, melee_hitbox: {width: 8, height: 8, offset_x: 0, offset_y: 0}}\n    health: 3\n")],
     ("enemies.yaml", "startup_frames: 4", "enemies[rattlesnake].weapon.startup_frames", "an integer from 5 to 60", "4"))
case("enemy-hit-reaction-unknown", [("enemies.yaml", "hit_reaction: both", "hit_reaction: bounce")],
     ("enemies.yaml", "hit_reaction", "enemies[scorpion].hit_reaction", "one of none, knockback, stun, both", '"bounce"'))
case("enemy-knockback-distance-high", [("enemies.yaml", "    health: 3\n", "    knockback_distance: 65\n    health: 3\n")],
     ("enemies.yaml", "knockback_distance", "enemies[rattlesnake].knockback_distance", "an integer from 0 to 64", "65"))
case("enemy-knockback-speed-zero", [("enemies.yaml", "    health: 3\n", "    knockback_speed: 0\n    health: 3\n")],
     ("enemies.yaml", "knockback_speed", "enemies[rattlesnake].knockback_speed", "an integer from 1 to 64", "0"))
case("enemy-stun-frames-high", [("enemies.yaml", "    health: 3\n", "    stun_frames: 256\n    health: 3\n")],
     ("enemies.yaml", "stun_frames", "enemies[rattlesnake].stun_frames", "an integer from 1 to 255", "256"))
case("enemy-armor-high", [("enemies.yaml", "armor: 1", "armor: 4")], ("enemies.yaml", "armor: 4", "enemies[outlaw].armor", "an integer from 0 to 3", "4"))
case("enemy-invulnerable-not-bool", [("enemies.yaml", "    health: 3\n", "    invulnerable: 1\n    health: 3\n")],
     ("enemies.yaml", "invulnerable", "enemies[rattlesnake].invulnerable", "true or false", "1"))
case("enemy-gravity-not-a-multiple-of-1-256", [("enemies.yaml", "gravity: 0.25", "gravity: 0.3")],
     ("enemies.yaml", "gravity: 0.3", "enemies[scorpion].gravity", "a number from 0.0625 to 1.0 that is a multiple of 1/256", "0.3"))
case("enemy-gravity-high", [("enemies.yaml", "gravity: 0.25", "gravity: 1.5")],
     ("enemies.yaml", "gravity: 1.5", "enemies[scorpion].gravity", "a number from 0.0625 to 1.0 that is a multiple of 1/256", "1.5"))
case("enemy-terminal-velocity-low", [("enemies.yaml", "terminal_fall_velocity: 6.0", "terminal_fall_velocity: 0.5")],
     ("enemies.yaml", "terminal_fall_velocity", "enemies[scorpion].terminal_fall_velocity", "a number from 1.0 to 16.0 that is a multiple of 1/256", "0.5"))
case("enemy-drop-probability-high", [("enemies.yaml", "probability: 25", "probability: 101")],
     ("enemies.yaml", "probability", "enemies[rattlesnake].drop.probability", "an integer from 0 to 100", "101"))
case("enemy-drop-item-unknown", [("enemies.yaml", "item: heart", "item: gem")],
     ("enemies.yaml", "item: gem", "enemies[rattlesnake].drop.item", "the name of an Item defined in items.yaml", '"gem"'))
case("enemy-deflect-sound-unknown", [("enemies.yaml", "    health: 3\n", "    deflect_sound: clang\n    health: 3\n")],
     ("enemies.yaml", "deflect_sound", "enemies[rattlesnake].deflect_sound", "the name of a sound effect defined in audio.yaml", '"clang"'))
case("enemy-sprite-unknown", [("enemies.yaml", "sprite: snake", "sprite: worm")], ("enemies.yaml", "sprite: worm", "enemies[rattlesnake].sprite", SPRITE, '"worm"'))
case("enemy-name-duplicate-two-files", [],
     ("enemies.more.yaml", "name: rattlesnake", "enemies[rattlesnake].name", "an Enemy name that appears once", '"rattlesnake", already defined in config/enemies.yaml:{L:enemies.yaml|name: rattlesnake}'),
     add={"enemies.more.yaml": "enemies:\n  - name: rattlesnake\n    archetype: Patrol\n    health: 1\n    contact_damage: 1\n    sprite: snake\n"})

# ---- bosses.yaml
_BOSS_ARCHETYPES = "Phase_Runner, Duelist, Arena_Hazard, Weak_Point, Segmented, Summoner"


def _boss(name, archetype, params="", extra=""):
    return (f"  - name: {name}\n    archetype: {archetype}\n{params}    health: 20\n    contact_damage: 8\n    sprite: giant\n"
            f"    title_card: boss.stone_giant\n    reward: {{item: heart}}\n{extra}")


case("boss-archetype-unknown", [("bosses.yaml", "archetype: Phase_Runner", "archetype: Brute")],
     ("bosses.yaml", "archetype: Brute", "bosses[stone_giant].archetype", f"one of {_BOSS_ARCHETYPES}, or a Custom_Boss_Archetype registered in archetypes.yaml", '"Brute"'))
case("boss-phases-missing", [("bosses.yaml", "    params:\n      phases:\n        - health_threshold: 20\n          speed: 16\n        - health_threshold: 10\n          attack:\n            archetype: Hopper\n            params: {jump_height: 48}\n          speed: 24\n", "")],
     ("bosses.yaml", "- name: stone_giant", "bosses[stone_giant].params.phases", "a list of 1 to 8 entries", "missing"))
case("boss-phases-nine", [("bosses.yaml", "          speed: 24\n", "          speed: 24\n" + "        - health_threshold: 5\n" * 7)],
     ("bosses.yaml", "phases:", "bosses[stone_giant].params.phases", "a list of 1 to 8 entries", "9 entries"))
case("boss-phase-threshold-zero", [("bosses.yaml", "health_threshold: 10", "health_threshold: 0")],
     ("bosses.yaml", "health_threshold: 0", "bosses[stone_giant].params.phases[1].health_threshold", "an integer from 1 to 255", "0"))
case("boss-phase-speed-high", [("bosses.yaml", "speed: 24", "speed: 65")], ("bosses.yaml", "speed: 65", "bosses[stone_giant].params.phases[1].speed", "an integer from 0 to 64", "65"))
case("boss-phase-attack-parameter-out-of-range", [("bosses.yaml", "jump_height: 48", "jump_height: 97")],
     ("bosses.yaml", "jump_height: 97", "bosses[stone_giant].params.phases[1].attack.params.jump_height", "an integer from 8 to 96", "97"))
case("boss-phase-attack-parameter-not-declared", [("bosses.yaml", "jump_height: 48", "jump_height: 48, range: 3")],
     ("bosses.yaml", "range: 3", "bosses[stone_giant].params.phases[1].attack.params.range",
      "a parameter that Hopper declares (jump_height, interval, horizontal_speed, toward_player)", 'the key "range"'))
case("boss-phase-attack-archetype-unknown", [("bosses.yaml", "archetype: Hopper", "archetype: Rammer")],
     ("bosses.yaml", "archetype: Rammer", "bosses[stone_giant].params.phases[1].attack.archetype", f"one of {_ARCHETYPES}, or a Custom_Enemy_Archetype registered in archetypes.yaml", '"Rammer"'))
case("boss-phase-attack-shooter-needs-weapon", [("bosses.yaml", "archetype: Hopper\n            params: {jump_height: 48}", "archetype: Turret")],
     ("bosses.yaml", "attack:", "bosses[stone_giant].params.phases[1].attack.weapon", "a weapon of kind ranged (the Turret archetype requires one)", "missing"))
case("boss-segmented-with-phases", [], ("bosses.more.yaml", "phases", "bosses[worm].params.phases",
                                         "a parameter that Segmented declares (part_count, part_spacing, follow_lag, speed)", 'the key "phases"'),
     add={"bosses.more.yaml": "bosses:\n" + _boss("worm", "Segmented", "    params: {phases: 1}\n")})
case("boss-segmented-part-count-high", [], ("bosses.more.yaml", "part_count", "bosses[worm].params.part_count", "an integer from 2 to 6", "7"),
     add={"bosses.more.yaml": "bosses:\n" + _boss("worm", "Segmented", "    params: {part_count: 7}\n")})
case("boss-summoner-minion-missing", [], ("bosses.more.yaml", "- name: caller", "bosses[caller].params.minion", "a non-empty string", "missing"),
     add={"bosses.more.yaml": "bosses:\n" + _boss("caller", "Summoner")})
case("boss-summoner-minion-unknown", [], ("bosses.more.yaml", "minion:", "bosses[caller].params.minion", "the name of an Enemy defined in enemies.yaml", '"ghost"'),
     add={"bosses.more.yaml": "bosses:\n" + _boss("caller", "Summoner", "    params: {minion: ghost}\n")})
case("boss-duelist-attack-with-both", [], ("bosses.more.yaml", "{archetype: Patrol, projectile", "bosses[duel].params.attacks[0]", "exactly one of archetype, projectile", "all of them"),
     add={"bosses.more.yaml": "bosses:\n" + _boss("duel", "Duelist", "    params:\n      attacks:\n        - {archetype: Patrol, projectile: bullet}\n")})
case("boss-duelist-attack-with-neither", [], ("bosses.more.yaml", "{duration: 20}", "bosses[duel].params.attacks[0]", "exactly one of archetype, projectile", "none of them"),
     add={"bosses.more.yaml": "bosses:\n" + _boss("duel", "Duelist", "    params:\n      attacks:\n        - {duration: 20}\n")})
case("boss-duelist-telegraph-low", [], ("bosses.more.yaml", "telegraph_frames", "bosses[duel].params.telegraph_frames", "an integer from 10 to 120", "9"),
     add={"bosses.more.yaml": "bosses:\n" + _boss("duel", "Duelist", "    params:\n      telegraph_frames: 9\n      attacks:\n        - {projectile: bullet}\n")})
case("boss-duelist-projectile-unknown", [], ("bosses.more.yaml", "{projectile", "bosses[duel].params.attacks[0].projectile", "the name of a projectile defined in projectiles.yaml", '"laser"'),
     add={"bosses.more.yaml": "bosses:\n" + _boss("duel", "Duelist", "    params:\n      attacks:\n        - {projectile: laser}\n")})
case("boss-arena-hazard-type-missing", [], ("bosses.more.yaml", "- name: pit", "bosses[pit].params.hazard_type", "one of falling_debris, rising_floor, platform_removal", "missing"),
     add={"bosses.more.yaml": "bosses:\n" + _boss("pit", "Arena_Hazard")})
case("boss-arena-hazard-interval-low", [], ("bosses.more.yaml", "interval", "bosses[pit].params.interval", "an integer from 30 to 255", "29"),
     add={"bosses.more.yaml": "bosses:\n" + _boss("pit", "Arena_Hazard", "    params: {hazard_type: rising_floor, interval: 29}\n")})
case("boss-weak-point-size-high", [], ("bosses.more.yaml", "size", "bosses[eye].params.size", "an integer from 8 to 32", "33"),
     add={"bosses.more.yaml": "bosses:\n" + _boss("eye", "Weak_Point", "    params: {size: 33}\n")})
case("boss-reward-missing", [("bosses.yaml", "    reward: {item: double_jump_boots}\n", "")], ("bosses.yaml", "- name: stone_giant", "bosses[stone_giant].reward", "a mapping", "missing"))
case("boss-reward-item-unknown", [("bosses.yaml", "item: double_jump_boots", "item: crown")],
     ("bosses.yaml", "item: crown", "bosses[stone_giant].reward.item", "the name of an Item defined in items.yaml", '"crown"'))
case("boss-title-card-unknown", [("bosses.yaml", "title_card: boss.stone_giant", "title_card: boss.nobody")],
     ("bosses.yaml", "title_card", "bosses[stone_giant].title_card", "the name of a text string defined in text.yaml", '"boss.nobody"'))
case("boss-title-card-missing", [("bosses.yaml", "    title_card: boss.stone_giant\n", "")], ("bosses.yaml", "- name: stone_giant", "bosses[stone_giant].title_card", "a non-empty string", "missing"))
case("boss-music-unknown", [("bosses.yaml", "music: boss_theme", "music: dirge")],
     ("bosses.yaml", "music:", "bosses[stone_giant].music", "the name of a music or jingle track defined in audio.yaml", '"dirge"'))
case("boss-health-zero", [("bosses.yaml", "health: 20\n    contact_damage", "health: 0\n    contact_damage")], ("bosses.yaml", "health: 0", "bosses[stone_giant].health", "an integer from 1 to 255", "0"))
case("boss-name-duplicate-two-files", [], ("bosses.more.yaml", "name: stone_giant", "bosses[stone_giant].name", "a Boss name that appears once",
                                           '"stone_giant", already defined in config/bosses.yaml:{L:bosses.yaml|name: stone_giant}'),
     add={"bosses.more.yaml": "bosses:\n" + _boss("stone_giant", "Weak_Point")})

# ---- connections.yaml
case("connection-room-unknown", [("connections.yaml", "- room: start", "- room: nowhere")],
     ("connections.yaml", "room: nowhere", "connections[0].room", "the name of a Room (a file in maps/ without .json)", '"nowhere"'))
case("connection-doorway-unknown", [("connections.yaml", "doorway: east", "doorway: north")],
     ("connections.yaml", "doorway: north", "connections[0].doorway", "one of east of Room start (maps/start.json)", '"north"'))
case("connection-destination-doorway-unknown", [("connections.yaml", "to_doorway: west", "to_doorway: up")],
     ("connections.yaml", "to_doorway: up", "connections[0].to_doorway", "one of west of Room hall (maps/hall.json)", '"up"'))
case("connection-destination-room-unknown", [("connections.yaml", "to_room: hall", "to_room: attic")],
     ("connections.yaml", "to_room: attic", "connections[0].to_room", "the name of a Room (a file in maps/ without .json)", '"attic"'))
case("connection-one-way-not-bool", [("connections.yaml", "to_doorway: west", "to_doorway: west\n    one_way: 1")],
     ("connections.yaml", "one_way", "connections[0].one_way", "true or false", "1"))
case("connection-doorway-listed-twice-in-two-files", [],
     ("connections.more.yaml", "- room: start", "connections[0]", "a Doorway connection that appears once", '"start/east", already defined in config/connections.yaml:{L:connections.yaml|- room: start}'),
     add={"connections.more.yaml": "connections:\n  - room: start\n    doorway: east\n    to_room: hall\n    to_doorway: west\n"})
case("connection-field-missing", [("connections.yaml", "    to_doorway: west\n", "")], ("connections.yaml", "- room: start", "connections[0].to_doorway", "a non-empty string", "missing"))

# ---- hud.yaml
ELEMENT_NAMES = "health_bar, weapon_meter, boss_health_bar, mana_bar, weapon_icon, player_label, boss_label, levitate_bar"
case("hud-x-high", [("hud.yaml", "x: 6, y: 2, width: 6", "x: 32, y: 2, width: 6")], ("hud.yaml", "player_label", "elements.player_label.x", "an integer from 0 to 31", "32"))
case("hud-y-high", [("hud.yaml", "x: 6, y: 2, width: 6", "x: 6, y: 6, width: 6")], ("hud.yaml", "player_label", "elements.player_label.y", "an integer from 0 to 5", "6"))
case("hud-width-high", [("hud.yaml", "width: 10, height: 1, segment_size", "width: 33, height: 1, segment_size")],
     ("hud.yaml", "health_bar", "elements.health_bar.width", "an integer from 1 to 32", "33"))
case("hud-segment-size-missing", [("hud.yaml", ", segment_size: 5", "")], ("hud.yaml", "health_bar", "elements.health_bar.segment_size", "an integer from 1 to 255 (the Health or Mana for each segment), or `partial_fill: true`", "neither segment_size nor partial_fill"))
case("hud-segment-size-high", [("hud.yaml", "segment_size: 5", "segment_size: 256")], ("hud.yaml", "segment_size: 256", "elements.health_bar.segment_size", "an integer from 1 to 255", "256"))
case("hud-partial-fill-not-a-bool", [("hud.yaml", "segment_size: 5", "partial_fill: 1")], ("hud.yaml", "partial_fill: 1", "elements.health_bar.partial_fill", "true or false", "1"))
case("hud-flash-interval-high", [("hud.yaml", "flash_interval_frames: 4", "flash_interval_frames: 16")],
     ("hud.yaml", "flash_interval_frames: 16", "elements.weapon_meter.flash_interval_frames", "an integer from 1 to 15", "16"))
case("hud-flash-frames-zero", [("hud.yaml", "flash_frames: 30", "flash_frames: 0")], ("hud.yaml", "flash_frames: 0", "elements.weapon_meter.flash_frames", "an integer from 1 to 255", "0"))
case("hud-flash-threshold-high", [("hud.yaml", "    flash_frames: 30\n", "    flash_frames: 30\n    flash_threshold: 16\n")],
     ("hud.yaml", "flash_threshold", "elements.weapon_meter.flash_threshold", "an integer from 1 to 15", "16"))
case("hud-meter-color-high", [("hud.yaml", "highlight_color: 22", "highlight_color: 64")],
     ("hud.yaml", "highlight_color: 64", "elements.weapon_meter.highlight_color", "an integer from 0 to 63", "64"))
case("hud-element-tile-high", [("hud.yaml", "x: 6, y: 2, width: 6, height: 1, tile: 48", "x: 6, y: 2, width: 6, height: 1, tile: 128")],
     ("hud.yaml", "tile: 128", "elements.player_label.tile", "an integer from 0 to 127", "128"))
case("hud-label-tile-missing", [("hud.yaml", "x: 6, y: 2, width: 6, height: 1, tile: 48", "x: 6, y: 2, width: 6, height: 1")],
     ("hud.yaml", "player_label", "elements.player_label.tile", "an integer from 0 to 127", "missing"))
case("hud-boss-label-tile-missing", [("hud.yaml", ", tile: 56", "")], ("hud.yaml", "boss_label", "elements.boss_label.tile", "an integer from 0 to 127", "missing"))
case("hud-minimap-element-removed", [("hud.yaml", "weapon_icons:", "  minimap: {x: 24, y: 0, width: 6, height: 3}\nweapon_icons:")],
     ("hud.yaml", "minimap", "elements.minimap", f"a field that this record declares ({ELEMENT_NAMES})", 'the key "minimap"'))
case("hud-lives-counter-removed", [("hud.yaml", "  boss_label:", "  lives_counter: {x: 20, y: 2, width: 2, height: 1}\n  boss_label:")],
     ("hud.yaml", "lives_counter", "elements.lives_counter", f"a field that this record declares ({ELEMENT_NAMES})", 'the key "lives_counter"'))
case("hud-temporary-weapon-icon-removed", [("hud.yaml", "  boss_label:", "  temporary_weapon_icon: {x: 20, y: 2, width: 2, height: 2}\n  boss_label:")],
     ("hud.yaml", "temporary_weapon_icon", "elements.temporary_weapon_icon", f"a field that this record declares ({ELEMENT_NAMES})", 'the key "temporary_weapon_icon"'))
case("hud-icon-highlight-tile-removed", [("hud.yaml", "x: 23, y: 2, tile: 10", "x: 23, y: 2, tile: 10, highlight_tile: 11")],
     ("hud.yaml", "highlight_tile", "icons[Double_Jump].highlight_tile", "a field that this record declares (ability, x, y, width, height, tile, decorative)", 'the key "highlight_tile"'))
case("hud-decorative-not-bool", [("hud.yaml", "boss_health_bar: {x: 12", "boss_health_bar: {decorative: maybe, x: 12")],
     ("hud.yaml", "decorative: maybe", "elements.boss_health_bar.decorative", "true or false", '"maybe"'))
case("hud-element-unknown", [("hud.yaml", "weapon_icons:", "  clock: {x: 1, y: 1, width: 1, height: 1}\nweapon_icons:")],
     ("hud.yaml", "clock", "elements.clock", f"a field that this record declares ({ELEMENT_NAMES})", 'the key "clock"'))
case("hud-icon-ability-unknown", [("hud.yaml", "ability: Double_Jump", "ability: Rope")],
     ("hud.yaml", "ability: Rope", "icons[Rope].ability", "the name of an Ability defined in abilities.yaml", '"Rope"'))
case("hud-icon-twice", [("hud.yaml", "icons:\n  - {ability: Double_Jump", "icons:\n  - {ability: Extra_Skill, x: 25, y: 2, tile: 12}\n  - {ability: Double_Jump"), ("hud.yaml", "ability: Extra_Skill, x: 25", "ability: Double_Jump, x: 25")],
     ("hud.yaml", ("ability: Double_Jump", 2), "icons[Double_Jump].ability", "an ability that appears once in this list", '"Double_Jump" again (first at line {L:ability: Double_Jump})'))
case("hud-icon-too-wide", [("hud.yaml", "x: 23, y: 2, tile: 10", "x: 23, y: 2, width: 3, height: 2, tile: 10")], ("hud.yaml", "width: 3, height: 2", "icons[Double_Jump].width", "an integer from 1 to 2", "3"))
case("hud-icon-tile-missing", [("hud.yaml", "x: 23, y: 2, tile: 10", "x: 23, y: 2")], ("hud.yaml", "x: 23, y: 2", "icons[Double_Jump].tile", "an integer from 0 to 127", "missing"))
case("hud-icon-decorative-not-bool", [("hud.yaml", "x: 23, y: 2, tile: 10", "x: 23, y: 2, tile: 10, decorative: maybe")],
     ("hud.yaml", "decorative: maybe", "icons[Double_Jump].decorative", "true or false", '"maybe"'))
case("hud-weapon-icon-tile-high", [("hud.yaml", "{weapon: lasso, tile: 30}", "{weapon: lasso, tile: 128}")], ("hud.yaml", "weapon: lasso", "weapon_icons[lasso].tile", "an integer from 0 to 127", "128"))
case("hud-weapon-icon-tile-missing", [("hud.yaml", "{weapon: lasso, tile: 30}", "{weapon: lasso}")], ("hud.yaml", "weapon: lasso", "weapon_icons[lasso].tile", "an integer from 0 to 127", "missing"))
case("hud-weapon-icon-weapon-missing", [("hud.yaml", "{weapon: lasso, tile: 30}", "{tile: 30}")], ("hud.yaml", "tile: 30", "weapon_icons[7].weapon", "a non-empty string", "missing"))
case("hud-weapon-icon-twice", [("hud.yaml", "{weapon: lasso, tile: 30}", "{weapon: pistol, tile: 30}")],
     ("hud.yaml", ("weapon: pistol", 2), "weapon_icons[pistol].weapon", "a weapon that appears once in this list", '"pistol" again (first at line {L:weapon: pistol})'))
case("hud-weapon-icon-unknown-weapon", [("hud.yaml", "{weapon: lasso, tile: 30}", "{weapon: sling, tile: 30}")],
     ("hud.yaml", "weapon: sling", "weapon_icons[sling].weapon", "the name of a Weapon defined in weapons.yaml", '"sling"'))
case("hud-graphics-missing", [("hud.yaml", "graphics: graphics/hud.png\n", "")], ("hud.yaml", "elements", "graphics", "a non-empty string", "missing"))
case("hud-elements-missing", [("hud.yaml", "elements:", "elements_x:")],
     ("hud.yaml", "elements_x", "elements_x", "a field that this record declares (graphics, background, palette, elements, weapon_icons, icons)", 'the key "elements_x"'),
     ("hud.yaml", "graphics", "elements", "a mapping", "missing"))

# ---- audio.yaml
case("audio-intro-jingle-missing", [("audio.yaml", "area_intro_jingle: intro_jingle\n", "")], ("audio.yaml", "tracks:", "area_intro_jingle", "a non-empty string", "missing"))
case("audio-title-music-missing", [("audio.yaml", "title_music: title_theme\n", "")], ("audio.yaml", "tracks:", "title_music", "a non-empty string", "missing"))
case("audio-title-music-unknown", [("audio.yaml", "title_music: title_theme", "title_music: silence")],
     ("audio.yaml", "title_music", "title_music", "the name of a music or jingle track defined in audio.yaml", '"silence"'))
case("audio-priority-high", [("audio.yaml", "priority: 3", "priority: 8")], ("audio.yaml", "priority: 8", "sounds[shot].priority", "an integer from 0 to 7", "8"))
case("audio-priority-missing", [("audio.yaml", ", priority: 5}", "}")], ("audio.yaml", "name: click", "sounds[click].priority", "an integer from 0 to 7", "missing"))
case("audio-track-name-twice", [("audio.yaml", "  - {name: item_jingle, file: audio/item.txt}\n", "  - {name: item_jingle, file: audio/item.txt}\n  - {name: title_theme, file: audio/x.txt}\n")],
     ("audio.yaml", ("name: title_theme", 2), "tracks[title_theme].name", "a music or jingle track name that appears once", '"title_theme", already defined in config/audio.yaml:{L:name: title_theme}'))
case("audio-event-sound-unknown", [("audio.yaml", "weapon_fire: shot", "weapon_fire: bang")],
     ("audio.yaml", "weapon_fire", "events.weapon_fire", "the name of a sound effect defined in audio.yaml", '"bang"'))
case("audio-event-unknown", [("audio.yaml", "  weapon_fire: shot\n", "  jump: shot\n")],
     ("audio.yaml", "jump:", "events.jump", "a field that this record declares (weapon_fire, melee_swing, item_collect, extra_life, damage, death, ability_acquired, boss_defeat, insufficient_ammo, grapple, grapple_miss, blocked, enemy_hit, enemy_death, boss_hit, boss_death, levitate, thaw, lava_fireball, enemy_fire)", 'the key "jump"'))
case("audio-low-health-threshold-high", [("audio.yaml", "threshold_percent: 25", "threshold_percent: 100")],
     ("audio.yaml", "threshold_percent", "low_health.threshold_percent", "an integer from 1 to 99", "100"))
case("audio-file-missing", [("audio.yaml", "- {name: title_theme, file: audio/title.txt}", "- {name: title_theme}")],
     ("audio.yaml", "- {name: title_theme}", "tracks[title_theme].file", "a non-empty string", "missing"))

# ---- text.yaml
case("text-title-missing", [("text.yaml", "title: SAMPLE GAME\n", "")], ("text.yaml", "story", "title", "a non-empty string", "missing"))
case("text-ready-missing", [("text.yaml", "ready: GET READY\n", "")], ("text.yaml", "title", "ready", "a non-empty string", "missing"))
case("text-game-over-missing", [("text.yaml", "game_over: GAME OVER\n", "")], ("text.yaml", "title", "game_over", "a non-empty string", "missing"))
case("text-continue-missing", [("text.yaml", "continue: CONTINUE\n", "")], ("text.yaml", "title", "continue", "a non-empty string", "missing"))
case("text-end-missing", [("text.yaml", "end: END\n", "")], ("text.yaml", "title", "end", "a non-empty string", "missing"))
case("physics-idle-high", [("physics.yaml", None, "title_idle_frames: 3601\n")], ("physics.yaml", "title_idle", "title_idle_frames", "an integer from 300 to 3600", "3601"))
case("physics-scroll-step-low", [("physics.yaml", None, "story_scroll_step: 0\n")], ("physics.yaml", "story_scroll", "story_scroll_step", "an integer from 1 to 8", "0"))
case("physics-scroll-step-high", [("physics.yaml", None, "story_scroll_step: 9\n")], ("physics.yaml", "story_scroll", "story_scroll_step", "an integer from 1 to 8", "9"))
case("physics-ready-low", [("physics.yaml", None, "ready_frames: 59\n")], ("physics.yaml", "ready_frames", "ready_frames", "an integer from 60 to 600", "59"))
case("physics-game-over-low", [("physics.yaml", None, "game_over_frames: 59\n")], ("physics.yaml", "game_over_frames", "game_over_frames", "an integer from 60 to 600", "59"))
case("physics-game-over-high", [("physics.yaml", None, "game_over_frames: 601\n")], ("physics.yaml", "game_over_frames", "game_over_frames", "an integer from 60 to 600", "601"))
case("text-empty-string", [("text.yaml", "ready: GET READY", "ready: ''")], ("text.yaml", "ready", "ready", "a non-empty string", '""'))
case("text-area-name-unknown-area", [("text.yaml", "  Frontier Town: FRONTIER TOWN\n", "  Frontier Town: FRONTIER TOWN\n  Desert: DESERT\n")],
     ("text.yaml", "Desert", "areas.Desert", "the name of an Area defined in areas.yaml", '"Desert"'))
case("text-area-name-missing", [("text.yaml", "areas:\n  Frontier Town: FRONTIER TOWN\n", "areas: {}\n")],
     ("areas.yaml", "name: Frontier Town", "areas[Frontier Town].name", "an Area name that has an entry under areas in text.yaml", '"Frontier Town"'))
case("text-string-key-invalid", [("text.yaml", "  msg.extra_skill: EXTRA SKILL\n", "  \"bad key!\": EXTRA SKILL\n")],
     ("text.yaml", "bad key", "strings.bad key!", "a key of letters, digits, underscores and dots", '"bad key!"'),
     ("abilities.yaml", "message: msg.extra_skill", "abilities[Extra_Skill].message", "the name of a text string defined in text.yaml", '"msg.extra_skill"'))
case("text-string-empty", [("text.yaml", "  msg.extra_skill: EXTRA SKILL\n", "  msg.extra_skill: ''\n")], ("text.yaml", "msg.extra_skill", "strings.msg.extra_skill", "a non-empty string", '""'))
case("text-menu-label-not-string", [("text.yaml", "areas:", "menu: {new_game: 5}\nareas:")], ("text.yaml", "menu:", "menu.new_game", "a non-empty string", "5"))


@pytest.mark.parametrize("edits,add,expected", CASES)
def test_invalid_config_gives_the_exact_error(tmp_path, edits, add, expected):
    project, texts = make_project(tmp_path, edits, add)
    _ctx, errors = run_load(project)
    assert errors == [message(texts, *e) for e in expected]


# ------------------------------------------------------------------------------------------------ valid files

BOUNDARY = [
    ("starting_state.yaml", "lives: 3", "lives: 1"), ("starting_state.yaml", "lives: 3", "lives: 9"),
    ("starting_state.yaml", "max_health: 50", "max_health: 1"), ("starting_state.yaml", "max_health: 50", "max_health: 255"),
    ("starting_state.yaml", "entry_x: 24", "entry_x: 0"), ("starting_state.yaml", "entry_x: 24", "entry_x: 65535"),
    ("physics.yaml", "random_seed: 44257", "random_seed: 1"), ("physics.yaml", "random_seed: 44257", "random_seed: 65535"),
    ("physics.yaml", "area_intro_frames: 180", "area_intro_frames: 60"), ("physics.yaml", "area_intro_frames: 180", "area_intro_frames: 600"),
    ("physics.yaml", None, "title_idle_frames: 300\n"), ("physics.yaml", None, "title_idle_frames: 3600\n"),
    ("physics.yaml", None, "story_scroll_step: 1\n"), ("physics.yaml", None, "story_scroll_step: 8\n"),
    ("physics.yaml", None, "game_over_frames: 60\n"), ("physics.yaml", None, "game_over_frames: 600\n"),
    ("physics.yaml", None, "drop_lifetime: 65535\n"), ("physics.yaml", "bosses: 12", "bosses: 0"), ("physics.yaml", "bosses: 12", "bosses: 64"),
    ("abilities.yaml", "id: 0", "id: 15"), ("abilities.yaml", "count: 1", "count: 4"),
    ("sprites.yaml", "width: 14, height: 8", "width: 64, height: 64"), ("sprites.yaml", "width: 14, height: 8", "width: 1, height: 1"),
    ("sprites.yaml", "offset_x: 1, offset_y: 0", "offset_x: -64, offset_y: 64"),
    ("sprites.yaml", "frame_width: 4", "frame_width: 8"), ("sprites.yaml", "{frame: 3, duration: 6}", "{frame: 3, duration: 255}"),
    ("sprites.yaml", "hitbox: {width: 10, height: 24, offset_x: 3, offset_y: 8}", "hitbox: {width: 4, height: 8, offset_x: 0, offset_y: 0}"),
    ("sprites.yaml", "hitbox: {width: 10, height: 24, offset_x: 3, offset_y: 8}", "hitbox: {width: 16, height: 32, offset_x: 16, offset_y: 32}"),
    ("areas.yaml", "- [1, 17, 33]", "- [0, 0, 0]"), ("areas.yaml", "- [1, 17, 33]", "- [63, 63, 63]"), ("areas.yaml", "backdrop: 15", "backdrop: 63"),
    ("projectiles.yaml", "speed: 24", "speed: 1"), ("projectiles.yaml", "speed: 48", "speed: 127"),     # task 13A.8: the low end is the grenade (a Special_Item projectile); the Temporary_Weapon bullet needs a range of 256 pixels (R23.47)
   
    ("projectiles.yaml", "radius: 2", "radius: 4"), ("projectiles.yaml", "radius: 2", "radius: 1"), ("projectiles.yaml", "gravity: 4", "gravity: 16"),
    ("projectiles.yaml", "lift: 20", "lift: 127"), ("projectiles.yaml", "detonation: {fuse: 60", "lifetime: 255\n    detonation: {fuse: 255"),   # a fuse is at most the lifetime (R23.40)
   
    ("weapons.yaml", "damage: 2", "damage: 255"), ("weapons.yaml", "damage: 2", "damage: 1"), ("weapons.yaml", "item_ammo_start: 3", "item_ammo_start: 9"),
    ("weapons.yaml", "item_ammo_start: 3", "item_ammo_start: 0"), ("weapons.yaml", "item_ammo_max: 9", "item_ammo_max: 255"),
    ("weapons.yaml", "range: 64", "range: 16"), ("weapons.yaml", "range: 64", "range: 128"), ("weapons.yaml", "pull_speed: 4.0", "pull_speed: 1.0"),
    ("weapons.yaml", "pull_speed: 4.0", "pull_speed: 8.0"), ("weapons.yaml", "count: 3", "count: 5"), ("weapons.yaml", "angle_step: 2", "angle_step: 8"),
    ("weapons.yaml", "    seconds: 20\n    max: 60\n", "    seconds: 99\n    max: 99\n"),   # a limit is at most max (R23.18)
    ("weapons.yaml", "    uses: 10\n    max: 30\n", "    uses: 255\n    max: 255\n"),
    ("items.yaml", "amount: 10", "amount: 255"),
    ("enemies.yaml", "health: 3", "health: 255"), ("enemies.yaml", "range: 10", "range: 32"), ("enemies.yaml", "range: 10", "range: 1"),
    ("enemies.yaml", "gravity: 0.25", "gravity: 0.0625"), ("enemies.yaml", "gravity: 0.25", "gravity: 1.0"),
    ("enemies.yaml", "terminal_fall_velocity: 6.0", "terminal_fall_velocity: 16.0"), ("enemies.yaml", "terminal_fall_velocity: 6.0", "terminal_fall_velocity: 1.0"),
    ("enemies.yaml", "probability: 25", "probability: 100"), ("enemies.yaml", "armor: 1", "armor: 3"), ("enemies.yaml", "jump_height: 24", "jump_height: 96"),
    ("bosses.yaml", "jump_height: 48", "jump_height: 96"), ("bosses.yaml", "jump_height: 48", "jump_height: 8"), ("bosses.yaml", "speed: 24", "speed: 64"),
    ("hud.yaml", "x: 6, y: 2, width: 6", "x: 31, y: 2, width: 1"), ("hud.yaml", "flash_interval_frames: 4", "flash_interval_frames: 15"),
    ("hud.yaml", "x: 6, y: 2, width: 6, height: 1, tile: 48", "x: 6, y: 2, width: 1, height: 1, tile: 119"), ("hud.yaml", "x: 23, y: 2, tile: 10", "x: 23, y: 2, width: 1, height: 1, tile: 10"),
    ("hud.yaml", "x: 23, y: 2, tile: 10", "x: 23, y: 2, width: 2, height: 2, tile: 10"), ("hud.yaml", "{weapon: lasso, tile: 30}", "{weapon: lasso, tile: 0}"), ("hud.yaml", "{weapon: lasso, tile: 30}", "{weapon: lasso, tile: 102}"),
    ("audio.yaml", "priority: 3", "priority: 0"), ("audio.yaml", "priority: 3", "priority: 7"), ("audio.yaml", "threshold_percent: 25", "threshold_percent: 99"),
    ("physics.yaml", None, "spawn_grace: 0\n"), ("physics.yaml", None, "spawn_grace: 255\n"),                                          # R29.3: the ends of the Spawn_Grace range
    ("enemies.yaml", "health: 3", "health: 3\n    spawn_grace: 0"), ("enemies.yaml", "health: 3", "health: 3\n    spawn_grace: 255"),
]


HUD_METER = "  weapon_meter:\n    x: 3\n    y: 3\n    width: 2\n    height: 1\n    normal_color: 48\n    highlight_color: 22\n    flash_interval_frames: 4\n    flash_frames: 30\n"
@pytest.mark.parametrize("edit", BOUNDARY, ids=[f"{e[0]}:{(e[2] or '').strip()[:40]}" for e in BOUNDARY])
def test_value_on_a_range_boundary_is_accepted(tmp_path, edit):
    # max_health 255 needs 51 segments of 5 (decision 10 of hud-13-1: at most the bar width, 10): the same test makes a segment 26
    extra = [("hud.yaml", "width: 10, height: 1, segment_size: 5", "width: 10, height: 1, segment_size: 26")] if edit[2] == "max_health: 255" else []
    if edit[0] == "weapons.yaml" and "255" in edit[2] and ("item_ammo_max" in edit[2] or "uses" in edit[2]):      # task 13A.12: the Weapon_Meter shows at most 99 (test_hud.py), so the schema's range ends are tried without the meter
        extra = [("hud.yaml", HUD_METER, "")]
    project, _texts = make_project(tmp_path, [edit, *extra])
    _ctx, errors = run_load(project)
    assert errors == []


def test_valid_game_has_one_valid_file_of_every_schema(tmp_path):
    project, _texts = make_project(tmp_path)
    ctx, errors = run_load(project)
    assert errors == []
    assert sorted(ctx.models) == sorted(f"{s}.yaml" for s in STEMS)
    assert sorted(load_schemas().schemas) == STEMS


def test_every_schema_file_is_in_the_engine_schema_directory():
    names = sorted(p.name for p in SCHEMA_DIR.glob("*.schema.yaml"))
    assert names == [f"{s}.schema.yaml" for s in STEMS]


def test_schema_files_name_no_game_project():
    for path in SCHEMA_DIR.iterdir():
        text = path.read_text()
        assert "games/" not in text and "dust_and_iron" not in text


def test_split_file_adds_to_the_lists_of_the_main_file(tmp_path):
    more = "enemies:\n  - name: bat\n    archetype: Sine_Flyer\n    health: 1\n    contact_damage: 1\n    sprite: snake\n"
    project, _ = make_project(tmp_path, add={"enemies.more.yaml": more, "bosses.more.yaml": "bosses:\n" + _boss("caller", "Summoner", "    params: {minion: bat}\n")})
    ctx, errors = run_load(project)
    assert errors == []
    assert ctx.models["enemies.more.yaml"]["enemies"][0]["name"] == "bat"


# ------------------------------------------------------------------------------------------------ Archetype defaults (R7.7, R7.8, R7.9)

def models_of(tmp_path, edits=(), add=None):
    project, _ = make_project(tmp_path, edits, add)
    ctx, errors = run_load(project)
    assert errors == []
    return ctx.models


def test_omitted_archetype_parameters_get_the_documented_defaults(tmp_path):
    enemies = {e["name"]: e for e in models_of(tmp_path)["enemies.yaml"]["enemies"]}
    assert enemies["rattlesnake"]["params"] == {}
    assert enemies["outlaw"]["params"] == {"range": 10, "fire_interval": 45, "patrol": False}      # patrol omitted
    assert enemies["scorpion"]["params"] == {"jump_height": 24, "interval": 60, "horizontal_speed": 16, "toward_player": False}


def test_all_six_enemy_archetypes_get_their_defaults(tmp_path):
    names = {"Patrol": {}, "Shooter": {"range": 8, "fire_interval": 60, "patrol": False}, "Sine_Flyer": {"amplitude": 16, "period": 64},
             "Hopper": {"jump_height": 32, "interval": 60, "horizontal_speed": 16, "toward_player": False},
             "Dropper": {"trigger_width": 32, "fall_speed": 32},
             "Turret": {"interval": 90, "aim_mode": "aimed", "fixed_direction": "left"}}
    weapon = "    weapon: {kind: ranged, damage: 1, projectile: bullet}\n"
    text = "enemies:\n" + "".join(f"  - name: e_{a}\n    archetype: {a}\n    health: 1\n    contact_damage: 1\n    sprite: snake\n"
                                  + (weapon if a in ("Shooter", "Turret") else "") for a in names)
    models = models_of(tmp_path, add={"enemies.more.yaml": text})
    got = {e["archetype"]: e["params"] for e in models["enemies.more.yaml"]["enemies"]}
    assert got == names


def test_movement_class_and_hit_reaction_defaults_per_archetype(tmp_path):
    names = ["Patrol", "Sine_Flyer", "Hopper", "Dropper"]
    text = "enemies:\n" + "".join(f"  - name: e_{a}\n    archetype: {a}\n    health: 1\n    contact_damage: 1\n    sprite: snake\n" for a in names)
    text += "  - name: e_Turret\n    archetype: Turret\n    health: 1\n    contact_damage: 1\n    sprite: snake\n    weapon: {kind: ranged, damage: 1, projectile: bullet}\n"
    models = models_of(tmp_path, add={"enemies.more.yaml": text})
    got = {e["archetype"]: (e["movement_class"], e["solid_collision"], e["hit_reaction"]) for e in models["enemies.more.yaml"]["enemies"]}
    assert got == {"Patrol": ("grounded", True, "knockback"), "Sine_Flyer": ("flying", False, "knockback"), "Hopper": ("grounded", True, "knockback"),
                   "Dropper": ("flying", False, "knockback"),
                   "Turret": ("grounded", True, "none")}


def test_shared_enemy_parameters_get_their_defaults(tmp_path):
    e = models_of(tmp_path)["enemies.yaml"]["enemies"][0]
    assert (e["speed"], e["armor"], e["invulnerable"], e["knockback_distance"], e["knockback_speed"], e["stun_frames"]) == (16, 0, False, 8, 32, 30)
    assert e["drop"] == {"item": "heart", "probability": 25}


def test_melee_enemy_weapon_gets_its_defaults(tmp_path):
    edit = ("enemies.yaml", "    health: 3\n", "    weapon: {kind: melee, damage: 2, melee_hitbox: {width: 8, height: 8, offset_x: 0, offset_y: 0}}\n    health: 3\n")
    w = models_of(tmp_path, [edit])["enemies.yaml"]["enemies"][0]["weapon"]
    assert (w["reach"], w["startup_frames"], w["active_frames"], w["recovery_frames"]) == (8, 20, 6, 30)


def test_two_records_of_one_archetype_keep_their_own_parameters(tmp_path):
    text = ("enemies:\n  - {name: a, archetype: Hopper, params: {jump_height: 20}, health: 1, contact_damage: 1, sprite: snake}\n"
            "  - {name: b, archetype: Hopper, params: {jump_height: 90, interval: 15}, health: 1, contact_damage: 1, sprite: snake}\n")
    got = {e["name"]: e["params"] for e in models_of(tmp_path, add={"enemies.more.yaml": text})["enemies.more.yaml"]["enemies"]}
    assert got == {"a": {"jump_height": 20, "interval": 60, "horizontal_speed": 16, "toward_player": False},
                   "b": {"jump_height": 90, "interval": 15, "horizontal_speed": 16, "toward_player": False}}


def test_boss_archetype_defaults_and_boss_hit_reaction_default(tmp_path):
    names = {"Duelist": ("    params:\n      attacks:\n        - {projectile: bullet}\n", {"telegraph_frames": 40, "recovery_frames": 30}),
             "Arena_Hazard": ("    params: {hazard_type: falling_debris}\n", {"hazard_type": "falling_debris", "interval": 90, "active_duration": 60}),
             "Weak_Point": ("", {"offset_x": 0, "offset_y": -16, "size": 16, "exposed_duration": 60, "cycle_length": 180, "speed": 0}),
             "Segmented": ("", {"part_count": 4, "part_spacing": 16, "follow_lag": 4, "speed": 16}),
             "Summoner": ("    params: {minion: rattlesnake}\n", {"minion": "rattlesnake", "count": 3, "spawn_interval": 120})}
    text = "bosses:\n" + "".join(_boss(f"b_{a}", a, p) for a, (p, _d) in names.items())
    bosses = {b["archetype"]: b for b in models_of(tmp_path, add={"bosses.more.yaml": text})["bosses.more.yaml"]["bosses"]}
    for archetype, (_p, defaults) in names.items():
        got = bosses[archetype]["params"]
        assert all(got[k] == v for k, v in defaults.items()), archetype
    assert bosses["Duelist"]["params"]["attacks"][0]["duration"] == 20
    assert bosses["Weak_Point"]["hit_reaction"] == "none" and bosses["Weak_Point"]["title_card_frames"] == 120


def test_phase_runner_phase_gets_default_speed_and_attack_defaults(tmp_path):
    phases = models_of(tmp_path)["bosses.yaml"]["bosses"][0]["params"]["phases"]
    assert phases[0] == {"health_threshold": 20, "speed": 16}
    assert phases[1]["attack"]["params"] == {"jump_height": 48, "interval": 60, "horizontal_speed": 16, "toward_player": False}


def test_ability_archetype_defaults(tmp_path):
    abilities = {a["name"]: a for a in models_of(tmp_path)["abilities.yaml"]["abilities"]}
    assert abilities["Triple_Jump"]["params"] == {"count": 1}
    assert abilities["Dynamite"]["params"] == {}


def test_projectile_defaults_per_motion(tmp_path):
    text = "projectiles:\n  - {name: s, motion: straight, sprite: spark}\n  - {name: a, motion: arc, sprite: spark}\n"
    got = {p["name"]: p for p in models_of(tmp_path, add={"projectiles.more.yaml": text})["projectiles.more.yaml"]["projectiles"]}
    assert dict(got["s"]) == {"name": "s", "motion": "straight", "sprite": "spark", "speed": 32, "lifetime": 120}
    assert (got["a"]["gravity"], got["a"]["lift"]) == (4, 0) and "turn_rate" not in got["a"]


def test_weapon_defaults(tmp_path):
    m = models_of(tmp_path)["weapons.yaml"]
    pistol = m["main_weapons"][0]
    assert (pistol["armor_piercing"], pistol["fire_interval"]) == (0, 15)
    assert m["temporary_weapons"][2]["shot_pattern"] == {"count": 3, "angle_step": 2}
    item = m["special_items"][1]
    assert item["action"] == "weapon" and (item["weapon"]["startup_frames"], item["weapon"]["active_frames"], item["weapon"]["recovery_frames"]) == (2, 6, 8)
    assert item["weapon"]["swing_projectile"] == {"projectile": "bullet"}
    assert m["special_items"][2]["utility"] == {"archetype": "grapple", "range": 64, "pull_speed": 4.0, "miss_sfx": 0}
    assert m["special_items"][0]["item_ammo_max"] == 9


def test_detonation_defaults(tmp_path):
    text = "projectiles:\n  - {name: d, motion: straight, sprite: spark, detonation: {}}\n"
    d = models_of(tmp_path, add={"projectiles.more.yaml": text})["projectiles.more.yaml"]["projectiles"][0]["detonation"]
    assert d == {"fuse": 60, "radius": 2, "hurts_player": False}            # spell 3 part B (R62): hurts_player defaults to false; splash_damage has no default (the Weapon's damage)


def test_physics_text_start_and_item_defaults(tmp_path):
    m = models_of(tmp_path)
    physics = m["physics.yaml"]
    assert (physics["transition_speed"], physics["max_transition_frames"], physics["fade_frames"], physics["spawn_margin"], physics["despawn_margin"]) == (4, 64, 16, 2, 4)
    assert (physics["max_spawns_per_frame"], physics["drop_lifetime"], physics["drop_blink_period"], physics["boss_rotation_exemption"]) == (1, 480, 120, True)
    assert physics["spawn_grace"] == 25 and "spawn_grace" not in m["enemies.yaml"]["enemies"][0]            # R29.1: the default is 25 frames; an Enemy has none of its own unless it sets one (task 10.8a item 15)
    assert (physics["title_idle_frames"], physics["story_scroll_step"], physics["ready_frames"], physics["game_over_frames"]) == (900, 2, 180, 240)
    assert dict(physics["sprite_budget"]) == {"player": 8, "player_projectiles": 8, "bosses": 12, "enemies": 20, "enemy_projectiles": 8, "drops_items": 4, "effects": 4, "rope": 8}
    assert "gravity" in physics and "coyote_frames" not in physics            # Player physics defaults are task 7.1
    text = m["text.yaml"]
    assert text["menu"]["new_game"] == "NEW GAME"
    items = {i["name"]: i for i in m["items.yaml"]["items"]}
    assert items["heart"]["effect"] == "restore_health" and "autosave" not in items["heart"]
    assert m["hud.yaml"]["elements"]["weapon_meter"]["flash_threshold"] == 3 and m["hud.yaml"]["icons"][0]["width"] == 1 and m["hud.yaml"]["weapon_icons"][0] == {"weapon": "pistol", "tile": 16}
    assert m["connections.yaml"]["connections"][0]["one_way"] is False


def test_starting_state_defaults(tmp_path):
    text = "room: start\nentry_x: 1\nentry_y: 2\nmax_health: 9\nmain_weapon: short_blade\n"
    project, _ = make_project(tmp_path)
    (project / "config" / "starting_state.yaml").write_text(text)
    ctx, errors = run_load(project)
    assert errors == []
    s = ctx.models["starting_state.yaml"]
    assert (s["lives"], s["abilities"]) == (3, [])


# ------------------------------------------------------------------------------------------------ whole-build behaviour

def test_every_error_of_every_file_is_reported_together(tmp_path):
    edits = [("game.yaml", "title: Sample Game\n", ""), ("enemies.yaml", "health: 3", "health: 0"), ("hud.yaml", "x: 6, y: 2, width: 6", "x: 32, y: 2, width: 6"),
             ("projectiles.yaml", "sprite: spark", "sprite: sparkle")]
    project, texts = make_project(tmp_path, edits)
    _ctx, errors = run_load(project)
    assert errors == [message(texts, "enemies.yaml", "health: 0", "enemies[rattlesnake].health", "an integer from 1 to 255", "0"),
                      message(texts, "game.yaml", "id:", "title", "a non-empty string", "missing"),
                      message(texts, "hud.yaml", "player_label", "elements.player_label.x", "an integer from 0 to 31", "32"),
                      message(texts, "projectiles.yaml", "sprite: sparkle", "projectiles[bullet].sprite", SPRITE, '"sparkle"')]


def test_a_file_that_cannot_be_read_does_not_cause_missing_name_errors(tmp_path):
    project, texts = make_project(tmp_path, [("sprites.yaml", "sprites:\n", "sprites: [\n")])
    _ctx, errors = run_load(project)
    assert len(errors) == 1 and errors[0].startswith("config/sprites.yaml:") and ": syntax: expected valid YAML" in errors[0]


def test_a_file_with_a_schema_error_still_lets_other_names_resolve(tmp_path):
    project, texts = make_project(tmp_path, [("sprites.yaml", "frame_width: 4", "frame_width: 9")])
    _ctx, errors = run_load(project)
    assert len(errors) == 1 and "sprites[giant].frame_width" in errors[0]


def test_an_unknown_file_name_is_a_warning_not_an_error(tmp_path):
    project, _ = make_project(tmp_path, add={"notes.yaml": "a: 1\n", "game.extra.yaml": "a: 1\n", "hooks.yaml": "a: 1\n"})
    ctx, errors = run_load(project)
    assert errors == []
    shown = [w.format() for w in ctx.warnings]
    assert len(shown) == 2
    assert shown[0].startswith('warning: config/game.extra.yaml:1: file name: expected one of the Game_Config file names (')
    assert shown[0].endswith('found "game.extra.yaml", which has no Schema')
    assert 'found "notes.yaml", which has no Schema' in shown[1]
    assert set(FILES_WITHOUT_SCHEMA) == {"archetypes", "hooks"}


def test_errors_are_the_same_on_two_runs_and_name_no_host_path(tmp_path):
    edits = [("enemies.yaml", "health: 3", "health: 0"), ("hud.yaml", "x: 6, y: 2, width: 6", "x: 32, y: 2, width: 6")]
    first, _ = make_project(tmp_path / "a", edits)
    second, _ = make_project(tmp_path / "b", edits)
    a, b = run_load(first)[1], run_load(second)[1]
    assert a == b and not any(str(tmp_path) in e for e in a)


def test_failed_validation_writes_no_stage_list_and_no_rom(tmp_path, capsys):
    project, _ = make_project(tmp_path, [("enemies.yaml", "health: 3", "health: 0")])
    root = tmp_path / "build"
    assert build_project(project, root) == 1
    err = capsys.readouterr().err
    assert "build failed at stage 'load': 1 Config_Error" in err
    assert "config/enemies.yaml:" in err and "enemies[rattlesnake].health: expected an integer from 1 to 255, found 0" in err
    assert not (root / "game" / "stages.txt").exists() and not list(tmp_path.rglob("*.nes"))


def test_valid_game_builds(tmp_path, capsys):
    """The `load` stage (prepare and load) accepts the fixture. Its Rooms are too small for the pipeline stage of task 7.9, which checks Room
    sizes (the full build of a complete game is in test_build_command.py and test_rom_build.py), so only the first two stages run here."""
    project, _ = make_project(tmp_path)
    assert build_project(project, tmp_path / "build", STAGES[:2]) == 0
    assert (tmp_path / "build" / "game" / "stages.txt").read_text() == "prepare\nload\n"


def test_template_project_still_loads(tmp_path):
    """Since task 7.9, part B the template is a complete game: it passes every stage, not only the load stage."""
    assert build_project(REPO_ROOT / "games" / "template", tmp_path / "build") == 0


def test_a_project_with_no_config_files_has_nothing_to_validate():
    errors = ErrorList()
    assert validate_config({}, {}, errors) == {} and not errors.items


def test_schema_text_is_valid_yaml_for_the_loader():
    for path in SCHEMA_DIR.glob("*.schema.yaml"):
        errors = ErrorList()
        assert load_yaml_text(path.read_text(), path.name, errors) is not None and not errors.items, path.name


# ------------------------------------------------------------------------------------------------ the task guide

def test_the_samples_in_the_guide_are_the_fixture_files():
    """The guide shows one sample file of every type; each must be the file of the valid fixture, byte for byte."""
    guide = (REPO_ROOT / "docs" / "engineering-notes" / "task-06" / "6.3-schemas-and-validation.md").read_text()
    samples = dict(re.findall(r"### config/(\S+\.yaml)\n\n```yaml\n(.*?)\n```", guide, flags=re.S))
    assert sorted(samples) == sorted(f"{s}.yaml" for s in STEMS)
    for name, text in samples.items():
        assert text.rstrip() == (VALID / "config" / name).read_text().rstrip(), name
