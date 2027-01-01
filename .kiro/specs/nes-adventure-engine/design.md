# Design Document: NES Adventure Engine

Companion to [requirements.md](requirements.md) and the files under `requirements/`. Requirement references use the form "R23.8" (Requirement 23, criterion 8). Terms in `Capitalized_Snake_Case` are defined in the glossary.

Numbers marked **(planning)** are estimates that the Milestone 1 spike replaces with measurements (R50.2). Section 11 lists the problems found in the requirements while designing and how each was resolved.

---

## 1. Overview

The system has two halves.

- **Host side.** A Python **Build_Tool** validates a Game_Project, converts it into ROM_Data_Tables, drives cc65 and writes one deterministic `.nes` file. An **Emulator_Test_Harness** (Mesen, Lua) tests the ROM.
- **Target side.** A C99/cc65 **Engine** with assembly hot paths runs on an MMC3 cartridge with 2 KB of RAM. The Engine reads only ROM tables. It never parses text (R5.2).

### 1.1 Key design decisions

| # | Decision | Reason | Reversible? |
|---|---|---|---|
| D1 | Build_Tool is Python 3.11+, with `jsonschema`, a line-number-preserving YAML loader, and Pillow for PNG. | Best library fit for YAML, JSON Schema, PNG and property tests (Hypothesis). Speed is not a concern. | Yes, it is host-only. |
| D2 | Schemas are JSON Schema files stored as YAML or JSON in `engine/schema/`. | R3.6 needs one Schema file per Game_Config file type. The same files drive validation and documentation. | Yes |
| D3 | All content dispatch (Archetype, hook, state) uses generated C `switch` statements. There are no function-pointer tables. | R31.18 to R31.20. The switch also works with cc65 bank trampolines. | No, it is required. |
| D4 | Banked code is called through cc65 `#pragma wrapped-call` trampolines that live in the fixed bank. | cc65 has no native banking. This restores the previous bank after each call (R28.14, R37.13). | Yes |
| D5 | Data layout is structure-of-arrays for every pool. Hot variables are in zero page. | Policy in ram-budget.md. cc65 indexes byte arrays much faster than struct arrays. | Yes |
| D6 | Collision, Streaming, OAM build and the PPU flush are hand-written 6502 assembly with C-callable interfaces. | R9.23. Documented in `docs/asm-routines.md`. | Yes |
| D7 | Sprites are 8×8. Background pattern table is `$0000`, sprite pattern table is `$1000`. | Gives clean A12 edges for the MMC3 scanline counter. | Revisit in M1 if 8×16 saves OAM. |
| D8 | Vertical Rooms use a **second IRQ split** where the scroll ring wraps over the HUD rows (§4.3). | A 2 KB VRAM ring cannot hold a static HUD and a wrapping Playfield otherwise. This is the highest technical risk. | M1 spike proves or kills it. |
| D9 | The Build_Tool emits per-Room Metatile "twins" for Metatiles that can change at run time (§5.3). | Keeps the collision lookup constant-time and the Room map read-only in ROM. | Yes |
| D10 | Music is converted with a pinned FamiStudio CLI call (§11, item 9; DR3). | The FamiStudio binary data format is large to reimplement. | Yes |

### 1.2 Assumptions made in this design

1. Controller mapping: A is jump, B is attack, Select cycles Weapons (R23.16), Start pauses. R14.7 implies a pause button but no requirement defines the pause behavior. Pause freezes gameplay, keeps music and HUD running, and shows a configurable text string.
2. Player Health, maximum Health, the remaining uses of a Temporary_Weapon and Item_Ammo are unsigned 8-bit values. Config_Error above 255. The requirements do not state a width.
3. NES 2.0 or iNES 1.0 header: mapper 4, battery bit set and 8 KB of PRG-RAM at `$6000` to `$7FFF` that hold only the Save_Record (R1.5, R52.1).
4. Modes without a HUD are the title screen and the boot sequence only. Every other mode keeps the HUD_Band (R45.2).

---

### 1.3 Feature gating (R2.10, R2.11)
Decided in docs/spec-proposals/engine-features-for-every-game.md. Three kinds of build symbol. (1) Content symbols, set by the Build_Tool from the Game_Project (for example `ITEMS`, `GATES`, `CHECKPOINTS`, `SLIDE`, `DRIFT`, `ENV`, the Sound_Engine features of the songs, `SAVES`, `SCREENS`, `BOSS_EXITS`, `MANA`, `STUDIES` of design/05, `LEVITATE`, `LIGHTS` of design/03): they keep a game that does not use a feature from paying its bytes, and they are the only way a feature is turned on. (2) The game build symbol `GAME`, set by the plain build command `nesbuild build <project>` (no option; task 15D.1 makes it the default, the view-only ROM moves to `--viewer`). (3) Test symbols (`ARENA`, `TOUR`, `PLAYTEST`, `DEMO`, `VIEWER`, `NOTEST` and the probe options): they select harness code, test controls and stand-ins only. A test symbol may also select a faster or smaller variant of a feature for a test ROM, but never the only implementation of it. A ROM-specific symbol on a feature is a defect, recorded in tasks.md with the task that removes it.

## Design parts

| File | Sections | Contents |
|---|---|---|
| [design/01-architecture-and-build.md](design/01-architecture-and-build.md) | 2, 6, 7 | Repository, build flow, Build_Tool, Limit_Report, ROM tables, Room blob, error handling |
| [design/02-runtime-and-video.md](design/02-runtime-and-video.md) | 3, 4 | Bank layout, RAM, frame loop, CPU budget, game modes, nametable layout, HUD split, Streaming, transitions |
| [design/03-player-and-world.md](design/03-player-and-world.md) | 5.1 to 5.4, 5.15, 5.19, 5.23, 5.24 | Fixed-point, collision, dynamic Metatiles, Player state machine and movement, Camera, Doorways |
| [design/04-combat-enemies-bosses.md](design/04-combat-enemies-bosses.md) | 5.5 to 5.7, 5.16 to 5.18, 5.26 to 5.28 | Combat, Enemy pool and spawning, Boss framework, built-in Archetypes, hit reactions and Items, freezing and the Fireball |
| [design/05-progression-saves-presentation.md](design/05-progression-saves-presentation.md) | 5.8 to 5.14, 5.21, 5.22, 5.25 | Flags and drops, Checkpoints and title flow, HUD, sprites and OAM, audio, text, hooks, cross-component flows |
| [design/06-verification.md](design/06-verification.md) | 5.20, 8, 9, 10, 14 | Reference_Game and Build_Tool checks, correctness properties, test strategy, milestones, documentation deliverables |

Section numbers are unique across all parts. Cross-references such as "§5.9" name the section, and this table gives its file.

---

## 11. Issues Found in the Requirements

The requirement changes that resolve these issues are listed in the Resolution column. Item 1 was closed by the hardware run of 2026-12-04 (test_harness/hardware/results/2026-12-04-d79789682553.md).

| # | Issue | Resolution | Status |
|---|---|---|---|
| 1 | HUD and vertical scrolling cannot share a 2 KB nametable ring. | R45.11 limits the fixed scanline to the first split. R45.17 adds the second scroll write. | Resolved: proved on hardware 2026-12-04 (test_harness/hardware/results/2026-12-04-d79789682553.md; FPGA mapper core only). |
| 2 | Segmented Boss history exceeds the 32-byte Boss_State. | R36.20 limits `(part_count - 1) x follow_lag` to 24. | Resolved |
| 3 | Placement flag array sized for 32 but R29.27 allows 256. | R6.36, R29.29. | Resolved |
| 4 | Saved_Flag_State shadow and override list were not counted, which put the RAM reserve at 188 bytes against 205. | R6.35 removes the shadow (a Game Over Continue and a death read RAM only, R52.7; the title CONTINUE reads the Save_Record, R52.6). R48.19 fixes Max_Active_Enemies at 5. ram-budget.md estimated 336 bytes of reserve; task 5 measured the spike and the estimate is now 224 bytes (DR6). | Resolved. M2 re-measures (R50.5). |
| 5 | (Removed: the Minimap was dropped from the project.) | | Removed |
| 6 | HUD palette and Ammo flash. | R45.12, R45.15 reserve background palette 3. | Resolved |
| 7 | Dynamic Metatiles needed a limit. | R6.33, R6.34. | Resolved |
| 8 | No Fade_Transition duration check. | R13.5. | Resolved |
| 9 | FamiStudio text export is not the engine format. | R46.8, R50.2. DR3: the pinned FamiStudio 4.5.4 command line reads the text export and writes ca65 data for the engine; the Build_Tool checks the export first and the result after (R46.12). | Resolved (task 3.2, DR3). |
| 10 | Gate geometry unknown. | R39.3, R39.12, R39.13, R4.9. | Resolved |
| 11 | Default `Max_Active_Enemies` 5 versus budget 8. | ram-budget.md sizes the pool for 5; task 10.8 lowered the default and the Reference_Game value to 4 (decision 40 of docs/spec-proposals/combat-10-7.md). | Resolved |
| 12 | Milestone order conflict. | R48.38 reworded. | Resolved |
| 13 | Pause undefined. | R22.12, R22.13. | Resolved |
| 14 | Health width undefined. | R40.9. | Resolved |
| 15 | DPCM sample fetches stall the CPU and delay the Scroll_Split writes: with DPCM playing, the split IRQ's timed writes landed up to 5 dots late on 1 to 16 of about 370 frames (task 5; cause inferred from the DMC DMA, not logged per frame). | R46.12 already makes DPCM a Config_Error unless the game enables it; the Build_Tool also refuses an `audio.s` that enables it, citing this limitation. Drums use the noise channel. Revisit if a game needs sampled drums. | Known limitation; DPCM refused (R46.12) until a split-safe method exists |

---

## 12. Decision Record

Decisions that the Milestone 1 spike makes. The spike writes the outcome here.

| ID | Decision | Options | Decided by | Outcome |
|---|---|---|---|---|
| DR1 | Vertical Room second split (D8, R45.17) | Second IRQ for distance 2 to 191 scanlines; for distance 1 the first IRQ handler waits one scanline and writes (latch 0 avoided). Fallback: four-screen VRAM board. | M1 exit test 4 | Chosen (task 2.5, emulator). Confirmed on hardware 2026-12-04 (NES-001, flash cartridge, FPGA mapper core; test_harness/hardware/results/2026-12-04-d79789682553.md). Real MMC3 chip revisions not tested. |
| DR2 | HUD CHR handling (R45.12) | Switch only BG bank R0 in the split IRQ; R1 (Area bank) is set in the NMI; HUD has 128 tiles. Fallback: reserve 64 HUD tiles and background palette 3 in every Area bank. | M1 timing measurements | Chosen (task 2.3, emulator). Confirmed on hardware 2026-12-04 (test_harness/hardware/results/2026-12-04-d79789682553.md): the HUD stays still in every mode. FPGA mapper core only. |
| DR3 | Audio conversion (R46.8) | Chosen: the command line of the pinned FamiStudio 4.5.4 application, called by the Build_Tool on the text export: `dotnet FamiStudio.dll <export.txt> famistudio-asm-export music.s -famistudio-asm-format:ca65 -export-songs:<n>` and `famistudio-asm-sfx-export sfx.s` for effects. The application is a .NET 8 program; the .NET 8.0.34 runtime is pinned in `tools.toml` and unpacked by `setup-tools`. Options tested: (1) the command line: it reads the FamiStudio text export, runs headless with no display on macOS arm64, and gave byte-identical output on 3 runs; the Linux zip has the same `FamiStudio.dll` and needs only the .NET runtime (not run on Linux). (2) A Python converter: not built; it would reimplement about 2,800 lines of `FamitoneMusicFile.cs` (pattern compression, envelopes, instrument sorting) and would need a check against FamiStudio for every engine change. The command line exits 0 on every error and exports an unknown instrument silently, so the Build_Tool checks the export text first and judges the result by its output and files. The music file lists the `FAMISTUDIO_USE_*` defines that the songs need; the Build_Tool compares them with `audio.s` and stops with the file, track and feature (R46.12). Evidence: `build_tool/tests/test_audio_convert.py` (two ROM builds from the sample export, one hash) and `test_harness/tests/test_audio_converted_song.py`. | M1 exit test 5 | Chosen (task 3.2) |
| DR4 | Sprite size (D7, R9.27) | 8×8 (chosen). 8×16 halves OAM entries but needs odd tile bases for MMC3 A12 timing. | Revisit if OAM build time exceeds budget | 8×8 |
| DR5 | Fixed-bank fit (§3.1) | Options: place Collision_System, Player physics, OAM builder, Streaming, Enemy and projectile loops, Save and the tables in the fixed banks (design 3.1 as first written); or keep only what R9.5, the interrupts and cross-bank calls require in the fixed banks and call every other subsystem through one trampoline per frame. Chosen: the second. Measured with the spike: `$E000` bank 6,978 of 8,186 (6,847 without the 131-byte spike set-up; 3,563 of them are the Streaming builders, which run only in the main loop), `$C000` bank 3,584 of 8,192 Engine plus 696 harness test code (demo build: 3,463 plus 1,958). The full Engine placed as in §3.1 needs about 22.8 KB of fixed space by estimate against 16.4 KB. The fixed banks hold the interrupt core, bank switching, Sound_Engine, Collision_System, cc65 runtime, Engine API, generated dispatch, Metatile_Table, the fixed tables and the OAM builder (about 6.3 KB in `$E000` and 6.8 KB in `$C000` by estimate). Player physics, Enemy and projectile loops with the built-in Enemy_Archetypes, the Streaming builders, the Boss framework, Save and Room load, and the HUD and text code are in code banks, called with `#pragma wrapped-call` once per subsystem per frame. Measured cost of one banked call (`_call_bank`): 136 cycles in the wrapper, about 156 with the call site, 13 to 14 bytes per call site; five to seven calls per frame cost 780 to 1,090 cycles (2.6 to 3.7 percent), added to the cycle budget. Fallbacks in order: move fixed tables read by one bank into that bank; drop unused audio features (708 bytes); compact Streaming builder; `room_dir` in a data bank. A DPCM sample budget in the fixed banks (about 1 KB was estimated) is deferred until a game enables DPCM. | M1 link map | Chosen (task 5 analysis, emulator figures). Re-measure at M2 with the Build_Tool's per-bank report. |
| DR6 | RAM reserve (R9.26) | Options: keep the plan; remove unplanned items; lower the target. Measured with the spike: Engine zero page 101 of 136 (plan: 35 left for the unbuilt parts, estimated need about 55), Engine RAM 425 of 936. Against the plan the Sound_Engine is 14 bytes more (174 against 160, 196 with the optional music features), the Streaming entry buffer of DR7 (74) and cc65 library data (37) are not in the plan. Full-game projection, plan rows for the unbuilt parts: reserve 209 bytes with the spike audio configuration and 187 with the music features, against 205 (minus up to 20 if the unbuilt parts need more zero page than the plan); the earlier estimate of 336 does not hold. Chosen: remove the `initlib` call (+37), build fade palettes in the queue entry instead of a 32-byte buffer (up to +32), keep R9.26 at 205; projection 224 to 246 with the first change alone, up to 256 to 278 with both. Measured with real songs (task 5; Mercury and Mars of a CC0 pack with the VRC6 and DPCM parts removed): the Sound_Engine is 177 bytes of RAM with Mars's features (FamiTracker tempo, volume track) and 191 with Mercury's (also slide notes and vibrato), zero page 8, ROM 2,200 and 2,436 bytes (1,972 in the spike configuration), against the 196 assumed. With these the projection is 229 to 283 (Mercury's set) and 243 to 297 (Mars's). The plan table is updated (Sound_Engine 196, Streaming buffer 74, `ram_max` 1,046). Fallbacks: software stack 96, then a requirements decision on R9.26. The limits apply to the total of the Engine and the harness and demo test variables, which are in separate segments; the reserve estimate uses the Engine only. | M1 exit test 3 | Chosen (task 5 analysis, emulator figures). Re-measure at M2 (R50.5). |
| DR7 | Stream entry buffer (R9.18, R10.19) | Dedicated `stream_buf` slot, separate from the generic PPU queue; generic queue limited to 40 of 80 units in a frame with a stream entry. Buffer sized for the larger of a column and a row. Fallback: add an increment-32 entry type to the generic queue. | Task 2.4 measurements | Chosen (task 2.4, emulator). Resize for rows in task 2.5. Confirmed on hardware 2026-12-04 (test_harness/hardware/results/2026-12-04-d79789682553.md): no wrong columns or rows at walk and run speed in either Room. |
| DR8 | PPU flush budget (R9.7, R45.13) | Plain-loop flush with an 80-unit budget (about 48 to 64 data bytes per frame, about 34 with a Streaming entry); deferral carries the rest. Fallback: unrolled `$2007` flush for more throughput. | Task 2.1 measurements | Chosen (task 2.1, emulator). Revisit if HUD, fade or Message_Screen tasks need more. |
| DR9 | Sound_Engine update budget (R9.24, R46.8) | The sound update runs in the NMI after the PPU work (OAM DMA, buffer flush, PPU registers, Scroll_Split set-up), which keeps IRQs masked and ends inside vblank. The NMI then executes `cli`, so the split IRQ can interrupt the sound update. The update's budget is then the frame and the next NMI, not the split. Measured worst `famistudio_update`: hand-written song 2,613 cycles (2,805 with two effects); converted FamiStudio export 3,437 (3,629 with two effects). Worst NMI 4,998 (hand-written) and 5,822 (converted), leaving at least 23,958 of the 29,780 cycles of a frame. The reason: instrument reloads at loop and pattern starts cost about 200 cycles each, and with IRQs masked for the whole NMI the converted song ended 53 cycles before the split IRQ was due. Fallback: run the sound update in the main loop, with catch-up ticks for lag frames. Real songs (task 5, 2A03 channels only, measured in the Rooms): worst tick Mercury 4,386 cycles (4,794 with two effects, mean 1,339) and Mars 3,491 (3,773) with DPCM; without DPCM Mercury 4,007 (4,403) and Mars 3,335 (3,532). The worst ticks are pattern starts, where every channel reads its stream. Chosen: the plan stays at 3,700 cycles (design 3.4), because raising it to 5,000 would put the design 3.4 table over the frame once the 10 percent reserve is counted, and a per-song limit: a song whose worst `famistudio_update` tick, with the game's configured number of effect streams busy (2), exceeds 3,700 cycles is refused. The message names the song, the track and the pattern and row of the worst tick, so that a composer can thin that pattern. Mercury is refused (4,403 at pattern 5, row 0), Mars passes (3,532). The check lives in the harness (`test_harness/harness/song_limit.py`, tested in `test_audio_real_song.py`), because the Build_Tool does not run an emulator (its output is deterministic and CI on Linux has no Mesen); task 7.5 adds the Build_Tool report and enforcement per Game_Project, from a measurement step or a conservative static estimate. | Task 3.1, 3.2 and 5 measurements | Chosen (task 3.2, emulator). Confirmed on hardware 2026-12-04 (test_harness/hardware/results/2026-12-04-d79789682553.md) for the hand-written song and one sound effect: the split is stable and the tempo is steady. Real songs were measured in the emulator only. |

---

## 13. Requirement Coverage Matrix

Every requirement appears in at least one design section. Section numbers refer to this document.

| Req | Topic | Design sections |
|---|---|---|
| 1 | Engine and Game_Project separation | 2.1, 2.3, 5.20 |
| 2 | Layout and build | 2.1, 2.2, 5.20 |
| 3 | Game_Config formats | 2.4, 6.5, 8 (P1, P2) |
| 4 | Validation and errors | 2.2, 2.5, 5.20 |
| 5 | Deterministic conversion | 2.2, 2.3, 6.1, 6.2 |
| 6 | Limit checks | 2.6, 3.2, 5.3, 6.4 |
| 7 | Behavior archetypes | 5.6, 5.14, 5.16 |
| 8 | Game_Hooks | 5.14, 9.4 |
| 9 | Technical constraints, Metatiles, determinism | 2.3, 3.1 to 3.4, 4.4, 5.2, 9.4, 8 (P4, P21) |
| 10 | World map and Rooms | 4.1, 4.4, 5.19 |
| 11 | Doorways | 5.19, 6.3 |
| 12 | Transition_Scroll | 4.5 |
| 13 | Fade_Transition | 4.6 |
| 14 | Transition rules and Direct_Load | 4.5 to 4.7, 5.19 |
| 15 | Physics units and ranges | 2.4, 5.1, 5.15 |
| 16 | Ground movement and jumping | 5.15 |
| 17 | Collision and Physics_Step | 5.2, 5.4 |
| 18 | Ability movement | 5.15 |
| 19 | Damage, Knockback, hazards, pits | 5.15 |
| 20 | Ladders | 5.15 |
| 21 | (Removed: swimming and breath were dropped from the project.) | 5.15 |
| 22 | Player state machine | 3.5, 5.4 |
| 23 | Combat | 5.5, 5.21 |
| 24 | Shared Enemy parameters | 5.6, 5.17 |
| 25 | Built-in Enemy_Archetypes | 5.16 |
| 26 | Hit reactions | 5.17 |
| 27 | Enemy runtime state and randomness | 5.6, 5.17 |
| 28 | Custom Enemy_Archetypes | 5.6, 5.14 |
| 29 | Spawning and despawning | 5.6, 5.19 |
| 30 | Sprite budget and flicker | 5.11 |
| 31 | Lifecycle state machine | 5.6, 5.7, 5.17 |
| 32 | Boss encounters | 5.7, 5.19, 5.21 |
| 33 | Boss framework | 5.7 |
| 34 | Phase_Runner and Duelist | 5.7 |
| 35 | Arena_Hazard and Weak_Point | 5.3, 5.7 |
| 36 | Segmented and Summoner | 5.7 |
| 37 | Custom Boss_Archetypes | 5.7, 5.14 |
| 38 | (Removed: Minibosses were dropped from the project.) | 5.18 |
| 39 | Abilities and progression | 5.3, 5.8, 5.21 |
| 40 | Health, Ammo | 5.18 |
| 41 | Items and classification | 5.18 |
| 42 | Drops and eviction | 5.8, 5.21 |
| 43 | Placed_Items and flags | 5.8, 5.19, 5.21 |
| 44 | Checkpoints | 5.21 |
| 45 | HUD | 4.1 to 4.3, 5.10 |
| 46 | Audio | 5.12, 5.21 |
| 47 | Text and Starting_State | 3.5, 5.13, 5.21, 6.5 |
| 48 | Reference_Game | 5.20 |
| 49 | Harness and hardware tests | 9 |
| 50 | Milestones and vertical slice | 10, 12 |
| 56 | Mana and spells | 5.22 |
| 57 | Levitate | 5.23 |
| 58 | Unlit rooms | 5.24 |
| 59 | Study rooms and teleport | 5.25 |
| 60 | Freezing | 5.26 |
| 61 | The Fireball Archetype | 5.26 |
| 64 | Stun spells | 5.27 |
| 65 | Moving platforms | 5.28 |
