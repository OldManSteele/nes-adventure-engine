#ifndef WORLD_H
#define WORLD_H
/* The Camera and the Doorway and Door triggers (task 9.1; R10.12 to R10.17, R10.19, R11.4, R11.5, R11.10, R11.11, R11.23 to R11.25; design 4.4, 5.19).
 * Code: engine/src/world.s, in code bank 2 (the $8000 window, DR5; the Physics_Step is in bank 0 and bank 2 holds the task 9 code since task 9.4), built only with -D WORLD (the task 9 test ROM; the tour of task 9.6 uses it too).
 * Routine documentation: engine/docs/asm-routines.md. Guide: docs/engineering-notes/task-09/9.1-room-load-camera-and-triggers.md.
 *
 * The code is reached through the bank trampoline (`call_bank`): one banked call per routine per frame. The Room loader (rload.c, room_load) calls
 * camera_start once per Room; the frame loop calls camera_update once per frame, after the Physics_Step. */
#include "mmc3.h"

#ifndef IN_BANK2           /* code in bank 2 itself (rules.c, task 9.4) calls these with a plain jsr */
#pragma wrapped-call(push, call_bank, 2)
#endif
/* The Camera for a Room that has just been opened: the Player's center centred on the Scroll_Axis, clamped to the Room (0 in a Non_Scrolling Room). The caller
 * has set rl_type and rl_cam_max (room_load does) and the Player_Position (ph_x, ph_y). Sets rl_cam, rl_ring and the staged Camera (stream_cam_x, _nt, _y). */
void camera_start(void);
/* One frame of the Camera (R10.12 to R10.17): follows the Player_Hitbox center inside the central third, clamps to 0 and to the extent minus one screen, moves at
 * most 16 pixels, queues the Metatile column or row that becomes visible (R10.19) and stages the Camera. Nothing happens in a Non_Scrolling Room. */
void camera_update(void);
/* The Doorway and Door triggers (R11.4, R11.5, R11.10, R11.11, R11.23 to R11.25): call once a frame after the Physics_Step with the same buttons and before the
 * attack update. Returns TR_NONE, TR_DOORWAY, TR_DOOR or TR_LOCKED (also in tr_kind). A Doorway or Door hit asks for PH_ST_IN_TRANSITION on the same call.
 * engine/docs/asm-routines.md has the full rules. */
unsigned char __fastcall__ triggers_test(unsigned char pad);
/* The Transition_Scroll (task 9.2; R12.1 to R12.17, design 4.5; engine/src/transition.c): begin it with the Doorway that triggers_test found (tr_rec) and the Transition_Speed
 * in pixels a frame (1, 2, 4 or 8); returns TX_STARTED, or TX_REFUSED and changes nothing. Then call transition_step once per frame: it streams, scrolls (it stages the
 * Camera and the mirroring for the NMI), carries the Player (tx_px, tx_py, Playfield pixels, for the caller to draw) and moves the outgoing Sprites (tx_oam_first,
 * tx_oam_count). It returns 1 while the transition goes on and 0 on the frame that completes it. */
unsigned char __fastcall__ transition_begin(unsigned char speed);
unsigned char transition_step(void);
#ifndef IN_BANK2
#pragma wrapped-call(pop)
#endif
#define TX_STARTED  0
#define TX_REFUSED  1
extern unsigned char tx_flags;      /* bit 0: running; bits 1 and 2: the direction (left, right, up, down); bit 3: TX_BAD_PHASE and bit 4: TX_UNALIGNED (reasons of a refusal, never set while running); bits 5 and 6: log2 of the speed */
extern unsigned int  tx_s;          /* pixels scrolled so far */
extern unsigned char tx_w0u;        /* the ring unit of the first visible unit of the outgoing screen */
extern int tx_px, tx_py;            /* the Player's screen position, Playfield pixels */
extern unsigned char tx_oam_first, tx_oam_count;    /* the OAM entries of the outgoing Room's Sprites */

#define TR_NONE     0
#define TR_DOORWAY  1       /* the Player walked, jumped or fell into a Doorway in its Transition_Direction */
#define TR_DOOR     2       /* up was pressed while standing at an unlocked Door */
#define TR_LOCKED   3       /* up was pressed at a locked Door: the caller plays the blocked sound and shows the locked_door message */
extern unsigned char tr_kind;               /* TR_* of the last call */
extern unsigned char tr_index;              /* the Doorway or Door index in the Room of a hit */
extern const unsigned char *tr_rec;         /* its record in the Room blob (data window): destination, Entry_Position, mode (rooms.py) */
extern unsigned char tr_prev;               /* the buttons of the previous call */
extern unsigned char tr_from;               /* task 9.4: the Player_State that a hit left (the state before PH_ST_IN_TRANSITION); R14.23 keeps CLIMBING */
extern unsigned char tr_sealed;             /* input, set by the Boss and Miniboss code: non-zero while the Room's exits are sealed */
extern unsigned char tr_gates;              /* input, set by the Ability_Gate code: bit g set while gate g of the Room is locked */

/* Camera state (Engine RAM, world.s). */
extern unsigned char rl_orig;       /* the ring origin (task 9.2): the ring column of Room column 0 (Horizontal_Scrolling and Non_Scrolling in a vertical mirror), or the slot of
                                       Room row 0; 0 after a Direct_Load */
extern unsigned char stream_mirror; /* the nametable mirroring that goes with the staged Camera, written to $A000 by the NMI (stream.s): 0 vertical, 1 horizontal */
extern unsigned char rl_type;       /* Room_Type code of the loaded Room (RL_*, rload.h) */
extern unsigned int  rl_cam;        /* pixels from the start of the Room along the Scroll_Axis */
extern unsigned int  rl_cam_max;    /* extent minus one screen (0 in a Non_Scrolling Room) */
#endif
