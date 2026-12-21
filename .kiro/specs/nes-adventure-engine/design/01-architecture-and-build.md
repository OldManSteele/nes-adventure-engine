# Design Part 1: Architecture, Build_Tool, Data Models, Error Handling

Part of the NES Adventure Engine design. The overview, key decisions, issues, decision record and coverage matrix are in [../design.md](../design.md). Terms are defined in [../requirements/00-introduction-and-glossary.md](../requirements/00-introduction-and-glossary.md). Requirement references use the form "R23.8".

---

## 2. Architecture

### 2.1 Repository layout (R1.4, R2.1, R48.1)

```
engine/
  src/            C and asm sources (fixed bank, archetype banks, core)
  include/        public C header engine_api.h (the only Game_Hook interface, R8.10)
  cfg/            ld65 linker config, MMC3 bank map, PRG-RAM segment at $6000 to $7FFF (the Save_Record only, R1.5, R52.1)
  schema/         one Schema per Game_Config file type
  docs/           developer guide, limits, RAM budget, cycle budget, asm routines
  third_party/    FamiStudio sound engine (pinned)
build_tool/
  nesbuild/       Python package (stages in §3)
  tests/          pytest + Hypothesis host tests
test_harness/
  lua/            Mesen scripts
  recordings/     per-frame input files
  tests/          test definitions
  hardware/       Hardware_Test_Checklist and results files
games/
  template/       minimum Game_Project (R2.2)
  dust_and_iron/  Reference_Game
```

A Game_Project has `config/`, `maps/`, `graphics/`, `audio/`, `hooks/`. All generated output goes to `build/<project>/` (R2.7). The Engine directory is never written (R1.5).

### 2.2 Build flow

```mermaid
flowchart LR
  GP[Game_Project] --> L[1 Load and syntax check]
  L --> V[2 Schema and reference validation]
  V --> G[3 Graph checks: reachability, gates, doorways]
  G --> P[4 Content_Pipeline: tables, CHR, audio, maps]
  P --> LC[5 Limit checks and reports]
  LC --> C[6 cc65 compile, hooks, generated C]
  C --> LK[7 ld65 link, bank overflow check]
  LK --> R[8 iNES ROM, map, symbol file]
```

| Stage | Responsibility | Requirements |
|---|---|---|
| 1 Load | Parse YAML and Tiled JSON. Report file and line for syntax errors. | R4.3 |
| 2 Validate | Validate each file against its Schema. Resolve every identifier reference. Check duplicates, ranges, Archetype parameters, and physics ranges. Collect **all** Config_Errors before stopping. | R4.1, R4.2, R4.4 to R4.7, R4.10, R7.7, R15.7 to R15.10 |
| 3 Graph | Reachability with all Abilities (R4.8). Progression soundness (R4.9, R39.7). Doorway reciprocity and entry checks (R11.12 to R11.19). Doorway trigger depth warning (R11.21). Door checks (R11.27 to R11.30). Fade/Scroll mode assignment (R11.6 to R11.9). Armor progression warning (R39.11). | |
| 4 Pipeline | Emit ROM_Data_Tables, CHR, audio data, Room blobs, Flag_Index and Defeated_Flag assignments, map file. | R5, R6.14, R6.24 |
| 5 Limits | Compute every Engine_Limit and RAM figure. Print Limit_Report and Physics_Report. | R6, R15.11, R30.18 |
| 6 to 8 | Generate C (dispatch switches, hook table, constants). Compile with `cc65`/`ca65`. Link. Write the ROM (iNES header: mapper 4, battery bit set, 8 KB PRG-RAM at $6000 to $7FFF, R1.5), `.map`, `.dbg` and a symbol file for the harness. | R1.5, R2.3, R8.4, R49.4 |

Stages 1 to 5 must finish with no Config_Error before stage 6 starts. A Config_Error writes no ROM (R4.12).

### 2.3 Determinism rules (R2.4, R5.3)

1. Every directory listing, dictionary and set is sorted before use. Indices come from declaration order in Game_Config (R5.8).
2. No timestamps, host paths, random values or locale-dependent formatting enter any output. Code never uses `__DATE__` or `__TIME__`.
3. Bank packing is a pure function of sorted inputs. Rooms are packed first-fit in Room-index order.
4. cc65, ca65 and ld65 versions are pinned and recorded in the Limit_Report.
5. CI builds each project twice and compares ROM hashes.

### 2.4 Build_Tool modules

| Module | Contents |
|---|---|
| `config/` | YAML loader with line marks, Schema loader, typed models (dataclasses). Includes the YAML round-trip writer (R3.7). |
| `tiled/` | Tiled JSON reader and canonical writer for Room_Header and Metatile_Map round-trip (R3.8). |
| `validate/` | Reference resolver, Archetype parameter checker, physics ranges, doorway rules, graph checks. |
| `physics/` | Reference Physics_Step simulator in Python. Produces the Physics_Report and checks jump height (R15.10, R15.11). Fixed_Point_8_8 conversion (R15.12). |
| `pipeline/` | Table emitters (§6), CHR packer, Metatile twin allocator, Room blob writer, bank packer, sprite worst-case scanline analysis (R30.18). |
| `audio/` | FamiStudio text reader (feature checks, R46.12) and converter driver. |
| `codegen/` | `archetype_dispatch.c`, `hook_table.c`, `config_generated.h`. |
| `report/` | Limit_Report, Physics_Report, map file, Flag_Index listing. |
| `cli.py` | The single documented build command (R2.3) and the single test command (R49.2). |

### 2.5 Config_Error format

Every error is `file:line: field.path: expected <type or range>, found <value>` (R4.2, R4.3). Reference errors name the referencing file and field and the missing identifier (R4.4). Duplicate errors name both files (R4.5). Warnings use the same format with a `warning` prefix and do not affect the exit status.

### 2.6 Limit_Report contents (R6)

The Limit_Report prints used, maximum and percent for each row (R6.9). A row over its maximum is a Config_Error (R6.5).

| Group | Rows |
|---|---|
| Counts | Rooms (256), Areas (16), Abilities (16), Enemy definitions (32), Boss definitions (16), Metatile_Table entries including twins (256), HUD elements, Enemy_Archetypes (24), Boss_Archetypes (14), Custom_Enemy_Archetypes (16), Custom_Boss_Archetypes (8), override regions per Room (4) |
| ROM | Total ROM size, PRG banks, CHR banks, per-bank use, music data size, fixed-bank use |
| Flags | Placed_Item plus reward count (256), Flag_Bitfield RAM (36) |
| PRG-RAM | Save_Slot use of the 8 KB at $6000 to $7FFF: two Save_Records (R52.2); nothing else is stored there (R1.5) |
| RAM | Total against 2048, per-Enemy entry size, Enemy_Pool, Spawn_Queue, placement flags, Boss_Slot, Player physics RAM, OAM_Shadow_Buffer, Enemy_Random, Sound_Engine, unallocated reserve in bytes and percent (warning below 205) |
| Per Room | Worst-case Sprite count per scanline with its scanline and Camera position (R6.8, R6.11) |
| Doorways | Each Fade_Transition Doorway with its source Room, destination Room and reason (R11.20) |
| Tool versions | cc65 and FamiStudio versions |

The Physics_Report (R15.11) is printed with it (R6.30).

---

## 6. Data Models

### 6.1 ROM_Data_Tables (R5)

| Table | Bank | Notes |
|---|---|---|
| `room_dir` | fixed | Per Room: bank, address lo, address hi. |
| `metatile_table` | fixed | §5.2. |
| `area_table` | fixed | Per Area: BG CHR bank pair, sprite CHR banks (three Area windows; the Shared_Sprite_Bank is the same in every Area), backdrop color, 3 background palettes, 4 sprite palettes, music index. |
| `ability_table` | fixed | Effect index, parameters, message string index. |
| `weapon_table` | fixed | Main_Weapon and Special_Items: kind, damage, Armor_Piercing_Level, shot pattern, melee box, startup, active, recovery, swing projectile, Item_Ammo, Ability (R23.1). §5.5. |
| `temp_weapon_table` | fixed | Temporary_Weapons: the weapon fields, the limit (uses or seconds) and the maximum (R23.1, R23.27 to R23.33). |
| `projectile_table` | fixed | Per projectile definition: motion (straight, arc; the homing motion id is reserved), speed (1/16 px/frame), sprite index, lifetime, gravity and lift (arc), fuse and radius or screen (detonation), and the velocities precomputed per Aim_Direction and shot pattern index (R23.24, R23.35). |
| `item_table` | fixed | Effect type, amount, Ability_ID or Temporary_Weapon or Special_Item index, requires Ability, sprite, jingle. |
| `enemy_table` | fixed | Archetype index, Shared_Enemy_Parameters, armor, weapon, drop, up to 8 archetype parameter bytes. |
| `boss_table` | fixed | Boss_Archetype index, parameters, gravity and terminal fall velocity (8.8, R33.17), title card, music, rewards, phase list pointer. |
| `physics_table` | fixed | Every physics value as Fixed_Point_8_8 plus integer settings. |
| `hud_table` | fixed | Element positions (weapon icon Metatile, digits, PLAYER and BOSS labels with the bars, inventory icons; no lives counter, no Special_Item row, no message line, R45.1, R45.27), regions, flash settings. The 24-byte header keeps its name bytes reserved (always 0), so the offsets do not move. |
| `sprite_table` | graphics bank | One entry per Sprite_Definition (§6.6): Sprite count, per frame the Tile index and x and y offset of each Sprite, Sprite_Palette index, hitbox (width, height, signed x and y offset from the origin), Animation steps and loop flags. Every sprite reference in the other tables is an index into it. |
| `text_table` | text bank | Length-prefixed tile strings. |
| `hook_table` | fixed | Registered event to function indices (consumed by the generated switch). |

The Build_Tool writes each table's name, bank, address and size to the map file (R5.9), along with every Flag_Index and Defeated_Flag index (R6.18, R6.24).

### 6.2 Room blob (R10, R11, R5.4)

```
Room_Header:  type, width, height, area, entry_x, entry_y, reserved_x, reserved_y,
              counts (doorways, doors, placements, items, gates, hazard markers, grapple points, a reserved byte (formerly save points, always 0), checkpoints),
              offsets of each section
Doors:        id, region (x, y, w, h), dest_room, dest_door, entry_x, entry_y, flags (one-way, gate index)
Doorways:     id, region (x, y, w, h), direction, dest_room, dest_doorway,
              entry_x, entry_y, mode (scroll/fade), flags (one-way, gate index)
Placements:   def, x, y   (sorted along the Scroll_Axis)
Items:        item, x, y, flag_index
Gates:        region, ability, replacement metatile, guards (doorways, doors, items)
Markers:      index, region
Boss/Mini:    kind, index, x, y, defeated_flag_index, reward flag_index, reward position
Metatile_Map: width × height bytes, row-major
```
`reserved_x` and `reserved_y` (the two bytes that held the Minimap position before the Minimap was dropped) stay in the layout as reserved: the Build_Tool writes `$FF` and the Engine does not read them, so the Room blob offsets do not change.

### 6.3 Doorway mode assignment (R11.6 to R11.9)

The Build_Tool rejects a Doorway whose Transition_Axis differs from the Scroll_Axis of a scrolling Room at either end (R11.6, R11.7): a Horizontal_Scrolling Room has only left and right Doorways, a Vertical_Scrolling Room only up and down Doorways, and a Non_Scrolling Room is the joint between the two kinds (for example a one-screen room at the foot of a cliff), and may also stand between two Rooms of the same kind (for example a one-screen Room between two horizontal Rooms). It selects Fade_Transition whenever the two Rooms lie in different Areas (R11.8); the fade carries the Area_Intro of R13.6 to R13.8. Otherwise it selects Transition_Scroll. The Limit_Report lists each Fade_Transition Doorway with the reason (R11.20). A Door always uses Fade_Transition, whatever the Room_Types and the Areas of its two Rooms (R11.22, R13.6); the Area_Intro, the music change and the entry Checkpoint apply only when the Area changes. After any Room_Transition the Engine sets the Player standing with zero velocity, or keeps the climbing state when the entry overlaps a ladder (R14.23).

### 6.4 Generated C

`config_generated.h`: sizes, counts, bank numbers, `MAX_ACTIVE_ENEMIES`, `ENEMY_ENTRY_STATE_SIZE`, `BOSS_STATE_SIZE`, `MAX_PLACEMENTS`, the sprite budget, and physics constants that C code needs at compile time. `archetype_dispatch.c` and `hook_table.c` contain the `switch` statements. The pools are declared with these sizes, which is how the compile-time-only allocation of R9.6 is achieved.

### 6.5 Game_Config file inventory (R3.2, R3.3, R3.5)

| File | Content |
|---|---|
| `game.yaml` | Game identifier, Game_Config version, title, `player_sprite` (a Sprite_Reference) |
| `starting_state.yaml` | Room, entry position, maximum Health, maximum Ammo, Abilities, equipped weapon |
| `physics.yaml` | All Requirement 15 values, Transition_Speed, maximum transition frames, fade frames, Random_Seed, Spawn_Margin, Despawn_Margin, Max_Active_Enemies, Max_Spawns_Per_Frame, Spawn_Grace, Sprite_Budget, Drop_Lifetime, Drop_Blink_Period, Boss rotation exemption, invincibility frames |
| `abilities.yaml`, `weapons.yaml`, `items.yaml` | Requirement 39, 23 and 41 definitions |
| `projectiles.yaml` | One projectile definition per projectile (R23.24) |
| `enemies.yaml`, `bosses.yaml` | Requirement 24 and 32 definitions |
| `archetypes.yaml` | `enemy:` and `boss:` sections (R28, R37) |
| `areas.yaml` | Tileset, backdrop color, 3 background palettes, 4 sprite palettes, music per Area |
| `sprites.yaml` | One Sprite_Definition per drawable object (R3.9 to R3.13, R3.15) |
| `connections.yaml` | Doorway destinations and one-way flags (R11.2) |
| `hud.yaml`, `audio.yaml`, `text.yaml`, `charmap.yaml`, `hooks.yaml` | HUD layout, audio assignments with priorities, strings, character map, hook registration |
| `maps/*.json` | One Tiled_Map per Room: Room_Type, dimensions, Metatile layer, placements, Doorways, entry positions, Ability_Gates with `guards`, Hazard_Markers, Grapple_Points, Checkpoints, reward markers |
| `graphics/*.png` | Indexed-color Tile graphics and sprite sheets |
| `audio/*.txt` | FamiStudio text exports |
| `hooks/*.c` | Game_Hook and custom Archetype source |

Each YAML file has one Schema in `engine/schema/` (R3.6).

### 6.6 Sprite and palette pipeline (R3.9 to R3.14, R5.11 to R5.14, R30.24 to R30.26)

**What a game supplies.** Tile PNGs and sprite sheet PNGs in `graphics/`, one `sprites.yaml`, and an `areas.yaml` that holds each Area's colors. A game looks different from another by these files alone; the Engine holds no art and no NES color values.

**Colors.** The PNG color index is the only pixel information the ROM keeps (R5.11): 0 is transparent (sprites) or the Area backdrop (background), 1 to 3 pick the three colors of the palette that the Tile uses. The RGB values of the PNG are only for the artist's preview. A background Tile takes its palette from the Metatile_Table attribute (R9.11); a sprite takes it from its Sprite_Definition (R3.9). Because palette 3 belongs to the HUD_Band (R45.12), an Area has three background palettes and four sprite palettes.

**Sprite sheet layout (R3.13).** One row of frames, left to right, each frame `frame_width × frame_height` Tiles. Authors draw every frame facing right. Sprites are 8×8 (DR4), so a frame is `frame_width × frame_height` Sprites, which is the Sprite count that the Sprite_Budget checks use (R30.24). Every Tile of a Sprite_Definition uses that Sprite_Definition's one Sprite_Palette.

**`sprite_table` entry.** Sprite count; for each frame, the CHR Tile index and the signed x and y offset (from the origin) of each Sprite in row-major order; the Sprite_Palette index; the hitbox (width, height, signed x and y offset from the origin; the Player's is the Player_Hitbox, R3.9); the Animation list, each Animation being its steps (frame index, duration) and its loop flag. The origin offset is applied by the Build_Tool when it writes the Sprite offsets, so the OAM builder only adds the object's screen position. For a left-facing object the OAM builder reverses the column order and sets the horizontal flip bit in each entry (R30.26), which costs no extra table data.

**Animations.** The state machines choose an Animation name (Player: R3.11; Enemy and Boss: R3.12; Duelist: `telegraph`). The animation timer is one byte of step counter and one byte of frames left, in the entity's pool entry, advanced where the Engine advances the object's state (for an Enemy in the spawning or dying Lifecycle_State only the animation timer advances, design 5.6 update order). A name the Sprite_Definition does not define plays `idle`.

**CHR layout.** The sprite pattern table (`$1000-$1FFF`) is four 1 KB windows selected by MMC3 registers R2 to R5. Window 0 is the Shared_Sprite_Bank: 64 Tiles that are identical in every Area and hold the Player, the Weapons' sprites and common effects. Windows 1 to 3 hold up to 192 Tiles of Area-specific sprites (the Enemies, Bosses, and Items that the Area's Rooms can show). Putting the Player in a window that never changes means an Area switch never has to reload the Player's Tiles, and a Fade_Transition happens only between different Areas (R11.8). This split (64 and 192) is a proposal; task 7.8 builds the packer and the Limit_Report shows the use, so the numbers are re-checked at Milestone 2 (R50.5).

**Background CHR placement and Tile_Animation (R10.27 to R10.31, task 13A.13).** An Area's background CHR is its tileset in two 2 KB banks (R0: Tiles 0 to 127, R1: Tiles 128 to 255), followed by one 2 KB bank for each listed `tile_animation` frame, so the frame banks are consecutive and directly after R1; the Area's sprite windows and the next Area follow. `area_chr_table` (fixed bank) has 4 bytes per Area: R0 bank, sprite window base, frame count (1 = none), `frame_time` (0 = none). The Engine's `area_r1` = R0 bank + 2 + 2 x frame; the tick is in the fixed bank and runs once per main-loop pass (§4.2 of design part 2). The Build_Report gives the animation CHR bytes of each animated Area.

**Errors.** The Build_Tool reports, with file, field and name: an unknown Sprite_Reference (R3.12), a missing `idle` Animation or a bad frame index (R3.10), a PNG of the wrong size or with a color index above 3 and the Tile position (R3.13), a palette value outside 0 to 63 (R3.14), a Sprite_Definition that the Player or a Weapon uses but that is not `shared`, and a bank over its Tile limit with the three largest Sprite_Definitions (R5.13). The worst-case scanline analysis (R30.18) reads the Sprite counts from the `sprite_table`.

---

## 7. Error Handling

| Condition | Behavior |
|---|---|
| Config_Error at any validation stage | All errors in the stage are reported. No ROM is written. Exit status non-zero (R4.10, R4.12). |
| Warning (armor progression, scanline overflow, placement density, reciprocal span mismatch, RAM reserve below 205) | Printed, build succeeds. |
| Bank overflow | ld65 error is parsed into "bank X over by N bytes" (R6.7). |
| Frame overrun at run time | `lag_flag` is set. The harness fails the test. Release builds drop the frame's buffer flush and continue. |
| Stack overflow | The harness checks 16 bytes of margin. Release builds have no run-time check. |
| Unknown state byte | Each `switch` has a `default:` case that sets a safe state and increments a debug counter, visible in the harness. |
