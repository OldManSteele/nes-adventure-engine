# RAM Budget (Draft Estimate)

This is a hand estimate for the 2048-byte CPU RAM of the NES, written before any code exists. Every number is a planning value. The Milestone 1 spike (Requirement 50, criterion 2) replaces them with measured sizes from the cc65 link map. Requirement 9, criterion 26 requires that the final budget live in the repository beside the Engine_Limits.

## Address map

| Range | Size | Use |
|---|---|---|
| $0000-$00FF | 256 | Zero page |
| $0100-$01FF | 256 | Hardware stack |
| $0200-$02FF | 256 | OAM_Shadow_Buffer |
| $0300-$07FF | 1280 | General RAM (cc65 software stack, Engine structures) |

## Estimated allocation

| Region | Item | Bytes |
|---|---|---|
| Zero page | cc65 runtime (sp, sreg, ptr1-4, tmp1-4, regbank) | 26 |
| Zero page | Engine hot variables (input, frame counter, Player X/Y, state, scroll, loop temporaries; 114 since task 11.3: the Items module's `ia_c` 2, `ia_t`, `ia_i`, taken from the reserve with the user's approval) | 114 |
| Zero page | Unallocated, kept for assembly hot paths (the region is 254 bytes, $02-$FF) | 114 |
| Stack page | Hardware stack (call depth plus NMI and IRQ) | 64 |
| Stack page | PPU update buffer of the game ROM (`--game`, $0100-$017F; the other ROMs keep it in RAM; approved after task 14.2, decision 4 of docs/spec-proposals/game-rom-14-1.md) | 128 |
| Stack page | Unused part of the stack page (not counted as reserve) | 64 |
| OAM page | OAM_Shadow_Buffer ($0200-$02FF) | 256 |
| RAM | cc65 software stack | 128 |
| RAM | Player physics and timers (Requirement 6, criterion 28; 33 since task 8.5: the extra jump count, the invincibility counter and the Knockback timer took 3 bytes, 1 more than the 32 of the plan) | 33 |
| RAM | Camera, scroll, Room state, Doorway and Transition state (17 since task 8.1: 15 went to the Metatile lookup state; measured 12 in the spike; task 9.1 measured 16 in the task 9 ROM: the Camera 7 (`rl_type`, `rl_cam`, `rl_cam_max`, `rl_ring`), the Room blob pointer 2, the Doorway and Door trigger state 7 (`tr_kind`, `tr_index`, `tr_rec`, `tr_prev`, `tr_sealed`, `tr_gates`); 43 since the plan of task 9.1: 16 measured, 6 for the Room state that `rload.c` keeps as test RAM today (`rl_index` 1, `rl_area` 1, `rl_w` 2, `rl_h` 2), about 20 for the transition state of tasks 9.2 to 9.4 and 1 spare; the 26 extra bytes come from the Sound_Engine row (5) and the Game_Hook scratch row (21), so the plan total and the reserve are unchanged; task 9.2 measured 18 more in the task 9 ROM: the Transition_Scroll state 16 (`tx_flags`, `tx_s` 2, `tx_w0u`, `tx_px` 2, `tx_py` 2, `tx_qx`, `tx_qy`, `tx_rx`, `tx_ry`, `tx_errx`, `tx_erry`, `tx_oam_first`, `tx_oam_count`), the ring origin `rl_orig` 1 and the mirroring of the staged Camera `stream_mirror` 1, so 40 of the 43 are used or held (34 measured, 6 for the Room state) and 3 are left for tasks 9.3 and 9.4; task 9.3 measured 21 more in the task 9 ROM: the Fade_Transition state 13 (`fd_phase`, `fd_t` 2, `fd_flags`, `fd_dest`, `fd_area`, `fd_ex` 2, `fd_ey` 2, `fd_fade`, `fd_intro` 2), the music requests 3 (`mu_req`, `mu_area`, `mu_seq`) and the active Respawn_Location 5 (`rs_room`, `rs_x` 2, `rs_y` 2), so the row is 61: the 3 spare bytes and 18 bytes from the Palette buffer row, which the fade no longer needs; 61 of 61 are used or held; task 9.4 measured 4 more in the task 9 ROM: the transition driver state 3 (`tf_mode`, `tf_flags`, `tf_speed`, rules.c) and `tr_from` 1 (world.s, the Player_State that a Doorway or Door hit left, for R14.23), taken from the Palette buffer row, so the row is 65 of 65) | 65 |
| RAM | Metatile lookup state: col_ylim 2, col_wlim 1, col_mode 1, col_rowlo 13, col_rowhi 13 (task 8.1, design 5.2, R9.12; 15 bytes from the Camera row and 15 from the miscellaneous row, so the total is unchanged) | 30 |
| RAM | Ability_Mask, Health, maximum Health, Temporary_Weapon (type and value), Item_Ammo for up to 6 Special_Items, equipped slot (no Saved_Flag_State copy, Requirement 6, criterion 35); 25 since task 8.5: the extra jump count of the Abilities (1) and their jump velocity (2) need 3 bytes where 2 were spare; 26 since task 10.1: the time limit of a Temporary_Weapon is a 2-byte counter (design 5.5); 27 since task 10.6: the index of the Grapple_Point of the pull, `ph_gp_index` (decision 3b of task 10.6, taken from the reserve with the user's approval; the pull velocity reuses `ph_vx` and `ph_vy`, and the steps to arrival reuse `ph_kb`); 18 since the removal of the player name (9 bytes) | 18 |
| RAM | Flag_Bitfield (32 + 4) | 36 |
| RAM | Enemy_Pool: 4 entries x 25 bytes (17 shared, including the Spawn_Grace counter, + 8 Archetype_State), the Reference_Game value of Max_Active_Enemies (5 and 120 bytes before task 10.8, decision 40 of docs/spec-proposals/combat-10-7.md; 96 before task 10.8a item 15, decision 46) | 100 |
| RAM | Combat state of combat.s (10, task 10.1: from the Palette buffer row) | 10 |
| RAM | Player projectiles 4 x 8 and Enemy projectiles 4 x 8; 108 since task 10.1: the owning Weapon of each Player projectile (4) and the heading of each homing projectile (8) (design 5.5); 112 since the 10.1 homing change: the target each Player homing projectile keeps (4); 80 since task 10.8: the Enemy projectile cap of 4 (decision 37 of docs/spec-proposals/combat-10-7.md) removes 4 slots of the 8 slot arrays; 68 since the removal of homing weapons (the 8-byte heading array and the 4-byte target array) | 68 |
| RAM | Boss_Slot: 24 shared + 32 Boss_State + 8 Enemy building-block state | 64 |
| RAM | Boss bar and card bit 2 (`boss_bar`, `boss_seen`), audio hook bytes 4, per-Boss card seen bits 4 (one per Defeated_Flag, a cap of 32 Bosses; `boss_seen` is the card-active byte only) (task 11.1, taken from the reserve with the user's approval) | 10 |
| RAM | Boss scratch Enemy entry (task 11.2): 17 shared plus 8 Archetype_State bytes in the `enemy.c` arrays; BOSS builds only | 25 |
| RAM | Spawn_Queue (8), the scan window `sp_lo`, `sp_hi` (2, task 10.4, taken from the reserve with the user's approval) and per-Enemy_Placement spawn-state flags (sized from the largest Room, Requirement 6, criterion 36: 4 bytes for 32 placements, 32 bytes for the 255-placement maximum of task 10.4) | 14 |
| RAM | Room override list (4 regions x 7 bytes; Requirement 6, criterion 33; task 11.4 built it as `ov_list` in `collide.s` under `-D GATES`, entries of 7 bytes: x, y, w, h in Metatiles, replacement index, Ability id, drawn state) | 28 |
| RAM | Drops and Items (108 since task 11.3, taken from the reserve with the user's approval; 44 before): pool 61 (6 entries x 10 arrays plus `item_seq`), pending Protected_Item records 28 (4 x 7), 7 bytes (`item_retry`, `item_room`, `item_defroom`, `item_defx` 2, `item_defy` 2), `item_a.s` scratch 10, `player_health_max` and `lives` 2 (the HUD ROM also has `ph_max_health`; task 12.4 merges them); the module's 4 zero-page bytes are in the Engine hot variables row | 108 |
| RAM | PPU update buffer (Streaming plus HUD updates) | 128 |
| RAM | Palette buffer (background 16 + sprite 16; 14 since task 9.3: the fade builds its palettes straight in the PPU buffer entry, DR6 option B, so no buffer is needed; 18 bytes went to the Camera, Room and Transition row and 14 were unused; task 9.4 took 4 of them for the Camera, Room and Transition row, so 10 are unused, which the user may release to the reserve) ; 0 since task 10.1: its 10 unused bytes hold the combat state of combat.s (`cb_view` and the Swing and hit state, design 5.5) | 0 |
| RAM | HUD shadow state | 24 |
| RAM | FamiStudio Sound_Engine state and sound-effect state (task 3.1: 174 with the spike configuration, 22 more for the optional music features; 191 since task 9.1: the largest measured real song, Mercury, is 191, see below; 5 bytes went to the Camera row) | 191 |
| RAM | Second sound stream of the game ROM (`--game`, `-D SOUND_JINGLES`, `engine/src/sound.inc`; task 15 part B5): stream 1 request and priorities 3, the jingle request 1 and count 2, the Area song 1, the low-health loop 2 and its Health cache 2, the idle flag `snd_any` 1, the multiply 5 (`audio.o` BSS 180 to 197; Limit_Report row `Second sound stream (sound.inc)`, the --game report only). The `--sound` and `--boss-sprites` test ROMs have their own 20 bytes and no row | 17 |
| RAM | Enemy_Random state (2) and miscellaneous Engine variables (7 since task 8.5: 2 went to the Player physics and Player state rows; 9 since task 8.1: 15 went to the Metatile lookup state; measured 0 in RAM) | 7 |
| RAM | Game_Hook scratch bytes (11 since task 9.1: 21 bytes went to the Camera row; measured in task 13.6: the Engine itself needs 0 RAM bytes for hooks, the registered-event mask is 2 ROM bytes (`hook_mask`); the hook demo (`--hooks`) uses 50 bytes of TESTBSS for its log, test only (`hook_n`, `hook_frames`, `hook_log[48]`), so the 11 are still free) | 11 |
| RAM | Streaming entry buffer (DR7, sized for a row: 2 address, 64 Tiles, 8 attribute bytes) | 74 |
| RAM | cc65 library data (`condes`, the `initlib` code in `DATA`): 37 before the `initlib` call is removed (DR6), 0 after | 0 |

General RAM ($0300-$07FF) estimate: 1170 of 1280 bytes allocated, leaving 110 bytes (task 11.3 raised the Drops and Items row from 44 to 108 bytes, 64 more, taken from the reserve with the user's approval, and the Items module adds 4 zero-page bytes to the Engine hot variables row; task 11.2 added 25 general RAM bytes, the scratch Enemy entry of the Boss building blocks, in BOSS builds only; the Boss_Slot reserve use is 17 of 51 bytes; task 11.1 added 8 general RAM bytes: the Boss bar and card bit, the audio hook bytes and the per-Boss card bits; the removal of game saves, the player name and homing weapons took out the 16-byte Save work area row, 9 name bytes and 12 homing bytes, so every reserve figure below that predates it is 37 bytes larger: the plan reserve is 241 against the 205 target; the Minimap was dropped, which removed the 32-byte explored-Room bitmask row, so every reserve figure below is 32 bytes larger; task 10.8a item 15 added 4 to the Enemy_Pool row, the Spawn_Grace counter byte of each of 4 entries, so every reserve figure below is 4 bytes smaller: the plan reserve is 256 against the 205 target; task 10.8 removed 32 from the projectile row, the Enemy projectile cap of 4, and 24 from the Enemy_Pool row, the default Max_Active_Enemies of 4, so every reserve figure below that predates it is 56 bytes larger: the plan reserve is 260 against the 205 target; 1194 and 86 before; task 10.6 added 1 to the Player state row, `ph_gp_index`, so the plan reserve is 204 against the 205 target and prints the R9.26 warning; task 10.4 added 2 to the Spawn_Queue row; task 10.1 added 17: 1 to the Player row and 16 to the projectile row, and moved the Palette buffer row's 10 unused bytes to the combat state; task 5 raised the Sound_Engine row by 36, added the 74-byte Streaming entry buffer and the cc65 library data row at 0 after the `initlib` call is removed; 1064 and 216 before). Zero page keeps 114 bytes free. The reserve that Requirement 9, criterion 26 requires is 205 bytes (10 percent of 2048), counted over zero page and general RAM and excluding the unused part of the stack page. The estimate gives 106 + 118 = 224 bytes of reserve (336 before task 5), before the fade palette change of DR6 (up to 32 more) and before the zero-page uncertainty of up to 20 bytes. Against the 205-byte target the margin is 19 bytes. A Room with 256 Enemy_Placements adds 28 bytes of flags (196 bytes) and a Game_Project that raises Max_Active_Enemies to 8 adds 72 bytes (152 bytes), so the target holds only for the Reference_Game build that R9.26 tests; the fade palette change and then a 96-byte software stack are the fallbacks (DR6). Milestone 2 re-measures it (R50.5).

Measured with real songs (task 5, derived copies of two CC0 songs, 2A03 channels only; the plan row above was 196 and is 191 since task 9.1). The projection is the 224 to 278 of DR6 plus the difference to the 196 of the plan row:

| Sound_Engine configuration | RAM | Zero page | ROM | Reserve projection |
|---|---|---|---|---|
| Plan row (spike configuration plus optional music features) | 191 (196 before task 9.1) | 8 | about 2,680 | 224 to 278 |
| Mars (FamiTracker tempo, volume track) | 177 | 8 | 2,200 | 243 to 297 |
| Mercury (also slide notes, vibrato) | 191 | 8 | 2,436 | 229 to 283 |

DPCM support adds 105 bytes of ROM (2,305 and 2,541 with these songs) and no RAM, but DPCM is not supported (design.md section 11 item 15). The figures are in `docs/maintainer-notes/task-05/notes-real-song.md`.

## Link-map limits

Task 2.2 turned the estimate into limits that the build checks. `build_tool/tests/test_memory_layout.py` reads this table and fails if the ld65 map of the spike ROM exceeds a limit. The table rows must keep the form `| key | number |`.

| Limit | Bytes | Derived from |
|---|---|---|
| zeropage_max | 140 | Zero page rows above: cc65 runtime 26 + Engine hot variables 114. The ZEROPAGE and TESTZP segments of the map together must not exceed it. |
| ram_max | 1046 | General RAM rows above: 1174 bytes allocated, minus the 128-byte software stack, which the linker config places above the RAM region. The DATA, BSS and TESTBSS segments of the map together must not exceed it. |
| oam_size | 256 | OAM_Shadow_Buffer at $0200. The OAM segment must be exactly this size. |
| reserve_min | 205 | R9.26: 10 percent of 2048. Computed as (254 - zero page used) + (1152 - RAM used), where 254 and 1152 are the sizes of the ZP and RAM regions in `engine/cfg/mmc3_spike.cfg`. |

Since task 5 the harness test variables, the demo variables and a few test-only counters are in their own segments (TESTZP and TESTBSS for data, TESTCODE and TESTRODATA for code, all defined in `engine/cfg/mmc3_spike.cfg`). The four limits above keep applying to the **total** of the Engine and test segments, because the test ROM must also fit the hardware. The plan table, the budget and the DR6 reserve estimate use the **Engine** figures (the Engine segments only). `build_tool/tests/test_test_segments.py` fails if a `t_` or `demo_` symbol is in an Engine segment or a test segment holds anything that is not a test item.

## Measured (spike ROM, task 3.1)

These are the figures from the link map of the spike ROM. The same test fails when they differ from the build, so any change to the Engine RAM updates this table in the same commit. The spike has little of the final Engine in it, so these figures are small; the allocation table above is the plan they must stay under.

Since task 5 each figure is given for the Engine (the Engine segments), for the test part (TESTZP and TESTBSS) and for the total of both. The limits above apply to the total, the budget and the DR6 estimate to the Engine figures. The reserve is (254 - zero page) + (1152 - RAM).

| Item | Bytes |
|---|---|
| engine_zeropage_used | 101 |
| engine_ram_used | 389 |
| engine_reserve | 916 |
| test_zeropage_used | 6 |
| test_ram_used | 47 |
| zeropage_used | 107 |
| ram_used | 436 |
| oam_size | 256 |
| reserve | 863 |

`zeropage_used`, `ram_used` and `reserve` are the totals. Task 5 only split them (107, 472, 827); task 8.1 removed the `initlib` call from `crt0.s` (DR6), which took 37 bytes of RAM out of the Engine: 435 and 864 then; task 30 (the 48-pixel HUD_Band) added one byte of Engine RAM: 436 and 863 now (2026-12). `engine_reserve` is 917 (101 zero-page bytes and 388 RAM bytes used; 880 and 425 before task 8.1).

Task 4.1 added the controller read (`pad_read` in `frame.s`, `t_pad_mode`, `t_pad`, `t_pad_reads` in `main.c`): 1 zero-page byte, 3 bytes of RAM, 28 bytes of fixed-bank code in `LOWCODE` and 14 bytes of `CODE`.

Breakdown of the Engine RAM, `engine_ram_used` (DATA 0, BSS 389 since task 30, 388 before; DATA was 37 bytes of cc65 library data until task 8.1 removed the `initlib` call): Sound_Engine 174 (task 3.1, see the next section), PPU update buffer 128, Streaming entry buffer 74, Player and Camera position 4 (horizontal Room), Vertical_Scrolling Room state 7 (Player row, Camera row, ring position, ring origin), Room-ready flag 1 and the HUD scroll byte 1 (`hud_y` of split.s, task 30: the band is hidden by scrolling it). Breakdown of the test RAM, `test_ram_used` (TESTBSS 47): the harness variables `t_...` of `main.c` 33, the probe pool of `ram.c` 12, and the two bank fixture bytes `bank0_which_r6` and `bank2_which_r6`. The test zero page (TESTZP 6) holds `nmi_flag`, `irq_count`, `irq2_count`, `spl_d`, `stream_queued` and `stream_flushed`, which only the tests read. Kept in the Engine although only the harness uses them (the plan names them or they are diagnostics): `nmi_frames`, `nmi_errors`, `lag_count`, `ppu_last_bytes`, `ppu_deferred`, `audio_ticks`, and `zp_tmp` (4 bytes, the loop temporaries of design 3.2). Task 2.3 added 13 zero-page bytes for the Scroll_Split (Camera x, y and nametable, enable, latch, wait count, Area banks R0 and R1, four values latched for the IRQ, IRQ counter) and 1 byte of test control. Task 2.4 added 17 zero-page bytes for Streaming (six state and Camera staging bytes, map pointer, Room width, six builder temporaries, one writer temporary) and 70 bytes of RAM. Task 2.5 added 17 zero-page bytes: 9 for the second split (vertical-Room flag, latch for the second IRQ, enable, distance-1 flag, distance, IRQ phase, second-split counter, two wait counts) and 8 for row Streaming (staged Camera Y, entry kind, two row pointers, two flags; the row builder borrows three temporaries of the column builder). Task 3.1 added the Sound_Engine: 8 zero-page bytes (the engine's four temporaries and two pointers) and 174 bytes of RAM. It added 21 bytes of RAM in task 2.5: 13 more for the Streaming entry buffer, which DR7 sizes to the larger of a column (61 bytes) and a row (74 bytes: 2 address, 64 Tiles, 8 attribute bytes, because a Vertical_Scrolling Room is 16 Metatiles wide, R10.11), 7 for the vertical Room state and 1 test control. The vertical Room has no copy of the nametable and no per-row RAM table: the partner-slot table (28 bytes) and the map are in ROM.

### Measured in the task 9 ROMs (link maps of 2026-12-06)

Figures from `build/tour-tour/tour-tour.map` (tour ROM) and `build/template-world/template-world.map` (world-probe ROM), in bytes. The tour and probe variables are TESTBSS (test-only RAM, not counted against the shipping Engine, as for the 8.7 PLAYTEST ROM), so no plan row is added. The Palette buffer row keeps its 10 unused bytes as spare. No plan number changed and every figure fits its plan row and the limits above.

| ROM | Zero page (ZEROPAGE) | TESTZP | Engine DATA | Engine BSS | TESTBSS | Total RAM |
|---|---|---|---|---|---|---|
| Tour | 97 | 6 | 4 | 505 | 394 | 903 |
| World-probe | 97 | 6 | 4 | 502 | 599 | 1105 (see note) |

Note: the world-probe total (1,105) is above `ram_max` (1,046) because its TESTBSS is large. The limit test reads the spike ROM only. Decided 2026-12-07, approved by the user: test ROMs (the world-probe, tour, random tour and PLAYTEST ROMs) are not held to `ram_max` (1,046 bytes), because their extra RAM is TESTBSS and TESTZP, test-only RAM that never ships; the limit applies to the shipping Engine and game RAM, which the limit test checks on the spike ROM. The tour TESTBSS in `9.6-tour.md` (386) came from an earlier build; the map says 394.

### Message_Popup RAM in the game ROM (task 15A.2 part 2a-fix)

Task 15A.2 part 2a linked the Message_Popup into every game ROM whose content has a message (`build.py popup_in_use`): 65 more bytes of RAM, 51 of `popup.c` and 14 of the IRQ chain tables in `split.s` (`pop_on`, `pop_run`, `pop_lat[4]`, `pop_kind[4]`, `pop_val[4]`). The RAM region then overflowed: dust_and_iron by 48 bytes, gate_vworld by 36 and game_hooks by 21.

Option A, a smaller cc65 software stack in the game ROM, was measured first and not taken. The harness requires at least 17 bytes of margin (R49.9, `test_harness/harness/limits.py`), and the peak software stack use measured in the affected tests (test_game_ability, test_game_jingles, test_gate_vworld, test_message_popup, test_popup_probe, test_dust_items_game, test_game_rom) was:

| ROM | Peak software stack (bytes of 128) | Where |
|---|---|---|
| dust_and_iron (`--game`) | 75 | the armor-piercing ammo fights of test_dust_items_game.py (frame 359); the same 75 with the popup left out |
| template (`--game`) | 59 | the 600-frame walk of test_game_rom.py; the Ability popup itself 38 |
| game_hooks (`--game`) | 59 | test_game_rom.py hooks route |
| game_env (`--game`) | 59 | test_game_rom.py Environment route |
| popup_world (`--popup`) | 42 | test_popup_probe.py |
| game_areas (`--game`) | 32 | test_game_rom.py |
| gate_vworld (`--game`) | 23 | test_gate_vworld.py |

75 + 17 = 92 bytes is the smallest stack that keeps the check passing, which frees 36 bytes, fewer than the 48 that dust_and_iron needs. The stack stays at 128 bytes in every ROM.

Option B is in place: the popup's variables are overlays, defined as symbols in `engine/src/popup_a.s`, and take no RAM of their own except `popup_busy` and `pp_state` (2 bytes), which game.c and the next popup read between popups.

| Popup variables | Bytes | Lie on | Why that RAM is idle |
|---|---|---|---|
| The draw and hold variables: `pp_h`, `pp_top`, `pp_off`, `pp_ncells`, `pp_ntbit`, `pp_lines`, `pp_text`, `pp_ev_top`, `pp_ev_bot`, `p_off`, `p_u`, `place_*`, `pps_*`, `pr_*`, `pp_r`, `pp_new`, `pp_a`, `line_text`, `pp_abase`, `pp_g0`, `pp_groups1`, `pp_groups2` | 44 | `stream_buf` bytes 0 to 43 (Streaming entry buffer, 74 bytes, `stream.s`) | While a popup is open the main loop waits in `popup_ability` (the probe: `game_play` returns before `camera_update`), so nothing builds a Streaming entry; the NMI reads `stream_buf` only while `stream_pending` is set, and the popup opens only when no entry is pending (`popup_ability` waits for the NMI, the probe ignores the press). The last reads (`restore_plan`, `shown(0)`) come before the first `queue_column` or `queue_row` of the restore, which rebuild `stream_buf`. |
| The close variables: `pp_t`, `pp_vert`, `pp_first`, `pp_count` | 5 | `message.c` draw variables `s_c0`, `s_vfirst`, `s_txt`, `s_len` (not static under `-D POPUP`) | They are working variables of `message.c show()` (the Message_Screen of the Boss title card), set before each use there; `show()` and the popup never run at the same time. |
| The IRQ chain tables of `split.s` | 14 | their own RAM | The NMI and the IRQ handlers read them during the close, while `stream_buf` is rebuilt. |

The Transition (`tx_*`, 16 bytes) and Fade (`fd_*`, 13 bytes) state was audited as the alternative and not used: together they are fewer than the 49 bytes, `tx_flags` keeps the reason of a refused Transition after the call, and `fade.o` also holds the respawn, music and save request bytes (`rs_*`, `mu_*`, `sv_req`), which live across Rooms.

RAM region ($0300-$077F, 1,152 bytes) of the game ROMs after the change (DATA + BSS + TESTBSS from the link maps; zero page 246 of 254 in each):

| ROM | RAM used | RAM free |
|---|---|---|
| dust_and_iron | 1,151 | 1 |
| gate_vworld | 1,139 | 13 |
| game_hooks | 1,124 | 28 |
| game_env | 1,097 | 55 |
| popup_world (`--popup`) | 1,084 | 68 |
| template | 1,083 | 69 |
| game_areas | 1,067 | 85 |

The popup now costs 16 bytes of RAM in a game ROM (17 in the probe, with `pp_cycle`) instead of 65. dust_and_iron has 1 byte of the RAM region left: the next RAM the Reference_Game needs has to come from elsewhere.

Task 15A.3 note: `popup.c` also shows the Boss title card (`popup_card`, sharing `popup_run` with `popup_ability`), and `message.c` leaves out `show()` and `message_card` in a ROM that links the popup. That frees 5 RAM bytes of `message.c` and `popup.c` adds 2 (`pp_card`), so every game ROM that links the popup has 3 bytes more free. The close variables still lie on `s_txt`, `s_c0`, `s_len` and `s_vfirst`, which stay defined in `message.c` under `POPUP`. The `oam_build()` call that `game.c` makes before the card added no RAM. Figures before that call (link maps, task 15A.3):

| ROM | RAM used | RAM free |
|---|---|---|
| dust_and_iron | 1,148 | 4 |
| gate_vworld | 1,136 | 16 |
| game_hooks | 1,121 | 31 |
| game_env | 1,094 | 58 |
| popup_world (`--popup`) | 1,081 | 71 |
| template | 1,080 | 72 |
| game_areas (no popup) | 1,067 | 85 |

dust_and_iron has 4 bytes of the RAM region left. In the `popup_world` probe ROM bank 7 is 6,492 bytes, exactly at the test ceiling (`0x2000 - 1700`); `dust_and_iron` bank 7 uses 8,014 bytes, 178 free.

## Sound_Engine (spike ROM, task 3.1)
The FamiStudio 4.5.4 sound engine and its glue (`engine/src/audio.s`), in the configuration of `audio.s`: NTSC only, no expansion audio, no DPCM, sound effects on with 2 effect streams, no optional track features. `build_tool/tests/test_memory_layout.py` compares these rows with the link map, so a change of the configuration updates this table in the same change. R46.11.
| Item | Bytes |
|---|---|
| sound_engine_zeropage | 8 |
| sound_engine_ram | 174 |
| sound_engine_rom | 1978 |
| sound_engine_glue_rom | 127 |
| music_bank_used | 225 |
| fixed_bank_e_used | 6937 |
| fixed_bank_c_used | 4293 |
| fixed_bank_c_engine_used | 3597 |
| fixed_bank_c_test_used | 696 |
`sound_engine_ram` is 168 bytes of engine state plus 6 bytes of glue (the request mailbox, the enable flag and the tick counter). The plan above reserved 160 for the engine, so the measured figure is 14 bytes higher; the second effect stream costs 15 of them (one stream: 159 bytes). `sound_engine_rom` is the engine and the glue (1851 + 127 bytes) in the fixed bank at `$E000`; it includes the 194 bytes of NTSC note tables. `music_bank_used` is the signature byte, the test track and the test effect in bank 5. Task 9.1 added 6 bytes to the glue (and so to `sound_engine_rom`, `sound_engine_glue_rom` and `fixed_bank_e_used`): with the Sound_Engine off the NMI now restores the `$8000` select register from `mmc3_select` (7 cycles per NMI), so an NMI inside a bank switch cannot send the bank number to CHR R1. `fixed_bank_e_used` is the startup code, the low code (NMI, IRQ, bank switching, Streaming, Scroll_Split) and the Sound_Engine: 6978 of 8186 bytes (1208 free; the `cli` of DR9, task 3.2, added 1 byte and the controller read of task 4.1 added 28). `fixed_bank_c_used` is `ONCE`, `CODE`, `RODATA`, `TESTCODE`, `TESTRODATA` and the load image of `DATA`: 4280 of 8192 bytes (the controller mapping of the spike, task 4.3, added 148 bytes). Since task 5 it is split: `fixed_bank_c_engine_used` (`ONCE`, `CODE`, `RODATA`, `DATA`) is 3584 and `fixed_bank_c_test_used` (`TESTCODE` and `TESTRODATA`: the harness `main.c`, 696 bytes, which includes `pad_step`) is 696. The Engine part still holds the spike Room code and data (`room.o`, `vroom.o`, `room_spike.o`, `room_vspike.o`: 2,564 bytes), which the Build_Tool output replaces, and the cc65 library routines that the test code pulls in. The `$E000` bank has no test segment: its 6978 bytes include about 131 bytes of spike set-up (`split_setup`, `fill_nametable` and the test palette in `split.s`). Zero page is 107 of the 136 bytes in `zeropage_max` (101 Engine, 6 test): 29 bytes remain for everything that is still to be written, 35 counting only the Engine, and the engine took 8 of the 38 that were free before task 3.1.

Configuration options (task 3.1 measured each one on its own, relative to the chosen configuration of 1972 bytes of ROM, 174 of RAM and 8 of zero page):
| Option | ROM | RAM | Zero page | Chosen |
|---|---|---|---|---|
| Sound effects off (the glue removed too) | -382 | -43 | 0 | no: the Engine plays effects (R46.4) |
| 1 effect stream instead of 2 | -5 | -15 | 0 | no: the low-health loop and an event effect need two (R46.6, R46.9) |
| 3 effect streams | +5 | +15 | 0 | no |
| DPCM support | +105 | 0 | 0 | no: the spike music has no DPCM channel (R46.12 reports a DPCM export as an error) |
| NTSC and PAL | not built | | | no: only the NTSC note tables are vendored |
| Volume track | +307 | +5 | 0 | off until a track uses it |
| Pitch track | +31 | +3 | 0 | off until a track uses it |
| Slide notes | +172 | +9 | 0 | off until a track uses it |
| Vibrato | +64 | +5 | 0 | off until a track uses it |
| Arpeggio | +95 | +5 | 0 | off until a track uses it |
| Release notes | +42 | 0 | 0 | off until a track uses it |
| Smooth vibrato | +98 | 0 | 0 | off |
| Equalizer | +23 | +5 | 0 | off |
| Duty cycle effect | +61 | +3 | 0 | off |
| FamiTracker tempo instead of FamiStudio tempo | -79 | -2 | 0 | no: FamiStudio tempo is the default of the FamiStudio export |
| Extended instrument range | +16 | 0 | 0 | off |
| Release, volume track, slides, vibrato, arpeggio and pitch track together | +708 | +22 | 0 | the likely upper end for ordinary music: 2680 bytes of ROM, 196 of RAM |
Task 3.2: the table above is for the default spike build, which still links the hand-written data. A spike build from the converted sample export (`build_spike(..., audio_export=...)`, see the 3.2 guide) has the same engine, RAM and zero page; its music data is 186 bytes and its effect 19 bytes (FamiStudio's own size report), and the ROM is the same 73,744 bytes with a different hash. Expansion audio chips (VRC6, VRC7, FDS, MMC5, N163, S5B) need hardware that an MMC3 cartridge does not have, so none is enabled. The engine with every optional feature except the delta counter (no expansion, no PAL) does not fit the space left in the `$E000` bank by 67 bytes (39 before the controller read of task 4.1); the code would then move to the `$C000` bank, which has 4060 bytes free.
## Demo build (task 4.5)
The demo ROM (`build_spike(out, demo=True)`, `nesbuild build-demo`) is built from the same sources with `-D DEMO`: the harness controls and the bank stress loop of `main.c` are left out and `demo.c`, the HUD font and the demo's start-up code are in. It is the file that goes to the flash cartridge, not a second Engine, so these figures are recorded apart from the spike figures above and do not change them (the harness build was byte-identical to the build before task 4.5, SHA-256 `4ac91776...`, 73,744 bytes; task 5 moved the test variables into test segments, which changed the addresses in both ROMs once: the harness ROM is now `9bc2a1a7...` and the demo ROM `cfdda2f5...`, both still 73,744 bytes). `build_tool/tests` (`test_demo.py::test_demo_figures_in_the_budget_file_match_the_demo_build`) compares this table with the demo link map.
| Item | Bytes |
|---|---|
| demo_engine_zeropage_used | 101 |
| demo_engine_ram_used | 389 |
| demo_engine_reserve | 916 |
| demo_test_zeropage_used | 6 |
| demo_test_ram_used | 67 |
| demo_zeropage_used | 107 |
| demo_ram_used | 456 |
| demo_reserve | 843 |
| demo_fixed_bank_e_used | 6911 |
| demo_fixed_bank_c_engine_used | 3470 |
| demo_fixed_bank_c_test_used | 2107 |
| demo_fixed_bank_c_used | 5577 |
| demo_music_bank_used | 225 |
The first block is the Engine and test split of the demo build (task 5): the Engine figures (101 zero-page bytes, 425 RAM bytes) are the same as the harness build's, and all of the difference between the two builds is in the test segments. `demo_test_ram_used` is 67: the demo variables `demo_...` (11 bytes) and the statics of `demo.c` (42: the 32-byte text row buffer, the 5 frame digits, the sweep phase, timer, dirty flags and the previous pad byte), the probe pool (12) and the two bank fixture bytes. `demo_fixed_bank_c_test_used` is 2107: `TESTCODE` 2041 and `TESTRODATA` 66 (`demo.c`, its text, the shared controller mapping and the player marker, and the 6-byte demo `main`).
Against the harness build: RAM is 20 bytes more (492 against 472: the demo's state variables, the 32-byte text row buffer and the 5 frame digits, less the harness test variables), zero page is the same (107 of 136), the fixed `$E000` bank is 26 bytes smaller (6952: the demo build leaves out the palette write of the split set-up in `split.s`, which `demo.c` has the NMI do in vblank) and the `$C000` bank is 1284 bytes larger (5564 of 8192: `demo.c`, its text, the shared controller mapping and the player marker, which is 228 bytes). The Engine part of the `$C000` bank is 127 bytes smaller in the demo (3457 against 3584): `room.c` and `vroom.c` are 40 bytes smaller each under `-D DEMO`, and the other 47 bytes are the cc65 library routines that each build pulls in. Every limit of the table `Link-map limits` holds for the demo build, applied to the total (zero page 107 of 136, RAM 492 of 1046, reserve 807 of 205 needed). The HUD font (42 Tiles, 672 bytes) and the marker Tile (16 bytes) are in the CHR bank, which is 8192 bytes in both builds. The marker uses Sprite 0 of the existing `oam_buf` and adds no RAM or zero page.
## Allocation policy

1. Put the most-used variables in zero page with `#pragma bss-name("ZEROPAGE")`. Access to zero page is faster and smaller in cc65 output.
2. Keep large tables (Enemy_Pool, projectile pools) in general RAM as arrays of bytes per field (structure of arrays). cc65 indexes these faster than arrays of structures.
3. Avoid local variables and function arguments in hot paths. cc65 puts them on the software stack, which costs cycles. Use `static` variables or zero-page globals there.
4. Keep the software stack at 128 bytes until the harness measures the peak depth (Requirement 49, criterion 9), then size it with at least 16 bytes of margin. Since task 4.2 every harness run measures the peak and fails at less than 17 bytes of margin. Measured in the spike: 20 bytes of 128 (Vertical_Scrolling Room run), so 108 bytes of margin.
5. Max_Active_Enemies has a default of 4 (Requirement 29, criterion 1) and the Reference_Game uses 4 (5 before task 10.8). Give Max_Active_Enemies a maximum of 8 and a maximum that the Limit_Report checks. Each additional Enemy costs the per-Enemy entry size, which depends on the largest Archetype_State in the Game_Project.
6. Treat the audio engine (196 bytes with the optional music features) and the PPU update buffer (128 bytes) as the two largest items that the Game_Project cannot shrink through configuration, and size them first in the spike.
7. Reserve at least 205 bytes, as above. Spend the reserve only after the Hardware_Test_Checklist passes for the vertical slice.

## Where the estimate is uncertain

1. The cc65 software stack depth depends on call depth in Game_Hook and Archetype code.
2. The FamiStudio engine size depends on the enabled features (sound-effect streams, volume tracks, DPCM). Task 3.1 measured it: 1972 bytes of ROM and 174 of RAM in the spike configuration, up to about 2700 and 196 with the features that ordinary music uses (see the Sound_Engine section).
3. The Boss_Slot grows to 32 bytes of Boss_State for a Custom_Boss_Archetype that uses the whole allowance. Segmented Bosses with many Boss_Parts may need all of it.

## The mage game budgets (task 28.10)
Measured on the `--game` ROM of `games/mage_budget` (all task-28 features in one ROM). These replace the starting values of D18 for the mage game (task 29.5). The slice (`dust_and_iron`) is not held to them: it has 4 bytes of RAM free and banks 2 and 15 at 99.2 percent, and it is not changed.
| Item | Limit | Measured | Test |
|---|---|---|---|
| Linker free RAM ($0300-$077F) | at least 16 bytes | 56 | `build_tool/tests/test_mage_budget_build.py::test_the_ram_leaves_16_bytes_and_zero_page_leaves_2` |
| Linker free zero page | at least 2 bytes | 2 | same |
| Every PRG bank | at most 98 percent full | fullest: bank 2 at 97.3 percent (222 free), bank 0 at 96.8 percent (265 free) | `test_no_prg_bank_is_more_than_98_percent_full` |
| Free bytes, banks 7 and 8 (the banks that grew in task 28) | no limit of their own | 837 and 1,541 | the bank report of the build |
Bank 2 does not grow with any task-28 feature (222 free in every task-28 ROM). The planning figure "Unallocated reserve" of the Limit_Report is 204 in this ROM (target 205); the linker figure above is the real free space.

The stack page (2026-12, task 30.7): `srow_edge` (4 bytes, stream.s, the outgoing edge row of a vertical Transition_Scroll) is at the bottom of the stack page, not in the RAM area: `$0100-$0103` in every ROM with the world code, `$0180-$0183` after the PPU ring in a game ROM (PAGE1 is `$0100-$0183`). The hardware stack keeps `$0104-$01FF` (`$0184-$01FF`, 124 bytes, in a game ROM) against its 64-byte reserve (design 3.2); the harness stack watcher starts above PAGE1. No ROM's RAM figure changes.
