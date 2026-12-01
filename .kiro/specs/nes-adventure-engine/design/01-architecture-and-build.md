# Design Part 1: Architecture, Build_Tool, Data Models, Error Handling

Part of the NES Adventure Engine design. The overview, key decisions, issues, decision record and coverage matrix are in [../design.md](../design.md). Terms are defined in [../requirements/00-introduction-and-glossary.md](../requirements/00-introduction-and-glossary.md). Requirement references use the form "R23.8".

---

## 2. Architecture

### 2.1 Repository layout (R1.4, R2.1, R48.1)

```
engine/
  src/            C and asm sources (fixed bank, archetype banks, core)
  include/        public C header engine_api.h (the only Game_Hook interface, R8.10)
  cfg/            ld65 linker config, MMC3 bank map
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
| 3 Graph | Reachability with all Abilities (R4.8). Progression soundness (R4.9, R39.7). Doorway reciprocity and entry checks (R11.12 to R11.19). Fade/Scroll mode assignment (R11.6 to R11.9). Armor progression warning (R39.11). | |
| 4 Pipeline | Emit ROM_Data_Tables, CHR, audio data, Room blobs, Flag_Index and Defeated_Flag assignments, map file. | R5, R6.14, R6.24 |
| 5 Limits | Compute every Engine_Limit and RAM figure. Print Limit_Report and Physics_Report. | R6, R15.11, R30.18 |
| 6 to 8 | Generate C (dispatch switches, hook table, constants). Compile with `cc65`/`ca65`. Link. Write ROM, `.map`, `.dbg` and a symbol file for the harness. | R2.3, R8.4, R49.4 |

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
| Counts | Rooms (256), Areas (16), Abilities (16), Enemy definitions (32), Boss definitions (16), Miniboss definitions, Boss plus Miniboss (32), Metatile_Table entries including twins (256), HUD elements, Enemy_Archetypes (24), Boss_Archetypes (14), Custom_Enemy_Archetypes (16), Custom_Boss_Archetypes (8), override regions per Room (4) |
| ROM | Total ROM size, PRG banks, CHR banks, per-bank use, music data size, fixed-bank use |
| Flags and saves | Placed_Item plus reward count (256), Flag_Bitfield RAM (36) and SRAM size, Save_Record size, SRAM use of two slots against 8192 |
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
| `area_table` | fixed | Per Area: BG CHR bank pair, sprite CHR banks, 3 background palettes, 4 sprite palettes, music index. |
| `ability_table` | fixed | Effect index, parameters, message string index, breath bonus. |
| `weapon_table` | fixed | §5.5. |
| `item_table` | fixed | Effect type, amount or Ability_ID, autosave, sprite, jingle. |
| `enemy_table` | fixed | Archetype index, Shared_Enemy_Parameters, armor, weapon, drop, up to 8 archetype parameter bytes. |
| `boss_table`, `miniboss_table` | fixed | Boss_Archetype index, parameters, title card, music, rewards, phase list pointer. |
| `physics_table` | fixed | Every physics value as Fixed_Point_8_8 plus integer settings. |
| `hud_table` | fixed | Element positions, regions, flash settings. |
| `sprite_table` | graphics bank | Metasprite and animation data. |
| `text_table` | text bank | Length-prefixed tile strings. |
| `minimap_grid` | graphics bank | At most 32×32 Room indices. |
| `hook_table` | fixed | Registered event to function indices (consumed by the generated switch). |

The Build_Tool writes each table's name, bank, address and size to the map file (R5.9), along with every Flag_Index and Defeated_Flag index (R6.18, R6.24).

### 6.2 Room blob (R10, R11, R5.4)

```
Room_Header:  type, width, height, area, entry_x, entry_y, minimap_x, minimap_y,
              counts (doorways, placements, items, gates, hazard markers, save points, checkpoints),
              offsets of each section
Doorways:     id, region (x, y, w, h), direction, dest_room, dest_doorway,
              entry_x, entry_y, mode (scroll/fade), flags (one-way, gate index)
Placements:   def, x, y   (sorted along the Scroll_Axis)
Items:        item, x, y, flag_index
Gates:        region, ability, replacement metatile, guards (doorways, items)
Markers:      index, region
Boss/Mini:    kind, index, x, y, defeated_flag_index, reward flag_index, reward position
Metatile_Map: width × height bytes, row-major
```

### 6.3 Doorway mode assignment (R11.6 to R11.9)

The Build_Tool selects Fade_Transition when the Transition_Axis differs from either Room's Scroll_Axis, or when the two Areas use different background CHR bank pairs or palette sets. Otherwise it selects Transition_Scroll. The Limit_Report lists each Fade_Transition Doorway with the reason (R11.20).

### 6.4 Generated C

`config_generated.h`: sizes, counts, bank numbers, `MAX_ACTIVE_ENEMIES`, `ENEMY_ENTRY_STATE_SIZE`, `BOSS_STATE_SIZE`, `MAX_PLACEMENTS`, the sprite budget, and physics constants that C code needs at compile time. `archetype_dispatch.c` and `hook_table.c` contain the `switch` statements. The pools are declared with these sizes, which is how the compile-time-only allocation of R9.6 is achieved.

### 6.5 Game_Config file inventory (R3.2, R3.3, R3.5)

| File | Content |
|---|---|
| `game.yaml` | Game identifier, Game_Config version, title |
| `starting_state.yaml` | Room, entry position, maximum Health, maximum Ammo, base breath, Abilities, equipped weapon |
| `physics.yaml` | All Requirement 15 values, Transition_Speed, maximum transition frames, fade frames, Random_Seed, Spawn_Margin, Despawn_Margin, Max_Active_Enemies, Max_Spawns_Per_Frame, Sprite_Budget, Drop_Lifetime, Drop_Blink_Period, Boss rotation exemption, invincibility frames |
| `abilities.yaml`, `weapons.yaml`, `items.yaml` | Requirement 39, 23 and 41 definitions |
| `enemies.yaml`, `bosses.yaml`, `minibosses.yaml` | Requirement 24, 32 and 38 definitions |
| `archetypes.yaml` | `enemy:` and `boss:` sections (R28, R37) |
| `areas.yaml` | Tileset, palettes, music per Area |
| `connections.yaml` | Doorway destinations and one-way flags (R11.2) |
| `hud.yaml`, `audio.yaml`, `text.yaml`, `charmap.yaml`, `hooks.yaml` | HUD layout, audio assignments with priorities, strings, character map, hook registration |
| `maps/*.json` | One Tiled_Map per Room: Room_Type, dimensions, Metatile layer, placements, Doorways, entry positions, Ability_Gates with `guards`, Hazard_Markers, Save_Points, Checkpoints, reward markers, Minimap position |
| `graphics/*.png` | Indexed-color Tile graphics |
| `audio/*.txt` | FamiStudio text exports |
| `hooks/*.c` | Game_Hook and custom Archetype source |

Each YAML file has one Schema in `engine/schema/` (R3.6).

---

## 7. Error Handling

| Condition | Behavior |
|---|---|
| Config_Error at any validation stage | All errors in the stage are reported. No ROM is written. Exit status non-zero (R4.10, R4.12). |
| Warning (armor progression, scanline overflow, placement density, reciprocal span mismatch, RAM reserve below 205) | Printed, build succeeds. |
| Bank overflow | ld65 error is parsed into "bank X over by N bytes" (R6.7). |
| Frame overrun at run time | `lag_flag` is set. The harness fails the test. Release builds drop the frame's buffer flush and continue. |
| Save write failure | One retry, then the error text, and the previous record stays valid (R44.26). |
| Corrupt save | Message and New Game (R44.5). |
| Stack overflow | The harness checks 16 bytes of margin. Release builds have no run-time check. |
| Unknown state byte | Each `switch` has a `default:` case that sets a safe state and increments a debug counter, visible in the harness. |
