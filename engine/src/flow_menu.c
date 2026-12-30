/* The title menu of task 13A.5 part A (R51.1, R51.5, R52.2, R52.6, R52.7; design 5.21, 5.9): NEW GAME and CONTINUE. Built and linked only with -D FLOW; code bank 7 with save.c (banks 0, 2, 4 and 6 are full).
 * title_step (flow.c, bank 6) calls flow_menu_read and flow_menu_draw, flow_frame (flow.c) calls flow_menu_continue, with banked calls. Header: engine/include/flow.h.
 *   flow_menu_read()      on the first call of the title after power on or END: save_read_slot; with a valid record the menu is CONTINUE (row 18) and NEW GAME (row 19), CONTINUE selected (fl_tsel 0);
 *                         without one fl_tsel is 1 and the title is as before (the title text and "PRESS START", flow_draw).
 *   flow_menu_draw(step)  calls 3 and 4 of the title with a record: row 18 CONTINUE, row 19 NEW GAME from flow_menu (data bank 1, $A000 window), the cursor ">" on the selection; one entry a call.
 *   flow_menu_continue()  called by flow_frame on the frame after START on CONTINUE (title_step has begun a New Game: flow_new_game, the phase, the hook, the Starting_State's destination): save_load (the saved state, START_LIVES, full Health, no Temporary_Weapon, the saved Respawn_Location), and the destination
 *                         of the fade that is running: the Ready_Screen follows, then the Direct_Load of the Respawn_Location (no Area_Intro: the fade is a respawn fade). Returns 1; 0 when the record is no longer
 *                         valid (fl_rec 0; the New Game that title_step began goes on). Nothing is written to the Save_Slot. */
#ifdef FLOW
#define IN_BANK7
#include "config_generated.h"
#include "flow.h"
#include "save.h"
#include "fade.h"
#include "frame.h"
#include "physics.h"
#include "mmc3.h"
#undef ROOM_COUNT                  /* rload.h reads the Room count from room_dir, as in rload.c */
#include "rload.h"
#pragma code-name(push, "BANK7")
#pragma rodata-name(push, "BANK7")
void flow_menu_read(void)
{
    fl_rec = save_read_slot();
    fl_tsel = (unsigned char)(fl_rec == 0);
}
unsigned char flow_menu_draw(unsigned char step)
{
    unsigned char ask = (fl_mode == FM_CONFIRM);
    unsigned char id = ask ? (unsigned char)((step == 2) ? FM_ROW_ASK : (step == 3) ? FM_ROW_ASK + 1 + (fl_yes != 0) : FM_ROW_ASK + 3 + (fl_yes == 0))
                           : (unsigned char)((step == 3) ? FM_ROW_CONT + (fl_tsel == 0) : FM_ROW_NEW_GAME + (fl_tsel == 1));
    unsigned char old = bank_r7;
    if (step < (unsigned char)(3 - ask) || step > 4) {
        return 0;                           /* calls 0 and 1 (and 2 without the confirmation), and call 5 (the band's attributes): the title's, flow_draw */
    }
    mmc3_set_r7(1);
    ppu_queue(0x2000 + ((unsigned int)(15 + step) << 5), flow_menu + ((unsigned int)id << 5), 32);
    mmc3_set_r7(old);
    return 1;
}
#ifdef WIN_FLAG
/* The ending screen of a game with a win condition (flow.c win_step): rows 17 and 19 from flow_menu (data bank 1), the win text and its second line. Not compiled without one, so no other ROM changes. */
unsigned char flow_win_draw(unsigned char step)
{
    unsigned char old = bank_r7;
    if (step != 2 && step != 4) {
        return 0;                           /* calls 0, 1, 3 and 5: flow_draw (the Camera, the blank rows and the band's attributes) */
    }
    mmc3_set_r7(1);
    ppu_queue(0x2000 + ((unsigned int)(15 + step) << 5), flow_menu + ((unsigned int)(FM_ROW_WIN + (step >> 2)) << 5), 32);
    mmc3_set_r7(old);
    return 1;
}
#endif
unsigned char flow_menu_idle(void)
{
    if (fl_mode != FM_CONFIRM) {
        return 0;
    }
    if (fl_t < 6) {                         /* no Story_Scroll while the confirmation is shown: the idle time does not run (it only counts the 6 calls of the drawing) */
        ++fl_t;
    }
    return 1;
}
unsigned char flow_menu_start(void)
{
    if (fl_mode == FM_CONFIRM) {
        if (fl_yes == 0) {                  /* NO: back to the menu, NEW GAME still selected; nothing erased */
            fl_mode = FM_TITLE;
            fl_t = 0;
            return 0;
        }
        save_erase();                       /* YES: the only write; the New Game follows as without a record */
        fl_rec = 0;
        fl_tsel = 1;
    } else if (fl_rec && fl_tsel == 1) {    /* NEW GAME over a record: ask first, NO selected */
        fl_mode = FM_CONFIRM;
        fl_yes = 0;
        fl_t = 0;
        return 0;
    }
    return 1;
}
void flow_menu_begin(void)
{
    fl_load = (unsigned char)(fl_tsel == 0);    /* CONTINUE (fl_tsel 0 only with a record); flow_frame loads the record on the next frame, outside the fade's banked calls (the hardware stack) */
    fl_phase = FL_FADE;
    fd_dest = rs_room = START_ROOM;         /* the Respawn_Location and the destination of the fade that is running (fade_begin_respawn read them when it began) */
    fd_ex = rs_x = START_X;
    fd_ey = rs_y = START_Y;
    fd_area = room_peek_area(START_ROOM);
}
void flow_menu_move(void)
{
    if (fl_rec && (fl_press & (PH_PAD_UP | PH_PAD_DOWN))) {
        if (fl_mode == FM_CONFIRM) {
            fl_yes ^= 1;
        } else {
            fl_tsel ^= 1;
        }
    }
}
unsigned char flow_menu_continue(void)
{
    if (!save_load()) {
        fl_rec = 0;
        fl_tsel = 1;
        return 0;
    }
    fd_dest = rs_room;
    fd_ex = rs_x;
    fd_ey = rs_y;
    fd_area = room_peek_area(rs_room);
    return 1;
}
#pragma rodata-name(pop)
#pragma code-name(pop)
#endif /* FLOW */
