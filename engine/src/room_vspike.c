/* The spike Vertical_Scrolling Room (task 2.5): one Room_Header, the Metatile_Map and the ring's partner table.
 *
 * Room_Header (R10.11): room_type 2 = Vertical_Scrolling, width 16 Metatiles (one screen), height 24 to 240 Metatiles.
 * The Metatile_Table is the one of the horizontal spike Room (room_spike.c): the two spike Rooms share it.
 * The map is row-major, 16 bytes a row, in bank 1 at $A000 (the data window, R10.20). It was made once with a seeded
 * random generator (seed 2025); a few cells are fixed so that every Metatile_Table entry occurs. The height of 45
 * rows is more than the 27 slots of the ring plus the 12 rows of the window, so the Camera can reach every
 * ring position (and so every distance to the wrap point, 1 to 191 scanlines) and the ring wraps.
 * The tests read this file, not the ROM, to get the expected picture (test_harness/harness/roomdata.py). */
#include "room.h"
#include "pool.h"

#define VROOM_TYPE_VERTICAL 2
#define VROOM_WIDTH  16
#define VROOM_HEIGHT 45
const unsigned char vroom_type = VROOM_TYPE_VERTICAL;
const unsigned char vroom_width = VROOM_WIDTH;
const unsigned char vroom_height = VROOM_HEIGHT;

/* Partner slot of every ring slot (design 4.3, R45.20): the other slot whose Tile rows share an Attribute_Table byte
 * with this slot, or 255 if there is none. Task 30: slot 0 (Tile rows 6 and 7, the lower half of Attribute byte row 1) pairs with nothing; slots 1 to 10 pair as (1,2), (3,4) ...,
 * slot 11 (Tile rows 28 and 29 of the first page) pairs with nothing; slots 12 to 25 pair as (12,13), (14,15) ..., slot 26 pairs with nothing.
 * The tests generate this table from the physical layout (harness/ring.py) and compare. */
const unsigned char ring_partner[RING_SLOTS] = {
    255, 2, 1, 4, 3, 6, 5, 8, 7, 10, 9, 255, 13, 12, 15, 14, 17, 16, 19, 18, 21, 20, 23, 22, 25, 24, 255
};

#pragma rodata-name(push, "BANK1")
const unsigned char vroom_map[720] = {
    /* row  0 */  0, 15,  5,  0, 11, 12,  7,  2, 12, 12,  3,  1,  3,  6, 12,  3,
    /* row  1 */ 13,  1,  0,  2,  6,  6,  0,  7, 12, 14, 11,  0,  3,  6,  6,  3,
    /* row  2 */  7,  1,  3,  4, 11,  1, 14,  8, 14,  5, 10, 14, 14, 12,  2, 13,
    /* row  3 */  0, 10,  7, 11,  7,  9,  5,  8, 10,  9, 11,  2,  4,  8,  8,  4,
    /* row  4 */  0, 11,  4, 12, 10,  7,  9,  0, 13,  1,  2,  6,  6,  6,  4, 14,
    /* row  5 */  4,  8,  0,  3, 13,  6,  4,  5,  7, 10,  8,  4, 10, 11,  4, 12,
    /* row  6 */  7, 14,  5,  2,  4,  7, 13, 10,  7,  0, 11, 11, 11, 15, 10,  3,
    /* row  7 */  2,  4,  9, 14, 13, 13, 10, 10,  3,  7,  4,  8,  3, 10,  7,  4,
    /* row  8 */ 15,  5,  2,  3,  5,  8, 11,  1,  0,  3, 10,  9,  7,  8,  8,  6,
    /* row  9 */  1, 12, 13,  9,  4, 10,  6,  8, 14,  1, 11,  0, 14,  4,  3, 12,
    /* row 10 */ 12, 11, 13,  1,  2,  9,  2,  3, 13, 15, 11,  2,  8,  3, 10, 11,
    /* row 11 */  0,  4, 14,  9,  3, 11,  8,  8,  3,  5,  0, 10,  9,  8,  1,  0,
    /* row 12 */  0,  9,  9, 13,  1,  5, 11, 10, 11,  4,  4,  4,  7,  8,  0, 15,
    /* row 13 */ 15, 15,  5,  6,  7,  3, 13,  8,  4,  3,  8,  8,  7,  1,  6,  4,
    /* row 14 */ 12,  6,  6,  1,  3, 10, 15,  9, 12,  0,  1,  9,  4,  0,  6, 11,
    /* row 15 */  4,  8,  9,  0,  4,  2,  4,  0,  4,  6,  4, 15,  4,  3,  1,  6,
    /* row 16 */  4,  3,  2,  7,  6, 11,  4, 10, 13, 15,  7,  5, 10,  6,  7,  9,
    /* row 17 */  6,  9, 10,  5, 14, 11, 13,  1,  5,  4,  3,  6,  1, 10,  9,  4,
    /* row 18 */  6, 15, 13, 14,  3, 12, 10, 14,  8,  3, 11,  5,  3, 10,  3,  0,
    /* row 19 */  0,  8,  2,  9,  9, 10,  4,  0, 14,  2,  6,  1, 10,  4, 11, 10,
    /* row 20 */  8,  6,  3,  3, 14,  5,  1,  9,  3,  4,  6, 10,  5,  9,  5, 12,
    /* row 21 */ 15,  3,  9,  6,  5,  6,  1, 13,  1,  4,  9,  4,  3,  3, 13, 15,
    /* row 22 */ 13, 15,  4,  9,  9,  5, 11,  8,  1,  2, 11,  9,  7, 14, 14,  9,
    /* row 23 */  7,  5, 10,  7,  6,  5,  8,  1,  8,  8,  1,  6,  9, 13,  4,  1,
    /* row 24 */  9,  3,  8,  9, 10, 11, 14,  3, 15,  5, 15, 11, 13,  2,  4, 13,
    /* row 25 */ 10,  3,  9, 13, 11,  5, 11, 11,  7, 11,  0, 12,  3, 13,  4,  1,
    /* row 26 */ 12, 10, 12, 13, 14, 15,  6,  1,  8,  7,  0,  1, 14,  1,  3,  7,
    /* row 27 */  2,  8, 10, 15, 15,  1, 11, 14,  4, 12,  7,  4, 12,  8,  6, 13,
    /* row 28 */ 14,  2, 12,  6, 11, 15, 13,  8,  7,  7, 12,  8, 12,  6, 13, 15,
    /* row 29 */  1, 12,  5,  1, 14,  5, 12, 13,  0,  5,  1,  3,  1, 10, 10,  1,
    /* row 30 */  5, 13,  6,  9, 10, 15,  9,  8,  3,  9, 12, 10,  9,  4, 13,  5,
    /* row 31 */ 13,  9,  7, 15, 10, 14,  2, 11,  2, 15, 11,  5,  4, 11,  2,  7,
    /* row 32 */ 13,  6,  2,  4,  3,  1, 14, 10,  0,  3,  0,  5,  3,  6, 12, 14,
    /* row 33 */  5, 13,  6,  1, 15,  7, 15, 11, 10,  0,  6, 11, 11,  0,  6,  0,
    /* row 34 */ 13,  3, 10,  4, 10, 11, 14,  8, 11,  3,  8, 15, 12,  8, 13,  7,
    /* row 35 */  1,  3,  5, 14, 12, 10,  4, 13,  5, 12,  0, 15,  1, 15,  2,  4,
    /* row 36 */  3,  9,  5,  9,  8, 12,  9,  2,  4,  7,  4, 11, 15,  2, 15, 13,
    /* row 37 */ 15,  2,  0,  7,  2, 14,  3,  7,  1, 11, 13,  9,  0,  1, 15,  0,
    /* row 38 */ 15,  1, 14,  2,  4,  0,  6, 15, 12, 15,  4, 15,  3,  2,  7,  1,
    /* row 39 */  8,  6, 13,  5, 13,  0, 12,  2, 12,  1,  9,  5,  5,  2, 12,  3,
    /* row 40 */  8,  3,  6,  7, 13,  6, 12, 11,  5,  9,  9,  0,  1,  7,  8,  4,
    /* row 41 */  5, 15, 14, 14, 10,  4,  8,  5, 15,  9, 14,  3,  9,  2,  9,  3,
    /* row 42 */  5,  7,  2,  7, 10,  1,  5, 13, 12,  4, 15, 10,  4,  6, 15,  9,
    /* row 43 */  7,  2,  5,  0,  0,  6, 10,  5, 12,  5,  1,  0,  3, 14,  1,  7,
    /* row 44 */  8,  3,  6,  0,  6,  5, 14, 15,  4,  4,  6, 13,  5,  7, 15, 11,
};
#pragma rodata-name(pop)
STATIC_ASSERT_EQ(sizeof(vroom_map), VROOM_WIDTH * VROOM_HEIGHT, vroom_map_size_is_width_times_height);
STATIC_ASSERT_LE(24, VROOM_HEIGHT, vroom_height_at_least_24);
STATIC_ASSERT_LE(VROOM_HEIGHT, 240, vroom_height_at_most_240);
STATIC_ASSERT_EQ(VROOM_WIDTH, 16, vroom_width_is_16);
STATIC_ASSERT_EQ(sizeof(ring_partner), 27, ring_partner_has_27_entries);
