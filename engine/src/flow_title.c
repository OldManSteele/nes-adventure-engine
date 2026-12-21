/* The title and the Story_Scroll of task 12.4 part B (R51.1 to R51.5, R45.25; design 5.21). Built and linked only with -D FLOW; code bank 0 (the bank with free room, next to physics.s and world.s).
 * flow_title_step is called by flow_ready_step (flow.c, bank 6) once a frame while the playfield is black, for fl_mode FM_TITLE and FM_STORY. Header: engine/include/flow.h. Guide: docs/engineering-notes/task-12/12.4-flow.md.
 *
 *   FM_TITLE  calls 0 to 4 draw the title text (row 17) and "PRESS START" (row 19) in the band of the Ready_Screen (flow_draw, bank 2); `fl_t` counts the calls since the last button (the idle time,
 *             CFG_TITLE_IDLE_FRAMES). START begins a New Game: flow_new_game, the Respawn_Location of the Starting_State (START_ROOM, START_X, START_Y), and the Ready_Screen from the next call. Any other
 *             button restarts the idle time. The title music is requested once (MU_TITLE on the first call while `fl_sel` is 0), and not again after the Story_Scroll (`fl_sel` 1).
 *   FM_STORY  only with story text (FLOW_STORY_LINES above 0), when the idle time is over. The ring of the vertical Rooms is used: 56 tile rows (nametable 0 rows 4 to 29, then nametable 2 rows 0 to 29, mirroring
 *             horizontal, the second Scroll_Split on). Its first 26 rows are the window of the title (the title picture, always); its other 30 rows take the story. Calls 0 to 25 write the 26 rows of the title picture
 *             (so that nothing of the Room shows), calls 26 to 40 the Attribute_Table of both pages (palette 3; the HUD row 0 of page 0 is left alone), then the Camera moves one pixel every
 *             CFG_STORY_SCROLL_STEP frames (stream_cam_y, stream_cam_nt as the vertical Rooms stage them). Whenever the pixel p is a multiple of 8, on its first frame, the ring row 26 + p / 8 is written as one
 *             entry of 32 Tiles, one line a time (35 bytes of the 80 of PPU_FLUSH_BUDGET): a story line, then blank rows, then the rows of the title picture again, before the row comes into the window.
 *             After 448 pixels (the ring) the window is the title picture again and the Story_Scroll ends. Any button ends it at once: the Camera goes back to the title's, whose rows are in the ring as they always
 *             are. The press is not a menu selection (START does not begin a game) and the idle time restarts. At most 30 story lines (the Build_Tool checks). */
#ifdef FLOW
#ifdef GAME
#define IN_BANK8                    /* task 14.1: the game ROM has this file in code bank 8 (code bank 0 is full there) */
#else
#define IN_BANK0
#endif
#include "config_generated.h"
#include "flow.h"
#include "fade.h"
#include "frame.h"
#include "mmc3.h"
#include "physics.h"
#include "room.h"
#include "split.h"
extern const unsigned char flow_story[];            /* flow_rows.s (data bank 1, the $A000 window) */
extern unsigned char stream_mirror;                 /* rload.c: the mirroring that the NMI writes (fade.c declares it the same way) */
#ifdef GAME
#pragma code-name(push, "BANK8")
#pragma rodata-name(push, "BANK8")
#else
#pragma code-name(push, "BANK0")
#pragma rodata-name(push, "BANK0")
#endif
#define STORY_RING      56
#define STORY_WINDOW    26
#define STORY_PREP      41
#if FLOW_STORY_LINES == 0
#define IS_LINE(m)      0                           /* no story text: the Story_Scroll never begins, this code is never reached */
#else
#define IS_LINE(m)      ((m) < FLOW_STORY_LINES)
#endif
/* One entry for the PPU address `addr` from flow_story (data bank 1, $A000 window): row n + 1 (line n of the story), or row 0 (the 8 attribute bytes $FF) when n is 0xFF. ppu_queue (fixed bank) drops
 * it when the ring has no room; the Story_Scroll writes at most one entry a frame. */
static void story_put(unsigned int addr, unsigned char n)
{
    unsigned char old = bank_r7;
    mmc3_set_r7(1);
    ppu_queue(addr, flow_story + ((unsigned int)(unsigned char)(n + 1) << 5), (n == 0xFF) ? 8 : 32);
    mmc3_set_r7(old);
}
/* Ring row i (0 to 55) as nametable row 4 + i of page 0, then row i - 26 of page 2 ($2800); `id` is a row of flow_rows, or a story line when it is FR_STORY or more. */
static void ring_row(unsigned char i, unsigned char id)
{
    unsigned char row = (i < STORY_WINDOW) ? (unsigned char)(i + 4) : (unsigned char)(i + 38);
    if (id >= FR_STORY) {
        story_put(0x2000 + ((unsigned int)row << 5), (unsigned char)(id - FR_STORY));
    } else {
        flow_row(row, id, 0);
    }
}
static unsigned char picture_id(unsigned char i)
{
    return (i == 13) ? FR_TITLE : (i == 15 && !fl_rec) ? FR_PRESS : FR_BLANK;     /* with a record (task 13A.5 part A) the menu rows are not in the ring: the title redraws them when the scroll ends */
}
static void to_title(void)
{
    fl_mode = FM_TITLE;
    fl_t = 0;
    fl_sel = 1;                                     /* the title music is playing: no new request */
    flow_draw(0);                                   /* the title's Camera at once: nametable 0, mirroring and split as the title has them */
}
unsigned char flow_story_step(void)
{
    unsigned char i, m = fl_m;
    if (fl_press) {
        to_title();
        return 1;
    }
    if (fl_t < STORY_PREP) {
        if (fl_t == 0) {
            stream_mirror = 1;
            split_vertical = 1;
            fl_m = 0;
            fl_sub = 0;
            fl_n = 0;
        }
        i = (unsigned char)fl_t;
        if (i < STORY_WINDOW) {
            ring_row(i, picture_id(i));
        } else {
            i -= 25;                                /* the attribute rows 1 to 15: page 0 rows 1 to 7, page 2 rows 0 to 7 */
            story_put(0x23C0 + ((unsigned int)i << 3) + (i >= 8 ? 0x7C0 : 0), 0xFF);
        }
        ++fl_t;
        return 1;
    }
    if (fl_n == 0 && fl_sub == 0) {                 /* the ring row of the virtual row m + 26 comes into the window next */
        i = (m >= 30) ? (unsigned char)(m - 30) : (unsigned char)(m + 26);
        ring_row(i, IS_LINE(m) ? (unsigned char)(FR_STORY + m) : (m >= 30) ? picture_id(i) : FR_BLANK);
    }
    if (++fl_n >= CFG_STORY_SCROLL_STEP) {
        fl_n = 0;
        if (++fl_sub == 8) {
            fl_sub = 0;
            fl_m = ++m;
        }
        if (m >= STORY_RING) {                      /* 448 pixels: the window is the title picture again */
            to_title();
        } else if (m < STORY_WINDOW) {
            stream_cam_y = (unsigned char)(32 + (m << 3) + fl_sub);
            stream_cam_nt = 0;
        } else {
            stream_cam_y = (unsigned char)(((m - STORY_WINDOW) << 3) + fl_sub);
            stream_cam_nt = 2;
        }
    }
    return 1;
}
#pragma rodata-name(pop)
#pragma code-name(pop)
#endif /* FLOW */
