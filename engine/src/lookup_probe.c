/* Test probe for the Metatile lookup (task 8.1). Built only with -D VIEWER and entered only when the harness sets `viewer_probe` (viewer.c); the
 * tour never runs it. Guide: docs/engineering-notes/task-08/8.1-metatile-lookup.md. Test: test_harness/tests/test_metatile_lookup.py.
 *
 * The harness script drives it with exec hooks and writes nothing else:
 *   - at lp_before() it writes the Room to probe (lp_room) and the pixel (lp_x, lp_y);
 *   - the loop loads the Room when lp_room differs from the loaded one (room_load calls col_set_room); with lp_synth set it takes the map, width
 *     and rows from lp_smap, lp_swidth and lp_srows instead (sizes that the template Rooms do not have: 256 wide, 240 high, odd widths);
 *     otherwise it runs tile_at and props_at;
 *   - at lp_after() the script reads lp_tile and lp_props.
 * The script also puts hooks on tile_at, props_at and the `rts` of each, and measures the cycles between them (collide.s).
 * Everything here is test code: variables in TESTBSS, code in TESTCODE, as in viewer.c, so the Engine figures of ram-budget.md leave it out. */
#ifdef VIEWER
#pragma bss-name(push, "TESTBSS")
#pragma code-name(push, "TESTCODE")
#pragma rodata-name(push, "TESTRODATA")
#include "collide.h"
#include "rload.h"
#include "room.h"

unsigned char lp_room;          /* the Room to probe */
unsigned int  lp_x, lp_y;       /* the pixel to look up */
unsigned char lp_tile;          /* tile_at(lp_x, lp_y) */
unsigned char lp_props;         /* props_at(lp_x, lp_y) */
unsigned char lp_synth;         /* 1: set up the synthetic Room below, then clear it */
unsigned int  lp_smap;          /* synthetic Room: address of its map (any bytes in the fixed bank), width in Metatiles and rows */
unsigned int  lp_swidth;
unsigned char lp_srows;

void lp_before(void)
{
}

void lp_after(void)
{
}

void lookup_probe(void)
{
    for (;;) {
        lp_before();
        if (lp_synth) {
            stream_map = (const unsigned char *)lp_smap;
            stream_w = lp_swidth;
            col_set_room(lp_srows);
            lp_synth = 0;
            continue;
        }
        if (lp_room != rl_index) {
            room_load(lp_room);
            continue;
        }
        lp_tile = tile_at(lp_x, lp_y);
        lp_props = props_at(lp_x, lp_y);
        lp_after();
    }
}
#endif /* VIEWER */
