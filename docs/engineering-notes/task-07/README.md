# Task 7 technical notes: the Content_Pipeline stages for the slice
Plain guide: [../../task-guides/task-07/README.md](../../task-guides/task-07/README.md)

## What this task is for

Task 7 finishes the Build_Tool for the first slice. Task 6 read and checked the game's files. Task 7 turns them into the bytes of a ROM and produces a `.nes` file that you can start in an emulator or on the Everdrive. The ROM only **views** the game (it draws the Rooms and scrolls through them), but every byte of it comes from the game's own files (R2.3, R2.4, R5.3; design 2.2, 2.3, section 8 P5).

## Glossary

| Term | Plain meaning |
|---|---|
| **Content_Pipeline** | The Build_Tool stage that converts the game's data (Rooms, pictures, physics values) into ROM tables. |
| **ROM_Data_Table** | A block of bytes in the ROM, for example the Metatile_Table or one Room. |
| **Bank** | An 8 KB piece of the ROM. The MMC3 chip shows only some banks at a time. |
| **Limit_Report** | A table printed after each build: how much of each limit the game uses. |
| **Deterministic build** | The same input files always give the same ROM bytes. |
| **View-only ROM** | A ROM built with the build option `VIEWER`: no Player, no Enemies, no sound. It only draws and scrolls Rooms. |

## The parts

| Sub-task | Result | Guide |
|---|---|---|
| 7.1 | Physics values: decimal numbers become the whole numbers the NES uses, nonsense values are rejected, and the jump height and distance are worked out frame by frame. This gives the Physics_Report. | [7.1-physics-model.md](7.1-physics-model.md) |
| 7.2 | The Metatile_Table and the Room rules (size, tiles, Doorways, Doors, connections). Each Room becomes a byte block (the Room blob). | [7.2-room-blobs.md](7.2-room-blobs.md) |
| 7.3 | PNG pictures become CHR (the NES tile format). The Area palettes are checked and written. The HUD colour reservation is enforced. | [7.3-png-to-chr-and-palettes.md](7.3-png-to-chr-and-palettes.md) |
| 7.4 | Rooms, items and bosses get fixed numbers (Room index, flag numbers). The bank packer decides which table goes in which bank. It writes the map file and the symbol file. | [7.4-bank-packer-flags-map.md](7.4-bank-packer-flags-map.md) |
| 7.5 | The Limit_Report: used amount, maximum and percentage for each limit, and an error when a game goes over. | [7.5-limit-report.md](7.5-limit-report.md) |
| 7.6 | Three generated C files that carry game facts into the Engine: Archetype dispatch, the Hook_Table and the game constants. The Engine never contains anything of one game. | [7.6-generated-c.md](7.6-generated-c.md) |
| 7.7 | Property tests (200 generated examples each): every table decodes back to what was written, and builds repeat byte for byte. | [7.7-determinism-and-round-trips.md](7.7-determinism-and-round-trips.md) |
| 7.8 | Sprite sheets become sprite Tiles in CHR, with the `sprite_table` and the `projectile_table`. | [7.8-sprite-definitions-and-tables.md](7.8-sprite-definitions-and-tables.md) |
| 7.9 | The build command produces the ROM. Part A: the stages `pipeline`, `compile`, `link` and `rom`. Part B: the three-Room template game. Part C: the Room loader and an automatic tour through the Rooms. | [7.9-view-only-rom.md](7.9-view-only-rom.md) |
| 7.10 | Group check: the template builds twice to the same ROM, the Limit_Report matches its golden file, and the full suite was run. | [7.10-group-check.md](7.10-group-check.md) |

## How the parts fit together

`python -m nesbuild build <project>` runs six stages and stops at the first one that fails (nothing is written after an error).

| # | Stage | What happens | Sub-tasks used |
|---|---|---|---|
| 1 | `prepare` | Checks the output folder is outside the Engine and the game. Deletes an old `.nes`. | 6.1 |
| 2 | `load` | Reads every YAML and Tiled file and checks it against its Schema. | 6.2 to 6.4 |
| 3 | `pipeline` | Physics, Metatile_Table and Room blobs, palettes and CHR, sprites, flag numbers, the bank packer, the generated C, the Limit_Report. | 7.1 to 7.8 |
| 4 | `compile` | cc65 and ca65 compile the Engine, the generated C and `game_data.s`. A warning is an error. | 7.6, 7.9 |
| 5 | `link` | ld65 links with an MMC3 configuration written for this ROM. | 7.9 |
| 6 | `rom` | Checks the linked image against the packer and writes the one `.nes` file, last. | 7.9 |

The same inputs give the same ROM in any folder (P5). Quick check done for 7.10: two builds of `games/template` into two folders both gave the SHA-256 `5a3596f279133c8b2f7bd653847c74fb39d7db6c146f14a9fda87d53144add12`.

## What the view-only ROM proves

* The Build_Tool output is complete enough to boot: the ROM starts in headless Mesen, runs without lag and shows the palettes of `areas.yaml`.
* The Engine uses only the game's data. A second game project with much bigger Rooms (100 by 13 and 16 by 120 Metatiles) is drawn correctly with no Engine change (R1.3).
* The tour loads Room 0 (Horizontal_Scrolling), Room 1 (Vertical_Scrolling) and Room 2 (Non_Scrolling) in order, and the picture of every first and last screen equals the Room's map.
* The HUD does not move while the Playfield scrolls, and the loader switches banks without a stale value for the NMI.
* Measured with 0 lag frames in the tour: 606 bytes of RAM reserve (205 are required), 426 bytes left in the fixed-bank code space, and the ROM is 147,456 bytes (37.5 percent of the limit).

## How to run everything

Build the template ROM (written to `build/template/template.nes`):
```
cd /Users/jeff.steele/nes-adventure-engine
.venv/bin/python -m nesbuild build games/template
```
Build into another folder (for the repeat-build check):
```
.venv/bin/python -m nesbuild build games/template --build-root /tmp/b1
```
Run it in Mesen (watch about 25 seconds: Room 0 scrolls right, Room 1 scrolls down, Room 2 stays 5 seconds, then it repeats; START pauses, SELECT skips to the next Room):
```
tools/mesen/darwin-arm64/Mesen.app/Contents/MacOS/Mesen --doNotSaveSettings build/template/template.nes
```
On the Everdrive N8 Pro (mapper 4, 128 KB PRG, 16 KB CHR): copy `build/template/template.nes` to the SD card, eject, pick it in the menu.
```
cp build/template/template.nes /Volumes/EVERDRIVE/
diskutil eject /Volumes/EVERDRIVE
```
Quick Build_Tool tests (seconds, not the full suite):
```
.venv/bin/python -m pytest -q --timeout=300 --no-cov -p no:cacheprovider build_tool/tests/test_limit_report.py build_tool/tests/test_physics.py
```
The full run (about 50 minutes) is in `7.10-group-check.md`.

## Open items and not verified

The Limit_Report of the template says "not yet available" for these rows:

| Row | Waits for |
|---|---|
| Enemy_Archetypes | Task 10.3, the Archetype registry |
| Boss_Archetypes | Task 11.2, the Archetype registry |
| Custom_Enemy_Archetypes and Custom_Boss_Archetypes | The task-7.6 hooks stage still has no `hooks.yaml` Schema. The row text says task 7.6, but the Schema is not part of 7.6; a later task has to add it. |
| Fade_Transition Doorways | The graph stage (design 2.2 stage 3, R11.20) |
| Music data size | The audio data pipeline: no song is packed into the ROM yet |
| Worst `famistudio_update` tick | A measurement file from the harness `song_limit` tool. Without it the build prints a warning, not an error. |

Other things the later tasks must do:
* No Player, Enemy, collision, sound or Game_Hook runs in the ROM. The Camera rules, backward scrolling and Doorway triggers belong to task 9.1.
* The Room blob has no placements, items, gates, markers or Boss section yet.
* Area CHR banks are Area 0's in the loader. A game with two Areas needs the CHR banks in `area_table`.
* Music, text and `minimap_grid` are not packed.
* `cli.py` and `tools.py` are below 90 percent coverage (see `7.10-group-check.md`).

## Open decisions for the user (from the guides)

1. **Metatile_Table source** (7.2): `config/metatiles.yaml`, added by me, because the spec names no file.
2. **Entry_Position** (7.2): read as the Player's position in the destination Room. R11.26 is not turned into an error because R11.27 to R11.30 do not list it.
3. **HUD colours** (7.3): decided by the user. Palette 3 comes from the optional `palette` field of `hud.yaml` (R45.28, with an Engine default). The Schema has the field. The Engine reads it in task 13.1.
4. **Metatile palette 3** (7.3): refused by `check_hud_reservation`, not by the Schema. Changing the Schema to "0 to 2" would change an existing test.
5. **Room index** (7.4): declaration order in `areas.yaml`. Room 0 is not necessarily the Starting_State Room.
6. **Symbol and map file formats** (7.4): chosen by me; the spec does not define the symbol file.
7. **Defeated_Flag per placement** (7.4): a Boss placed in two Rooms would get two flags. Should a definition have exactly one placement?
8. **Miniboss reward** (7.4): a Miniboss has a reward flag only if its record has a `reward` key. The Schema task must keep that name.
9. **Save_Record size** (7.5): it includes the 9-byte name, so 98 bytes. Decided: design 5 now says 98.
10. **HUD element count** (7.5): the spec names no maximum, so it is reported with none.
11. **Missing song measurement** (7.5): a warning. Decided by the user: it stays a warning, because some games or Rooms have no music.
12. **Sprite indices** (7.8) follow the order of names; Area sprites that no Room shows are a warning; custom projectile motions are written as motion 3 until `hooks.yaml` has a Schema.
13. **`n` in `ROOM n`** (7.9) is the Room index (0 based). One line changes it to index plus one.
14. **`mt_pal` RAM or ROM** (7.9, decide at task 9.1): 256 bytes of RAM today, or a sixth 256-byte array in the Metatile_Table (no RAM, 256 bytes of ROM), or a shift in `stream.s` (about 200 more cycles in the builder).
15. **Hook function signature** (7.6): `void f(void)` for now; task 13.6 documents the arguments (R8.2).
