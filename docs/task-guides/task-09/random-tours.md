# Random tours (three playtest ROMs from seeds 1, 2 and 3)
Status: built, walked and recorded. Not played by the user yet. Guide cleaned up before the close of task 9; dated changes are in the History list at the end.

## What this is for
The user wants to playtest more than the six-Room tour. `build_tool/scripts/make_random_tour.py` makes a complete Game_Project of 10 Rooms in 2 Areas from a seed, so that each seed is its own ROM. The same seed gives the same files and the same ROM bytes. The generator changes nothing of the Engine, the Build_Tool, `games/template` or `games/tour`.

## Glossary
- **Tour:** a Game_Project made to be walked through, built with `nesbuild build <project> --tour`.
- **Seed:** the integer that decides every choice (Room types, sizes, Doorway columns, layouts, Area themes).
- **Reachability check:** `check_room` in the generator, a conservative grid model of the Player's movement (below).
- **Standing cell:** a Metatile cell where the 24-pixel Player stands: the cell and the one above it are free, the one below is solid or a plank.

## What was built and where
- `build_tool/scripts/make_random_tour.py` (imports `make_template.py`: `Grid`, `tiled_map`, the Metatiles, the tileset and the songs).
- `games/tour_r1`, `games/tour_r2`, `games/tour_r3`: the generated projects (`--seed 1`, `2`, `3`).
- `build_tool/tests/test_random_tour.py`: the generator and build tests.
- Output ROMs: `build/tour_rN-tour/tour_rN-tour.nes`.

**The rules every tour follows** (the current values of [9.6-tour.md](9.6-tour.md)):
- 10 Rooms, 2 Areas of at least 3 Rooms each, all three Room types present. Room 0 (the start) is Horizontal or Non_Scrolling, standing at (32, 152) in the first Area.
- The Room graph is a random tree (each new Room joins a free Doorway of an earlier Room), plus 1 or 2 interior Door pairs. Doorway ports make the type rules automatic: a Horizontal Room has only left and right Doorways, a Vertical Room only up and down, so they meet only through a Non_Scrolling Room (R11.6, R11.7). Every connection is written both ways.
- Exactly one Doorway pair joins the Areas (a Fade_Transition with the Area_Intro). The tree is cut at an edge that leaves at least 3 Rooms on each side. Door pairs are inside one Area, between Horizontal or Non_Scrolling Rooms that have no up Doorway (16 x 32 region at rows 9 and 10, `door_top` and `door_bottom` Metatiles, Collision_Type empty).
- Sizes: Horizontal 32, 48 or 64 wide (even, a multiple of 16) by 13; Vertical 16 by 27 or 31 (odd, at least 26); Non_Scrolling 16 by 13.
- Floors are two ground rows (11, 12, floor top y 176). Side Doorways: rows 9 and 10 (y 144, height 32), regions 8 px deep, flush with the edge, walls close every other outermost column (R10.23). Entry for a left Doorway: x 16, for a right Doorway x = Room width - 32, y 152 (flush with the return Doorway). Reciprocal Doorways are aligned (the same span, R11.19, a Config_Error otherwise) and the arrival span is free of solid Metatiles (a Config_Error). Up and down Doorways: 16 wide at a hole column (3 to 12), regions 8 px deep. A down hole is open in the bottom ground row only, with a plank in the upper ground row; the up-arrival (`y = 16 * (height - 2) - 24`) stands on that plank. The down-arrival (`y 24`) stands on the top plank (row 3), one Full_Jump below the up Doorway.
- Rises: ledges are planks 2 rows (32 px) apart, each overlapping the one below by a column, so each rise is at most 32 px (Full_Jump 38.25 px). Steps are 1 or 2 bricks high. Spikes (`hazard`) stand on the ground only, one Metatile wide with 3 free columns each side (a Full_Jump clears them level for about 42 px with a 26 px need: the margin is 16 px). Planks, steps and spikes keep clear of the Door columns (3 columns) and of the hole columns.
- The model's jump limits (Physics_Report: Full_Jump 38.25 px high, 54 px far at the walking speed, so 16 px margin is kept): level jump across at most 3 columns (centre to centre), up 1 row across at most 2, up 2 rows across at most 1; the ceiling and walls block the arc; a body cell with spikes is never entered.
- Areas: two different names from MEADOW, CANYON, CAVE, DUSK, each with a backdrop and three background palettes from a fixed list (`THEMES`); the HUD palette comes from `hud.yaml` copied from the template unchanged.
- Music: both Areas play `theme` (the project's own Theme in FamiTracker tempo), the Area_Intro jingle is `intro` (Blip). The Mars licence lift covers `games/tour` only; `audio/SOURCE.md` says so.
- A Room whose layout fails the reachability check is made again with the next sub-seed (all 30 Rooms of the three tours passed at the first try).

**Tour 1 (seed 1): Dusk (Rooms 0 to 6) and Meadow (7 to 9).** Join: n3.up - v7.down. Doors: n8 - h9 (Meadow).
| Room | Name | Type | Size | Area | Connections |
|---|---|---|---|---|---|
| 0 | h0 | Horizontal | 32 x 13 | Dusk | east - 1, west - 2 |
| 1 | n1 | Non_Scrolling | 16 x 13 | Dusk | west - 0, east - 3, up - 4 |
| 2 | h2 | Horizontal | 32 x 13 | Dusk | east - 0 |
| 3 | n3 | Non_Scrolling | 16 x 13 | Dusk | west - 1, east - 5, up - 7 (fade, Area_Intro) |
| 4 | n4 | Non_Scrolling | 16 x 13 | Dusk | down - 1, up - 6 |
| 5 | n5 | Non_Scrolling | 16 x 13 | Dusk | west - 3 |
| 6 | v6 | Vertical | 16 x 31 | Dusk | down - 4 |
| 7 | v7 | Vertical | 16 x 27 | Meadow | down - 3 (fade, Area_Intro), up - 8 |
| 8 | n8 | Non_Scrolling | 16 x 13 | Meadow | down - 7, west - 9, gate - 9 |
| 9 | h9 | Horizontal | 48 x 13 | Meadow | east - 8, gate - 8 |

**Tour 2 (seed 2): Cave (Rooms 0 to 4) and Dusk (5 to 9).** Join: n0.down - n5.up. Doors: h1 - h3 (Cave), h6 - n7 (Dusk).
| Room | Name | Type | Size | Area | Connections |
|---|---|---|---|---|---|
| 0 | n0 | Non_Scrolling | 16 x 13 | Cave | down - 5 (fade, Area_Intro), west - 1, up - 2 |
| 1 | h1 | Horizontal | 32 x 13 | Cave | east - 0, west - 3, gate - 3 |
| 2 | v2 | Vertical | 16 x 31 | Cave | down - 0, up - 4 |
| 3 | h3 | Horizontal | 64 x 13 | Cave | east - 1, gate - 1 |
| 4 | v4 | Vertical | 16 x 27 | Cave | down - 2 |
| 5 | n5 | Non_Scrolling | 16 x 13 | Dusk | up - 0 (fade, Area_Intro), east - 6, west - 7, down - 8 |
| 6 | h6 | Horizontal | 32 x 13 | Dusk | west - 5, gate - 7 |
| 7 | n7 | Non_Scrolling | 16 x 13 | Dusk | east - 5, down - 9, gate - 6 |
| 8 | n8 | Non_Scrolling | 16 x 13 | Dusk | up - 5 |
| 9 | v9 | Vertical | 16 x 27 | Dusk | up - 7 |

**Tour 3 (seed 3): Cave (Rooms 0 to 5) and Canyon (6 to 9).** Join: n4.up - n6.down. Doors: h1 - h2 (Cave).
| Room | Name | Type | Size | Area | Connections |
|---|---|---|---|---|---|
| 0 | h0 | Horizontal | 64 x 13 | Cave | east - 1, west - 2 |
| 1 | h1 | Horizontal | 32 x 13 | Cave | west - 0, east - 3, gate - 2 |
| 2 | h2 | Horizontal | 32 x 13 | Cave | east - 0, west - 4, gate - 1 |
| 3 | h3 | Horizontal | 48 x 13 | Cave | west - 1 |
| 4 | n4 | Non_Scrolling | 16 x 13 | Cave | east - 2, west - 5, up - 6 (fade, Area_Intro) |
| 5 | n5 | Non_Scrolling | 16 x 13 | Cave | east - 4 |
| 6 | n6 | Non_Scrolling | 16 x 13 | Canyon | down - 4 (fade, Area_Intro), up - 7 |
| 7 | n7 | Non_Scrolling | 16 x 13 | Canyon | down - 6, up - 8 |
| 8 | n8 | Non_Scrolling | 16 x 13 | Canyon | down - 7, up - 9 |
| 9 | v9 | Vertical | 16 x 31 | Canyon | down - 8 |

(Seed 2's Door h6 - n7 goes between two Rooms that also join through n5, so it is a shortcut.)

**Possible scroll refusals** (9.2, `TX_BAD_PHASE`: a Non_Scrolling Room entered by a Transition_Scroll along one axis and left along the other; the Engine then falls back to a fade, which the rules allow). `scroll_refusal_candidates` lists the pairs; this is a static list, not what the Engine does. Seed 1: 6 (n1 in by west from h0 and out by up; n1 in by east from n3 and out by up; n1 in by up from n4 and out by west or east; n8 in by down from v7 and out by west; n8 in by west from h9 and out by down). Seed 2: 8 (n0 twice; n5 four times; n7 twice). Seed 3: none. Horizontal widths are multiples of 16, so the cases "in from a Horizontal Room, out vertically" probably work; the cases after a Vertical Room (height 27 or 31) or another Non_Scrolling Room are the likely refusals.

## How to run or check it
Make a tour from a seed (the project is written to `--out`):
`cd /Users/jeff.steele/nes-adventure-engine && .venv/bin/python build_tool/scripts/make_random_tour.py --seed 1 --out games/tour_r1`

Build and play the three ROMs:
```
.venv/bin/python -m nesbuild build games/tour_r1 --tour
tools/mesen/darwin-arm64/Mesen.app/Contents/MacOS/Mesen build/tour_r1-tour/tour_r1-tour.nes
.venv/bin/python -m nesbuild build games/tour_r2 --tour
tools/mesen/darwin-arm64/Mesen.app/Contents/MacOS/Mesen build/tour_r2-tour/tour_r2-tour.nes
.venv/bin/python -m nesbuild build games/tour_r3 --tour
tools/mesen/darwin-arm64/Mesen.app/Contents/MacOS/Mesen build/tour_r3-tour/tour_r3-tour.nes
```
Controls as in the 9.6 guide: Up opens a Door, Down plus A drops through a plank, SELECT respawns after a death. The tests: `.venv/bin/python -m pytest -q --timeout=280 --no-cov -p no:cacheprovider build_tool/tests/test_random_tour.py` (about 5 s).

## How we know it works
- `test_random_tour.py`: same seed twice gives identical trees and equals the committed project; the three tours differ; each follows `check_project` (10 Rooms, 2 Areas of 3 or more, types, sizes, directions, reciprocal links, one Area-joining pair, an interior Door pair, a connected graph, Room 0 is the start, reachability of every Doorway and Door from every Entry_Position, every plank reachable); the model rejects a blocked Room, an unreachable plank and a non-standing Entry_Position; each tour builds with exit 0 and no error, to equal ROM bytes in two builds; `games/template` and `games/tour` are unchanged and `make_template.py --tour` still regenerates `games/tour` byte for byte. `test_tour_build.py` still passes.
- Builds: each tour builds with exit 0. Warnings: no Room warning (the 8-pixel Doorway regions are the rule, R11.21) and 2 "not measured" song warnings (the Music row says not yet available, so no cycle figure); the tests accept exactly those. SHA-256 (first 8 digits; the full value is printed by `shasum -a 256 build/<id>-tour/<id>-tour.nes`): tour_r1 `62e024a3`, tour_r2 `ac78cf56`, tour_r3 `376007a0` (the pinned values are in the tests; earlier values are in History).

## Open items and not verified
None open; see the README. The routes do not cover every refusal pair, and the refusals after the carry re-recording were not re-read: decided, left as is unless the user hits one. Listening to the songs: the user's own testing, not tracked. Spike margin and the Door model: decided, no action.

## Walking the tours
**Files:** `test_harness/random_tour_plan.py` (reads a project, plans the route, finds each leg's path with the generator's `Model`), `test_harness/lua/random_tour_record.lua` (the driver), `test_harness/record_random_tour.py` (builds the ROM, runs the driver, writes the recording), `test_harness/recordings/tour_r1.txt`, `tour_r2.txt`, `tour_r3.txt`, `test_harness/tests/test_random_tour_session.py` (the same tests for each tour).
**The route:** a depth-first walk of the Doorway tree from Room 0 (each Doorway is used once as an exit, so every connection runs both ways, the Area join included), and each Door pair taken there and back where it is first reached. It ends in Room 0. Each leg starts at an Entry_Position and goes to a Doorway or Door of the same Room by the cheapest path (walking is preferred; a jump or a rise only where the model needs one).
**The driver** reads the Player's position, state and velocity every frame and presses buttons only: Left or Right to walk (also steering a fall), A held while rising for a Full_Jump (a jump up to a ledge first rises straight, then steers), Down plus A for a Drop_Through, A under an up Doorway, Up at a Door. It stands still for 6 frames before every jump, drop or Up, because a jump pressed in the first frames after a transition is buffered and made later without A held (a short hop). It never writes RAM after the start. Frame limit per leg: 2,400.
**Run it** (about 4 seconds for each tour):
```
cd /Users/jeff.steele/nes-adventure-engine
.venv/bin/python test_harness/record_random_tour.py 1      # or 2, 3: writes test_harness/recordings/tour_r1.txt
.venv/bin/python -m pytest -q --timeout=280 --no-cov -p no:cacheprovider test_harness/tests/test_random_tour_session.py -s     # about 95 s
```
If a leg cannot be walked, the recorder stops there, prints the leg, the move, the position and the last 90 frames (x, y, state, vy, pad) and exits with 2; the recording then holds the legs walked and its header says STOPPED. Run it again only when a tour's Rooms or the physics change (two recordings from the same plan are byte-identical).
The leg, scroll, fade and refusal counts below are from the first recordings (before the carry rule of 2026-12-07); the frame counts are the current files. Not re-counted after the re-recording: `pytest -s` on `test_random_tour_session.py` prints the observed refusals.
| Tour | Legs | Recording frames | Doorway scrolls | Fades (Door or Area join) | Refused scrolls |
|---|---|---|---|---|---|
| 1 | 20 | 4,254 | 16 | 4 (2 Door legs, 2 Area join) | 0 |
| 2 | 22 | 4,763 | 16 | 6 (4 Door legs, 2 Area join) | 0 |
| 3 | 20 | 5,646 (re-recorded in task 9.7: the spikes hurt now; was 5,546) | 16 | 4 (2 Door legs, 2 Area join) | 0 |
Every leg passed on all three tours; no leg failed and none needed a retry. Each replay takes about 5 s; the session tests take about 95 s (six replays, two for each tour).
**What the tests check:** P21 (two replays, equal per-frame state hashes); the marks equal the planned route (`boot`, `tNN_room_exit` for each leg, `end`); the route uses every Doorway and Door once as an exit and ends in Room 0; after every transition the Room, the Area, the Entry_Position, standing with zero velocity, no solid Metatile under the 16 x 24 hitbox, and the Player never dies; the Area_Intro (180 frames) and the Area name (read from the screen, upper case) only on the two Area changes; `mu_seq` (the music request counter) changes only inside an Area change; a Door or the Area join is a fade, every other Doorway is a Transition_Scroll unless `tf_flags` says TF_FALLBACK (refused), and a refusal must be on the static list.
**Observed refusals against the static list (first recordings):** none on any of the three routes. The static candidates that a route exercises ran as scrolls: tour 1, 3 of 6 (`n1 in by east from n3, out by up`; `n1 in by up from n4, out by west`; `n8 in by west from h9, out by down`); tour 2, 4 of 8 (`n0 in by west from h1, out by up`; `n5 in by west from n7, out by down`; `n7 in by down from v9, out by east`; `n7 in by east from n5, out by down`); tour 3 lists none. Not on these routes, so still unknown: tour 1 `n1 in by up from n4, out by east`, `n1 in by west from h0, out by up`, `n8 in by down from v7, out by west`; tour 2 `n0 in by up from v2, out by west`, `n5 in by down from n8, out by east`, `n5 in by down from n8, out by west`, `n5 in by east from h6, out by down`. The recorder also logs `tx_flags` at the start of each transition; none had bit 3 (TX_BAD_PHASE).
**Not verified:** the routes do not cover every (in, out) pair of a Non_Scrolling Room; the music is only checked as a request counter, not heard; the walks follow the model's own paths, so a Room whose path the model did not offer is not tried.
## History
- First version: tour ROMs `715245ec...`, `beab7d13...`, `5d425200...` (tours 1 to 3); the generator only.
- 2026-12-05: Doorway holes aligned (reciprocal Doorways cover the same span); the 8-pixel Doorway regions of the tour project were copied (18 depth warnings per tour).
- 2026-12-06: two ground rows, the darker sky and the HUD palette; the recordings were made.
- 2026-12-07: the carry rule (a scroll keeps the other coordinate, the velocity and the state); the three recordings were made again, and went from 4,228, 4,639 and 5,573 frames to 4,254, 4,763 and 5,546.
- 2026-12-08: R11.21 is 8 pixels, so the 18 depth warnings per tour are gone and the tests no longer list them.
