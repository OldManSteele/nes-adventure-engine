"""The single documented build command (R2.3): `nesbuild build <project>`.

The build is a list of named stages (design 2.2). The runner runs them in order, prints each stage name, stops at the first
stage that fails, prints the stage name and the reason, and returns a non-zero exit status (R2.6). All output goes to
`build/<project>/` and nothing is written to the Engine directory or the Game_Project (R2.7, R1.5).

Task 7.9 (part A) adds `pipeline` (the Content_Pipeline stages and the bank packer, the generated C and the link inputs), `compile`
(cc65 and ca65), `link` (ld65 with the MMC3 configuration) and `rom` (the check of the image and the one `.nes` file, written last, so a
failing stage leaves no ROM, R2.6). The ROM is the view-only build of the Engine (`-D VIEWER`, engine/src/viewer.c).
The `load` stage reads every YAML and Tiled JSON file, checks every config file against its Schema (task 6.3, design 2.2
stage 2), collects every Config_Error of every file and raises them together (R4.10); a build with a
Config_Error writes no stage list and no ROM (R4.12)."""

from __future__ import annotations

import dataclasses
import hashlib
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Sequence

from .banks import PackResult, Table
from .diagnostics import ConfigError, ConfigErrors, ErrorList, LDict
from .spike import ENGINE, BuildError
from .tiledload import TiledRoom, load_tiled_map
from .tools import REPO_ROOT
from .schema import load_schemas
from .physics import format_report, report_from_models
from .validate import config_stem, validate_config
from .hud import check_hud_png
from .yamlload import load_yaml

PROJECT_DIRS = ("config", "maps", "graphics", "audio", "hooks")   # the Game_Project layout (R2.1)
DEFAULT_BUILD_ROOT = REPO_ROOT / "build"


def popup_in_use(ctx: "BuildContext") -> bool:
    """Task 15A.2 (R2.10): the game ROM links the Message_Popup (popup.c, popup_a.s and the IRQ chain of split.s, -D POPUP) whenever its content has an Ability or key item message or a Boss title card
    (the texts that message_text.used_texts finds); the probe (`--popup`) always links it. No other ROM does."""
    if not ctx.game:
        return False
    from .message_text import used_texts
    return ctx.popup or bool(used_texts(ctx.models)) or studies_in_use(ctx)       # task 28.9: the Teleport_Menu is a Message_Popup
@dataclass
class BuildContext:
    """What every stage can see. `out_dir` is the only place a stage may write."""
    project: Path
    out_dir: Path
    done: list[str] = field(default_factory=list)
    config: dict[str, LDict] = field(default_factory=dict)       # config/*.yaml by file name, filled by the load stage
    rooms: dict[str, TiledRoom] = field(default_factory=dict)    # maps/*.json by file stem, filled by the load stage
    models: dict[str, LDict] = field(default_factory=dict)       # config/*.yaml after the Schema check, defaults applied
    warnings: list[ConfigError] = field(default_factory=list)
    report_lines: list[str] = field(default_factory=list)       # the Physics_Report, printed after a successful build (R6.30)
    limit_report: object = None                                 # the LimitReport behind limit_lines (the compile stage fills the music size, task 13.4)
    limit_lines: list[str] = field(default_factory=list)        # the Limit_Report, printed after a successful build (R2.8, filled by the pipeline stage)
    rom_name: str = ""                                          # the ROM is build/<project>/<rom_name>.nes (the game `id`, else the project directory)
    tables: list[Table] = field(default_factory=list)           # the tables that the pipeline stage packed
    pack: PackResult | None = None
    rom_plan: object = None                                     # rom.RomPlan
    objects: list[Path] = field(default_factory=list)           # object files in link order, filled by the compile stage
    image: Path | None = None                                   # the linked image, filled by the link stage
    rom: Path | None = None                                     # the ROM, filled by the rom stage
    popup: bool = False                                         # task 15A.1 (`build --popup`): the probe's SELECT control only (-D POPUP_PROBE, task 15A.2); whether the popup is linked at all is popup_in_use(ctx); output goes to build/<project>-popup/
    game: bool = False                                          # task 14.1 (`build --game`): the game ROM, the flow ROM with the HUD and the OAM builder and the loop of game.c (-D GAME)
    playtest: bool = False                                      # build the playable stand-in demo (task 8.7, `build --playtest`) instead of the view-only ROM
    playtest_room: int | None = None                            # the Room index that the playable demo loads, found by the pipeline stage
    anim_tiles: bool = False                                    # task 13A.13 part C1: build the Tile_Animation demo (`build --anim-tiles`): the tour code base (its loop runs anim_tick), output in build/<project>-animtiles/
    tour: bool = False                                          # build the tour of task 9.6 (`build --tour`): the task 9 code with the main loop of tour.c
    combat: bool = False                                        # build the task 10.1 test ROM (`build --combat-probe`): the view-only ROM plus the weapon runtime and its probe
    combat_world: bool = False                                  # build the task 10.5 combined test ROM (`build --combat-world`): world and combat set as well; spawn.s in code bank 6
    hud: bool = False                                           # build the task 13.1 HUD demo (`build --hud`): the tour code base with -D HUD and the `hud` table (hud.hud_table) in the fixed bank
    hooks: bool = False                                         # task 13.6 (`build --hooks`, -D HOOKS): the --hud --boss-probe code base with the Game_Hooks: hooks/*.c in one code bank, generated hook_table.c and hook_table.h
    hook_list: list = field(default_factory=list)               # the registered Hook entries of config/hooks.yaml (every build checks them, task 13.6)
    message: bool = False                                       # task 13.5 part C: write the `strings` text table (message_text.s, message_text.h) and check the Title_Safe_Area of the texts in use (`build --message`, -D MESSAGES, task 13.5 part D: the --hud --boss-probe code base)
    boss_sprites: bool = False                                  # build the task 13.3 part E2 boss sprite demo (`build --boss-sprites`): hud, boss and sprites set, plus -D BOSS_SPRITES and the boss_sprite_table
    flow_sound: bool = False                                    # build the task 13.4 part E flow music ROM (`build --flow-sound`): the --flow ROM plus the Sound_Engine (converted tracks, -D FLOW_SOUND -D SOUND_EVENTS) and the music consumer of flow_demo
    sound: bool = False                                         # build the task 13.4 part C sound demo (`build --sound`): the tour code base with -D SOUND_EVENTS and the sound event code of engine/src/sound.inc
    sprites: bool = False                                       # build the task 13.3 sprite demo (`build --sprites`): the tour code base plus generated/sprite_budget.s and engine/src/oam_build.s
    boss: bool = False                                          # build the task 11.1 Boss test ROM (`build --boss-probe`): the combat ROM plus boss.c (-D BOSS) and the Boss probe operations
    flow: bool = False                                          # build the task 12.4 game flow test ROM (`build --flow`): the combat world ROM with the Boss and Items code and flow.c (-D FLOW)
    arena: bool = False                                         # build the task 10.7 arena demo (`build --arena`): tour and combat set; tour_run, playtest.c and spawn.s in code bank 6
    room_order: list[str] = field(default_factory=list)         # the Room names in Room index order, filled by the pipeline stage (the arena's pickup table keys on it)
    world: bool = False                                         # build the task 9 test ROM (task 9.1, `build --world-probe`): the view-only ROM plus the Camera and trigger code and its probe


Stage = tuple[str, Callable[[BuildContext], None]]


def hooks_stage(ctx: "BuildContext", errors: ErrorList) -> list:
    """Task 13.6 (R8.3, R8.8): read config/hooks.yaml if the project has one, check its entries and that every registered function is defined by a hooks/*.c file.
    Every Config_Error goes to `errors`, so a bad hook fails every build of the project, not only --hooks. Returns the Hook entries."""
    from .codegen import check_hook_functions, parse_hooks
    data = ctx.config.get("hooks.yaml")
    if data is None:
        return []
    hooks = parse_hooks(data, errors)
    sources = {p.name: p.read_text(encoding="utf-8", errors="replace") for p in sorted((ctx.project / "hooks").glob("*.c"))}
    check_hook_functions(hooks, sources, errors)
    ctx.hook_list = hooks
    return hooks
def gates_in_use(ctx: "BuildContext") -> bool:
    """Task 11.4 part B: -D GATES (the override list and the gate lookup of collide.s) only for a boss ROM of a project with Items whose Rooms hold an Ability_Gate; every other ROM keeps its bytes."""
    from .abilities import gate_placements
    from .weak import weak_count      # task 29 part C2: a weak region is an override region, so it also needs the override list
    return bool(ctx.boss and "items.yaml" in ctx.models and (any(gate_placements(r) for r in ctx.rooms.values()) or weak_count(ctx.models, ctx.rooms)))
def checkpoints_in_use(ctx: "BuildContext") -> bool:
    """Task 12.2: -D CHECKPOINTS (rload.c reads the Checkpoint of a Room into the Respawn_Location, fade.c keeps it over the Area entry) only for a ROM with the world code of a project whose Rooms hold a Checkpoint; every other ROM keeps its bytes."""
    return bool((ctx.world or ctx.tour) and any(p.kind == "Checkpoint" for r in ctx.rooms.values() for p in r.placements))
def slide_in_use(ctx: "BuildContext") -> bool:
    """Task 13A.9: -D SLIDE (the SLIDING state of physics.s and its users) only for a project with an Ability whose effect is `slide`; every other ROM keeps its bytes."""
    from .slide import slide_ability
    return slide_ability(ctx.models) is not None
def saves_in_use(ctx: "BuildContext") -> bool:
    """Task 15F.4: -D SAVES (save.c, save_a.s, the Save_Record writes and the title CONTINUE) and the battery bit of the iNES header: a project with `saves: true` in game.yaml. A ROM that is not a
    flow ROM ignores it (the view-only and test ROMs keep their header)."""
    from .saves import saves_on
    return saves_on(ctx.models)


def mana_in_use(ctx: "BuildContext") -> bool:
    """Task 28.6: -D MANA (the Mana pool of weapon.s, item.c, save.c and hud_a.s) only in the --game ROM of a project with a `mana` entry in game.yaml; every other ROM keeps its bytes."""
    from .mana import mana_of
    return bool(ctx.game and mana_of(ctx.models) is not None)
def studies_in_use(ctx: "BuildContext") -> bool:
    """Task 28.9: -D STUDIES (the Desk, the Teleport_Menu and the Study texts of the Message_Popup) only in the --game ROM of a project with `studies` in game.yaml or a `Desk` placement; every other ROM keeps its bytes."""
    from .studies import in_use
    return bool(ctx.game and in_use(ctx.models, getattr(ctx, "rooms", None) or {}))
def fireball_in_use(ctx: "BuildContext") -> bool:
    """Task 29.2 (R61): -D FIREBALL (the Fireball archetype of enemy_a.s, the hidden flag of combat.s and oam_build.s) only for a ROM with the Enemy code (the game ROM) of a project in which some Enemy uses the Fireball archetype; every other ROM keeps its bytes."""
    from .enemies import fireball_in_use as used
    return bool(ctx.game and used(ctx.models))
def platform_in_use(ctx: "BuildContext") -> bool:
    """R65 (moving platforms): -D PLATFORM (platform_a.s, the Platform update, and freeze_a.s in code bank 11 as the solid-from-above box of the Player's collision) only in the --game ROM of a project
    in which some Enemy uses the Platform archetype; every other ROM keeps its bytes."""
    from .enemies import platform_in_use as used
    return bool(ctx.game and used(ctx.models))
def splash_in_use(ctx: "BuildContext") -> bool:
    """Task 30 part B1 (R62): -D SPLASH only in the --game ROM of a project in which some projectile detonation sets `splash_damage` or `hurts_player`; every other ROM keeps its bytes."""
    from .sprites import splash_in_use as used
    return bool(ctx.game and used(ctx.models))
def stun_in_use(ctx: "BuildContext") -> bool:
    """Task 29.2 spell 4 (R64.7): -D STUN (the stun of combat.s, the burst start of proj.s) only in the --game ROM of a project in which some Weapon has `stuns`; every other ROM keeps its bytes."""
    from .weapons import _sections
    if not ctx.game:
        return False
    mains, specials, temps = _sections(ctx.models)
    weapons = [w for _f, w in mains + temps] + [s.get("weapon") or {} for _f, s in specials]
    return any(w.get("stuns") for w in weapons)
def weak_in_use(ctx: "BuildContext") -> bool:
    """Task 29 part C2 (R63.6): -D WEAK only in the --game ROM of a project with at least one weak region in its Room maps; every other ROM keeps its bytes."""
    from .weak import weak_count
    return bool(ctx.game and weak_count(ctx.models, getattr(ctx, "rooms", None) or {}))
def ladder_in_use(ctx: "BuildContext") -> bool:
    """Task 18.3 (R20): -D LADDER (the Ladder_Top of physics.s and the climb of ladder_a.s) only in the --game ROM of a project whose Metatile_Table has a ladder Metatile; every other ROM keeps its bytes."""
    from .ladder import in_use
    return bool(ctx.game) and in_use(ctx.models)
def freeze_in_use(ctx: "BuildContext") -> bool:
    """Task 29.2 part B (R60.8): -D FREEZE (the freezing hit of combat.s, the frozen tick of enemy_a.s, the frozen palette of oam_build.s) only in the --game ROM of a project in which some Weapon has `freezes: true`
    or some Enemy has a `freeze` entry; every other ROM keeps its bytes."""
    from .enemies import freeze_in_use as used
    return bool(ctx.game and used(ctx.models))
def game_sounds_in_use(ctx: "BuildContext") -> bool:
    """Task 29.2 sounds (R46.13): -D GAME_SOUNDS (the sound hooks of combat.s, weapon.s, physics.s and enemy_a.s for the events enemy_hit, enemy_death, boss_hit, boss_death, levitate, thaw, lava_fireball and enemy_fire and the
    per-Weapon fire and hit sounds) only in the --game ROM of a project that names one of them; every other ROM keeps its bytes."""
    from .audio_events import game_sounds_in_use as used
    return bool(ctx.game and used(ctx.models))
def nomelee_in_use(ctx: "BuildContext") -> bool:
    """-D NOMELEE (combat.s: no Melee_Hitbox and no swing_step, which frees code bank 0 for the slide) only in the --game ROM of a project with a slide Ability and no melee Weapon; every other ROM keeps its bytes."""
    from .weapons import _sections
    if not (ctx.game and slide_in_use(ctx)):
        return False
    mains, specials, temps = _sections(ctx.models)
    weapons = [w for _f, w in mains + temps] + [s.get("weapon") or {} for _f, s in specials]
    return not any(w.get("kind") == "melee" for w in weapons)
def patrol_turn_in_use(ctx: "BuildContext") -> bool:
    """Task 31.7: -D PATROL_TURN (enemy_a.s patrol_wall: a walking Enemy that turns at a wall moves by 2 * offset_x + width so that its mirrored hitbox is flush with the wall) only in the --game ROM of a
    project in which some Patrol or Shooter Enemy has a Sprite whose hitbox is not symmetric about x (2 * offset_x + width not 0); every other ROM keeps its bytes."""
    if not ctx.game:
        return False
    boxes = {s.get("name"): s.get("hitbox") or {} for s in (ctx.models.get("sprites.yaml") or {}).get("sprites") or []}
    for e in (ctx.models.get("enemies.yaml") or {}).get("enemies") or []:
        h = boxes.get(e.get("sprite")) or {}
        if e.get("archetype") in ("Patrol", "Shooter") and h and 2 * int(h.get("offset_x", 0)) + int(h.get("width", 0)) != 0:
            return True
    return False
def cast_pose_in_use(ctx: "BuildContext") -> bool:
    """-D CAST_POSE (oam_build.s: the Player plays its attack Animation for 8 frames after a ranged Weapon fires) only in the --game ROM of a project whose Player Sprite_Definition (game.yaml player_sprite)
    defines an Animation named `attack`; every other ROM keeps its bytes."""
    if not ctx.game:
        return False
    player = (ctx.models.get("game.yaml") or {}).get("player_sprite")
    for s in (ctx.models.get("sprites.yaml") or {}).get("sprites") or []:
        if s.get("name") == player:
            return any(a.get("name") == "attack" for a in s.get("animations") or [])
    return False
def levitate_in_use(ctx: "BuildContext") -> bool:
    """Task 28.8: -D LEVITATE (the hover of physics.s and its users) only for a project with an Ability whose effect is `levitate`; every other ROM keeps its bytes."""
    from .levitate import levitate_ability
    return levitate_ability(ctx.models) is not None
def drift_in_use(ctx: "BuildContext") -> bool:
    """Task 13B.6: -D DRIFT (the drift of physics.s, enemy_a.s and world.s) only for a project with a Metatile that has a `drift`; every other ROM keeps its bytes."""
    from .drift import in_use
    return in_use(ctx.models)
def hud_bg_in_use(ctx: "BuildContext") -> bool:
    """-D HUD_BG (rload.c draws the band from the `hud_bg` table): a --hud ROM whose hud.yaml has a `background`; every other ROM keeps its bytes."""
    return bool(ctx.hud and (ctx.models.get("hud.yaml") or {}).get("background"))
def hud_spells_in_use(ctx: "BuildContext") -> bool:
    """-D HUD_SPELLS (hud_a.s: the spell bar): a --hud ROM whose weapon_icon has `pulse_frames`; every other ROM keeps its bytes."""
    return bool(ctx.hud and "pulse_frames" in (((ctx.models.get("hud.yaml") or {}).get("elements") or {}).get("weapon_icon") or {}))
def hud_fill_in_use(ctx: "BuildContext") -> bool:
    """Task 31.2: -D HUD_FILL (the fine-grained fill of hud_a.s and hud_fill_a.s in code bank 11) in the --game ROM (bank 11 and the bank trampoline are the game ROM's) whose hud.yaml has a `partial_fill` bar or a `levitate_bar`; every other ROM keeps its bytes."""
    from .hud import partial_in_use
    return bool(ctx.game and partial_in_use(ctx.models))
def levitate_bar_in_use(ctx: "BuildContext") -> bool:
    """Task 31.2: -D LEVITATE_BAR (the Levitate bar of hud_a.s and its `hud_lev_table`) in the --game ROM of a project with a `levitate_bar` element and a levitate Ability; every other ROM keeps its bytes."""
    from .hud import levitate_bar
    return bool(ctx.game and levitate_bar(ctx.models) is not None and levitate_in_use(ctx))
def behind_in_use(ctx: "BuildContext") -> bool:
    """-D BEHIND (oam_build.s: the Player's Sprites behind the background over a `behind` Metatile) only for a project with such a Metatile; every other ROM keeps its bytes."""
    from .metatiles import behind_in_use as used
    return used(ctx.models)
def room_palettes_in_use(ctx: "BuildContext") -> bool:
    """Task 29.3 (R10.32): -D ROOM_PALETTES and the room palette tables in every ROM of a project with `room_palettes` in areas.yaml; every other ROM keeps its bytes."""
    from .room_palettes import in_use
    return in_use(ctx.models)
def env_in_use(ctx: "BuildContext") -> bool:
    """Task 13A.10: -D ENV (env.c, code bank 7: the Environments of areas.yaml, R10.26) only in the --flow ROM of a project that defines at least one Environment; every other ROM keeps its bytes.
    Task 14.1: the --game ROM (which is also a flow ROM) is named here as well; flow_frame calls env_frame once a pass in the PLAY phase."""
    from .environment import has_environments
    return bool((ctx.flow or ctx.game) and has_environments(ctx.models))
def _inside(path: Path, parent: Path) -> bool:
    return path == parent or parent in path.parents


def stage_prepare(ctx: BuildContext) -> None:
    """Check that the output directory is outside the Engine and the Game_Project, then create it (R2.7, R1.5)."""
    if not ctx.project.is_dir():
        raise BuildError("prepare", f"{ctx.project}: not a directory")
    for forbidden, what in ((ENGINE.resolve(), "the Engine directory"), (ctx.project, "the Game_Project directory")):
        if _inside(ctx.out_dir, forbidden):
            raise BuildError("prepare", f"output directory {ctx.out_dir} is inside {what} {forbidden}")
    ctx.out_dir.mkdir(parents=True, exist_ok=True)
    for stale in ctx.out_dir.glob("*.nes"):       # a failing build must leave no ROM, not even the one of an earlier build (R2.6)
        stale.unlink()


def stage_load(ctx: BuildContext) -> None:
    """Check the Game_Project layout (R2.1), then read every `config/*.yaml` and `maps/*.json` (R3.1, R3.3, R3.4) and check
    each config file against its Schema, with the duplicate and reference checks across files (task 6.3; R4.1, R4.4, R4.5).

    Files are read in sorted order (R2.3 determinism). Every syntax error and every structure error of every file is
    collected, and the stage fails once, at the end, with all of them (R4.10, R4.3)."""
    missing = [d for d in PROJECT_DIRS if not (ctx.project / d).is_dir()]
    if missing:
        raise BuildError("load", f"{ctx.project}: missing directories: {', '.join(missing)}")
    errors = ErrorList()
    for path in sorted((ctx.project / "config").glob("*.yaml")):
        data = load_yaml(path, ctx.project, errors)
        if data is not None:
            ctx.config[path.name] = data
    for path in sorted((ctx.project / "maps").glob("*.json")):
        room = load_tiled_map(path, ctx.project, errors)
        if room is not None:
            ctx.rooms[path.stem] = room
    unreadable = bool(errors.errors)     # a file that cannot be read has no definitions, so names would be reported missing
    ctx.models = validate_config(ctx.config, ctx.rooms, errors, resolve=not unreadable)
    if not errors.errors:
        check_hud_png(ctx.project, ctx.models, errors)      # R45.22, R45.28: the Tiles of the HUD PNG
        from . import audio_events
        audio_events.check_audio_files(ctx.models, ctx.project, errors)      # R46.7: an audio file that does not exist
    ctx.warnings.extend(errors.warnings)
    if errors.errors:
        ctx.config.clear()
        ctx.rooms.clear()
        ctx.models = {}
        raise ConfigErrors("load", errors.errors)
    stems = {n: config_stem(n, load_schemas()) for n in ctx.models}
    report = report_from_models(ctx.models, stems)
    if report is not None:
        ctx.report_lines = format_report(report)


REQUIRED_FOR_ROM = ("areas.yaml", "metatiles.yaml")      # config files that the ROM stages cannot do without


PLAYTEST_ROOM_NAME = "hub"


def playtest_room_index(ctx: BuildContext, order: Sequence[str], sprites) -> int:
    """The Room the playable demo loads (task 8.7): the Room named `hub` when it is Non_Scrolling, else the first Non_Scrolling Room (the demo has
    no Camera). The demo also needs the Player's Sprite_Definition and its sheet, because it reads the Player_Hitbox from the `sprite_table`."""
    player = (ctx.models.get("game.yaml") or {}).get("player_sprite")
    if sprites is None or player not in sprites.sprite_index:
        raise BuildError("pipeline", "the playtest ROM needs the Player's Sprite_Definition (game.yaml player_sprite) and the sprite sheets of config/sprites.yaml: "
                                     "it reads the Player_Hitbox from the sprite_table")
    flat = [n for n in order if ctx.rooms[n].room_type == "Non_Scrolling"]
    if not flat:
        raise BuildError("pipeline", "the playtest ROM needs a Non_Scrolling Room (it has no Camera), and the project has none")
    return list(order).index(PLAYTEST_ROOM_NAME if PLAYTEST_ROOM_NAME in flat else flat[0])


def stage_pipeline(ctx: BuildContext) -> None:
    """The Content_Pipeline (design 2.2): Rooms and the Metatile_Table (7.2), Flag_Index values (7.5), Area palettes and tileset CHR (7.3),
    sprites (7.8, when the sheets exist), the bank packer, the map and symbol files (7.4), the generated C (7.6) and the Limit_Report
    (7.7). It writes the inputs of the compile and link stages to the output directory; every Config_Error of the stage is collected."""
    from . import rom as romlib
    from .banks import format_map, format_symbols, pack, tables_from_pipeline
    from .codegen import generate, write_generated
    from .flags import assign_flags
    from .limits import compute_report, format_report as format_limits, load_measurements
    from .palettes import area_animation, area_tileset_chr, areas_from_models, with_animation
    from .rooms import build_rooms
    from .sprites import build_sprites, read_sprite_defs, sheets_present
    missing = [f"config/{n}" for n in REQUIRED_FOR_ROM if n not in ctx.models]
    if not ctx.rooms:
        missing.append("maps/*.json (at least one Room)")
    if ctx.flow and "items.yaml" not in ctx.models:
        missing.append("config/items.yaml (the flow ROM links the Items code: lives and the extra life Item)")
    if missing:
        raise BuildError("pipeline", "the ROM needs " + ", ".join(missing) + " (the file is missing)")
    stems = {n: config_stem(n, load_schemas()) for n in ctx.models}
    errors = ErrorList()
    data = build_rooms(ctx.models, stems, ctx.rooms, errors, ctx.combat or (ctx.hud and ctx.boss), ctx.game)     # part F: the --hud --boss-probe ROM has the Boss section too
    ctx.warnings.extend(errors.warnings)     # the Room checks (R11.21, R10.22 and the rest) warn through this list
    seen = len(errors.warnings)
    if data is None:
        raise ConfigErrors("pipeline", errors.errors)
    order = sorted(data.room_index, key=data.room_index.get)
    ctx.room_order = list(order)
    flags = assign_flags(ctx.rooms, order, errors)
    areas = areas_from_models(ctx.models)
    area_chr = [area_tileset_chr(ctx.project / a["tileset"], ctx.project, errors) for a in ctx.models["areas.yaml"]["areas"]]
    animation = []      # task 13A.13: (frame count, frame_time) of each Area; an animated Area's CHR table holds the tileset (2 banks) and the frames
    for i, a in enumerate(ctx.models["areas.yaml"]["areas"]):
        frames = area_animation(a, ctx.project, area_chr[i], errors)
        if frames and area_chr[i] is not None:
            area_chr[i] = with_animation(area_chr[i], frames)
            animation.append((1 + len(frames), a["tile_animation"]["frame_time"]))
        else:
            animation.append((1, 0))
    sprites = None
    if read_sprite_defs(ctx.models) and sheets_present(ctx.models, ctx.project):
        sprites = build_sprites(ctx.project, ctx.models, ctx.rooms, errors, ctx.message, ctx.game)
    if ctx.game:                # a game is played by people: a Door must have a picture (rooms.py warn_hidden_doors)
        from .rooms import warn_hidden_doors
        warn_hidden_doors(ctx.rooms, errors)
        from .bosses import warn_boss_boxes
        warn_boss_boxes(ctx.models, errors)
    ctx.warnings.extend(errors.warnings[seen:])
    if errors.errors or flags is None:
        raise ConfigErrors("pipeline", errors.errors)
    if room_palettes_in_use(ctx):       # task 29.3 (R10.32): the room palette sets after the Areas' records in area_table, and the record of each Room
        from .room_palettes import TABLE, tables as room_palette_tables
        extra, per_room = room_palette_tables(ctx.models, ctx.rooms)
        areas = areas + extra
    tables = tables_from_pipeline(data, areas, area_chr, animation) + (sprites.tables() if sprites is not None else [])
    if room_palettes_in_use(ctx):
        tables.append(Table(TABLE, per_room, "fixed", "config/areas.yaml"))
    if ctx.game:        # task 14.1: the palette (0 to 3) of every Metatile as a ROM table in the fixed bank, for stream.s (viewer_mt.s mt_pal); the other ROMs keep the RAM copy that rload.c fills (mt_pal_ram)
        props = data.metatile_table[1024:1280]
        tables.append(Table("mt_pal_table", bytes((p >> 3) & 3 for p in props).ljust(256, b"\0"), "fixed", "config/metatiles.yaml"))
    if (ctx.boss_sprites or ctx.game) and sprites is not None:    # task 13.3 part E2 (task 14.1: the game ROM too): the Sprite_Definition index of each Boss, for the OAM builder (the boss_table row has none); the boss sprite ROM only
        from .bosses import emit_boss_sprite_table
        tables.append(Table("boss_sprite_table", emit_boss_sprite_table(ctx.models, sprites.sprite_index, ctx.game), "fixed", "config/bosses.yaml"))
    if ctx.combat:
        if sprites is None:
            raise BuildError("pipeline", "the combat ROM needs the sprite sheets of config/sprites.yaml: the weapon tables are built with the sprites")
        tables += sprites.combat_tables()
    if ctx.hud:         # task 13.1 part C1: the `hud` table of config/hud.yaml, in the --hud ROM only (every other ROM keeps its bytes)
        from . import hud as hudlib
        tables.append(Table("hud_table", hudlib.hud_table(ctx.models), "fixed", hudlib.FILE))
        tables.append(Table("hud_wicons", hudlib.weapon_icon_table(ctx.models) or bytes([hudlib.NO_TILE]), "fixed", hudlib.FILE))     # task 13A.12: the weapon icon Tile of each weapon_table row, then of each temp_weapon_table row (0xFF = none)
        if hud_spells_in_use(ctx):      # the spell bar (2026-12): the column of each weapon's icon
            tables.append(Table("hud_wslot", hudlib.spell_slot_table(ctx.models) or bytes([hudlib.NO_TILE]), "fixed", hudlib.FILE))
        if hud_bg_in_use(ctx):          # the parchment HUD (2026-12): the picture of the band, drawn by the Room load
            bg_errors = ErrorList()
            bg = hudlib.background_table(ctx.project, ctx.models, bg_errors)
            if bg is None:
                raise ConfigErrors("pipeline", bg_errors.errors)
            tables.append(Table("hud_bg", bg, "fixed", hudlib.FILE))
        if sprites is None:
            raise BuildError("pipeline", "the --hud ROM needs the sprite sheets of config/sprites.yaml: the weapon tables (Weapon_Meter, task 13.1 part D) are built with the sprites")
        tables += sprites.combat_tables()[:2]       # task 13.1 part D: weapon_table and temp_weapon_table for weapon.s (not the Enemy tables: the --hud ROM has no Enemies)
        if ctx.boss:    # task 11.1 part F: `--hud --boss-probe` adds the Boss bar element and (13A.12) the BOSS label (hud_boss_table, 8 bytes) and the Boss definitions (boss_table) for boss.c
            tables.append(Table("hud_boss_table", hudlib.boss_bar_table(ctx.models), "fixed", hudlib.FILE))
            tables += [Table("boss_table", sprites.boss_table, "fixed", "config/bosses.yaml")] if sprites.boss_table else []
            tables += [Table("boss_phase_table", sprites.boss_phase_table, "fixed", "config/bosses.yaml")] if sprites.boss_table else []    # task 11.2 part B: the Phase_Runner phases for boss.c
            tables += sprites.item_tables()     # task 11.3 part A: item_table (and enemy_drop_table) when the project has Items
    if ctx.arena:       # task 13.1 part H: the Weapon_Meter of hud.yaml in the arena (the `hud` table; the Health bar is not drawn there)
        from . import hud as hudlib
        tables.append(Table("hud_table", hudlib.hud_table(ctx.models), "fixed", hudlib.FILE))
        from .enemies import emit_enemy_sprite_table      # task 13.3 part F1: the Sprite_Definition index of each Enemy, for the OAM builder (the enemy_table row has none; arena only)
        tables.append(Table("enemy_sprite_table", emit_enemy_sprite_table(ctx.models, sprites.sprite_index), "fixed", "config/enemies.yaml"))
    if ctx.game and sprites is not None:       # task 14.1 part B: the Enemies' Sprite_Definition index for the OAM builder, as the arena (a game without Enemies: one byte, never read)
        from .enemies import emit_enemy_sprite_table
        tables.append(Table("enemy_sprite_table", emit_enemy_sprite_table(ctx.models, sprites.sprite_index) or b"\0", "fixed", "config/enemies.yaml"))
    if freeze_in_use(ctx) and sprites is not None:      # task 29.2 part B (R60): the freeze time and palette of each Enemy (2 bytes), the --game ROM with -D FREEZE only
        from .enemies import emit_enemy_freeze_table
        tables.append(Table("enemy_freeze_table", emit_enemy_freeze_table(ctx.models) or b"\0\0", "fixed", "config/enemies.yaml"))
    if game_sounds_in_use(ctx):     # task 29.2 sounds (R46.13): the event row of the fire sound and the hit sound of each Weapon id (2 bytes), the --game ROM with -D GAME_SOUNDS only
        from .audio_events import emit_weapon_sound_table
        tables.append(Table("weapon_sound_table", emit_weapon_sound_table(ctx.models), "fixed", "config/weapons.yaml"))
    if mana_in_use(ctx):        # task 28.6: the HUD's mana_bar element (5 bytes), in the --game ROM of a project with a `mana` entry only
        from .mana import hud_table as mana_hud_table
        tables.append(Table("hud_mana_table", mana_hud_table(ctx.models), "fixed", "config/hud.yaml"))
    if levitate_bar_in_use(ctx):    # task 31.2: the HUD's levitate_bar element (4 bytes), in the --game ROM with -D LEVITATE_BAR only
        from .hud import levitate_bar_table
        tables.append(Table("hud_lev_table", levitate_bar_table(ctx.models), "fixed", "config/hud.yaml"))
    if ctx.game:        # task 14.1: the combat, hud and boss branches above each add the weapon, item and Boss tables; the game ROM has all three, so the first of each name is kept (no other ROM reaches this: they fail on a duplicate)
        seen_names: set[str] = set()
        tables = [t for t in tables if not (t.name in seen_names or seen_names.add(t.name))]
        for name in ("boss_table", "boss_phase_table", "boss_block_table"):     # a game without a Boss (the template): boss.c and boss_a.s are linked, so their tables exist with a count of 0 (no Room has a Boss section)
            if name not in seen_names:
                tables.append(Table(name, b"\0", "fixed", "config/bosses.yaml"))
        if "ability_table" not in seen_names:      # message.c (the Message_Screen) reads the Ability table: a game without Abilities has an empty one (count 0)
            tables.append(Table("ability_table", b"\0", "data", "config/abilities.yaml"))
    result = plan = None
    for banks in romlib.VIEWER_PRG_BANKS:
        plan, pack_errors = romlib.viewer_plan(banks, ctx.playtest, ctx.world, ctx.tour, ctx.combat, ctx.combat_world, ctx.arena, ctx.hud, ctx.boss, ctx.boss and "items.yaml" in ctx.models, gates_in_use(ctx), checkpoints_in_use(ctx), ctx.flow, ctx.boss_sprites, ctx.message, ctx.hooks, ctx.game, stun_in_use(ctx), ladder_in_use(ctx), game_sounds_in_use(ctx), splash_in_use(ctx) and studies_in_use(ctx) and not platform_in_use(ctx), platform=platform_in_use(ctx), hud_fill=hud_fill_in_use(ctx)), ErrorList()
        result = pack(tables, plan, pack_errors)
        if result is not None:
            break
    if result is None:
        raise ConfigErrors("pipeline", pack_errors.errors)
    symbols = format_symbols(result, errors)
    if symbols is None:
        raise ConfigErrors("pipeline", errors.errors)
    rp = romlib.rom_plan(plan, result)
    # The Limit_Report shows the ROM that is written: the CHR size is the 8 KB units that the tables need, not the 128 KB the packer may use.
    limits_file = ctx.project / "audio" / "song_limits.json"      # task 14.1: the harness measurement of the project's tracks, when the project holds one
    load_errors = ErrorList()
    measured = load_measurements(limits_file, load_errors) if limits_file.is_file() else None
    if load_errors.errors:
        raise ConfigErrors("pipeline", load_errors.errors)
    rep = compute_report(ctx.models, ctx.rooms, measurements=measured, flags=flags, pack=result, plan=dataclasses.replace(plan, chr_bytes=rp.chr_units * 0x2000),
                         sprites=sprites, fade_doorways=data.fade_doorways(),
                         linked=[n for n, on in (("env", env_in_use(ctx)), ("hazard", ctx.game), ("slide", slide_in_use(ctx)), ("levitate", levitate_in_use(ctx)), ("mana", mana_in_use(ctx)), ("levitate_bar", levitate_bar_in_use(ctx)), ("jingles", ctx.game)) if on])      # task 15 part B4: the RAM that this ROM links (part B5: the second sound stream of the game ROM)
    ctx.warnings.extend(rep.errors.warnings)
    if rep.errors.errors:
        raise ConfigErrors("pipeline", rep.errors.errors)
    out = ctx.out_dir
    game = ctx.models.get("game.yaml") or {}
    ctx.rom_name = str(game.get("id") or ctx.project.name) + ("-playtest" if ctx.playtest else "-popup" if ctx.popup else "-game" if ctx.game else "-hooks" if ctx.hooks else "-message" if ctx.message else "-bosssprites" if ctx.boss_sprites else "-hud" if ctx.hud else "-sprites" if ctx.sprites else "-sound" if ctx.sound else "-flowsound" if ctx.flow_sound else "-flow" if ctx.flow else "-boss" if ctx.boss else "-arena" if ctx.arena else "-combatworld" if ctx.combat_world else "-world" if ctx.world else "-animtiles" if ctx.anim_tiles else "-tour" if ctx.tour else "-combat" if ctx.combat else "")
    if ctx.playtest:
        ctx.playtest_room = playtest_room_index(ctx, order, sprites)
    hook_list = hooks_stage(ctx, errors)
    generated = generate(ctx.models, ctx.rooms, hook_list if ctx.hooks else (), plan=plan, errors=errors, hook_bank=romlib.HOOK_BANK if ctx.hooks else None, mana=mana_in_use(ctx))
    if ctx.flow:
        from .codegen import flow_story
        flow_story(ctx.models, errors)                  # task 12.4 part B: the story lines of the Story_Scroll (HUD font, Title_Safe_Area, at most 30 lines)
    if ctx.flow or ctx.game:
        from .codegen import check_win
        check_win(ctx.models, ctx.rooms, errors)        # the win condition: its Boss must be placed in a Room
    if ctx.message:
        from .message_text import check_message_texts
        check_message_texts(ctx.models, errors, popup=ctx.popup, popup_used=popup_in_use(ctx))         # task 13.5 part C: R45.25 and R47.3 for the `strings` texts that an Ability message or a Boss title card shows
    if errors.errors:
        raise ConfigErrors("pipeline", errors.errors)
    write_generated(out / "generated", generated)
    if ctx.message:
        from .message_text import write_message_text
        write_message_text(ctx.models, out / "generated", True, segment="BANK8" if ctx.game else "BANK4", copy_segment="BANK7" if popup_in_use(ctx) else None)   # task 14.1 part C: message.c is in code bank 8 of the game ROM
    romlib.write_table_files(out / "data", tables, result)
    hud_chr = romlib.hud_chr_bytes(ctx.project, ctx.models, errors)
    if ctx.flow:
        hud_chr = romlib.with_flow_cursor(hud_chr)      # task 12.4 part B: the cursor ">" at Tile 30 in the --flow ROM only
    if studies_in_use(ctx):
        from .studies import with_study_cursors
        hud_chr = with_study_cursors(hud_chr)           # task 28.9: the arrows "<" and ">" of the Teleport_Menu (Tiles 28 and 30), when the game's font leaves them blank
    if popup_in_use(ctx):
        from .popup_frame import with_popup_frame
        hud_chr = with_popup_frame(hud_chr)             # task 15A.2: the border Tiles 120 to 125 of the Message_Popup, in the ROMs that link the popup only
    if errors.errors:
        raise ConfigErrors("pipeline", errors.errors)
    (out / "data" / "hud_chr.bin").write_bytes(hud_chr)
    (out / "tables.map").write_text(format_map(result, flags))
    (out / "tables.lbl").write_text(symbols)
    (out / "game_data.s").write_text(romlib.game_data_source(result, plan))
    (out / "link.cfg").write_text(romlib.link_config(rp, result, ctx.combat_world or ctx.arena or ctx.hud or ctx.boss, code_bank7=ctx.flow, extra_code_banks=romlib.game_code_banks(platform_in_use(ctx), hud_fill_in_use(ctx)) if ctx.game else ()))   # task 11.2 part B: boss_a.s is in code bank 6
    ctx.tables, ctx.pack, ctx.rom_plan = tables, result, rp
    ctx.limit_lines = format_limits(rep)
    ctx.limit_report = rep


def stage_compile(ctx: BuildContext) -> None:
    """cc65 and ca65 on the Engine sources of the view-only build, the generated C and the table data (warnings are errors)."""
    from . import rom as romlib
    audio_dir = None
    if ctx.tour or ctx.flow_sound:        # the tour only (task 9.6 part 3), and the flow music ROM (task 13.4 part E): the converted tracks replace the Engine's hand-written music data, and tour.c gets its song numbers
        from . import audio
        audio_dir = ctx.out_dir / "audio"
        conv = audio.convert_tracks(ctx.project, audio.tracks_of(ctx.models), audio_dir, enabled=audio.engine_enabled_features(defines=["TOUR"]), sounds=audio.sounds_of(ctx.models))
        (audio_dir / "audio_data.s").write_text(audio.audio_data_source(conv, "tracks.txt", empty_sfx=True))
        (ctx.out_dir / "generated" / "tour_music.h").write_text(audio.tour_music_header(ctx.models))
        if ctx.limit_report is not None:        # task 13.4 part B (R46.11): the real size of the converted music and effects replaces the `pending` row
            from . import audio_events, limits
            from .limits import format_report as format_limits
            limits.with_music_size(ctx.limit_report, audio_events.music_bytes(conv.music_s, conv.sfx_s))
            ctx.limit_lines = format_limits(ctx.limit_report)
    from . import audio_events      # task 13.4 part B: the event tables, written for a project that assigns events; no ROM includes them yet
    if audio_events.has_events(ctx.models) and audio_events.files_present(ctx.models, ctx.project):      # a missing file is the Config_Error of audio_events.check_audio_files (R46.7)
        h, inc = audio_events.audio_events_files(ctx.project, ctx.models)
        (ctx.out_dir / "generated" / "audio_events.h").write_text(h)
        (ctx.out_dir / "generated" / "audio_events.inc").write_text(inc)
        (ctx.out_dir / "generated" / "audio_events_ids.inc").write_text(audio_events.event_ids_inc())     # task 13.4 part D1: the ids for the SOUND_EVENT hooks of the engine sources
    if ctx.game:        # task 15 part B2: the game ROM draws the explosion of a detonating projectile too (explode.c, explode_a.s)
        from . import weapons
        (ctx.out_dir / "generated" / "arena_blast.h").write_text(weapons.blast_header(ctx.models))
    if ctx.arena:       # task 10.7 part C: the pickup table of the arena (games/arena/pickups.txt), resolved against the Room indexes and the weapon rows
        from . import pickups, weapons
        (ctx.out_dir / "generated" / "arena_blast.h").write_text(weapons.blast_header(ctx.models))           # engine fix list item 13: the explosion drawing       # part D2: the 4 letter names of the HUD weapon field
        (ctx.out_dir / "generated" / "pickup_table.h").write_text(pickups.pickup_header(pickups.read_pickups(ctx.project / pickups.FILE_NAME, ctx.room_order, ctx.models)))
        (ctx.out_dir / "data" / "pickup_letters.bin").write_bytes(pickups.letter_chr((ctx.out_dir / "data" / "hud_chr.bin").read_bytes()))     # engine fix list item 5: the letter Tiles (chr.s)
    ctx.objects = romlib.compile_all(ctx.out_dir, ctx.rom_plan, ctx.out_dir / "generated", ctx.out_dir / "data", ctx.playtest_room if ctx.playtest else None, ctx.world, ctx.tour, audio_dir, ctx.combat, ctx.combat_world, ctx.arena, ctx.hud, ctx.boss, ctx.boss and "items.yaml" in ctx.models, gates_in_use(ctx), checkpoints_in_use(ctx), ctx.flow, ctx.sprites, ctx.boss_sprites, ctx.sound, ctx.flow_sound, ctx.message, romlib.HOOK_BANK if ctx.hooks else None, sorted((ctx.project / "hooks").glob("*.c")) if ctx.hooks else (), slide=slide_in_use(ctx), levitate=levitate_in_use(ctx), mana=mana_in_use(ctx), env=env_in_use(ctx), drift=drift_in_use(ctx), behind=behind_in_use(ctx), hud_bg=hud_bg_in_use(ctx), hud_spells=hud_spells_in_use(ctx), hud_fill=hud_fill_in_use(ctx), levitate_bar=levitate_bar_in_use(ctx), game=ctx.game, popup=popup_in_use(ctx), popup_probe=ctx.popup, saves=saves_in_use(ctx), studies=studies_in_use(ctx), fireball=fireball_in_use(ctx), freeze=freeze_in_use(ctx), platform=platform_in_use(ctx), splash=splash_in_use(ctx), weak=weak_in_use(ctx), stun=stun_in_use(ctx), ladder=ladder_in_use(ctx), game_sounds=game_sounds_in_use(ctx), room_palettes=room_palettes_in_use(ctx), cast_pose=cast_pose_in_use(ctx), nomelee=nomelee_in_use(ctx), patrol_turn=patrol_turn_in_use(ctx))


def stage_link(ctx: BuildContext) -> None:
    """ld65 with the configuration of this ROM: the MMC3 layout of engine/cfg/mmc3_spike.cfg for the number of banks the packer chose."""
    from . import rom as romlib
    ctx.image = ctx.out_dir / "obj" / f"{ctx.rom_name}.img"
    romlib.link(ctx.out_dir, ctx.objects, ctx.out_dir / "link.cfg", ctx.image, ctx.out_dir / f"{ctx.rom_name}.map", ctx.out_dir / f"{ctx.rom_name}.lbl")
    if ctx.limit_report is not None:        # task 15 part B4 (R50.5): the linker's free zero page and RAM, and the ROM size with each bank's used and free bytes
        from .limits import format_report as format_limits, with_link_map
        with_link_map(ctx.limit_report, (ctx.out_dir / f"{ctx.rom_name}.map").read_text(), ctx.rom_plan.plan.prg_banks, 16 + ctx.rom_plan.plan.prg_banks * 0x2000 + ctx.rom_plan.chr_units * 0x2000)
        ctx.limit_lines = format_limits(ctx.limit_report)


def stage_rom(ctx: BuildContext) -> None:
    """Check the linked image against the packer (the iNES header, every table at its address), then write the one `.nes` file."""
    from . import rom as romlib
    image = ctx.image.read_bytes()
    problems = romlib.check_image(image, ctx.rom_plan, ctx.pack, ctx.tables)
    if problems:
        raise BuildError("rom", "; ".join(problems))
    rom = ctx.out_dir / f"{ctx.rom_name}.nes"
    temp = rom.with_suffix(".nes.tmp")
    temp.write_bytes(image)
    temp.replace(rom)                  # written last and in one step: a failing stage never leaves a half-written ROM
    ctx.rom = rom


STAGES: list[Stage] = [("prepare", stage_prepare), ("load", stage_load), ("pipeline", stage_pipeline), ("compile", stage_compile),
                       ("link", stage_link), ("rom", stage_rom)]


def run_stages(stages: Sequence[Stage], ctx: BuildContext, out=None, err=None) -> int:
    """Run the stages in order. Stop at the first failure, print its name and reason, return 1; return 0 if all pass."""
    out = out or sys.stdout
    err = err or sys.stderr
    for number, (name, func) in enumerate(stages, 1):
        print(f"stage {number}/{len(stages)}: {name}", file=out)
        try:
            func(ctx)
        except BuildError as e:
            print(f"build failed at stage '{name}': {e.reason}", file=err)
            return 1
        except Exception as e:   # a bug in a stage must still stop the build and name the stage
            print(f"build failed at stage '{name}': {type(e).__name__}: {e}", file=err)
            return 1
        ctx.done.append(name)
    return 0


def build_project(project: Path, build_root: Path | None = None, stages: Sequence[Stage] | None = None, out=None, err=None, playtest: bool = False, world: bool = False, tour: bool = False, combat: bool = False, combat_world: bool = False, arena: bool = False, hud: bool = False, boss: bool = False, flow: bool = False, sprites: bool = False, boss_sprites: bool = False, sound: bool = False, flow_sound: bool = False, message: bool = False, hooks: bool = False, anim_tiles: bool = False, game: bool = False, popup: bool = False) -> int:
    """Run the stages. With `playtest` the ROM is the playable stand-in demo of task 8.7, written to `build/<project>-playtest/<id>-playtest.nes`, so it never
    replaces the view-only ROM of the same project. With `world` it is the task 9 test ROM (the Camera and the triggers, task 9.1), written to `build/<project>-world/<id>-world.nes`. With `tour` it is the tour of task 9.6, written to `build/<project>-tour/<id>-tour.nes`. With `combat` it is the task 10.1 test ROM, written to `build/<project>-combat/<id>-combat.nes`."""
    project = Path(project).resolve()
    root = Path(build_root).resolve() if build_root is not None else DEFAULT_BUILD_ROOT
    game = game or popup                                                # task 15A.1: the popup probe is the game ROM with -D POPUP
    flow_sound = flow_sound or game
    hooks = hooks or (game and (Path(project) / "config" / "hooks.yaml").is_file())    # task 14.1: a game ROM of a project with config/hooks.yaml registers its Game_Hooks (a project without the file keeps the ROM it had)
    message = message or game                                           # task 14.1 part C: the game ROM links the Message_Screen (message.c, -D MESSAGES, the generated message_text)
    hud, sprites = hud or game, sprites or game                         # task 14.1: the game ROM has the HUD and the OAM builder
    flow = flow or flow_sound                                          # task 13.4 part E: the flow music ROM is the --flow ROM with the Sound_Engine
    combat_world, boss = combat_world or flow, boss or flow            # the game flow ROM (task 12.4 part A) is the combined combat world ROM with the Boss and Items code and -D FLOW
    world, combat = world or combat_world, combat or combat_world      # the combined ROM sets both (task 10.5 part C2a)
    hud = hud or boss_sprites or message or (hooks and not (combat_world or arena))                                                     # task 13.3 part E2: the boss sprite demo is the --hud --boss-probe ROM with the builder
    boss = boss or boss_sprites or message or hooks
    sprites = sprites or boss_sprites
    tour = tour or ((hud or sprites) and not game) or sound or anim_tiles    # task 14.1: the game ROM is the flow ROM's code base (viewer.c and game.c), not the tour's
    #                                                # the HUD demo (task 13.1 part C1) is the tour code base with -D HUD
    combat = combat or (boss and not hud)                              # the Boss test ROM (task 11.1 part B) is the combat ROM with -D BOSS; with --hud it is the HUD demo code base with -D BOSS (part F, the Boss bar)
    tour, combat = tour or arena, combat or arena                      # the arena (task 10.7 part B1) is the tour loop with the combat code
    ctx = BuildContext(project=project, out_dir=root / (project.name + ("-playtest" if playtest else "-popup" if popup else "-game" if game else "-hooks" if hooks else "-message" if message else "-bosssprites" if boss_sprites else "-hud" if hud else "-sprites" if sprites else "-sound" if sound else "-flowsound" if flow_sound else "-flow" if flow else "-boss" if boss else "-arena" if arena else "-combatworld" if combat_world else "-world" if world else "-animtiles" if anim_tiles else "-tour" if tour else "-combat" if combat else "")), playtest=playtest, world=world, tour=tour, combat=combat, combat_world=combat_world, arena=arena, hud=hud, boss=boss, flow=flow, sprites=sprites, boss_sprites=boss_sprites, sound=sound, flow_sound=flow_sound, message=message, hooks=hooks, anim_tiles=anim_tiles, game=game, popup=popup)
    stages = STAGES if stages is None else stages
    status = run_stages(stages, ctx, out, err)
    for warning in ctx.warnings:
        print(warning.format(), file=err or sys.stderr)
    if status == 0:
        for line in ctx.report_lines + ctx.limit_lines:
            print(line, file=out or sys.stdout)
        (ctx.out_dir / "stages.txt").write_text("".join(f"{n}\n" for n in ctx.done))
        print(f"stages done: {', '.join(ctx.done)}. Output directory: {ctx.out_dir}", file=out or sys.stdout)
        if ctx.rom is not None:
            print(f"ROM written: {ctx.rom}", file=out or sys.stdout)
        else:
            print("no ROM written: the build ran without the rom stage", file=out or sys.stdout)
    return status


def hash_tree(root: Path) -> str:
    """SHA-256 over every file path and content under `root`, in sorted order. Used to show a build leaves a directory unchanged."""
    h = hashlib.sha256()
    for p in sorted(q for q in Path(root).rglob("*") if q.is_file()):
        h.update(p.relative_to(root).as_posix().encode() + b"\0")
        h.update(p.read_bytes() + b"\0")
    return h.hexdigest()
