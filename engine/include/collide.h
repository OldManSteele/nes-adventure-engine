#ifndef COLLIDE_H
#define COLLIDE_H
/* Metatile lookup of the Collision_System (task 8.1; R9.12, R9.14, R9.23; design 5.2). Code: engine/src/collide.s. Guide: engine/docs/asm-routines.md.
 *
 * The functions take pixel coordinates of the Room (x 0 to 4095, y 0 to 3839) and divide them by 16. A pixel outside the Room gives 0 from
 * both lookups, so callers clamp positions to the Room. Call col_set_room() once per Room, after the Room loader has set stream_map and
 * stream_w and mapped the Room's bank in the data window; the lookups then read the map through that window. */

/* Collision_Type of a Metatile: props & COL_TYPE_MASK (the props byte of the Metatile_Table, metatiles.py). */
#define COL_EMPTY     0
#define COL_SOLID     1
#define COL_PLATFORM  2
#define COL_HAZARD    3
#define COL_LADDER    4
#define COL_WATER     5
#define COL_TYPE_MASK 0x07
#define COL_PALETTE_SHIFT 3     /* props bits 3 and 4 */
#define COL_DYNAMIC   0x20      /* props bit 5: the Metatile lies in an override region (design 5.3) */

/* Prepare the lookup for the loaded Room. rows is the height in Metatiles (1 to 240; 13 in a Room that is not 16 wide). */
void __fastcall__ col_set_room(unsigned char rows);
/* The Metatile index at pixel (x, y), or 0 outside the Room. */
unsigned char __fastcall__ tile_at(unsigned int x, unsigned int y);
/* The props byte of the Metatile at pixel (x, y), or 0 outside the Room. */
unsigned char __fastcall__ props_at(unsigned int x, unsigned int y);
#endif
