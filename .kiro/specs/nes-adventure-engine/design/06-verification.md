# Design Part 6: Verification, Milestones and Documentation

Part of the NES Adventure Engine design. The overview, key decisions, issues, decision record and coverage matrix are in [../design.md](../design.md). Terms are defined in [../requirements/00-introduction-and-glossary.md](../requirements/00-introduction-and-glossary.md). Requirement references use the form "R23.8".

---

## 8. Correctness Properties

Each property is tested where noted. "Host" means Python tests with Hypothesis. "Emu" means a Mesen harness test with a generated or recorded input sequence. "HW" means Hardware_Test_Checklist.

| ID | Property | Requirements | Test |
|---|---|---|---|
| P1 | YAML parse, write, parse yields an equal structure (Game_Config, Archetypes_File including the boss section). | R3.7, R28.23, R37.19 | Host |
| P2 | Tiled read, write, read yields an equal Room_Header and Metatile_Map. | R3.8 | Host |
| P3 | Decoding every ROM_Data_Table returns the originating record. | R5.10 | Host |
| P4 | Metatile_Map to nametable and attributes and back returns the original map. | R9.18 | Host (ring model) and Emu |
| P5 | Two builds of unchanged inputs give byte-identical ROMs and tables. | R2.4, R5.3 | Host and CI |
| P6 | Decimal to Fixed_Point_8_8 to decimal round trip for multiples of 1/256. | R15.12 | Host |
| P7 | Full-jump height from standing equals the Physics_Report within 1 pixel. Tap_Jump ≤ Full_Jump. | R15.13, R16.20 | Emu |
| P8 | At most one Coyote jump per loss of ground. One Jump_Buffer press starts at most one jump. | R16.17, R16.18 | Emu |
| P9 | Downward velocity never exceeds the terminal fall velocity. Per-axis displacement ≤ 16. No overlap with solid Metatile after any Physics_Step. | R16.19, R17.16, R17.17 | Emu |
| P10 | While climbing, the hitbox center equals the ladder column center. | R20.10 | Emu |
| P11 | (Removed: swimming and breath were dropped from the project.) | R21.9 | Emu |
| P12 | Every Player_State change is in the transition table. | R22.11 | Emu |
| P13 | Every Lifecycle_State change is in the lifecycle table. Behavior_State changes only while active. | R31.26 | Emu |
| P14 | Each Enemy or Boss loses Health at most once per Swing. | R23.19 | Emu |
| P15 | A press with insufficient Ammo leaves Ammo, projectile count and Swing state unchanged. | R23.20 | Emu |
| P16 | No ranged projectile starts with a purely downward velocity. Consecutive shots are at least `fire interval` apart. | R23.21, R23.23 | Emu |
| P17 | Invulnerable, armored and piercing rules from R26.21, R26.24 and R26.25 hold for any hit sequence. | R26 | Emu |
| P18 | Enemy_Random is deterministic per seed and per Room load. | R27.13, R27.14 | Emu |
| P19 | Defeat, leave, return yields one active Enemy at the original position. | R29.29 | Emu |
| P20 | OAM order contains every active sprite once, within category budgets, with the Player first. | R30.21 | Emu |
| P21 | The same inputs and the same initial state give the same positions and states every frame. Replay is confluent. | R9.21, R9.22 | Emu |
| P22 | Enemy_Pool RAM equals `Max_Active_Enemies × (shared bytes + largest Archetype_State)`. | R28.24 | Host |
| P23 | A Boss using an Enemy_Archetype as a building block matches an Enemy with the same parameters, spawn point, Player track and random state. | R33.11 | Emu |
| P24 | Weak_Point Health drops only when the box is exposed and the hit overlaps it. | R35.15 | Emu |
| P25 | A Segmented Boss is defeated if and only if every part has zero Health. | R36.9 | Emu |
| P26 | A Summoner accepts a hit if and only if no Minion is active or pending. Active Enemies ≤ `Max_Active_Enemies`. | R36.19 | Emu |
| P27 | Duelist telegraph and cycle frame counts equal the configured values. | R34.12 | Emu |
| P28 | At most one Arena_Hazard is active at any frame. | R35.9 | Emu |
| P29 | Drops: sprite use ≤ budget, evictions follow spawn order, expiry equals `Drop_Lifetime`, Protected_Items persist until collected or Room unload. | R42.20 to R42.22 | Emu |
| P30 | At most one reward instance per Boss. A reward is collected at most once between New Game or flag revert. A collected flag means zero instances on load. Loading N times keeps one instance of an uncollected Placed_Item. | R43.13 to R43.16 | Emu |
| P31 | A defeated Boss is never recreated. | R32.5 | Emu |
| P32 | Save round trip: after a write, reading restores the Flag_Bitfield, Ability_Mask, Item_Ammo, maximum values and Respawn_Location unchanged; of two valid Save_Records the newer Sequence_Counter wins, and a wrong checksum is ignored. | R52.9, R52.2 | Emu |
| P33 | Flag persistence: collect, die, and the Item stays collected (the Game Over CONTINUE state is RAM only; the title CONTINUE restores it from the Save_Record). | R44.17, R51.21, R52.6 | Emu |
| P34 | Power loss: cutting a Save_Record write after any byte leaves one valid Save_Record, and CONTINUE restores the older or the newer state. | R52.8 | Emu |
| P35 | Transition_Scroll final Player screen position equals the Doorway Entry_Position on the Transition_Axis and the exit position, clamped into the span, on the other axis; velocity and state are kept. | R12.17 | Emu |
| P36 | HUD_Band stays unscrolled and the Playfield carries the Camera scroll on every frame of a recorded session, for each Room_Type, including both transition kinds. | R45.14 | Emu |

---

## 9. Testing Strategy

### 9.1 Host tests (Build_Tool)

`pytest` plus Hypothesis. Generators produce valid Game_Config trees, Tiled maps, physics files and Archetypes_Files. Invalid-input tests assert exact Config_Error text for each error criterion in R4, R6, R11, R15 and the per-requirement validation lists. The Python Physics_Step reference is the model for P7.

### 9.2 Emulator_Test_Harness (R49)

- **Runner.** Mesen in test-runner mode with Lua. `harness run` builds the template game, runs each test, prints failures and exits non-zero on any failure (R49.2).
- **Input.** A recording is a text file with one line of button states per frame (R49.3). Generated sequences for the property tests use a seeded generator.
- **State access.** Lua reads and writes RAM by symbol using the `.dbg` or `.sym` file that the Build_Tool writes (R49.4).
- **Measurement.** Every run records CPU cycles per frame, peak hardware stack and peak software stack, and fails on overrun or on a 16-byte stack margin (R49.8, R49.9).
- **Save power loss (R52.8).** The Lua runner cuts a Save_Record write after every byte (it stops the write routine and resets), then reads the Save_Slot. It also corrupts one byte of a record and checks that the record is ignored and the other is used, and it measures that a write adds at most one frame (R52.5).
- **PPU checks.** A frame callback reads PPU scroll and nametable state to check the HUD split (P36).
- **CI.** Run on every commit to main. A failing test rejects the commit (R49.10).

### 9.3 Hardware (R49.11 to R49.17)

The checklist in `test_harness/hardware/checklist.md` follows R49.13 to R49.15. A results file per ROM build records date, build id, console and cartridge (including MMC3 revision where known), tester and per-item pass or fail (R49.16). No release is final without every item passing (R49.17).

### 9.4 Other test and documentation rules

- **Emulators (R9.8).** The harness runs on Mesen. FCEUX gets the manual checks of the Hardware_Test_Checklist preparation list.
- **Video standard (R49.18).** The developer guide states that NTSC is supported and that PAL timing and expansion audio chips are out of scope.
- **Hook timing (R8.9).** The harness reports a hook that pushes a frame past one NMI interval.
- **Vblank budget (R9.7).** The harness checks that the NMI finishes its PPU writes and DMA inside vertical blank.

---

## 10. Milestone Mapping

| Milestone | Design content delivered | Gate |
|---|---|---|
| M1 Spike | MMC3 boot, HUD split, one Horizontal and one Vertical Room with Streaming and the second split (D8), Sound_Engine with one track and one sound effect, harness running one recording, Build_Tool stages for tables, CHR and Room blobs only. Measurements of cycles, RAM, fixed-bank size, IRQ timing. | Stable split on hardware. Budgets recorded. §11 items 1 and 9 resolved. |
| M2 Vertical slice | Template Game_Project, 8 Rooms, 1 Area, 2 Abilities, 3 Enemy Archetypes, 1 Boss, HUD. Build_Tool stages used by the slice. | Harness passes. Hardware_Test_Checklist passes. |
| M3 Feature complete | R1 to R47 and R49 against the template and fixtures. | All applicable tests pass. |
| M5 Mage game | The mage game, optimized against the budgets of task 28.10. | Full playthrough on hardware. |

---

## 5. Components (Reference_Game and Build_Tool checks)

### 5.20 Reference_Game, template and Build_Tool-only checks (R1, R2, R4, R6, R7, R48)

- **Template Game_Project (R2.2).** One Area, a few Rooms of each Room_Type, one Ability, one of each Enemy kind needed to boot, and a minimal HUD, audio and text. It builds with no warnings and is used by the harness.
- **Reference_Game (R48).** Content is data only (R48.2, R48.3). The first slice at M2 contains 8 Rooms, 1 Area, 2 Abilities, 3 Enemy Archetypes, 1 Boss (R50.3). Status (2026-12): the content below is not built (M5 replaces M4); the table is kept as the record of what R48 asked for.

| Item | Content |
|---|---|
| Areas (R48.5, R48.11) | Frontier Town, Desert Canyon, Abandoned Mine, Saloon, Bone Gulch, each with its own tileset, palette set, music |
| Abilities (R48.6, R48.7, R48.33, R48.34) | Slide and Double_Jump (Boss rewards), Dynamite and Lasso (pickups), the key items Canteen, Lantern and four keys (ids 10 to 15); 16-bit mask, ids 5 and 6 reserved, no Ability at the start |
| Enemies (R48.8, R48.24, R48.25, R48.40, R48.41) | Rattlesnake (Patrol), outlaw (Shooter), vulture (Sine_Flyer), scorpion or jackrabbit (Hopper), bat (Dropper), cannon (Turret), one Custom_Enemy_Archetype, Armor_Level 1, 2 and 3 examples, a melee Enemy_Weapon |
| Bosses (R48.9, R48.27, R48.28) | Five Bosses, one per Area: Bandit Chief (Phase_Runner, second phase at 50 percent Health), The Train (Segmented), Rock Golem (Background_Boss), The Gunslinger (Duelist), Skeleton Outlaw (Custom_Boss_Archetype); numbers in catalog-13b.md section 8 |
| Minibosses (R48.29) | (Removed: Minibosses were dropped from the project.) |
| Rooms (R48.10, R48.16) | At least 60, with all three Room_Types and dead-ends that hold Items |
| Starting_State and economy (R48.12 to R48.14) | 20 Health, the pocketknife, no Ammo and no Ability; Health pickup 5, Health Upgrade 5; pickups and upgrades as listed |
| Physics (R48.17, R48.31, R48.32) | Values from R48.31. Sanity check: a Full_Jump with `Initial_Jump_Velocity` 5.5 and Gravity 0.25 rises 0.25 × (21 × 22 / 2) = 57.75 pixels (3.6 Metatiles), above the 48-pixel minimum |
| Limits (R48.19 to R48.23, R48.30, R48.35, R48.37) | `Max_Active_Enemies` 4, Drop_Lifetime 480, Drop_Blink_Period 120, Boss rotation exemption true, flag counts within 256 and 32, at least 205 bytes of RAM reserve |

- **Rebuild test (R48.18).** The harness changes the Ability, Enemy and Area definitions of a copy of the Reference_Game and checks that the rebuilt ROM reflects them with no Engine source change.
- **Build_Tool-only checks.** `validate/` implements the R4, R6, R7.7, R7.8, R11.12 to R11.19, R11.21, R11.27 to R11.30, R12.2, R12.3, R13.5, R15, R18.11, R24, R26.15 to R26.18, R28.5 to R28.9, R29.2, R29.3, R30.2 to R30.5, R33.5 to R33.9, R34.2, R34.11, R35.8, R35.11, R36.8, R36.18, R37, R39.7, R39.11 to R39.13, R41.5, R41.6, R42.2, R42.7, R42.8, R43.12, R45.7, R45.22, R45.27, R45.29, R46.7, R46.12 and R47.3 checks, the slide low-passage Config_Error (R18.16), the Weak_Point reachability warning (R35.16), the HUD Tile bank limit of 128 (R45.22), the Boss armor route warning (R48.53), the drift Config_Errors and warning (R54.1, R54.5), the environment validation (R10.26: unknown Ability_ID, unknown palette, value out of range), the key item validation (R39.15), the message-line and `hud_messages` Config_Error (R45.27), and the title text keys including the erase confirmation (R51.13), each with a host test that asserts the exact Config_Error text.
- **Documentation.** The documents of Appendix A are generated or checked in CI so that no Archetype or field lacks documentation (R1.6, R7.6).


---

## 14. Appendix A: Documentation Deliverables

| Document | Contents | Requirements |
|---|---|---|
| `engine/docs/developer-guide.md` | Every Game_Config file, field and Archetype; Fixed_Point_8_8; hazard and pit rules; out-of-scope features; NTSC statement | R1.6, R7.6, R9.20, R15.3, R19.10, R49.18 |
| `engine/schema/*.yaml` | One Schema per Game_Config file type | R3.6 |
| `engine/docs/limits.md` | Every Engine_Limit and its value | R6.1 |
| `engine/docs/hooks.md` | Hook events, signatures, arguments, return values, calling bank | R8.2 |
| `engine/docs/player-states.md` | Player_State set, State_Transition_Table, Player_State_Flags, Blocked_Transitions | R22.3, R22.4 |
| `engine/docs/lifecycle.md` | Lifecycle_State table and Behavior_State counts | R31.3, R31.23 |
| `engine/docs/archetypes.md` | Built-in Enemy and Boss Archetype behavior, Archetype_State and Boss_State sizes, parameters | R25.35, R27.5, R33.13 |
| `engine/docs/custom-archetypes.md` | Archetype_Interface, Archetypes_File Schema, bank rules, worked examples | R28.22, R37.18 |
| `engine/docs/asm-routines.md` | Each assembly routine and its C interface | R9.23 |
| `engine/docs/cpu-budget.md`, `ram-budget.md` | Cycle and RAM budgets | R9.24, R9.26 |
| `test_harness/hardware/checklist.md` | Hardware_Test_Checklist | R49.11 to R49.15 |
