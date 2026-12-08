# Task 9 technical notes: Rooms, the Camera and the transitions
Plain guide: [../../task-guides/task-09/README.md](../../task-guides/task-09/README.md)

## What this task is for
Task 9 makes the world move. Before it, the Engine could load one Room and draw it. After it, the Camera follows the Player through Rooms wider and taller than the screen, the Player walks through Doorways and Doors into other Rooms, the screen scrolls or fades between them, an Area change shows the Area name with a jingle, and a death sends the Player back to the last Area entry. A playable tour of six Rooms in two Areas, and three generated random tours, let you try all of it in an emulator and on the cartridge (R10, R11, R12, R13, R14, R46.1, R51.10, R51.16; design 4.1, 4.5 to 4.7, 5.19).
What it does not do: no Enemies, Items, saves, Minimap, real HUD, ladders, hooks or Ready_Screen (tasks 10 to 19, 12.4 and 13), and no real jingle (13.4).
Status: task 9 is complete. Full suite `ci-task9c.log`: 2,283 passed, exit 0 (commit 59ae8f4). The guides were cleaned up before the close: each describes what is true now, and a History list at its end keeps the dated decisions.
## Glossary
| Term | Plain meaning |
|---|---|
| **Room, Room_Type** | One map. Horizontal_Scrolling scrolls sideways, Vertical_Scrolling up and down, Non_Scrolling is one screen. |
| **Camera** | How many pixels of the Room are off the left (or top) of the screen. It follows the Player inside the middle third of the screen and stops at the Room's ends. |
| **Doorway** | A region at a Room's edge that takes the Player into another Room, with the Entry_Position there. Reciprocal Doorways cover the same span (R11.19). |
| **Door** | A region inside a Room, opened with Up, that always fades to another Room. |
| **Transition_Scroll** | The screen slides from one Room to the next, 64 frames sideways and 52 vertically at speed 4. The Player keeps its other coordinate, velocity and state. |
| **Fade_Transition** | The screen fades out, the next Room is drawn while it is black, the screen fades in. |
| **Area_Intro** | After a fade into another Area: the Area name and a jingle for 3 seconds. |
| **Direct_Load** | Loading a Room while the screen is black, with no scroll. |
| **Respawn_Location** | The Room and Entry_Position a dead Player returns to: the last Area entry, or the start. |
| **Fallback fade** | A scroll that the Engine refuses (a known limit) runs as a fade. |
| **Recording, mark** | A file of one controller state per frame, and named points (`# mark: name`) in it. |
| **P21** | The property that two replays of the same recording give the same state on every frame. |
## The parts
| Sub-task | Result | Guide |
|---|---|---|
| 9.1 | Room loading with a Camera, the Streaming of columns and rows, and the Doorway and Door tests. | [9.1-room-load-camera-and-triggers.md](9.1-room-load-camera-and-triggers.md) |
| 9.2 | The Transition_Scroll, both axes, with the mirroring switch. | [9.2-transition-scroll.md](9.2-transition-scroll.md) |
| 9.3 | The Fade_Transition, the Direct_Load, the Area_Intro and the respawn. | [9.3-fade-transition-and-direct-load.md](9.3-fade-transition-and-direct-load.md) |
| 9.4 | The bank move (a second code bank) and the transition rules and frame-loop driver. | [9.4-transition-rules.md](9.4-transition-rules.md) |
| 9.5 | The suite of the transition rules over random chains. | [9.5-transition-suite.md](9.5-transition-suite.md) |
| 9.6 | The tour: six Rooms, music, the recorded session, the Limit_Report row. | [9.6-tour.md](9.6-tour.md) |
| 9.6 (extra) | Three generated random tours with recorded walks. | [9.6-tour.md](9.6-tour.md) |
| 9.7 | Group check: the deferred items closed, `TX_UNALIGNED` refused, APU continuity, cycles re-measured. | [9.7-group-check.md](9.7-group-check.md) |
Reference files: [cpu-budget.md](../../../engine/docs/cpu-budget.md) (measured cycles, with the tour's whole route), [asm-routines.md](../../../engine/docs/asm-routines.md), [player-states.md](../../../engine/docs/player-states.md) (IN_TRANSITION to AIRBORNE is allowed). The proposal behind the tour is [task9-demo.md](../../spec-proposals/task9-demo.md).
## How the parts fit together
```
frame loop (rules.c, 9.4)  ->  gameplay frame:  physics_step (task 8), camera_update (9.1), triggers_test (9.1)
                           ->  trigger hit:     transition_begin (9.2)  -> Transition_Scroll frames
                                                or fade_begin (9.3)     -> fade out, Direct_Load, [Area_Intro], fade in
                           ->  death + SELECT:  transition_respawn (9.3) -> fade out, Direct_Load of the Respawn_Location, fade in
the tour (9.6): the loop of 9.4 with the stand-in box of 8.7, six Rooms, the Sound_Engine (Mars, Theme, Blip)
```
A refused scroll becomes a fade (9.2, 9.4). Each Area change asks for three music requests (stop, jingle, Area music), which the tour turns into Sound_Engine calls. The task 9 code is in code bank 2 behind a banked call (DR5, 9.4), and the tour's loop is in code bank 4. The tour's recorded session replays all of it and fixes it as a regression test. The Build_Tool checks the Room links: reciprocal Doorways cover the same span (R11.19), the Entry_Position lies inside the reciprocal span, and the arrival span is free of solid Metatiles (Config_Errors).
## How to run everything
Build and play the tour (Mesen):
```
cd /Users/jeff.steele/nes-adventure-engine
.venv/bin/python build_tool/scripts/make_template.py --tour
.venv/bin/python -m nesbuild build games/tour --tour
tools/mesen/darwin-arm64/Mesen.app/Contents/MacOS/Mesen --doNotSaveSettings build/tour-tour/tour-tour.nes
```
Everdrive N8 Pro: `cp build/tour-tour/tour-tour.nes /Volumes/EVERDRIVE/` then `diskutil eject /Volumes/EVERDRIVE`. The controls, the route and what to try are in [9.6-tour.md](9.6-tour.md). The random tours (`games/tour_r1` to `tour_r3`) are built the same way (`nesbuild build games/tour_r1 --tour`; see [9.6-tour.md](9.6-tour.md)).
Tests, one file at a time with `.venv/bin/python -m pytest -q --timeout=280 --no-cov -p no:cacheprovider <file>`: `test_harness/tests/test_world.py` (75 s), `test_transition.py`, `test_fade.py`, `test_rules.py`, `test_transition_suite.py`, `test_tour_boot.py`, `test_tour_loop.py`, `test_tour_session.py` (40 s), `test_random_tour_session.py` (95 s), `build_tool/tests/test_tour_build.py`, `test_random_tour.py`, `test_limit_report.py`. The full suite (about 1.5 hours) is the user's: `scripts/ci.sh` with the log command from the working rules.
Make the recordings again (only after a change to the tours' Rooms or the physics): `.venv/bin/python test_harness/record_tour.py` and `.venv/bin/python test_harness/record_random_tour.py 1` (or 2, 3).
Expected build output of the tour: the 3 "not measured" song warnings and no Room warning (every project uses the 8-pixel Doorway regions of R11.21). Each random tour prints 2 song warnings; the template prints only its audio warning.
Current ROM hashes (first 8 digits; pins are in `test_playtest_build.py` and `test_tour_build.py`): spike `f726ceb1`, demo `9931acd9`, view-only fixture `b1d61ab1`, template view-only `0aa9b223`, world-probe `429c04b3`, tour `5fd72a71`, tour_r1 `36cbd4cf`, tour_r2 `5e40958b`, tour_r3 `d04f09ef`, PLAYTEST `6c2b5691`. Task 9.7 changed them twice: the `TX_UNALIGNED` refusal in `transition.c` (world-probe and tours; were `c3c4cf13`, `5115d3a5`, `62e024a3`, `ac78cf56`, `376007a0`), then the hazard test for Rooms of any size (PLAYTEST and tours; PLAYTEST was `13083647`). The template view-only, spike, demo and view-only fixture ROMs are unchanged. Recordings: `tour.txt` 5,065 frames, `tour_r1.txt` 4,254, `tour_r2.txt` 4,763, `tour_r3.txt` 5,646 (re-recorded in 9.7).
## Open items and not verified
Every item has one state: done, decided, deferred to a task whose text in `tasks.md` names the work, or the user's own testing (not tracked). None is open.
| Item | From | State |
|---|---|---|
| Play the tour in Mesen and on the cartridge; listen to the three songs; the look of the fade, the HUD background in a fade, the jingle against black, the mirroring switch on the FPGA MMC3 | 9.2, 9.3, 9.6 | the user's own testing, not tracked |
| Plank D in the hub and spikes in the arrival Room | 9.6 | decided: plank D and the arrival spikes are confirmed (ladders: task 18.3) |
| The 8-pixel Doorway regions (R11.21) | 9.6, random tours | decided: keep 8 px |
| Leaving the hub sideways after the climb is refused (`TX_BAD_PHASE`) and falls back to a fade | 9.2 item 1, 9.6 | decided: the quiet settle is not built |
| Whole NMI 6,279 against the 5,800 row of design 3.4 | 9.6 | deferred to task 15 (re-measure) |
| Camera frame with the NMI 29,701 of 29,780 (26,581 after the 9.7 hazard scan); refusal frame 24,044 against 23,980 (20,456 in 9.7, fits); NMI 6,271 against 5,800 | 9.6 | refusal frame done in 9.7; the NMI and the full frame deferred to task 15 (re-measure, bullets in tasks.md) |
| The Camera and trigger row of 700 against the measured frames | 9.1 | deferred to task 15 |
| Odd-width Horizontal_Scrolling Room cannot scroll at its right end | 9.2 | deferred to task 16.8 |
| R12.2, R12.3, R13.5, R13.9 Config_Errors and the R13.1 keys | 9.2, 9.3 | deferred to task 16.3 |
| `TX_UNALIGNED` jump of up to 15 pixels | 9.2 | done in 9.7: measured (2 pixels sideways, 9 vertically), fixed by a refusal that falls back to a Fade_Transition; `test_a_scroll_that_starts_with_the_camera_off_a_16_pixel_line_is_refused_and_changes_nothing` |
| A Doorway span shorter than the hitbox | 9.2 | deferred to task 16.8 (R11.32 Config_Error) |
| The Ready_Screen (`ready_screen_step` stand-in), Health, lives and Temporary_Weapon after a respawn | 9.3 | deferred to task 12.4 |
| Per-Area CHR banks | 9.1, 9.3 | deferred to task 13.8 |
| The exit and enter hooks (`hook_fire` stand-in) | 9.4 | deferred to task 13.6 |
| The real Area_Intro jingle (Blip stand-in) | 9.6 | deferred to task 13.4 |
| Player Sprite during a scroll and the box during a fade; outgoing Sprites | 9.2, 9.3, 9.6 | deferred to task 13.3 |
| Pin changes from the state-table fix | 9.2 | decided: kept |
| Crawling, swimming and knocked-back Players after a scroll | 9.2, 9.4 | decided: they arrive standing with zero velocity (R14.23) |
| The arrival-span check | 9.6 | decided: covers only the cells inside the Doorway span |
| Ladder movement (the climbing arrival is built); Up held at a top Doorway on a ladder | 9.1, 9.2, 9.4 | deferred to task 18.3 |
| Freeze over real Enemy, projectile and timer RAM; the real loop rule | 9.4, 9.5 | deferred to tasks 10.5 and 15 |
| Spawn of Enemies (R14.12), Boss presentation, Save_Points (R14.8), Minimap (R10.4) | 9.4, 9.5 | deferred to tasks 10.4, 11.1, 12.2 and 13.2 |
| Room load items of design 5.19 | 9.1 | deferred to tasks 10.4, 11.1, 11.3 and 17.4 |
| APU continuity across a transition (R14.6) | 9.5 | done in 9.7: `test_tour_audio.py` |
| The Camera far outside the central third catches up at 16 pixels a frame | 9.1 | decided: kept as behaviour |
| The vertical Camera follows the hitbox center | 9.1 | decided in 9.7: kept as built (R10.14 keeps the Player's center in the central third; waiting for landing would be a spec change) |
| RAM plan rows for the task 9 and tour RAM | 9.1, 9.6 | done: measured table in `ram-budget.md`; tour and probe variables are TESTBSS, no plan row added; the NMI fix is in every build. The world-probe total of 1,105 above `ram_max` (1,046) is decided (2026-12-07, approved by the user): test ROMs are not held to `ram_max`, their extra RAM is TESTBSS and TESTZP and never ships |
| Where the HUD_Message_Line sits; the HUD text during a fade | 9.3, 9.6 | deferred to task 13.1 |
| cc65 `?:` 16 bit subtraction pattern in other Engine code | 9.2 | done in 9.7: every subtraction of the Engine C files reviewed, no other instance (see 9.7) |
| Random tours: routes do not exercise every (in, out) pair of the refusal list | random tours | decided: left as is unless the user hits one |
| Scripted cycle figures of the driver after the carry rule; cost of other cross-bank calls; SRAM assertion of the scroll P36 test not mutation-checked | 9.4, 9.5 | done in 9.7: re-measured (`cpu-budget.md`), mutation check fails as it should |
| GitHub Actions deselects the emulator tests | 9.1 to 9.6 | decided: Actions runs the host tests, the emulator tests run in `scripts/ci.sh` |
