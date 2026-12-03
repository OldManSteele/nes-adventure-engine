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
| Zero page | Engine hot variables (input, frame counter, Player X/Y, state, scroll, loop temporaries) | 110 |
| Zero page | Unallocated, kept for assembly hot paths | 120 |
| Stack page | Hardware stack (call depth plus NMI and IRQ) | 64 |
| Stack page | Unused part of the stack page (not counted as reserve) | 192 |
| OAM page | OAM_Shadow_Buffer ($0200-$02FF) | 256 |
| RAM | cc65 software stack | 128 |
| RAM | Player physics, timers, Breath_Timer, Maximum_Breath (Requirement 6, criterion 28) | 32 |
| RAM | Camera, scroll, Room state, Doorway and Transition state | 32 |
| RAM | Ability_Mask, Health, Ammo, maximums, equipped weapon (no Saved_Flag_State copy: death re-reads SRAM, Requirement 6, criterion 35) | 24 |
| RAM | Flag_Bitfield (32 + 4) | 36 |
| RAM | Explored-Room bitmask (256 Rooms) | 32 |
| RAM | Enemy_Pool: 5 entries x 24 bytes (16 shared + 8 Archetype_State), the Reference_Game value of Max_Active_Enemies | 120 |
| RAM | Player projectiles 4 x 8 and Enemy projectiles 8 x 8 | 96 |
| RAM | Boss_Slot: 24 shared + 32 Boss_State + 8 Enemy building-block state | 64 |
| RAM | Spawn_Queue (8) and per-Enemy_Placement spawn-state flags (sized from the largest Room, Requirement 6, criterion 36: 4 bytes for 32 placements, 32 bytes for the 256-placement maximum) | 12 |
| RAM | Room override list (4 regions x 7 bytes; Requirement 6, criterion 33) | 28 |
| RAM | Drops and Items: 6 entries x 6 bytes, spawn order, lifetime timers | 44 |
| RAM | PPU update buffer (Streaming plus HUD updates) | 128 |
| RAM | Palette buffer (background 16 + sprite 16) | 32 |
| RAM | HUD and Minimap shadow state | 24 |
| RAM | FamiStudio Sound_Engine state and sound-effect state | 160 |
| RAM | Save work area (Save_Record staging, checksum, Sequence_Counter) | 16 |
| RAM | Enemy_Random state (2) and miscellaneous Engine variables | 24 |
| RAM | Game_Hook scratch bytes | 32 |

General RAM ($0300-$07FF) estimate: 1064 of 1280 bytes allocated, leaving 216 bytes (the earlier 1108 plus the 28-byte override list, minus 72 bytes for an Enemy_Pool of 5 entries instead of 8). Zero page keeps 120 bytes free. The reserve that Requirement 9, criterion 26 requires is 205 bytes (10 percent of 2048), counted over zero page and general RAM and excluding the unused part of the stack page. The estimate gives 216 + 120 = 336 bytes of reserve. A Room with 256 Enemy_Placements adds 28 bytes of flags (308 bytes). A Game_Project that raises Max_Active_Enemies to 8 adds 72 bytes (236 bytes at most). The target of 205 bytes holds in all three cases. The spike re-measures it.

## Link-map limits

Task 2.2 turned the estimate into limits that the build checks. `build_tool/tests/test_memory_layout.py` reads this table and fails if the ld65 map of the spike ROM exceeds a limit. The table rows must keep the form `| key | number |`.

| Limit | Bytes | Derived from |
|---|---|---|
| zeropage_max | 136 | Zero page rows above: cc65 runtime 26 + Engine hot variables 110. The ZEROPAGE segment of the map must not exceed it. |
| ram_max | 936 | General RAM rows above: 1064 bytes allocated, minus the 128-byte software stack, which the linker config places above the RAM region. The DATA plus BSS segments of the map must not exceed it. |
| oam_size | 256 | OAM_Shadow_Buffer at $0200. The OAM segment must be exactly this size. |
| reserve_min | 205 | R9.26: 10 percent of 2048. Computed as (254 - zero page used) + (1152 - RAM used), where 254 and 1152 are the sizes of the ZP and RAM regions in `engine/cfg/mmc3_spike.cfg`. |

## Measured (spike ROM, task 3.1)

These are the figures from the link map of the spike ROM. The same test fails when they differ from the build, so any change to the Engine RAM updates this table in the same commit. The spike has little of the final Engine in it, so these figures are small; the allocation table above is the plan they must stay under.

| Item | Bytes |
|---|---|
| zeropage_used | 107 |
| ram_used | 472 |
| oam_size | 256 |
| reserve | 827 |

Task 4.1 added the controller read (`pad_read` in `frame.s`, `t_pad_mode`, `t_pad`, `t_pad_reads` in `main.c`): 1 zero-page byte, 3 bytes of RAM, 28 bytes of fixed-bank code in `LOWCODE` and 14 bytes of `CODE`.

Breakdown of `ram_used` (DATA 37, BSS 432): Sound_Engine 174 (task 3.1, see the next section), PPU update buffer 128, Streaming entry buffer 74, cc65 library data 37, probe pool 12, Player and Camera position 4 (horizontal Room), Vertical_Scrolling Room state 7 (Player row, Camera row, ring position, ring origin), Room-ready flag 1, and the spike test variables (about 32). Task 2.3 added 13 zero-page bytes for the Scroll_Split (Camera x, y and nametable, enable, latch, wait count, Area banks R0 and R1, four values latched for the IRQ, IRQ counter) and 1 byte of test control. Task 2.4 added 17 zero-page bytes for Streaming (six state and Camera staging bytes, map pointer, Room width, six builder temporaries, one writer temporary) and 70 bytes of RAM. Task 2.5 added 17 zero-page bytes: 9 for the second split (vertical-Room flag, latch for the second IRQ, enable, distance-1 flag, distance, IRQ phase, second-split counter, two wait counts) and 8 for row Streaming (staged Camera Y, entry kind, two row pointers, two flags; the row builder borrows three temporaries of the column builder). Task 3.1 added the Sound_Engine: 8 zero-page bytes (the engine's four temporaries and two pointers) and 174 bytes of RAM. It added 21 bytes of RAM in task 2.5: 13 more for the Streaming entry buffer, which DR7 sizes to the larger of a column (61 bytes) and a row (74 bytes: 2 address, 64 Tiles, 8 attribute bytes, because a Vertical_Scrolling Room is 16 Metatiles wide, R10.11), 7 for the vertical Room state and 1 test control. The vertical Room has no copy of the nametable and no per-row RAM table: the partner-slot table (28 bytes) and the map are in ROM.

## Sound_Engine (spike ROM, task 3.1)
The FamiStudio 4.5.4 sound engine and its glue (`engine/src/audio.s`), in the configuration of `audio.s`: NTSC only, no expansion audio, no DPCM, sound effects on with 2 effect streams, no optional track features. `build_tool/tests/test_memory_layout.py` compares these rows with the link map, so a change of the configuration updates this table in the same change. R46.11.
| Item | Bytes |
|---|---|
| sound_engine_zeropage | 8 |
| sound_engine_ram | 174 |
| sound_engine_rom | 1972 |
| sound_engine_glue_rom | 121 |
| music_bank_used | 225 |
| fixed_bank_e_used | 6978 |
| fixed_bank_c_used | 4280 |
`sound_engine_ram` is 168 bytes of engine state plus 6 bytes of glue (the request mailbox, the enable flag and the tick counter). The plan above reserved 160 for the engine, so the measured figure is 14 bytes higher; the second effect stream costs 15 of them (one stream: 159 bytes). `sound_engine_rom` is the engine and the glue (1851 + 121 bytes) in the fixed bank at `$E000`; it includes the 194 bytes of NTSC note tables. `music_bank_used` is the signature byte, the test track and the test effect in bank 5. `fixed_bank_e_used` is the startup code, the low code (NMI, IRQ, bank switching, Streaming, Scroll_Split) and the Sound_Engine: 6978 of 8186 bytes (1208 free; the `cli` of DR9, task 3.2, added 1 byte and the controller read of task 4.1 added 28). `fixed_bank_c_used` is `ONCE`, `CODE`, `RODATA` and the load image of `DATA`: 4280 of 8192 bytes (the controller mapping of the spike, task 4.3, added 148 bytes). Zero page is 107 of the 136 bytes in `zeropage_max`: 29 bytes remain for everything that is still to be written, and the engine took 8 of the 38 that were free before task 3.1.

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
The demo ROM (`build_spike(out, demo=True)`, `nesbuild build-demo`) is built from the same sources with `-D DEMO`: the harness controls and the bank stress loop of `main.c` are left out and `demo.c`, the HUD font and the demo's start-up code are in. It is the file that goes to the flash cartridge, not a second Engine, so these figures are recorded apart from the spike figures above and do not change them (the harness build is byte-identical to the build before task 4.5, SHA-256 `4ac91776...`, 73,744 bytes). `build_tool/tests` (`test_demo.py::test_demo_figures_in_the_budget_file_match_the_demo_build`) compares this table with the demo link map.
| Item | Bytes |
|---|---|
| demo_zeropage_used | 107 |
| demo_ram_used | 492 |
| demo_reserve | 807 |
| demo_fixed_bank_e_used | 6952 |
| demo_fixed_bank_c_used | 5421 |
| demo_music_bank_used | 225 |
Against the harness build: RAM is 20 bytes more (492 against 472: the demo's state variables, the 32-byte text row buffer and the 5 frame digits, less the harness test variables), zero page is the same (107 of 136), the fixed `$E000` bank is 26 bytes smaller (6952: the demo build leaves out the palette write of the split set-up in `split.s`, which `demo.c` has the NMI do in vblank) and the `$C000` bank is 1,141 bytes larger (5421 of 8192: `demo.c`, its text, the shared controller mapping and the player marker, which is 228 bytes). Every limit of the table `Link-map limits` holds for the demo build (zero page 107 of 136, RAM 492 of 936, reserve 807 of 205 needed). The HUD font (42 Tiles, 672 bytes) and the marker Tile (16 bytes) are in the CHR bank, which is 8192 bytes in both builds. The marker uses Sprite 0 of the existing `oam_buf` and adds no RAM or zero page.
## Allocation policy

1. Put the most-used variables in zero page with `#pragma bss-name("ZEROPAGE")`. Access to zero page is faster and smaller in cc65 output.
2. Keep large tables (Enemy_Pool, projectile pools) in general RAM as arrays of bytes per field (structure of arrays). cc65 indexes these faster than arrays of structures.
3. Avoid local variables and function arguments in hot paths. cc65 puts them on the software stack, which costs cycles. Use `static` variables or zero-page globals there.
4. Keep the software stack at 128 bytes until the harness measures the peak depth (Requirement 49, criterion 9), then size it with at least 16 bytes of margin. Since task 4.2 every harness run measures the peak and fails at less than 17 bytes of margin. Measured in the spike: 20 bytes of 128 (Vertical_Scrolling Room run), so 108 bytes of margin.
5. Max_Active_Enemies has a default of 5 (Requirement 29, criterion 1) and the Reference_Game uses 5. Give Max_Active_Enemies a maximum of 8 and a maximum that the Limit_Report checks. Each additional Enemy costs the per-Enemy entry size, which depends on the largest Archetype_State in the Game_Project.
6. Treat the audio engine (160 bytes) and the PPU update buffer (128 bytes) as the two largest items that the Game_Project cannot shrink through configuration, and size them first in the spike.
7. Reserve at least 205 bytes, as above. Spend the reserve only after the Hardware_Test_Checklist passes for the vertical slice.

## Where the estimate is uncertain

1. The cc65 software stack depth depends on call depth in Game_Hook and Archetype code.
2. The FamiStudio engine size depends on the enabled features (sound-effect streams, volume tracks, DPCM). Task 3.1 measured it: 1972 bytes of ROM and 174 of RAM in the spike configuration, up to about 2700 and 196 with the features that ordinary music uses (see the Sound_Engine section).
3. The Boss_Slot grows to 32 bytes of Boss_State for a Custom_Boss_Archetype that uses the whole allowance. Segmented Bosses with many Boss_Parts may need all of it.
