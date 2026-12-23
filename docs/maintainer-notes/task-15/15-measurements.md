# Task 15, Part A: measurements of the slice (`games/dust_and_iron --game`)
Status: measure only. No Engine, Build_Tool, test or spec file was changed. New files: `test_harness/measure_slice_walk.py`, `measure_slice_forced.py`, `measure_slice_gate.py`, `measure_slice_jingles.py`, `lua/measure_slice_probe.lua`, `lua/measure_slice_forced.lua`, and this document. Existing tools run unchanged: `lag_dust_scroll.py`, `lag_dust_arrival.py`.
Emulator: Mesen 2.1.1 headless through `harness.run_rom`, NTSC, 29,780 cycles a frame. "Frame" = NMI release to `frame_end`, NMIs inside it counted ("with the NMI"). "Call" figures are inclusive of callees, with the cycles of NMIs that land inside the call taken out (the split IRQ, about 159 cycles on some frames, is not taken out). Every number below was read from a run of this session; estimates are marked **estimate**.
Commands (repository root, `.venv/bin/python`):
- `test_harness/measure_slice_walk.py --room R --x X [--y Y] [--dir D] [--frames N] [--mode walk|boss] [--vgate]` (walks with every Ability bit set, like `dust_save.lua` MODE 'walk'; prints the worst call, mean, calls and worst pass of each routine, the worst frame, the worst NMI, a transition trace).
- `test_harness/measure_slice_forced.py` (pokes RAM in the start Room: HUD cases, corrupted controller reads, dynamite throws).
- `test_harness/lag_dust_scroll.py --room R --x X --frames N --weapons rapid,buckshot,none` (scrolling with shots; existing tool). `test_harness/measure_slice_gate.py` is the same with every Ability bit set (the gate is open).
- `test_harness/lag_dust_arrival.py --room R --target T` (arrival passes; existing tool). `test_harness/measure_slice_jingles.py` (build with `-D SOUND_JINGLES`, in a temp directory).
## Runs used
| Run | Room and route | Frames |
|---|---|---|
| walk | street, stream, desert, mine_tunnel, well (vertical, falling), boss (Boss fight, MODE 'boss') | 600 to 1,200 each |
| forced | street, 20 scenarios of 50 frames | about 1,100 |
| scroll | stream, street, desert, mine_tunnel with rapid_fire, buckshot, knife, none | 300 each |
| arrival | street to stream (Doorways), mine_entrance to mine_tunnel (Door), mine_tunnel to boss (Door) | 700 to 1,200 |
## 1. Zero page, RAM, banks, ROM size, world size
| Measure | Value | Budget or row | Verdict | Method or script |
|---|---|---|---|---|
| Zero page | 246 (ZEROPAGE) + 6 (TESTZP, the HUD code) = 252 of 254; 2 free | 254 | fits, 2 free | map `Segment list` of `build/dust_and_iron-game/dust_and_iron-game.map` |
| General RAM ($0300-$077F, 1,152 bytes) | BSS 1,054 + DATA 5 + TESTBSS 53 = 1,112; **40 free** (ends at $0758, the cc65 stack starts at $0780) | R9.26 asks 205 free | **over** (by 165) | same map; `link.cfg` RAM area |
| Limit_Report "Unallocated reserve" | 238 of 2,048 (RAM total 1,616 of 2,048) | 205 | fits on paper | `nesbuild build games/dust_and_iron --game`. This is 2,048 minus the rows of the planning table in `limits.py`, not the linker's free bytes; the two figures differ by 196. The template `--game` ROM prints the same 1,616 / 238 (same Engine) |
| OAM page, PPU ring (PAGE1), hardware stack | 256, 128 ($0100-$017F), 64 reserved at $0180-$01FF | | fits | link.cfg |
| Free bytes per bank (8,192 each) | bank 0: 404; bank 1 ($A000): 7,807; **bank 2: 8**; bank 3: 8,191; bank 4: 526; bank 5: 7,535 (music 656); bank 6: 1,217; bank 7: 4,274; **bank 8: 101**; bank 9: 506; bank 10 (tables): 1,650; banks 11 to 13: not written | | bank 2 and bank 8 are the tight ones | `Segment list` sizes of BANK0..BANK9, GD10 |
| Fixed banks | $C000 half 7,257 of 8,192 (935 free, 4,912 of code, 2,345 of tables); $E000 half (STARTUP, LOWCODE, AUDIO) 8,033 of 8,186: **153 free** | | fits | Limit_Report; map |
| ROM size | 155,664 bytes file (155,648 without the header: 16 PRG banks 131,072 + 24 CHR banks 24,576) | 393,216 (256 KB PRG + 128 KB CHR) | fits (39.6 %) | Limit_Report "Total ROM size" |
| Limit_Report line "ROM size and banks" | does not exist in a real build. It is the "not yet available" placeholder of `limits.py:238`, used only when no ROM was packed. A real build prints "Total ROM size", "PRG banks 16 / 32", "CHR banks", "PRG bank 10", "PRG bank 14 (fixed)" | | the task 15 bullet is met by those rows; the golden files keep the placeholder text | limits.py lines 236-260 |
| Room map bytes per screen | 208 for the tiles of one 16 x 13 screen (one byte a Metatile). Marginal measured: street 905 bytes for 4 screens vs 275 for a 1-screen Room = 210 a screen. Fixed part of a Room 65 to 67 bytes (header, objects). The 12 Rooms: 6,331 bytes for about 25 screens = 250 a screen with the objects; `room_dir` 36 bytes (3 a Room) | | informational | `build/.../data/room_*.bin` sizes, maps/*.json |
| World size estimate | 400 to 550 screens over at most 256 Rooms: 210 x 400 to 550 = 84 to 116 KB of tiles, plus 256 x 65 = 16.6 KB of Room parts and 0.8 KB of directory = **about 101 to 133 KB** of Room data. 256 KB PRG less 7 code banks, 2 fixed halves, bank 1/3/5 pieces = about 20 banks (160 KB) for tables. Left for music, Sprite, Metatile, Area and text tables: 27 to 59 KB. Real songs are about 2.7 KB each (the slice has 656 bytes for 6 short tracks) | 256 KB | fits, thin at 550 screens (about 27 KB for 16 Areas of music and tables) | arithmetic from the figures above |
| Options to grow it | (a) compressed Room maps, a column-wise RLE with a column offset table: 2 to 3 times smaller (**estimate**), costs Build_Tool work, a decoder in `stream_build`/`stream_build_row` (code bank 0 has 404 bytes free, so the decoder goes to another bank) and CPU per column. (b) 512 KB PRG (64 banks, MMC3 allows it): raise the cap in `limits.py`, the packer and the header; costs a bigger flash cartridge and nothing in RAM. (c) 2-byte Room index: lifts the 256-Room cap; every Doorway, Door, Room directory entry and the Save_Slot grow by a byte and `rl_index` becomes 2 bytes (RAM 40 free, zero page 2 free): the dearest option | | for the user's decision | |
## 2. Full frame with combat
| Measure | Value | Budget or row | Verdict | Method or script |
|---|---|---|---|---|
| Enemies in the slice | Enemy_Pool 4 entries (`max_active_enemies: 4` in physics.yaml, 100 bytes), not 5. At most 3 Enemies placed in a Room (stream), 2 in street, desert, mine_tunnel. At most 2 live at once in the runs | 5 in design 3.4 | the 5-Enemy row cannot be reached in this ROM | map objects; scroll runs |
| `enemy_frame` | worst call 7,472 (stream walk), 5,617 (scroll, 2 live), 2,931 (street) | row 5,500 (5 resting 5,260 in 10.2) | 7,472 over the row on one call; the frame still fits | measure_slice_walk |
| `combat_frame`, typical | 435 to 480 idle; 2,509 knife swing; 4,975 to 4,979 rapid_fire with 3 shots live (stream); 5,717 buckshot (3 pellets live); 4,657 in desert | 1,500 row; 4,454 typical in 10.2 | over the row, same as 10.2 | scroll, walk |
| 4 detonations | not reachable: `dynamite_blast` has `max_projectiles: 1`, `item_ammo_max 9`, a 60-frame fuse. One detonation window (240 frames, 4 throws): `combat_frame` 3,309 worst, frame 18,340 | 11,218 in 10.2 | fits (one at a time) | `measure_slice_forced.py` scenario dynamite_throws |
| **Worst frame with rapid_fire** | **28,441** (stream, 2 live Enemies, 3 shots, scrolling; breakdown: enemy_frame 5,617, oam_build 5,192, combat_frame 4,979, physics_step 2,675, NMI 2,155, spawn_frame 1,815, item_frame 1,327). Main loop alone 26,286 (over the 23,980 line on 17 of 300 passes) | 29,780 | fits, 1,339 spare | lag_dust_scroll.py --room stream --weapons none,knife,rapid |
| Other frames | knife 26,423; buckshot street 22,709, mine_tunnel 27,711; ap not run; Boss fight worst frame 24,298 (boss_frame 5,848 worst call) | 29,780 | fits | scroll, walk --mode boss |
| 3 Player projectiles needed? | The slice weapons already cap at 3 (rapid_fire 3, buckshot 3, armor_piercing 2, dynamite 1). The worst frame with 3 fits, so the fall back to 3 is not needed for this content. The 4th Player slot is not reachable by the slice | | no change needed | weapons.yaml, scroll runs |
| Frames that lag | rapid_fire while the Camera builds the column of an **open gate** (desert, every Ability set): **31,606** (camera_update 11,397, 1 lag frame). Door arrival into mine_tunnel with the Red_Key gate open: **31,296** (item 11) | 29,780 | **over** | measure_slice_gate.py --room desert --x 330 --weapons rapid,none; lag_dust_arrival.py |
| `env_frame` in the frame (item 8) | see item 8 | | | |
## 3. Camera, triggers and the frame loop
| Measure | Value | Budget or row | Verdict | Method or script |
|---|---|---|---|---|
| `camera_update` (it calls `stream_build`, so it includes the column) | worst 2,242 street, 2,527 well (row 1,769), 11,484 with an open gate column (item 7); mean 537 to 658 | row 700 with triggers (9.1: camera 2,275, triggers 1,819) | camera without the build about 700 to 1,000; the call with the build over the row, as in 9.1 | measure_slice_walk |
| `triggers_test` | worst 769 street, 1,347 stream, 999 desert, 870 mine_tunnel, 657 well; mean 222 to 536 | row 700 shared with the Camera | over the row on 1 to 2 percent of passes (as 1,819 in 9.1) | same |
| Camera frame with the NMI | scrolling frames with a column and the NMI: 28,019 worst (rapid_fire in stream; 26,046 with the knife); worst frame of any pass in the walks 28,548 (a Doorway arrival) | 29,701 of 29,780 (9.6), 26,581 (9.7) | fits | scroll, walk |
| Gameplay only on TF_GAMEPLAY frames (R14.3, R14.4) | `game.c` line 301: `if (ph == FL_PLAY && transition_frame(pad) == TF_GAMEPLAY) game_play(pad, pressed); else { ob_swing[4] = 0; gm_after = 0; }`. `game_play` (lines 170-214) is the only caller of physics_step, camera_update, gate_update, triggers_test, enemy_frame, spawn_frame, combat_frame, boss_frame, item_frame, env_hazard_frame. Harness trace: in 6 walks (8,108 passes, 338 with `tf_mode` not 0 at `frame_begin`) the calls of those ten routines on passes with tf_mode not 0 are **0** (`ptf_` columns: physics_step 794 calls with tf 0, 0 otherwise; same for the other nine). On those passes only pad_read_stable, flow_frame, transition_frame, transition_step, oam_build, hud_update, anim_tick, stream_build and the load routines run | | confirmed | measure_slice_walk.py, "calls tf0 / tf!=0" columns |
## 4. HUD row
| Measure | Value | Budget or row | Verdict | Method or script |
|---|---|---|---|---|
| Idle `hud_update` | 118 | 800 | fits | measure_slice_forced.py |
| Health inside a segment | 407 | 800 | fits | same |
| **Whole Health bar redraw** | **758** up, 718 down (807 in the `--hud` ROM, 13.1) | 800 | fits (the game ROM's bar is 49 cycles cheaper) | same |
| Seconds redraw | 725 (first), 769 (value jump to 130), 319 (running) | 800 (821 in 13.1) | fits | same |
| Weapon_Meter from uses | 652 | 800 | fits | same |
| **Weapon change** (`wpn_sel` 0 to 1) | **835**, 747 back | 800; candidate 830 | **over** both 800 and 830 (by 35 and 5) | same; 4 Enemies not placeable in this Room (max 3), so the figure is without Enemies |
| Weapon change plus Health change in one frame | 798 (the second element waits a frame) | 800 | fits | same |
| Boss bar (Boss fight), item icon grant (mine_tunnel walk) | **1,249** and 1,239 | 800 | **over**, one frame each, the frame total still fits (24,298 and 27,441) | measure_slice_walk --mode boss, mine_tunnel |
| Whole frame in the 50-frame HUD windows | 14,450 to 16,008 (street, 1 Enemy) | 29,780 | fits | forced |

After part B3 (`measure_slice_forced.py`): weapon change 835 to **693**, back 747, with a Health change 800; the Boss bar and the icon grant stay as recorded. See `docs/engineering-notes/task-15/15.B3-hud-scenarios.md`.
## 5. Input row
| Measure | Value | Budget or row | Verdict | Method or script |
|---|---|---|---|---|
| `pad_read_stable`, clean bus | 301 | 460 | fits | forced, pad_clean |
| One corrupted read in the second pass (4 reads) | **609** (the 8.4 figure) | 460 | over the row by 149 | forced, pad_one_corrupt (reads == 9 flipped) |
| One corrupted read in the first pass (3 reads) | 455 | 460 | fits | pad_one_corrupt_first |
| Controller that never settles (PAD_READS_MAX = 8 reads) | 1,231 | 460 | over (extreme, not a DMC case) | pad_max_reads |
| Seen in the walks (music, DPCM-free) | 460 on some calls in every walk (301 mean) | 460 | at the row | measure_slice_walk |
| Frame with it | the worst frame found, 28,548 (Doorway arrival), plus 149 = 28,697; plus 771 for the 1,231 case = 29,319 | 29,780 | fits in both | arithmetic on the measured frame; the forced windows saw +274 (609) and +1,900 (1,231, includes the Player running into the garbled buttons) over idle |
## 6. Worst NMI with music, and the refused Transition_Scroll
| Measure | Value | Budget or row | Verdict | Method or script |
|---|---|---|---|---|
| Worst NMI with music (entry to `nmi_end` plus 6; any IRQ inside included) | **6,533** (6,526 to 6,533 in every walk; mean 2,160 to 2,198) | 5,800 set aside; 6,279 (9.6), 6,271 (9.7) | over the set-aside by 733, 254 over 9.6; the frames still fit | measure_slice_walk `nmi` |
| Worst frame plus worst NMI | frames already contain their NMIs; the worst measured whole frames are 28,548 (arrival), 28,441 (rapid_fire), plus the lag cases of item 2 | 29,780 | fits except the two lag cases | |
| Frame where a Transition_Scroll is refused (`TX_UNALIGNED`, a Fade_Transition begins in its place) | **not measurable in the slice**: every Doorway pair of the 12 Rooms is aligned, so `transition_begin` never refuses. The nearest frames are the first fade frame of a Door: `transition_frame` 23,628 (mine_entrance to mine_tunnel, gate open), 18,478 (mine_tunnel to boss) | 23,980 line; 20,456 (9.7) | the Door fade frame is 23,628, 352 under the line | lag_dust_arrival.py |
## 7. item_frame, gates
| Measure | Value | Budget or row | Verdict | Method or script |
|---|---|---|---|---|
| `item_frame`, live entries | street (heart, rapid_pack): 1,099 mean, 3,016 worst; stream 1,327; mine_tunnel 3,686 worst; boss fight 2,740 worst. About 550 an entry. (The 5.4 million cycle calls are the Item grant message screen, a frozen frame by design, R39.4) | 150 an entry in the plan; 1,700 for 2 entries in 11.3 | over the plan, fits the frame | measure_slice_walk |
| `gate_update` per gameplay frame | 464 (no gate), 623 (stream, boss, street), 790 to 950 (desert, mine_tunnel), 1,335 to 1,578 on the frame a gate changes (it calls `gate_redraw`, 165 to 172) | about 1,300 in 14.1; 150 in the plan | fits; 300 to 500 cycles below the 14.1 figure | same |
| Open-gate **column** build | `stream_build` 10,754 for the column that holds the open desert gate against 1,507 mean: **+9,250**. With rapid_fire in the same frame the frame is 31,606 and lags | 150 extra (plan); 5,000 (11.4) | **over, and reachable with one weapon** | measure_slice_walk desert; measure_slice_gate.py |
| Open-gate **row** (Vertical_Scrolling), `gate_patch` row path | `stream_build_row` 13,916 against 1,769 plain: **+12,150**. The frame of that pass was 27,417; no lag. The picture was not checked | 150 extra (plan) | over; the picture is **unverified** | `measure_slice_walk.py --room well --x 112 --y 40 --dir 4 --frames 500 --vgate`: a temp copy of the slice with an Ability_Gate (Dynamite, 32 x 32, `guards: up`) added to `well` |
| Projects with a gate in a Vertical_Scrolling Room | **none**: gates exist in boss_probe, checkpoint_world, flow_sound, gate_world, key_world, message_demo (all Non_Scrolling 16 x 13), and dust_and_iron desert and mine_tunnel (Horizontal) | | the row path has no test | a scan of every `maps/*.json` |
| Fixture needed | a small project `gate_vworld` (copy of `gate_world`: one Vertical_Scrolling Room of 16 x 30 Metatiles with an Ability_Gate, a Doorway it guards and the Ability), built `--game` or `--flow`, with a harness test that compares both nametables (gate drawn closed, drawn open while scrolling down and up, and drawn open after a grant) | | to add | |
## 8. env_frame and the slide RAM
| Measure | Value | Budget or row | Verdict | Method or script |
|---|---|---|---|---|
| `env_frame` | 180 (street, well), 315 (stream), 485 (desert drain), **3,553** in mine_tunnel (the dark palette set queued); `env_hazard_frame` 4,037 there (with `hazard_frame` 1,239) | 3,356 max (13A.10); 4,000 test limit | 197 over 3,356; the frame fits (worst whole frame of that walk 27,441) | measure_slice_walk mine_tunnel |
| Environment RAM in the game ROM | `env.o` BSS 10 bytes (`env_t`, `env_loads`, `env_pal` and 7 more), `hazard_a.o` BSS 5. Both are ordinary RAM (the 10 zero-page bytes of 13A.10 are a `--flow` ROM figure; the game ROM has no zero page left) | 10 zero-page bytes in the bullet | 15 bytes of RAM, 0 of zero page | map |
| Slide RAM (`ph_slide_ok`, `ph_slide_t`, `ph_sby`, `ph_sbh`) | 4 bytes of BSS in `physics.s` under `.ifdef SLIDE` (lines 169-172). **Not measurable in the slice**: the slice has no Slide Ability (`.lbl` has no slide symbol) and `games/slide_demo` cannot be built with `--game` (the build asks for `config/items.yaml`) | 4 | 4 by the source | read of physics.s; failed build of slide_demo --game |
| Does the Limit_Report print them | **No.** The RAM table (`limits.py` lines 40-70) is a fixed list of planning rows (for example "Player physics RAM 33", "Miscellaneous Engine variables 5"); no row for env, hazard or slide. "RAM total" is the sum of those rows | | the 10 and 4 bytes need rows, or the table needs the linker's real sizes | grep of the report |
## 9. Boss Room arrival, entry wave
| Measure | Value | Budget or row | Verdict | Method or script |
|---|---|---|---|---|
| Boss Room arrival by Transition_Scroll | **not reachable in the slice**: the Boss Room `boss` is entered by a Door (always a Fade_Transition, R11.22) from mine_tunnel. The 27,352 of 14.1 is the `game_hooks` project | 23,980 line; 29,780 frame | | connections.yaml |
| Boss Room arrival in the slice (Door, fade) | 26,976 (`transition_frame` 18,478, `boss_room_load` 5,482, `room_enter_enemies` 2,945, `item_room_load` 2,204, oam_build 3,787, NMI 1,861) | 29,780 | fits, 2,804 spare; 3,000 over the 23,980 main-loop line (the NMI is 1,861 here) | lag_dust_arrival.py --room mine_tunnel --target 11 |
| Entry wave on the last slide frame (pop-in) | Confirmed. In the trace of the street to store walk the slide passes (tf_mode 1) hold the old Room's Enemy (1 live) and the pass in which tf_mode returns to 0 (pass 874, 26,652 cycles) runs `room_enter_enemies` 2,945 and `spawn_room_enter` 1,234: the wave spawns on the first pass after the last slide frame, in a Room that is already on the screen. Moving it to the slide start moves 2,945 to 6,987 cycles from the arrival pass to the scroll passes (those have 14,000 to 15,000 of room) | | the fix would also remove the arrival lag risk | `measure_slice_walk.py --room street` (trace) and lag_dust_arrival.py |
## 10. OAM builder 4-slot cache
| Measure | Value | Budget or row | Verdict | Method or script |
|---|---|---|---|---|
| Slice as built | `load_def` misses 0.02 a pass, 5 at most (the first pass of a Room); no collision in the routes | | fits | lag_dust_scroll.py |
| One collision (rename `muzzle` or `outlaw` so that two definitions share a slot) | misses 0.32 a pass (max 5); `oam_build` 6,309 vs 5,192 in the worst pass (+1,117); worst frame **29,555** vs 28,441 (225 under the limit); mean frame +347. About 1,150 cycles a miss | 29,780 | fits by 225 cycles | `lag_dust_scroll.py --room stream --weapons rapid --rename muzzle=zmuzzle` |
| Option A: 8 slots or LRU | 80 more bytes (`sl` is 80 bytes of zero page; zero page has 2 free, so the 8 slots go to BSS where 40 bytes are free: not possible without freeing 40 bytes or more; absolute addressing costs about 1 cycle an access, **estimate** 300 to 500 a pass); saves about 4,000 (the figure of the bullet; here one collision is 1,117) | | RAM it does not have | read of oam_build.s lines 20, 167, 279 |
| Option B: `span` extents precomputed in `sprite_table` | ROM only: 4 bytes a definition x 6 = 24 bytes in table bank 10 (1,650 free); no RAM; saves about 2,200 a load (**estimate**, the bullet's figure); code in oam_build.s `load_def` (bank 9, 506 free) shrinks | | fits | |
| Option C: Build_Tool warning for a Room with a collision | 0 RAM, 0 cycles, 0 ROM; a check in Python: two sprite definitions that share an index and 3 and appear in one Room | | fits; the content limit stays | |
## 11. Arrival passes (from lag_dust_arrival.py)
| Measure | Value | Budget or row | Verdict | Method or script |
|---|---|---|---|---|
| `item_room_load` | 4,259 to 4,374 on every load (street 2 Items 4,259; store 2 Items 4,290; stream 1 Item 4,304; desert 4,374; mine_tunnel 4,259; boss walk 5,332 worst). **Flat: it does not grow with the Items of the Room.** The "2,550 each" of 14.2 does not hold now | 2,550 an Item | the cost is a fixed 4.3k, the Item limit protects nothing | lag_dust_arrival.py |
| `oam_build` on the arrival pass | 3,746 to 3,787 (1,500 an Item in 14.2); 1,156 on a slide pass | | | same |
| `gate_room_open` | 2,065 to 2,224 gate closed; 4,981 to 5,142 open (**+2,900**) | 2,900 | as noted | same |
| `room_enter_enemies` (entry wave) | 2,945 (no Enemy), 3,332 (stream, 3), 6,747 (desert, 2), 6,987 (mine_tunnel, 2) | 2,900 to 7,500 | as noted | same |
| `spawn_room_enter` 1,234; `boss_room_load` 884 (5,482 in the Boss Room); `item_room_unload` 514; `spawn_room_load` 417; `spawn_frame` 710 to 4,516 (two calls in mine_tunnel) | | | | same |
| Doorway arrival pass, worst | 28,548 (street to stream; `transition_step` 11,613, `transition_frame` 20,994, entry wave 3,332, Item 4,304, oam_build 3,746) | 29,780 | fits, 1,232 spare | same |
| **mine_tunnel by Door** (mine_entrance to mine_tunnel, gate open) | **31,296** (NMI 3,643 inside; `transition_frame` 23,628, `room_enter_enemies` 6,987, `gate_room_open` 4,983, `spawn_frame` 4,516 x 2). `lag_flag` set on that pass | 29,780; "20 to 42 cycles of margin" in 14.2 | **over by 1,516** with every Ability set (the Red_Key gate open). With the gate closed (no key) about 2,900 less: 28,400, fits | `lag_dust_arrival.py --room mine_entrance --x 24 --target 8` |
| Other arrivals | desert to its next Room 27,674 (Door fade), mine_tunnel new-game load pass 27,441, Boss Room 26,976 | 29,780 | fits | lag_dust_arrival.py, measure_slice_walk |
## 12. Explosion and SOUND_JINGLES in the game ROM
| Measure | Value | Budget or row | Verdict | Method or script |
|---|---|---|---|---|
| Explosion drawn in the game ROM | No. `game.c` line 48: `game_blast` is a constant `blast_t` of zeros; `oam_build.s` `cat_effects` draws only when `t <> 0`; `ex_r` is stubbed as `_ex_r = 0` (oam_build.s line 69) because `explode.c` is `-D ARENA` only | | | read |
| Smallest change | Link `explode.c` (ex_r 12 bytes of RODATA, `pool_has_free` 43 bytes) and `explode_a.s` (`explode_frame`, 172 bytes) outside `-D ARENA`; make `game_blast` a 5-byte variable (RAM +5) that `game_play` passes to `explode_frame` while a grenade is followed. In the arena both are in code bank 2, which has **8 bytes free**: they go to bank 7 (4,274 free) or bank 6 (1,217 free) with a banked call. Cost: about 215 bytes of ROM in bank 7, 12 in the fixed bank, 5 bytes of RAM (40 free), about 1,000 cycles on frames with a detonating shot or ring (the arena figure, **estimate**) on top of 3,309: about 4,300 + frame 18,340 fits. The `oam_build` ring code is already linked | | fits | explode.c, explode_a.s sizes from `build/arena-arena/arena-arena.map` |
| `-D SOUND_JINGLES` in the game ROM | Build with the Config_Errors off and `sound=True`: **link fails**: `AUDIO` (fixed bank $E000 half, 153 free) grows 2,384 to 2,621 (**+237**): overflows `PRGE` by **84 bytes**. BSS +17 bytes (1,054 to 1,071; RAM free 40 to 23). BANK6 +23 bytes (6,975 to 6,998; 1,217 free, fits). Zero page unchanged. Bank 2 is not touched. The jingle streams themselves would add data to bank 5 (7,535 free) only for the slice's jingles (none are configured) | 205 free RAM | **bank that overflows: the fixed $E000 half, by 84 bytes**; RAM 17 | `measure_slice_jingles.py` (temp directory; the first link error stops the build, so other overflows after it are not seen) |
## Other results kept for the report
- Boss Room fight (MODE 'boss'): `boss_frame` 5,848 worst call, 2,319 mean; `combat_frame` 3,145; `hud_update` 1,249; worst frame 24,298; no lag.
- Worst NMI 6,533; `anim_tick` 63 worst; `game_music` 142 to 147; `hook_fire` 59.
- `stream_build_row` plain 1,769 worst (well) against 1,500 (design 3.4 Streaming row): over by 269 on rows, 1,668 on columns against 1,500: over by 168, as in 2.4/2.5 with the NMI.
- Not measured: a gameplay frame of 4 or 5 live Enemies (pool 4, content 3), 4 simultaneous detonations (1 grenade), the refused Transition_Scroll, the slide RAM, the Vertical-Room gate picture, Boss Room arrival by Transition_Scroll, `ap` ammo scroll, real hardware.
## Recommendations
| # | Item | Action | Reason |
|---|---|---|---|
| 1a | Zero page and RAM reserve (2 and 40 free bytes against 205) | **Defer to task 16** (Build_Tool validation): add a Limit_Report row with the linker's free bytes next to the 238; the user decides the RAM options (more ROM tables, smaller pools, PRG-RAM work RAM) before any new RAM is added | Nothing in the slice needs more RAM; the 238 hides the linker's 42 |
| 1b | Bank 2 (8 free), bank 8 (101), fixed $E000 half (153) | **Accept and record**; new Engine code goes to bank 7 (4,274 free) or bank 6 | Bank 7 has room for the explosion and the gate fix |
| 1c | ROM size, world estimate, options | **Accept and record**; the user chooses among compressed maps, 512 KB PRG and a 2-byte Room index when the Area count passes about 8 | 101 to 133 KB of rooms fits 256 KB, with 27 KB slack at 550 screens |
| 2 | Full frame with combat | **Accept and record**: worst reachable 28,441; keep 4 projectile slots, content keeps weapons at 3 shots; re-set the Enemy_Pool and projectile rows to 7,500 and 5,800 in design 3.4 (user approval) | It fits with 1,339 cycles; the two lag cases come from item 7 and item 11 |
| 3 | Camera and trigger row | **Accept and record**: re-set the row to 2,100 (camera without the build 1,000, triggers 1,350) as a tracked row | R14.3 and R14.4 are confirmed by `game.c` line 301 and the trace; no Engine change |
| 4 | HUD row | **Fix now** the weapon change (835) by the cheaper of: draw the meter on the next frame, or set the row to 840; accept the Boss bar 1,249 and icon 1,239 as one-frame costs | Bar 758 and seconds 769 fit; the one 800 row item over is 35 cycles |
| 5 | Input row | **Accept and record**: set the row to 610 (one corrupted read); keep the frame margin note | Frame still fits with 609 and with 1,231 |
| 6 | NMI 6,533 | **Accept and record**: the NMI set-aside becomes 6,600 and the main loop line 23,200 | The whole frames fit; the 23,980 line is a planning figure |
| 6b | Refused Transition_Scroll | **Defer to task 16** (a fixture with one unaligned Doorway) to measure it | The slice has no such Doorway |
| 7a | Open-gate column and row (+9,250 and +12,150) | **Fix now**: patch only the cells inside the gate rectangle in `gate_patch` (about 4 cells, not 13 rows x 2 columns); desert + rapid_fire lags today | The lag is reachable in the slice. Bank 0 has 404 free, so the change must be smaller or move `gate_patch` |
| 7b | `item_frame` (550 an entry) and `gate_update` (464 to 950) | **Accept and record**; call `gate_update` only on a change if the fix of 7a needs cycles | Both fit |
| 7c | Gate in a Vertical_Scrolling Room | **Fix now**: add the fixture `gate_vworld` and a nametable test; the one run here has no crash but the picture was not checked | The row path is untested |
| 8 | env_frame and slide RAM | **Fix now**: add the env (15 bytes), hazard and slide (4 bytes, when linked) rows to the Limit_Report RAM table; accept 3,553 as the env_frame worst case (limit 4,000) | The table does not show them |
| 9 | Boss Room arrival; entry wave pop-in | **Defer to task 17** (Enemy and Boss behavior): the Boss Room arrival is by Door in the slice and fits (26,976); move the entry wave to the slide start there, together with the fix of item 11 | Same code path (`room_enter_enemies`, up to 6,987) |
| 10 | OAM cache | **Fix now** with option C (Build_Tool warning); defer A (no RAM for it) and B (ROM 24 bytes, saves 2,200 a load) to the full game | One collision costs 1,117 and leaves 225 cycles on the worst frame |
| 11 | Arrival passes | **Fix now** the mine_tunnel Door arrival (31,296, a lag when the Red_Key is held): move `gate_room_open` open-gate work (+2,900) or the entry wave (6,987) off the arrival pass; item_room_load is a flat 4.3k, so the "one Item" content limit can be lifted | It lags in a reachable game state |
| 12a | Explosion for a detonating projectile | **Fix now** (bank 7, about 215 bytes, 5 bytes of RAM, 12 fixed-bank bytes), then check `dynamite_blast` | Fits; the user's play-test audit asked for it |
| 12b | SOUND_JINGLES | **Defer to task 19** (progression, presentation and audio), with a decision for the user: needs 84 bytes out of the fixed $E000 half (move a LOWCODE routine to bank 7) and 17 bytes of RAM (40 free) | It does not link today; the two Config_Errors stay until then |
## Long tests not run
`scripts/ci.sh` and the full suite (about 1.5 hours); `test_horizontal_room.py` and `test_vertical_room.py` 50-sequence tests (18 to 21 minutes each); the two soaks in `test_soak.py` (17 to 21 minutes each); no pytest test ran at all in this part. `test_dust_arrivals_game.py` (about 1.5 minutes) was not run; it covers the Doorways only, and mine_tunnel by Door (item 11) is not in it.
