/* Pickups of the arena (task 10.7 part C, decision 1 of docs/spec-proposals/combat-10-7.md). Built only with -D ARENA, code in bank 6 next to tour.c.
 * Not the Placed_Item section of the Room blob (task 7.4): a small table keyed by Room, generated from the arena Game_Project's pickups.txt (build_tool/nesbuild/pickups.py, which also
 * describes the 8 byte record: room, x (16 bit), y (16 bit), kind, value, the letter Tile). Pickup box: 8 by 8 pixels, x and y its top left in Room pixels.
 *
 * pickup_frame() (assembler since part D3, pickup_a.s), once per gameplay frame after combat_frame: the live Player_Hitbox overlapping an uncollected pickup of the loaded Room collects it
 * (wpn_pickup_temp(type, amount) or wpn_pickup_special(row)), the pickup disappears. A Room load (rl_loads changes, also a Direct_Load of the same Room, or rl_index changes: a Transition_Scroll does not
 * count in rl_loads) clears the collected bits, as Enemies respawn. The stand-in draw is one solid tile Sprite (the tile of the Player's box) per pickup in OAM entries 40 to 47 (decision 9).
 * RAM: three bytes in test RAM (pk_mask, pk_loads, pk_room). A Room holds at most 8 pickups (checked by the Build_Tool). */
#ifdef ARENA
#pragma bss-name(push, "TESTBSS")
#pragma code-name(push, "BANK6")
#pragma rodata-name(push, "TESTRODATA")
#include "oam.h"
#include "physics.h"
#include "rload.h"
#include "weapon.h"
#include "pickup_table.h"       /* generated: PICKUP_COUNT and pickup_table[] */
#define PK_RECORD       8       /* engine fix list item 5: byte 7 is the letter Tile */
#define PK_END          0xFF
#define PK_SPECIAL      0x80
#define PK_SIZE         8       /* pixels */
#define PK_OAM_FIRST    40
#define PK_OAM_COUNT    8
#define PK_TILE         1       /* the solid sprite Tile of the Player's box (playtest.c BOX_TILE_BODY) */
#define PK_ATTR         2       /* sprite palette 2 */
#define PK_TOP          31      /* OAM Y of Room pixel row 0 (PLAYFIELD_TOP - 1 of playtest.c) */
unsigned char pk_mask;   /* bit n: the n-th pickup of the loaded Room is collected */
unsigned char pk_loads;  /* rl_loads when pk_mask was cleared */
unsigned char pk_room;   /* rl_index when pk_mask was cleared */
/* pickup_frame itself is assembler since task 10.7 part D3 (pickup_a.s: the scan, the overlap test, the pk_mask bookkeeping and the OAM entries 40 to 47); it calls this once, after the scan, for
 * the one pickup that the Player touched (record = its 8 byte pickup_table row). */
void __fastcall__ pickup_collect(const unsigned char *p)
{
    if (p[5] & PK_SPECIAL) {
        wpn_pickup_special(p[5] & (unsigned char)~PK_SPECIAL);
        ability_grant(p[6]);        /* arena only (decision 24): the Ability pickup proper is task 11.4; p[6] is the Ability id of the Special_Item */
    } else {
        wpn_pickup_temp(p[5], p[6]);
    }
}
#pragma rodata-name(pop)
#pragma code-name(pop)
#pragma bss-name(pop)
#endif /* ARENA */
