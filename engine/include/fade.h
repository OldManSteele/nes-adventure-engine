#ifndef FADE_H
#define FADE_H
/* The Fade_Transition and the Direct_Load (task 9.3; R13.1 to R13.9, R14.17 to R14.21, R11.8, R11.22, R51.5, R51.10, R51.16, R45.25, R46.1; design 4.6, 4.7).
 * Code: engine/src/fade.c, in code bank 2 (the $8000 window, DR5), built only with -D WORLD (the task 9 test ROM; the tour of task 9.6 uses it too).
 * Guide: docs/engineering-notes/task-09/9.3-fade-transition-and-direct-load.md.
 *
 * Use. On the frame that triggers_test returns a Fade_Transition Doorway (tr_kind TR_DOORWAY with mode 1), a Door (TR_DOOR), or when transition_begin refused a
 * Transition_Scroll (the frame loop's fallback): call fade_begin() once (one frame later, as for transition_begin). For a respawn, New Game or Continue set
 * rs_room, rs_x and rs_y and call fade_begin_respawn(). Then call fade_step() once a frame, draw, call wait_frame(), until fade_step returns 0 (the frame that
 * completes the transition). No Physics_Step, no input and no Enemy update runs meanwhile (task 9.4 owns that rule).
 *
 * The frames, for the fade duration F (default 16) and the Area_Intro time I (default 180), with U the load frames (one Metatile column or row a frame):
 *   fade out   F frames   the palettes of the outgoing Area step to black in 4 levels, the last level on the last F/4 frames; the HUD palette 3 is never written
 *   Area_Intro I frames   only on a Fade_Transition into another Area: the Area name on the black playfield, the jingle
 *   Ready      0 or more  only on a respawn, New Game or Continue: ready_screen_step() (task 12.4 supplies it) runs until it returns 0
 *   load       U frames   the destination Room is opened (Direct_Load: Player standing, zero velocity), one column or row is queued a frame
 *   fade in    F frames   the palettes of the destination Area step up in 4 levels
 * The length of a Fade_Transition is 2 x F + U frames, plus I frames when the Area changes. */
#include "mmc3.h"

#ifndef IN_BANK2           /* code in bank 2 itself (rules.c, task 9.4) calls these with a plain jsr */
#pragma wrapped-call(push, call_bank, 2)
#endif
/* Begin the Fade_Transition of the Doorway or Door that triggers_test found (tr_rec, tr_kind). The destination is the Room of the record and the Player stands at its
 * Entry_Position. It shows the Area_Intro, changes the music and records the Respawn_Location only when the destination Room lies in another Area (R13.6 to R13.8).
 * Returns FD_STARTED, or FD_REFUSED (changes nothing) when tr_kind is neither a Doorway nor a Door or the destination Room does not exist. */
unsigned char fade_begin(void);
/* Begin the fade of a respawn, New Game or Continue (R51.5, R51.10, R51.16): fade out, ready_screen_step(), Direct_Load of the Respawn_Location (rs_room, rs_x, rs_y),
 * fade in. Never an Area_Intro, even into another Area; the Area music starts with the fade-in; the Respawn_Location is not changed. */
unsigned char fade_begin_respawn(void);
/* One frame of the fade. Returns 1 while it goes on and 0 on the frame that completes it (and when none is running). */
unsigned char fade_step(void);
#ifndef IN_BANK2
#pragma wrapped-call(pop)
#endif

#define FD_STARTED  0
#define FD_REFUSED  1

#define FADE_FRAMES         16      /* R13.1: the default of each of fade-out and fade-in; fd_fade (0 = this) overrides it */
#define AREA_INTRO_FRAMES   180     /* R13.1: the default Area_Intro time, 3 s; fd_intro (0 = this) overrides it (60 to 600) */

/* fd_phase */
#define FP_IDLE     0
#define FP_OUT      1
#define FP_INTRO    2
#define FP_READY    3
#define FP_LOAD     4
#define FP_IN       5
/* fd_flags */
#define FD_INTRO    0x01    /* show the Area_Intro (the Area changes) */
#define FD_MUSIC    0x02    /* stop the music when the playfield is black, start the Area music with the fade-in (Area change, respawn, New Game, Continue) */
#define FD_CHECK    0x04    /* record the destination as the Respawn_Location when the fade completes (Area change) */
#define FD_READY    0x08    /* run ready_screen_step() after the black (respawn, New Game, Continue) */

extern unsigned char fd_phase;      /* FP_* */
extern unsigned int  fd_t;          /* frames of the phase so far */
extern unsigned char fd_flags;      /* FD_* */
extern unsigned char fd_dest;       /* the destination Room */
extern unsigned char fd_area;       /* its Area */
extern unsigned int  fd_ex, fd_ey;  /* its Entry_Position */
extern unsigned char fd_fade;       /* the fade duration in frames (4 to 60, 0 = FADE_FRAMES) */
extern unsigned int  fd_intro;      /* the Area_Intro time in frames (60 to 600, 0 = AREA_INTRO_FRAMES) */

/* The music requests (R13.6, R13.7, R14.14). The Sound_Engine is not linked in the task 9 test ROM, so the fade records what it asks for and the main loop of the tour
 * (task 9.6) turns each new request into AUDIO_PLAY_MUSIC (audio.h): mu_seq counts the requests, mu_req is the last one, mu_area the Area of an MU_AREA. */
#define MU_NONE     0
#define MU_STOP     1       /* the playfield is black: stop the outgoing music */
#define MU_JINGLE   2       /* the Area intro jingle begins */
#define MU_AREA     3       /* the first fade-in frame: start the music of Area mu_area */
#define MU_READY    4       /* task 12.4: the ready jingle begins (the Ready_Screen) */
#define MU_OVER     5       /* task 12.4: the game over jingle begins (the Game Over screen) */
#define MU_DEATH    6       /* task 12.4: the death sound */
#define MU_TITLE    7       /* task 12.4 part B: the title music begins (once for the title and the Story_Scroll, flow.c) */
#define MU_WIN      8       /* the ending screen begins (flow.c, a game with a win condition): its jingle (audio.yaml win_jingle) or no music */
extern unsigned char mu_req;
extern unsigned char mu_area;
extern unsigned char mu_seq;

/* The active Respawn_Location (R13.8, R44.6, R51.8): a Room and an Entry_Position in RAM. The game flow (task 12.4) and the tour set it to the Starting_State; a
 * Fade_Transition into another Area replaces it. Nothing here is saved (R13.8: no SRAM write). */
extern unsigned char rs_room;
#ifdef FLOW
#include "save_points.h"       /* task 15F.4: SV_STAND, SV_BOSS */
extern unsigned char sv_req;        /* task 13A.5 part B: a Save_Record is wanted; flow_frame writes it (fade.c) */
#endif
extern unsigned int  rs_x, rs_y;

/* Supplied by the game: the Area name for the Area_Intro, as a string of at most 28 characters of the HUD font (capitals, digits and the space), ended by 0; and the
 * Ready_Screen, called once a frame after the fade-out of a respawn, New Game or Continue until it returns 0 (the first call may return 0 at once). The task 9 test ROM
 * has stand-ins in world_probe.c; the text pipeline (R47) and task 12.4 replace them. */
const unsigned char *area_name(unsigned char area);
unsigned char ready_screen_step(void);
#endif
