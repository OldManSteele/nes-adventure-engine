# Task 5 notes: DR5, DR6, issue 9 and the exit tests (before the hardware run)

Status: working notes for the non-hardware part of task 5. Task 5 stays open: the hardware run (demo ROM on the NES-001 with the Everdrive N8 Pro, `test_harness/hardware/checklist.md`) decides DR1, DR2, DR7 and design open issue 1. `docs/task-guides/task-05/README.md` is written after that run. Nothing in `design.md`, the requirements or `milestones.md` has been edited. Every proposal below is text for the user to approve.

Labels used for the basis of a figure: **M** measured (link map, label file or harness run), **D** design figure (design text), **E** my estimate (reason given).

## 1. Part 1 result: test and demo variables are out of the Engine figures

New linker segments in `engine/cfg/mmc3_spike.cfg`: `TESTZP` (zero page, after `ZEROPAGE`), `TESTBSS` (RAM, after `BSS`), `TESTCODE` and `TESTRODATA` (loaded in the `$C000` bank, after `RODATA`).

What moved (names unchanged, so every test and Lua script that reads them by symbol still resolves):

| Where | Moved to | Items |
|---|---|---|
| `main.c` (whole file, harness `main` and demo `main`) | `TESTBSS`, `TESTCODE`, `TESTRODATA` | all `t_...` variables (33 bytes), `main`, `spin`, `queue_test_writes`, and `pad_step` (the static function of `padmap.h`, compiled into `main.c` and `demo.c`) |
| `demo.c` (whole file) | `TESTBSS`, `TESTCODE`, `TESTRODATA` | the `demo_...` variables (11 bytes), the statics `prev_pad`, `phase`, `timer`, `hud_dirty`, `digits`, `row_buf` (42 bytes), all demo code and text |
| `bank0.c`, `bank2.c` | `TESTBSS` | `bank0_which_r6`, `bank2_which_r6` (bank test fixtures) |
| `ram.c` | `TESTBSS` | the probe pool `probe_x`, `probe_y`, `probe_state` (12 bytes; its own comment says it exists to exercise the POOL macros) |
| `crt0.s` | `TESTZP` | `nmi_flag` |
| `split.s` | `TESTZP` | `irq_count`, `irq2_count`, `spl_d` |
| `stream.s` | `TESTZP` | `stream_queued`, `stream_flushed` |

The six zero-page bytes are written or incremented by Engine code but never used for a decision; only tests read them. They stay in zero page, so no instruction changed size or addressing mode.

Kept in the Engine although only the harness reads them (list for the user to veto): `nmi_frames` (frame counter, named in the plan), `nmi_errors` (the debug counter of design 7), `lag_count` (R9.25), `ppu_last_bytes` (read by the NMI), `ppu_deferred` (named in DR8), `audio_ticks` (inside the 174 bytes of the Sound_Engine glue), `zp_tmp[4]` (the loop temporaries of design 3.2, nothing uses them yet), and everything the real Engine needs (audio, PPU queue and buffer, `stream_buf`, split state, frame handshake, `oam_buf`, Camera and Room state, `player_x`, `cam_x`, `vplayer_y`, `vcam_y`, `vring_*`, `room_ready`).

Not moved, reported by module (see section 2): the spike Room code and data (`room.c`, `vroom.c`, `room_spike.c`, `room_vspike.c`: 2,564 bytes in the `$C000` bank), and 131 bytes of spike set-up in the `$E000` bank (`split_setup`, `fill_nametable`, test palette in `split.s`). They are spike content, not test or demo code.

### Figures

| | Harness build (spike) | Demo build |
|---|---|---|
| Zero page, Engine / test / total | 101 / 6 / 107 of 136 | 101 / 6 / 107 of 136 |
| RAM, Engine / test / total | 425 / 47 / 472 of 936 | 425 / 67 / 492 of 936 |
| Reserve, Engine / total | 880 / 827 | 880 / 807 |
| `$E000` bank (no test code in it) | 6,978 of 8,186 | 6,952 |
| `$C000` bank, Engine / test / total | 3,584 / 696 / 4,280 of 8,192 | 3,463 / 1,958 / 5,421 |
| ROM SHA-256 (73,744 bytes) | `9bc2a1a7dd7c63bfe23178232da6613e62abeaec6f04f76225e10fa066691bb8` (was `4ac91776...`) | `cfdda2f5920e44b3ae9fb5f398721d626b808a1346db723e78118fd8ccb5c8fb` (was `f5124370...`) |

Totals are unchanged from before (107, 472, 827, 6,978, 4,280; demo 107, 492, 807, 6,952, 5,421): only the split is new. The Engine part is the same in both builds (101 and 425), which is the point: all of the difference between the builds is test or demo.

The hashes are for the tree as of this note, built twice per variant with identical results. The demo ROM for the hardware run must be rebuilt (`nesbuild build-demo`); the old file on the card has the old hash. The results template asks for the SHA-256, so use the new one.

Tests added: `build_tool/tests/test_test_segments.py` (16 tests, 6 s). Two drift tests on both builds: no symbol named `t_...` or `demo_...` (as `_t_`, `_demo_` in the label file) is in an Engine segment; every symbol in a test segment is `t_`/`demo_`-named or in `ALLOWED_TEST_SYMBOLS` (with a reason for each), and only the listed object files may put anything into a test segment (`TEST_MODULES`). The label file is used and not the map's export list because the map leaves out exports that nothing imports, which is every `t_` variable. A third test covers statics (not exported): `main.o`, `demo.o`, `bank0.o`, `bank2.o` have nothing in an Engine segment. Further tests: a positive list of Engine variables that must stay in Engine segments, the arithmetic of the Engine/test split, and four small-map cases for the checkers. Seen failing first: I ran the new checker on the maps and label files of the ROMs built before the change. It reported 28 `t_` symbols in `BSS` in the harness build, and in the demo build 9 `demo_` variables in `BSS` plus `_demo_run` in `CODE`; neither build had a test segment. The module changes of `memmap.py` (`MemoryReport.engine_*`, `fixed_banks`, `label_addresses`, `segment_of`) are covered by `test_memory_layout.py` and `test_demo.py`, which now compare the new rows of `ram-budget.md` with the builds.

Changed tests: `test_memory_layout.py` (Measured table with Engine and test rows, the fixed-bank rows, a test that the limits apply to the total while the Engine figures are smaller) and `test_demo.py::test_demo_figures_in_the_budget_file_match_the_demo_build`. The link-map limit checks (`check_limits`) are untouched and apply to the total.

Cycles: the same measuring scripts run on the ROM before and after give identical maxima (`stream_build` 1365, `stream_flush` 712, NMI with a column 1523 and with a full generic queue 2003, `stream_build_row` 1392, NMI with a row and full queue 2010); main-loop logic in the vertical Room is 1 cycle higher (4691 to 4692). `cpu-budget.md` got a short note.

## 2. DR5: fixed-bank fit (design 3.1, "M1 link map")

### 2.1 Where the fixed banks stand (M)

Both fixed banks together hold 16,378 bytes (`$E000` bank 8,186 up to the vectors, `$C000` bank 8,192).

`$E000` bank, harness build, 6,978 bytes (1,208 free). No test code is in it. By module:

| Module | Bytes | Content |
|---|---|---|
| `crt0.o` | 141 + 75 | reset and startup; NMI body |
| `mmc3.o` | 73 | bank switching, `_call_bank` (43 of them) |
| `frame.o` | 182 | frame handshake, PPU flush, PPU registers, `pad_read` (28) |
| `stream.o` | 4,102 | column builder 1,774; row builder 1,789; `stream_flush` 45; `stream_write_now` 494 |
| `split.o` | 433 | `split_nmi`, IRQ handlers and constants 263; `split_start` 39; spike set-up `split_setup` 56 + `fill_nametable` 59 + test palette 16 (131) |
| `audio.o` | 1,972 | FamiStudio engine 1,851, glue 121 |

Engine only, without the spike set-up: **6,847 bytes** (1,339 free). Of the 4,102 bytes of `stream.o`, 3,563 are the two builders. They run in the main loop only, but they sit in the `$E000` bank today.

`$C000` bank, Engine part **3,584 bytes** (4,608 free), harness test code 696 bytes (total 4,280). Demo build: Engine 3,463, demo 1,958. The Engine part is `ppu_queue` 214, `oam_clear` 45, `room.c` 1,059 + 16, `vroom.c` 1,374, the Room data of `room_spike.c` and `room_vspike.c` 115, cc65 library routines 712, `ONCE` 12 and the 37-byte `DATA` load image. The library routines include those that the test code pulls in; they cannot be separated.

### 2.2 What must be fixed, and what can be banked

R9.5 names five items that must be in the fixed banks: reset, NMI and IRQ, bank switching, the Sound_Engine, the Collision_System. Everything else in design 3.1's fixed list is the design's choice, not a requirement.

| Group | Items | Why | Fixed? |
|---|---|---|---|
| Interrupt and switch-time | reset; NMI body; IRQ and `split_nmi`; `mmc3_set_r6/r7`; `_call_bank`; frame handshake and PPU flush; `stream_flush` and `stream_write_now`; palette and HUD entry writers; OAM DMA; Sound_Engine (code; its data is banked at `$A000`) | They run while any bank is mapped. The NMI and IRQ restore `$8000` from the RAM copy, so their code cannot be in a window. | Must be fixed (E) |
| Called from banked code | cc65 runtime and library routines; Collision_System (R9.5); Engine API functions that hooks and Archetypes may call (R28.15: damage, flags, RNG, sound request, Sprite helpers, hit resolution); generated dispatch and trampoline call sites (D3, D4); Hook_Table | Code in the `$8000` window may call only fixed-bank functions and its own bank. | Must be fixed |
| Read by the interrupts or by every bank | Metatile_Table (collision props), `room_dir`, `physics_table`, `enemy_table`, `weapon_table`, `ability_table`, `area_table`, `hud_table` | Design 3.1 and 6.1 put them in the fixed bank. A table that only one banked subsystem reads can move into that subsystem's bank. | Fixed by design; `boss_table`, `miniboss_table`, `item_table` can go to the bank of the code that reads them |
| Main-loop code, one entry per frame | OAM builder; Enemy_Pool and projectile loops with spawning; Player physics and state machine; Streaming builders | Nothing calls them from an interrupt. Design 3.1 puts them in `$C000`. | Bankable at one trampoline call per frame each |
| Main-loop code, rare or large | Boss framework and the six built-in Boss_Archetypes; the 24 built-in Enemy_Archetypes; Room load, Doorways, Transition_Scroll and Fade_Transition; Save write and read; HUD and Minimap build; text, Message_Screen, title and pause screens; Game_Hook and custom Archetype code (already banked, R9.5) | Called once per event or per frame from the main loop. | Banked |

### 2.3 Cost of the trampoline (M, task 1.2 mechanism)

`docs/maintainer-notes/task-05/measure_call_bank.py` runs the harness ROM's bank stress loop (`bank0_add(3)` through `_call_bank`) in Mesen and keeps the sample no interrupt landed in. Measured: **75 cycles** from the first instruction of `_call_bank` to the first instruction of the callee, and **61 cycles** from the callee's return to the caller (a total of 211 for this call including a 75-cycle callee). The wrapper's own cost is **136 cycles**. The call site in the caller adds `jsr` (6), `stx`/`ldy` for the bank (3 or 5) and the two address stores (10), so about **156 cycles per banked call** compared with a plain call. Bytes: `_call_bank` 43 plus `mmc3_set_r6` 15, once; each call site is 13 or 14 bytes against 3 for a direct `jsr` (so +10 or +11 per call site). Hardware stack: 3 bytes pushed by the wrapper plus 2 for the nested `jsr`, so about 7 bytes of the 64 over the caller's depth (the harness peak is 25 to 27 today).

At 156 cycles, a banked call costs 0.52 percent of a frame. Five per frame is 780 cycles (2.6 percent). Per-entity calls (5 Enemies each through `_call_bank`) would cost the same as five subsystem calls, so the rule is: one trampoline per subsystem per frame, with the loop inside the bank.

### 2.4 Fixed-space need per item (estimates)

Basis for the **E** rows: cc65 produced about 1 KB for 200 lines of C in `room.c` (1,059 bytes) and `demo.c` (1,833 bytes for 383 lines); assembly paths in this tree are 1.5 to 2 times larger than expected because they are unrolled for cycles (the column builder is 1,774 bytes for 1,361 cycles). Ranges are about plus or minus 40 percent; the proposal below keeps at least 15 percent free in both banks for that reason.

| # | Item | Bytes | Basis | Placement proposed |
|---|---|---|---|---|
| 1 | Reset and startup | 250 | M 141; E +110 for SRAM check, Game init | E |
| 2 | NMI body incl. palette, HUD, fade writers | 400 | M 75; E for the writers | E |
| 3 | Bank switching and `_call_bank` | 73 | M | E |
| 4 | Frame handshake, PPU flush, input | 320 | M 182; E +138 for HUD and palette entry kinds | E |
| 5 | `stream_flush`, `stream_write_now` | 539 | M | E |
| 6 | `split_nmi`, IRQ, `split_start` | 302 | M (263 + 39) | E |
| 7 | Sound_Engine and glue | 2,093 now; 2,801 with the optional features that ordinary music uses | M (ram-budget.md option table: +708) | E |
| 8 | Collision_System (asm, R9.5) | 800 | E: sweep of the hitbox against Metatile props on both axes, slopes none | E |
| 9 | cc65 runtime and library | 1,500 | M 712 for the spike; E for 16-bit and 8.8 arithmetic, `memcpy`, shifts used by banked code | C |
| 10 | Engine API for hooks and Archetypes | 1,000 | E: about 25 functions of 40 bytes | C |
| 11 | Generated dispatch, Hook_Table, trampoline call sites | 700 | E: at most 62 Archetype slots (24 + 14 + 16 + 8) at about 12 bytes, one 14-byte call site per banked entry; Reference_Game about 400 | C |
| 12 | Metatile_Table | 1,280 | D (design 3.1) | C |
| 13 | Fixed tables: `room_dir` 768 (D), `enemy_table` 640, `weapon_table` 256, `area_table` 256, `ability_table` 128, `physics_table` 128, `hud_table` 100 | 2,276 | D and E at the Engine_Limit counts (R6) with the row sizes of design 5.5, 5.6, 6.1 | C |
| 14 | OAM builder (asm, D6) | 800 | E | E |
| 15 | Enemy_Pool and projectile loops, spawning, damage resolution | 2,200 | E | banked (Enemy bank) |
| 16 | Player physics, state machine, Abilities | 4,000 | E: 12 states, Coyote, Jump_Buffer, Knockback, ladders, water | banked (Player bank) |
| 17 | Streaming builders (column and row) | 3,563 | M | banked (Streaming bank) |
| 18 | Built-in Enemy_Archetypes (24) | 4,000 | E: 24 at about 170 | banked (Enemy bank, with 15) |
| 19 | Boss framework and 6 Boss_Archetypes | 4,000 | E | banked (Boss bank) |
| 20 | Save write and read | 800 | E (R44.25 to R44.28: two slots, checksum, sequence counter, one retry) | banked |
| 21 | Room load, Doorways, transitions | 3,500 | E: `room.c` is 1,059 for the Camera and the spike fill alone | banked (World bank) |
| 22 | HUD, Minimap, text, Message_Screen, title and pause | 2,400 | E | banked (UI bank) |

If everything of rows 1 to 17 stays fixed, as design 3.1 has it, the fixed space needed is **22.8 KB** (rows 1 to 8: 5,485; rows 9 to 13: 6,756; rows 14 to 17: 10,562; together 22,803 bytes, with the optional audio features), against 16,378 available: **6.4 KB over, 39 percent**. The design's own fallback (Boss and Save behind trampolines) does not close this, because both are already counted as banked above. The overflow comes from Player physics, the Streaming builders, the Enemy loops and the OAM builder, which the design places in `$C000`.

### 2.5 Proposed decision

Keep in the fixed banks what R9.5 requires, what interrupts run, and what banked code calls; bank every other subsystem behind one trampoline call per frame.

| Bank | Content | Bytes (rows) | Free |
|---|---|---|---|
| `$E000` fixed | rows 1 to 8 and 14 | 6,285 with the optional audio features (5,577 with the spike audio) | 1,901 of 8,186 (23 percent) |
| `$C000` fixed | rows 9 to 13 | 6,756 | 1,436 of 8,192 (18 percent) |
| Code bank "Player" | row 16 | 4,000 | |
| Code bank "Enemy" | rows 15 and 18 | 6,200 | |
| Code bank "Streaming" | row 17 | 3,563 | |
| Code bank "Boss" | row 19 | 4,000 | |
| Code bank "World" | rows 20 and 21 | 4,300 | |
| Code bank "UI" | row 22 | 2,400 | |

Cost: one call per subsystem per frame, at most five in a normal frame (Player, Enemy, Streaming when a column or row is due, UI, one Game_Hook) and seven with a Boss and a second hook bank: 780 to 1,090 cycles (2.6 to 3.7 percent of a frame). Design 3.4 has 700 cycles unassigned. This line must be added to the cycle budget (`cpu-budget.md`, R9.24) and the 10 percent reserve of 2,978 cycles must be re-checked after M2. The Player bank may call Collision, the API and its own code only; hit resolution (row 10) is in the fixed bank because the Player, Enemy and Boss banks all use it. Hardware stack: add about 7 bytes to the deepest chain.

If the fixed banks still overflow after the Build_Tool bank packer reports real sizes (in order of preference): (1) move the fixed tables of row 13 that only banked code reads into that bank (up to 1,400 bytes, no cycle cost); (2) drop optional audio features not used by the songs (up to 708 bytes); (3) write a compact Streaming builder (the unrolled even and odd column paths are why `stream_build` is 1,774 bytes; an estimated 1,000 bytes each for column and row at about 2,000 cycles per build, over the 1,500 line of design 3.4, so only with a revised line); (4) put `room_dir` (768) in a data bank read with an R7 switch (about 30 extra cycles per Room load). There is no requirement change: R9.5 lists five items, and those fit with large margin (the five items total about 5,500 bytes, rows 1 to 8).

### 2.6 Proposed text for design.md section 12, row DR5

> **DR5** Fixed-bank fit (§3.1). Options: place Collision_System, Player physics, OAM builder, Streaming, Enemy and projectile loops, Save and the tables in the fixed banks (design 3.1); or keep only what R9.5, the interrupts and cross-bank calls require in the fixed banks and call every other subsystem through one trampoline per frame. Decided by: M1 link map. Outcome: **Decided (task 5)**: measured with the spike, `$E000` bank 6,978 of 8,186 (6,847 without the 131-byte spike set-up; 3,563 of them are the Streaming builders, which run only in the main loop), `$C000` bank 3,584 of 8,192 Engine plus 696 harness test code (demo build: 3,463 plus 1,958). The full Engine placed as in §3.1 needs about 22.8 KB of fixed space by estimate against 16.4 KB. The fixed banks hold the interrupt core, bank switching, Sound_Engine, Collision_System, cc65 runtime, Engine API, generated dispatch, Metatile_Table, the fixed tables and the OAM builder (about 6.3 KB in `$E000` and 6.8 KB in `$C000` by estimate). Player physics, Enemy and projectile loops with the built-in Enemy_Archetypes, the Streaming builders, the Boss framework, Save and Room load, and the HUD and text code are in code banks, called with `#pragma wrapped-call` once per subsystem per frame. Measured cost of one banked call (`_call_bank`): 136 cycles in the wrapper, about 156 with the call site, 13 to 14 bytes per call site; five to seven calls per frame cost 780 to 1,090 cycles (2.6 to 3.7 percent), added to the cycle budget. Fallbacks in order: move fixed tables read by one bank into that bank; drop unused audio features (708 bytes); compact Streaming builder; `room_dir` in a data bank. Re-measure at M2 with the Build_Tool's per-bank report.

Also needs approval: design 3.1 "Fixed-bank pressure" (last paragraph) and the `$C000-$DFFF` row of the layout table repeat the old placement and should follow the decision.

## 3. DR6: RAM reserve (R9.26, "M1 exit test 3")

All figures are Engine figures from part 1.

### 3.1 Zero page

Engine zero page now: **101 bytes**: cc65 runtime 26 (plan 26, M) and 75 of the 110 bytes the plan gives to Engine hot variables. The 75: `crt0` 2, `mmc3` 3, `frame` 16 (handshake, PPU buffer pointers, scroll shadows, flush temporaries, `pad_bits`), Streaming 23, Scroll_Split 19, Sound_Engine 8, `zp_tmp` 4.

The plan still assigns **35 bytes** (110 - 75) to everything unbuilt: input, Player position, velocity, state and timers, collision and loop temporaries, OAM builder, Enemy loop, RNG, game mode. `zeropage_max` is 136, so 35 bytes are left inside the limit. My estimate of what the unbuilt parts want in zero page is about 55 (E, from the variables listed in design 3.3 and 5.x): input 3, Player position, velocity and state 14, Player timers 5, Collision temporaries 8, OAM builder 6, Enemy and projectile loops 12, RNG 2, game mode and misc 5. That is about 20 more than the plan row. Up to 19 of them (Player position, velocity, timers) would replace bytes of the RAM row "Player physics, timers, Breath_Timer" (32), because the plan does not say which of the two regions holds them; so the net excess over the plan is between 1 and 20 bytes. The reserve counts free zero page and free RAM together, so moving a variable from RAM to zero page costs nothing; only the net excess lowers it. It would breach the `zeropage_max` check of 136, which must then follow the real figure at M2. Physical zero page: 254 bytes (`$02` to `$FF`), 153 free today. The plan table adds to 256 (26 + 110 + 120), two more than the real region.

### 3.2 General RAM, row by row

Plan: 936 bytes outside the 128-byte software stack (1,064 with it). Built: 425 (Engine), measured.

| Plan row | Plan | Built (M) | Use in the full-game estimate |
|---|---|---|---|
| cc65 software stack | 128 | 128 reserved, outside the region; peak measured 26 (demo), 20 (vertical Room run) | 0 (outside) |
| Player physics, timers, breath | 32 | 4 (`player_x`, `vplayer_y`) | 32 (plan) |
| Camera, scroll, Room state | 32 | 8 (`cam_x`, `vcam_y`, `vring_c`, `vring_origin`, `room_ready`) | 32 (plan) |
| Ability_Mask, Health, Ammo | 24 | 0 | 24 |
| Flag_Bitfield | 36 | 0 | 36 |
| Explored-Room bitmask | 32 | 0 | 32 |
| Enemy_Pool (5 x 24) | 120 | 0 | 120 |
| Projectiles | 96 | 0 | 96 |
| Boss_Slot | 64 | 0 | 64 |
| Spawn_Queue and placement flags | 12 | 0 | 12 |
| Room override list | 28 | 0 | 28 |
| Drops and Items | 44 | 0 | 44 |
| **PPU update buffer** | 128 | **128** (`ppu_buf`) | 128 |
| Palette buffer | 32 | 0 (the palette goes through the queue) | 32 |
| HUD and Minimap shadow | 24 | 0 | 24 |
| **Sound_Engine state** | 160 | **174** (168 engine state + 6 glue: mailbox, enable flag, tick counter) | 174 (spike audio) or 196 (optional features of ordinary music, M, ram-budget.md options table) |
| Save work area | 16 | 0 | 16 |
| Enemy_Random and misc | 24 | 0 | 24 |
| Game_Hook scratch | 32 | 0 | 32 |
| **Streaming entry buffer** (DR7) | not in the plan | **74** (`stream_buf`) | 74 |
| **cc65 library data** (`condes`, the `initlib` code in `DATA`) | not in the plan | **37** | 37 |
| Total | 936 | 425 | **1,061** (spike audio) or **1,083** (music features) |

Other rows of the budget: OAM_Shadow_Buffer 256 planned and built (`oam_size` 256, M). Hardware stack 64 planned; measured peaks 20 (random runs), 25 (session), 27 (demo); the stack page is not part of the reserve. Not built: 648 of the plan's 936 RAM bytes (everything except `ppu_buf` and the Sound_Engine), and 52 of the 64 bytes of Player and Camera state (about 12 exist).

### 3.3 Reserve for the full game

| | Plan (ram-budget.md) | Projection, spike audio | Projection, music features |
|---|---|---|---|
| Zero page used | 136 | 136 (if the unbuilt parts fit in 35 bytes) | 136 |
| Zero page free (254 - used) | 120 (the plan says 120; the real region gives 118) | 118 | 118 |
| General RAM used | 936 | 1,061 | 1,083 |
| General RAM free (1,152 - used) | 216 | 91 | 69 |
| **Reserve** | **336** | **209** | **187** |
| Against 205 | +131 | **+4** | **-18** |

The three changes from the plan are the Sound_Engine (+14, or +36 with features), `stream_buf` (+74) and cc65 library data (+37), and 2 bytes from the zero-page region size. The zero-page uncertainty of 3.1 (net excess of 1 to 20 bytes) is not in the table: it moves the projections to 189 to 209 and 167 to 187.

The 205-byte reserve **does not hold with a safe margin**. With the audio configuration of the spike it holds by 4 bytes at best, which is 0.6 percent of the 648 unbuilt RAM bytes, so any estimate error breaches it. With the features that ordinary music needs (volume track, slides, vibrato, arpeggio, pitch, release notes: +22 RAM, measured) it is **18 bytes short** at best. The Reference_Game's music is likely to use them, so the projection to plan for is 187 or lower. If the Enemy_Pool is raised to 8 entries the reserve falls by 72 more, and a Room with 256 Enemy_Placements by 28 (R6.36), as already noted in ram-budget.md; those two are outside the Reference_Game build that R9.26 tests.

### 3.4 Mitigations and proposed decision

| | Change | Effect (RAM bytes) | Basis |
|---|---|---|---|
| A | Drop the `initlib` call in `crt0.s` (nothing uses constructors; `__CONSTRUCTOR_COUNT__` is 0). The linker then leaves out `condes.o`. | **+37** reserve, and 61 bytes less in `$C000` and 3 in `$E000` | M: experiment on a copy of the Engine (not applied): Engine RAM 425 to 388, reserve 880 to 917, links without warnings; the test suite was not run on it |
| B | No persistent palette buffer: build each fade step from the ROM palette straight into the queue entry | up to +32 | E: the plan row is unbuilt; cycles for fades are not time critical |
| C | Software stack 128 to 96 (peak 26 measured in the spike; the harness fails below a 16-byte margin) | +32 | needs the peak of the real Engine, so only at M2 |
| D | Fold `stream_buf` into the generic queue with an increment-32 entry type (DR7 fallback) | up to +74 | E: costs NMI cycles in the column writer; not recommended while A and B suffice |
| E | Lower the target in R9.26 | none | requirement change |

Proposed decision: adopt A now (a deletion of two lines that removes an unplanned 37 bytes) and B in the NMI palette code, keep the 205-byte requirement, and update the plan table as in 3.5. With A the projection is 246 (spike audio) or 224 (music features): 19 to 41 bytes of margin, which the zero-page uncertainty of up to 20 bytes could use up. With A and B it is up to 278 or 256, and 236 or more after the worst zero-page excess. Re-measure at M2 with the vertical slice (R50.5); if B is not possible and the slice shows the reserve under 205 again, the fallback is C, then a requirements decision on R9.26 (E). I do not propose lowering R9.26 now.

### 3.5 Proposed ram-budget.md plan changes (not applied)

1. Sound_Engine row 160 to 196 (174 measured with the spike configuration, 22 for the optional features).
2. New row: "Streaming entry buffer (DR7): 74".
3. New row: "cc65 library data: 0 after change A (37 before)".
4. Zero page "Unallocated" 120 to 118 (region of 254 bytes).
5. General RAM total 936 to 1,046 (936 + 36 + 74 + 0); `ram_max` 936 to 1,046; `zeropage_max` stays 136 until M2 gives the real figure.
6. Reserve sentence: "The estimate gives 224 bytes of reserve" (118 free zero page + 106 free RAM), before change B and before the zero-page uncertainty of up to 20 bytes.
7. Text "The estimate is 336 bytes of reserve" in `milestones.md` exit test 3 and in `design.md` issue 4 ("Resolved. M1 re-measures.") and DR6 follow the new figure.

`ram_max` is derived from the plan rows, so its change is arithmetic, not a policy change.

### 3.6 Proposed text for design.md section 12, row DR6

> **DR6** RAM reserve (R9.26). Options: keep the plan; remove unplanned items; lower the target. Decided by: M1 exit test 3. Outcome: **Decided (task 5)**: measured with the spike, Engine zero page 101 of 136 (plan: 35 left for the unbuilt parts, estimated need about 55), Engine RAM 425 of 936. Against the plan the Sound_Engine is 14 bytes more (174 against 160, 196 with the optional music features), the Streaming entry buffer of DR7 (74) and cc65 library data (37) are not in the plan. Full-game projection, plan rows for the unbuilt parts: reserve 209 bytes with the spike audio configuration and 187 with the music features, against 205 (minus up to 20 if the unbuilt parts need more zero page than the plan); the earlier estimate of 336 does not hold. Decision: remove the `initlib` call (+37), build fade palettes in the queue entry instead of a 32-byte buffer (up to +32), keep R9.26 at 205; projection 224 to 246 with the first change alone, up to 256 to 278 with both. The plan table is updated (Sound_Engine 196, Streaming buffer 74, `ram_max` 1,046). Fallbacks: software stack 96, then a requirements decision on R9.26. Re-measure at M2 (R50.5). The limits apply to the total of the Engine and the harness and demo test variables, which are in separate segments; the reserve estimate uses the Engine only.

### 3.7 R50.5 and the requirements

R50.5 asks that a breach is recorded in the milestones document with the change that resolves it before the next milestone. The projection is a conditional breach (187 against 205 with music features). If the user approves 3.4 no requirement changes. The record is one paragraph in `milestones.md` under Milestone 1 ("Finding: ..."), and the new figure in exit test 3. If the user instead keeps the plan unchanged, R9.26 would need a lower target; at 187 projected that would be 5 percent (102 bytes), which I do not recommend.

## 4. Design issue 9

Current: "FamiStudio text export is not the engine format. | R46.8, R50.2. | Open until M1 selects the method."

Proposed:

> | 9 | FamiStudio text export is not the engine format. | R46.8, R50.2. DR3: the pinned FamiStudio 4.5.4 command line reads the text export and writes ca65 data for the engine; the Build_Tool checks the export first and the result after (R46.12). | Resolved (task 3.2, DR3). |

Also D10 in design 1.1 ("unless M1 shows that it cannot read the text export (§11, item 9)") and the sentence above the issue table ("Items 1 and 9 stay open until the Milestone 1 spike measures them") need to read "Item 1 stays open until the hardware run of Milestone 1."

## 5. Milestone 1 exit tests

| # | Test | Status | Evidence | Remains |
|---|---|---|---|---|
| 2 | Measured RAM and per-frame cycles recorded against ram-budget.md and the R9 budgets | **Met for the measurements** | RAM: `ram-budget.md` "Measured", "Sound_Engine", "Demo build" (checked against the builds by `test_memory_layout.py` and `test_demo.py`). Cycles: `engine/docs/cpu-budget.md` sections task 2.3 to 4.5, with the limits of design 3.4 in the rows (NMI 2,010 of 2,273; `stream_build` 1,365 and `stream_build_row` 1,392 of 1,500; sound update 3,437 (3,629 with two effects) against 3,700; main loop at most 5,204 of 29,780; IRQ 146 + 13). | R9.24 says the budget is documented: design 3.4 holds the plan and `cpu-budget.md` the measurements, not side by side. Add a plan-against-measured table and the new bank-call line (156 cycles per call, DR5) to `cpu-budget.md` when the README is written. Two figures are above their plan line: NMI PPU work 2,010 against 1,900, IRQ on frames with a second split 304 against 200; both stay inside their real limits (vblank 2,273, frame). A stale figure: the `stream_flush` row of task 2.4 says 701, the current ROM measures 712 (before and after part 1 alike, from task 2.5). No hardware needed. |
| 3 | ram-budget.md updated with measured sizes including the fixed-bank size; breach resolved in the requirements | **Partly met** | Measured sizes and fixed-bank sizes, split into Engine and test: `ram-budget.md` (part 1). Projection in section 3 above. | The DR6 decision and the plan changes of 3.5 need approval; the conditional breach (187 against 205) is resolved without a requirement change if A and B are adopted, and recorded in `milestones.md` (R50.5). The `milestones.md` text "the estimate is 336 bytes" is out of date. |
| 5 | Audio conversion method selected and recorded in the decision record | **Met** | `design.md` section 12, DR3 ("Chosen (task 3.2)"); `build_tool/tests/test_audio_convert.py` (two ROM builds from the sample export, one hash); `test_harness/tests/test_audio_converted_song.py`; `docs/task-guides/task-03/3.2-audio-conversion-method.md`. | Issue 9 in section 11 still says "Open" (text in section 4). The demo ROM plays the hand-written song; the converted song has been played in the emulator only. If the user wants the converted data heard on hardware, build the demo with `audio_export` and add one line to the checklist; the exit test does not ask for it. |

## 6. Tests run in this session

All with `pytest -q`, no git, no `scripts/ci.sh`, no soak, no 50-sequence test. Result: all passed.

| Tests | Result | Time |
|---|---|---|
| `build_tool/tests` (all) | 107 passed | 36 s |
| `build_tool/tests/test_test_segments.py` (new, part of the line above) | 16 passed | 6 s |
| `test_harness/tests/test_demo.py` | 18 passed | 71 s |
| `test_limits.py` | 30 passed | 22 s |
| `test_session.py` and `test_oam_layout.py` | 29 passed | 103 s |
| `test_frame_loop.py` and `test_spike_runtime.py` | 7 passed | 50 s |
| `test_horizontal_room.py -k "nmi_with_a_column or budgets_are_reported or vertical_mirroring or camera_chases or broken_streaming"` | 9 passed | 18 s |
| `test_vertical_room.py -k "nmi_with_a_row or budgets_are_reported or second_split_timing or horizontal_mirroring or hud_row_leaking or one_scanline_early or camera_chases"` | 7 passed | 21 s |
| `test_scroll_check.py` and `test_scroll_split.py -k "not sweep"` | 26 passed | 64 s |

Long tests the next full run must cover: `test_horizontal_room.py` and `test_vertical_room.py` in full (the 50-sequence property tests, the delay sweeps and the ring-origin runs); `test_soak.py` (72,000 frames per Room type); `test_scroll_split.py::test_latch_and_delay_constants_come_from_the_sweep` (deselected here); `test_audio.py` and `test_audio_converted_song.py` (they read `nmi_errors`, `audio_ticks` and the IRQ counters and build padded copies of the Engine); `test_infrastructure.py`, `test_artifacts.py`, `test_statehash.py`, `test_fixtures.py`, `test_generator.py`, `test_recording.py`, `test_room_data.py`, `test_vroom_data.py`; and the determinism check at the end of `scripts/ci.sh`.

Symbol check: every name that the tests and Lua scripts quote as a RAM symbol (`t_...`, `demo_...`, `bank0_which_r6`, `irq_count`, `irq2_count`, `spl_d`, `nmi_flag`, `stream_queued`, `stream_flushed`, `probe_...`) was looked up in the label files of both new builds. Every symbol resolves. The names that did not resolve in that check are info keys (`demo_modes` and so on) and the two variables that `test_limits.py` inserts into its own copy of `main.c` (`t_hw_push`, `t_soft_push`).

## 7. Open items

1. Approve or change: the six zero-page test counters and the probe pool in the test segments (section 1), the DR5 text (2.6), the DR6 text (3.6), the plan changes (3.5), the issue 9 text (4).
2. Change A of 3.4 (drop `initlib`) was tried only as a link on a copy; it is not applied and its tests have not run.
3. The zero-page estimate of 55 bytes for the unbuilt Engine and the sizes of rows 8 to 22 in 2.4 are estimates; the first real measurement is at M2.
4. The `$C000` bank still holds the spike Room code (2,564 bytes), and the `$E000` bank 131 bytes of spike set-up. The Engine-only figures include them. They are not test or demo code, so they were not moved.
5. The cc65 library routines pulled in by test and demo code (part of 712 bytes in `$C000`) cannot be counted as test code.
6. `cpu-budget.md` has the stale `stream_flush` figure (701, now 712) and no plan-against-measured table; both belong in the README step.
7. Rebuild the demo ROM before the hardware run; its hash changed.
