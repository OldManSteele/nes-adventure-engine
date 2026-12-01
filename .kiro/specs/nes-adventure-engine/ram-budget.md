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

## Allocation policy

1. Put the most-used variables in zero page with `#pragma bss-name("ZEROPAGE")`. Access to zero page is faster and smaller in cc65 output.
2. Keep large tables (Enemy_Pool, projectile pools) in general RAM as arrays of bytes per field (structure of arrays). cc65 indexes these faster than arrays of structures.
3. Avoid local variables and function arguments in hot paths. cc65 puts them on the software stack, which costs cycles. Use `static` variables or zero-page globals there.
4. Keep the software stack at 128 bytes until the harness measures the peak depth (Requirement 49, criterion 9), then size it with at least 16 bytes of margin.
5. Max_Active_Enemies has a default of 5 (Requirement 29, criterion 1) and the Reference_Game uses 5. Give Max_Active_Enemies a maximum of 8 and a maximum that the Limit_Report checks. Each additional Enemy costs the per-Enemy entry size, which depends on the largest Archetype_State in the Game_Project.
6. Treat the audio engine (160 bytes) and the PPU update buffer (128 bytes) as the two largest items that the Game_Project cannot shrink through configuration, and size them first in the spike.
7. Reserve at least 205 bytes, as above. Spend the reserve only after the Hardware_Test_Checklist passes for the vertical slice.

## Where the estimate is uncertain

1. The cc65 software stack depth depends on call depth in Game_Hook and Archetype code.
2. The FamiStudio engine size depends on the enabled features (sound-effect streams, volume tracks, DPCM). Check its configuration in the spike.
3. The Boss_Slot grows to 32 bytes of Boss_State for a Custom_Boss_Archetype that uses the whole allowance. Segmented Bosses with many Boss_Parts may need all of it.
