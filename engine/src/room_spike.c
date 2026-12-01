/* The spike Horizontal_Scrolling Room (task 2.4): one Room_Header, the Metatile_Table and the Metatile_Map.
 *
 * Room_Header (R10.6): room_type 1 = Horizontal_Scrolling, room_width in Metatiles (32 to 256, R10.10), room_height 13.
 * The width is odd on purpose, so the last column has no partner column in its Attribute_Table byte.
 * Metatile_Table (R9.11): four Tile indices and a 2-bit palette per entry, stored as one array per field so that
 * the Streaming code indexes each with one instruction. The spike has 16 entries (the Engine allows 256, R9.13).
 * Every entry has a different look (Tiles and palette), so the nametable can be decoded back to the map (R9.18).
 * Palette 3 is not used: it belongs to the HUD (design 4.2).
 * The tests read this file, not the ROM, to get the expected picture (test_harness/harness/roomdata.py).
 *
 * The Metatile_Table stays in the fixed bank (design 3.1). The map is row-major, one byte per Metatile (R9.10), and
 * lives in bank 1 at $A000, the data window, which holds the current Room's bank during gameplay (R10.20).
 * The map was made once with a seeded random generator (seed 2024); a few cells are fixed so every entry occurs. */
#include "room.h"
#include "pool.h"

#define ROOM_TYPE_HORIZONTAL 1
#define ROOM_WIDTH  81
#define ROOM_HEIGHT 13
const unsigned char room_type = ROOM_TYPE_HORIZONTAL;
const unsigned int  room_width = ROOM_WIDTH;
const unsigned char room_height = ROOM_HEIGHT;

const unsigned char mt_tl[16] = {
    0x01, 0x02, 0x03, 0x81, 0x01, 0x02, 0x03, 0x81, 0x01, 0x02, 0x03, 0x81, 0x01, 0x02, 0x03, 0x81,
};
const unsigned char mt_tr[16] = {
    0x01, 0x01, 0x01, 0x01, 0x02, 0x02, 0x02, 0x02, 0x03, 0x03, 0x03, 0x03, 0x81, 0x81, 0x81, 0x81,
};
const unsigned char mt_bl[16] = {
    0x02, 0x03, 0x81, 0x82, 0x01, 0x02, 0x03, 0x81, 0x82, 0x01, 0x02, 0x03, 0x81, 0x82, 0x01, 0x02,
};
const unsigned char mt_br[16] = {
    0x03, 0x81, 0x82, 0x01, 0x02, 0x03, 0x81, 0x82, 0x01, 0x02, 0x03, 0x81, 0x82, 0x01, 0x02, 0x03,
};
const unsigned char mt_pal[16] = {
    0x00, 0x01, 0x02, 0x00, 0x01, 0x02, 0x00, 0x01, 0x02, 0x00, 0x01, 0x02, 0x00, 0x01, 0x02, 0x00,
};

#pragma rodata-name(push, "BANK1")
const unsigned char room_map[1053] = {
    /* row  0 */ 15,  5,  9,  6, 13,  0,  7, 15, 11, 13,  6,  9, 10,  2,  6, 14,  4,  6, 13,  1, 11, 13, 14,  3,  4, 10, 12, 10, 11,  6, 10, 13, 13, 10,  6, 13,  7,  6,  1,  7,  0,  8, 10, 13,  3, 10,  7,  7, 14, 11,  4,  6, 11, 15,  4,  8, 12, 10, 10, 14,  5,  4, 10,  6,  2,  3,  5,  0,  4, 14, 13, 11,  7,  2,  6,  9,  7, 14,  8, 15, 13,
    /* row  1 */ 13,  6,  2,  9,  9,  8,  4,  8,  3, 15,  1,  6, 12,  5,  7, 10, 11,  1, 12,  2,  3,  7,  1,  4,  6,  2,  5,  7, 15,  5,  5,  2,  4,  3,  0,  3,  5, 10,  0,  3,  8,  0,  5,  1,  3,  6,  6,  6, 14,  5, 15, 10,  8, 14, 14,  6, 12, 14, 13,  4,  6,  5,  9, 12,  6,  5, 11, 14,  0,  3, 10,  0,  7, 13,  1, 14, 14, 15,  1, 13, 10,
    /* row  2 */  0, 10,  8,  5,  7,  3, 13,  2,  4,  5,  0, 10,  9,  8, 15,  2, 11, 14, 13, 15, 10,  5,  1,  3,  3, 11, 13,  5,  3,  1, 13,  0,  8,  7,  3, 10,  4,  6,  3, 13,  3,  8, 13,  5,  7,  0,  3,  6, 12, 13, 14,  5,  7,  9,  8, 11, 14,  3, 12, 12,  9, 10,  7,  7, 11,  7, 13, 14,  9,  9,  6, 14,  1,  8, 12,  6,  8, 13,  4, 10, 15,
    /* row  3 */  4,  2,  7, 14,  8,  9,  7, 12,  9,  5, 15, 11,  0, 12,  2,  4,  3, 13, 10,  6,  3,  8,  1,  8,  6, 13,  5,  6, 15,  8,  2, 14,  3,  3,  8,  4, 12,  3,  7,  7,  5,  9,  4, 12,  3,  4, 10, 13, 10, 10,  7,  0,  8, 12,  4,  8,  5,  8,  6,  4, 13,  6,  4,  4,  7,  8,  0,  3, 13, 13,  1, 15,  4,  8, 11, 14, 11,  9, 15, 14,  1,
    /* row  4 */  9,  5, 12, 15, 11, 15, 11,  5,  2,  8,  6,  5, 14, 14, 10,  0,  4,  3, 13,  1,  9,  2,  2, 15, 14,  4,  7, 10,  9, 15,  9,  1,  6, 15,  7,  9, 10,  8, 10,  1,  4,  8, 11, 11,  4,  1, 11,  0, 10, 10,  6,  5,  9, 14,  1,  5,  3, 15,  8, 12,  1, 13,  6,  4,  4, 11,  0, 14, 11, 13,  7,  3, 10, 14, 10,  0, 13, 14,  6,  4,  3,
    /* row  5 */ 13, 15, 12, 15, 14,  7,  1, 14,  2,  8,  3, 11, 11,  2, 10, 15, 15,  8, 13, 12,  8,  3,  0,  7, 13,  5,  4,  6,  0,  0,  5,  1,  3, 10,  5,  7,  7,  8,  2,  4,  1,  8, 11,  2, 11,  5,  3, 11,  8,  0, 13, 14,  7,  1,  4, 11,  8,  0, 14,  7, 11, 14,  1,  4,  6, 10,  2,  3, 14,  2,  2,  7,  0,  2,  5, 14,  6,  6,  7, 15, 13,
    /* row  6 */  2, 13, 12,  8,  4,  7, 11,  6,  4, 15,  0,  4,  8, 13,  7, 13, 12,  5, 12, 12, 14,  3,  8,  8,  4, 10,  3, 11,  2, 11, 15,  3,  6,  4,  4,  6,  3, 12, 14, 13, 14, 15, 10, 10,  7,  5,  7, 13,  0, 14, 11,  1,  9,  5,  8,  7,  7, 13, 14, 11,  2, 14,  9, 10,  0,  6, 15,  6,  9, 14, 13,  2,  4, 15, 13,  9,  8, 10,  2,  4,  6,
    /* row  7 */  2,  1, 15,  6,  5,  5,  2,  8, 12,  4, 10,  9, 10, 10, 15,  5, 14,  7, 12, 14,  2,  1,  1, 13,  9,  5,  6,  1,  3,  4,  6,  2,  5,  3,  3, 10,  0,  3,  7, 14,  7, 15,  6,  0,  9, 11, 12,  8,  0,  2, 14, 11, 10, 13,  6, 14,  4,  2,  9,  3,  5,  7, 11,  7, 12,  5, 11,  6,  4, 12,  2,  5,  7,  0,  9,  3,  7, 15, 10, 13,  6,
    /* row  8 */  1,  1,  8,  6, 10, 14,  6,  0,  7,  2,  7, 15,  8, 15,  5, 11,  1,  1, 14, 13, 10, 13, 12,  2,  2,  5, 10,  8,  4,  3, 11, 15,  7,  0, 12,  5, 12, 11,  4,  1, 12,  5, 11,  2,  7,  8,  8,  4,  9,  0, 15, 11, 13, 13, 11,  1,  0,  8,  1, 15,  1,  6,  6,  7, 15,  5,  0,  2,  3,  0,  3, 15,  1,  9,  9, 12,  1,  1,  3,  7, 13,
    /* row  9 */  2,  1,  2, 10,  2,  3,  1, 13,  8,  2,  3, 13,  1, 15, 15, 14,  3, 12, 12,  4,  6, 12,  5, 15,  4,  6,  6,  1,  9,  9, 12,  0, 14, 11,  0, 15,  1,  0,  9, 10,  4, 11,  6, 14,  0,  4,  9,  6, 12,  8,  9, 14,  6,  7, 15,  1,  0,  3, 12,  1,  0, 13,  7,  5,  8, 13, 15, 13,  8,  1, 14,  1,  5, 14, 11,  3, 15, 13,  6,  5,  1,
    /* row 10 */ 12, 10,  2, 10, 10, 13,  9, 12,  3,  9, 15,  2, 11, 13, 15,  2,  9, 14, 11, 12,  1,  2,  1, 14, 11, 15,  6,  0,  2,  2,  2,  1, 11, 10,  7,  3,  1,  0,  2,  2,  3, 11,  0,  1,  6,  8,  8,  0, 13, 15,  3, 13, 15, 10, 11, 10, 14, 13,  3, 14,  2,  1, 15,  3, 14,  0,  5,  5,  5,  5,  6,  2, 11,  1,  7, 12,  0,  3, 14,  0, 12,
    /* row 11 */  1, 11, 11, 13,  8, 11,  6, 15, 13,  4,  0,  4,  9,  8, 11, 14, 13,  8,  7,  5,  2, 12,  0,  9, 12,  2,  3,  9, 14,  1, 12, 12, 10,  4,  3,  9,  3,  7, 14,  1, 10, 10, 14, 13,  4, 11, 13, 12, 12, 14, 11,  3, 13,  6, 11,  6,  7, 10, 11,  6, 11,  5, 15,  7, 11, 11,  4,  0, 14,  6,  0, 11,  6,  7, 13, 10, 10,  1, 14, 15, 14,
    /* row 12 */ 12,  0,  4,  7,  0, 15, 11,  5,  9,  1, 11,  9,  8,  5,  5, 10, 11,  6,  5, 15,  0,  2,  3,  2,  3, 11, 10, 14, 14,  3, 11,  9,  4, 13, 13,  1,  4,  2, 10, 10,  0,  6,  4,  3,  2,  5, 13,  3, 13,  9,  1,  3,  9,  2,  7, 10,  9,  2,  1,  2,  3,  1,  9,  2,  4, 12, 15, 15,  6,  3, 11,  0,  7,  4,  9,  2,  3,  9,  8, 12,  8,
};
#pragma rodata-name(pop)
/* The build stops if the header and the data disagree (R10.10, R9.10). */
STATIC_ASSERT_EQ(sizeof(room_map), ROOM_WIDTH * ROOM_HEIGHT, room_map_size_is_width_times_height);
STATIC_ASSERT_LE(32, ROOM_WIDTH, room_width_at_least_32);
STATIC_ASSERT_LE(ROOM_WIDTH, 256, room_width_at_most_256);
STATIC_ASSERT_EQ(ROOM_HEIGHT, 13, room_height_is_13);
STATIC_ASSERT_EQ(sizeof(mt_tl), sizeof(mt_pal), metatile_table_arrays_match);
