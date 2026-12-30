#ifndef FLOW_H
#define FLOW_H
#ifdef FLOW
/* The game flow of task 12.4 (R51.1 to R51.11, R51.14, R51.19 to R51.22, R45.25; design 5.21, 3.4): part A lives, the death sequence, the Ready_Screen, Game Over and Continue; part B the title and the Story_Scroll.
 * Built and linked only with -D FLOW (`nesbuild build <project> --flow`); code in bank 6 with item.c (flow.c, the screen timing and the choice) and bank 2 with fade.c (flow_screen.c, the drawing, and the generated flow_rows.s); the Story_Scroll is flow_title.c in bank 0, the story lines are in data bank 1 (flow_story, generated).
 * Guide: docs/engineering-notes/task-12/12.4-flow.md.
 *
 * Use. Once a frame the main loop calls flow_frame(pad) with the buttons of the frame, after the Player's frame (Health and state are up to date), and does nothing else while it returns
 * FL_DEATH or FL_FADE except draw the dead Player (FL_DEATH) and wait_frame(). A game starts with START on the title (or flow_start_game() after the caller has set rs_room, rs_x and
 * rs_y, the probe's New Game). END on the Game Over screen shows the title (part B) on the black screen that is already up: fl_mode FM_TITLE, the phase stays FL_FADE until START has begun the next game.
 *
 * The phases of flow_frame:
 *   FL_PLAY    the Player plays. The frame that finds ph_state PH_ST_DEAD takes one life (never below 0), requests MU_DEATH and begins FL_DEATH.
 *   FL_DEATH   FLOW_DEATH_FRAMES frames of the death animation (the caller keeps drawing the dead Player), then fade_begin_respawn() with the Ready_Screen (lives left) or the Game Over
 *              screen (no life left).
 *   FL_FADE    fade_step() once a frame: fade out, the Ready_Screen or Game Over screen (flow_ready_step, called by fade.c), Direct_Load of rs_room/rs_x/rs_y, fade in. At the end Health is the
 *              maximum, the Temporary_Weapon is gone, and the phase is FL_PLAY. The title runs inside this phase (fade level 4, fl_mode FM_TITLE or FM_STORY).
 *   FL_TITLE   not used since part B (END shows the title inside the fade).
 * Part B (R51.1 to R51.5): flow_probe(0xFE) shows the title after the fade out of what is on the screen (FM_TITLE: title text, PRESS START; START begins a New Game with the Starting_State, START_ROOM, START_X, START_Y);
 * after CFG_TITLE_IDLE_FRAMES frames without a button the Story_Scroll (FM_STORY) scrolls the story text of text.yaml, CFG_STORY_SCROLL_STEP frames a pixel, and any button or its end returns to the title.
 * The free-running --flow ROM (Mesen) is flow_demo in world_probe.c (test code, fixed bank): the title from the 10th frame, play with the Physics_Step, the Camera and the transitions, SELECT as the stand-in
 * death. Music: MU_TITLE once (fade.h).
 * Lives, Item_Ammo, Collected_Flags, Defeated_Flags, the Ability_Mask and the maxima are changed only by the rules in the header of flow.c. RAM only. */
#include "mmc3.h"
#ifndef IN_BANK6
#pragma wrapped-call(push, call_bank, 6)
#endif
void flow_new_game(void);                           /* New Game: Collected_Flags, Defeated_Flags, the Items pool, lives, max Health, Item_Ammo and the Temporary_Weapon from the Starting_State (R51.7, R51.21) */
unsigned char flow_start_game(void);                /* flow_new_game, then the Ready_Screen, Direct_Load of rs_room/rs_x/rs_y and the fade in (R51.5); returns FD_STARTED or FD_REFUSED */
unsigned char flow_title(void);                     /* the title after power on (part B): flow_new_game, then the fade out of the screen and the title on the black screen; returns FD_STARTED or FD_REFUSED */
unsigned char flow_probe(unsigned char item);       /* test code's entry (world_probe.c, op 31): 0xFF is flow_start_game(), 0xFE flow_title(), any other value is item_apply(item) (returns 0) */
unsigned char flow_frame(unsigned char pad);        /* one frame of the flow; returns the phase */
unsigned char flow_ready_step(void);                /* the Ready_Screen and the Game Over screen for fade.c (replaces ready_screen_step) */
#ifndef IN_BANK6
#pragma wrapped-call(pop)
#endif
#if defined(GAME) && !defined(IN_BANK8)
#pragma wrapped-call(push, call_bank, 8)     /* task 14.1: flow_title.c is in code bank 8 in the game ROM */
#elif !defined(GAME) && !defined(IN_BANK0)
#pragma wrapped-call(push, call_bank, 0)
#endif
unsigned char flow_story_step(void);                /* flow_title.c, code bank 0: one frame of the Story_Scroll (fl_mode FM_STORY) for the title step of flow.c; returns 1 */
#if (defined(GAME) && !defined(IN_BANK8)) || (!defined(GAME) && !defined(IN_BANK0))
#pragma wrapped-call(pop)
#endif
#ifndef IN_BANK2
#pragma wrapped-call(push, call_bank, 2)
#endif
void flow_draw(unsigned char step);                 /* flow_screen.c, code bank 2: call `step` (0 to 4) of the Ready_Screen or Game Over screen: the Camera and the attribute band, then tile rows 16 to 19 */
void flow_row(unsigned char row, unsigned char id, unsigned char digit);   /* tile row `row` of nametable 0 from flow_rows row `id`, with the lives Tile `digit` (0 none) patched in */
#ifndef IN_BANK2
#pragma wrapped-call(pop)
#endif
#ifndef IN_BANK7
#pragma wrapped-call(push, call_bank, 7)
#endif
void flow_menu_read(void);                          /* flow_menu.c, code bank 7 (task 13A.5 part A): read the Save_Slot, set fl_rec and fl_tsel */
unsigned char flow_menu_draw(unsigned char step);           /* returns 1 when it drew; 0 for the calls that are the title's (flow_draw). Calls 3 and 4 of the title with a record: rows 18 and 19, CONTINUE and NEW GAME; with the erase confirmation (FM_CONFIRM) calls 2 to 4: rows 17 (the question), 18 (YES) and 19 (NO) */
unsigned char flow_menu_continue(void);             /* START on CONTINUE: the saved state and the fade's destination; 0 when no valid record (NEW GAME only) */
unsigned char flow_menu_idle(void);                 /* the idle step of the title: 1 (and the draw counter fl_t runs to 5) while the erase confirmation is shown, so the Story_Scroll cannot begin; else 0 */
unsigned char flow_menu_start(void);                        /* START on the title: the erase confirmation opens (NEW GAME over a record), or NO returns to the menu, or 1 for the New Game (a YES has erased the Save_Slot; CONTINUE sets fl_load) */
void flow_menu_begin(void);                         /* after flow_new_game: the Ready_Screen follows, the Respawn_Location and the destination of the fade; fl_load for CONTINUE */
void flow_menu_move(void);                          /* Up or Down on the title: moves the menu selection, or the YES/NO selection of the confirmation */
unsigned char flow_win_draw(unsigned char step);    /* the ending screen: calls 2 and 4 draw rows 17 and 19 (FM_ROW_WIN, + 1) and return 1; the other calls are flow_draw's (0) */
#ifndef IN_BANK7
#pragma wrapped-call(pop)
#endif
extern const unsigned char flow_rows[];             /* generated (flow_rows.s, data bank 1 at $A000, read with R7 switched; it was code bank 2 before 2026-12): FR_COUNT rows of 32 Tiles, composed by the Build_Tool from text.yaml (the FR_* ids); FLOW_LIVES_COL is in config_generated.h */
#define FR_BLANK        0                           /* flow_rows: a blank row */
#define FR_READY        1                           /* the ready text, centred */
#define FR_GAME_OVER    2                           /* the game over text, centred */
#define FR_LIVES        3                           /* the lives label, a blank and a 0 Tile at column FLOW_LIVES_COL (flow_screen.c patches the digit in), centred */
#define FR_CONTINUE     4                           /* CONTINUE without the cursor; +1 with it */
#define FR_END          6                           /* END without the cursor; +1 with it */
#define FR_TITLE        8                           /* the title text, centred */
#define FR_ATTR         9                           /* the 8 Attribute_Table bytes of the band, all $FF (palette 3) */
#define FR_PRESS        10                          /* "PRESS START", centred (part B) */
#define FR_COUNT        11
extern const unsigned char flow_menu[];             /* generated (flow_menu.s, data bank 1, the $A000 window): the title menu rows (task 13A.5 part A), 32 Tiles each; flow_menu.c reads them with R7 switched */
#define FM_ROW_NEW_GAME 0                           /* flow_menu: NEW GAME without the cursor; +1 with it */
#define FM_ROW_CONT     2                           /* flow_menu: CONTINUE without the cursor, aligned with NEW GAME; +1 with it */
#define FM_ROW_ASK      4                           /* flow_menu: the erase question; YES without the cursor 5, with it 6; NO 7 and 8 */
#define FM_ROW_WIN      9                           /* flow_menu, a game with a win condition (WIN_FLAG): the win text; FM_ROW_WIN + 1 its second line (text.yaml win, win_line) */
#define FR_STORY        16                          /* ids from here are rows of flow_story (data bank 1, $A000 window, generated): FR_STORY + n is line n of the story (FLOW_STORY_LINES lines) */
#define FL_PLAY         0
#define FL_DEATH        1
#define FL_FADE         2
#define FL_TITLE        3
#define FL_WIN          4                           /* the win condition is met (WIN_FLAG): WIN_DELAY_FRAMES of the frozen picture, then the fade to the ending screen */
#define FM_READY        0                           /* fl_mode: what flow_ready_step shows */
#define FM_OVER         1
#define FM_CHOICE       2
#define FM_TITLE        3                           /* the title screen (part B) */
#define FM_STORY        4                           /* the Story_Scroll (part B) */
#define FM_CONFIRM      5                           /* the erase confirmation of NEW GAME with a record (task 13A.5 part C); no Story_Scroll while it is shown */
#define FM_WIN          6                           /* the ending screen: the win text and its line until START (after WIN_MIN_FRAMES), then the title */
#define WIN_DELAY_FRAMES    90                      /* the picture held after the win condition is met, before the fade */
#define WIN_MIN_FRAMES      120                     /* the ending screen ignores START for this long */
#define FLOW_DEATH_FRAMES   60                      /* the death animation; the Player's dead state is drawn by the caller */
#define FLOW_LIVES_CAP      9                       /* R51.7 */
extern unsigned char fl_phase;      /* FL_* */
extern unsigned char fl_rec;        /* the title (task 13A.5 part A): 1 when the Save_Slot holds a valid record (read when the title is shown); the menu is then CONTINUE (row 18) and NEW GAME (row 19) */
extern unsigned char fl_tsel;       /* the title menu selection: 0 CONTINUE, 1 NEW GAME (always 1 without a record) */
extern unsigned char fl_load;       /* 1 from START on CONTINUE to the next flow_frame, which loads the Save_Record */
extern unsigned char fl_yes;        /* the confirmation: 1 when YES is selected (0 on opening: NO) */
extern unsigned char fl_mode;       /* FM_*: the screen of flow_ready_step */
extern unsigned int  fl_t;          /* frames of the death animation, or calls of the screen so far */
extern unsigned char fl_sel;        /* the Continue choice: 0 CONTINUE, 1 END */
extern unsigned char fl_press;      /* the buttons that went down this frame (flow_frame) */
extern unsigned char fl_dirty;      /* bit 0: the choice row of CONTINUE is to be written, bit 1: the row of END */
extern unsigned char fl_titles;     /* how often the title was shown: at boot and after each END */
extern unsigned char fl_m;          /* the Story_Scroll: the pixels scrolled so far are 8 * fl_m + fl_sub */
extern unsigned char fl_sub;
extern unsigned char fl_n;          /* the Story_Scroll: frames since the last pixel */
#endif
#endif
