/* The drawing of the Ready_Screen, the Game Over screen and the title of task 12.4 (R51.1, R51.6, R51.19 to R51.22, R45.25; design 5.21). Built and linked only with -D FLOW; code in bank 2 with fade.c (flow_draw, flow_row, the rows of flow_rows.s).
 * The game flow (lives, death, the phases) and the timing and the choice of the screens (flow_ready_step) are flow.c in bank 6, which calls these with banked calls. Header: engine/include/flow.h. Guide: docs/engineering-notes/task-12/12.4-flow.md.
 *
 * The screens. flow_ready_step (flow.c) is called by fade.c once a frame while the playfield is black (fade level 4), as the Area_Intro is: the Camera is pointed at nametable 0, the Playfield CHR bank
 * is the HUD bank (the font), and tile rows 16 to 19 of nametable 0 and their Attribute_Table row (palette 3, which the fade never writes) are written one entry a frame on calls 0 to 4. Nothing of the Room is read, and
 * the Direct_Load that follows rewrites every nametable unit that its Camera shows. The Build_Tool composes the rows (flow_rows.s: flow_rows, 32 Tiles each, centred, the font Tile = ASCII code - 32, the cursor
 * Tile of ">" two columns before the menu labels), so this file only copies them: row 17 the ready text or the game over text, row 19 the lives ("LIVES 3", the digit patched in at column FLOW_LIVES_COL) on the
 * Ready_Screen, rows 18 and 19 CONTINUE and END on the choice. All inside the Title_Safe_Area (columns 2 to 29, tile rows 3 to 26: the Build_Tool refuses a text wider than 28 characters, a menu label wider than 24).
 * Lengths and choice: flow.c. */
#ifdef FLOW
#define IN_BANK2
#include "config_generated.h"
#include "flow.h"
#include "fade.h"
#include "frame.h"
#include "item.h"
#include "mmc3.h"
#include "physics.h"
#include "room.h"
#include "split.h"
#include "weapon.h"
#ifndef START_LIVES
#error "flow_screen.c needs START_LIVES in config_generated.h (starting_state.yaml lives)"
#endif
#pragma code-name(push, "BANK2")
#pragma rodata-name(push, "BANK2")
#define BAND_ATTR       0x23E0
extern unsigned char stream_mirror; /* rload.c: the mirroring that the NMI writes (fade.c declares it the same way) */
/* One entry of `len` bytes for the PPU address `addr`, from the row `id` of flow_rows (32 bytes a row), with the Tile `digit` at column FLOW_LIVES_COL when it is not 0. The ring is checked for room as fade.c's qopen does. */
static void put(unsigned int addr, unsigned char id, unsigned char len, unsigned char digit)
{
    const unsigned char *p = flow_rows + ((unsigned int)id << 5);
    unsigned char t = ppu_tail, i, old;
    if ((unsigned char)((ppu_head - t - 1) & PPU_BUF_MASK) < (unsigned char)(len + 3)) {
        return;
    }
    old = bank_r7;                                  /* 2026-12: flow_rows is in data bank 1 ($A000 window), as flow_story: code bank 2 of the --flow ROMs was 45 bytes over with task 30 */
    mmc3_set_r7(1);
    ppu_buf[t] = len;
    t = (unsigned char)((t + 1) & PPU_BUF_MASK);
    ppu_buf[t] = (unsigned char)(addr >> 8);
    t = (unsigned char)((t + 1) & PPU_BUF_MASK);
    ppu_buf[t] = (unsigned char)addr;
    for (i = 0; i < len; ++i) {
        t = (unsigned char)((t + 1) & PPU_BUF_MASK);
        ppu_buf[t] = (digit != 0 && i == FLOW_LIVES_COL) ? digit : p[i];
    }
    ppu_tail = (unsigned char)((t + 1) & PPU_BUF_MASK);
    mmc3_set_r7(old);
}
/* Tile row `row` of the nametables ($2000 + 32 * row: 0 to 29 page 0, 64 to 93 page 2) as one entry. */
void flow_row(unsigned char row, unsigned char id, unsigned char digit)
{
    put(0x2000 + ((unsigned int)row << 5), id, 32, digit);
}
/* Call `step` (0 to 5) of the Ready_Screen or the Game Over screen. Step 0 sets the Camera and the HUD bank, steps 1 to 4 write tile rows 16 to 19, step 5 their Attribute_Table row (palette 3): the
 * attributes come last, so the Tiles that the rows held before (the Room of a boot load, the Room of the last gameplay) never show in the HUD bank and palette 3, which the fade never darkens. */
void flow_draw(unsigned char step)
{
    unsigned char id = FR_BLANK;
    if (step == 0) {
        stream_cam_x = 0;                               /* nametable 0, scrolled to its tile row 4 (the picture of the Area_Intro, fade.c) */
        stream_cam_nt = 0;
        stream_cam_y = CAMERA_Y;
        stream_mirror = 0;
        split_vertical = 0;
        area_r0 = SPLIT_HUD_R0;
        return;
    }
    if (step == 5) {
        put(BAND_ATTR, FR_ATTR, 8, 0);
        return;
    }
    if (step == 2) {
        id = (fl_mode == FM_READY) ? FR_READY : (fl_mode == FM_OVER) ? FR_GAME_OVER : FR_TITLE;
    } else if (step == 4) {
        id = (fl_mode == FM_READY) ? FR_LIVES : (fl_mode == FM_OVER) ? FR_BLANK : FR_PRESS;
    }
    flow_row((unsigned char)(15 + step), id, (id == FR_LIVES) ? (unsigned char)(16 + lives) : 0);     /* rows 16 to 19; the Tile of the digit is '0' - 32 = 16 */
}
#pragma rodata-name(pop)
#pragma code-name(pop)
#endif /* FLOW */
