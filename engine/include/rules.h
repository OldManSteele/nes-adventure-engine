#ifndef RULES_H
#define RULES_H
/* The common transition rules (task 9.4; R14.1 to R14.16, R14.22, R14.23; design 5.19) and the frame-loop driver that owns IN_TRANSITION.
 * Code: engine/src/rules.c, in code bank 2 (the $8000 window, DR5) with world.s, transition.c and fade.c, built only with -D WORLD (the task 9 test ROM; the tour of
 * task 9.6 uses it too). Guide: docs/engineering-notes/task-09/9.4-common-transition-rules.md.
 *
 * Use. One call a frame, first thing after the controller is read, in the gameplay loop:
 *
 *     r = transition_frame(pad);
 *     if (r == TF_GAMEPLAY) {
 *         ... the gameplay frame: physics_step(pad), camera_update(), triggers_test(pad), then the Enemy, projectile and timer updates, the attacks and the damage ...
 *     } else {
 *         ... no gameplay at all: draw the Player at (tx_px, tx_py) during a Transition_Scroll (tf_mode == TF_M_SCROLL), draw nothing of the Playfield sprites
 *             or the Player during a fade; keep the HUD, the Scroll_Split and the Sound_Engine running; on TF_COMPLETED spawn the destination Room's Enemies
 *             (R14.12; task 10) ...
 *     }
 *     wait_frame();
 *
 * The call that returns TF_GAMEPLAY with the Player in PH_ST_IN_TRANSITION does not exist: a hit of triggers_test (TR_DOORWAY or TR_DOOR) leaves IN_TRANSITION, the next
 * call of transition_frame is the first frame of the transition (the one-frame delay: the Player has not moved, so the exit position of R12.4 is the same), and the call that
 * completes it returns TF_COMPLETED. The first frame after that one is a gameplay frame: input is back (R14.10) and a Physics_Step runs (R14.16).
 *
 * What a frame of a transition does (R14):
 *   - the first call fires the Room exit hook for the outgoing Room (hook_fire, R14.1), then calls transition_begin at the Transition_Speed tf_speed (0 = 4) when the Doorway
 *     is a Transition_Scroll, and falls back to fade_begin when it refuses (any refusal: TF_FALLBACK), or calls fade_begin for a Fade_Transition Doorway and for a Door; the
 *     same call runs the first step, so a transition is 64, 52 or 2 x fade + load (+ Area_Intro) calls long, as in tasks 9.2 and 9.3;
 *   - the pad of every call is dropped: the stored previous buttons (ph_prev, tr_prev) follow it, so a button that is held when the transition ends is not a new press and
 *     no jump press is remembered (R14.2), START does not pause (R14.7), and Up does not reopen the Door the Player arrives at;
 *   - no Physics_Step runs, so the Player's Health, Abilities, weapons, velocity, state, Knockback, Coyote_Time, Jump_Buffer, Drop_Through stay as they were
 *     (R14.3), and the caller runs no Enemy, projectile or timer code (R14.4) and no damage (R14.5: damage_player refuses in IN_TRANSITION and DEAD as well);
 *   - no Save_Point is offered and nothing is written to SRAM (R14.8): this code never writes $6000 to $7FFF;
 *   - the last call arrives (R14.16, R14.23): Coyote_Time, Jump_Buffer, Drop_Through and landing timers 0; after a Fade_Transition or a Direct_Load velocity 0 and the Player
 *     standing, or still climbing when it left CLIMBING and its hitbox at the Entry_Position overlaps a ladder Metatile; after a Transition_Scroll a standing or airborne
 *     Player keeps its velocity and state (the jump arc goes on); then the Room enter hook fires for the destination Room (R14.13, R14.20).
 * The Area music requests (stop, Area intro jingle, destination music) are the fade's (fade.h, mu_*); a Transition_Scroll never changes the Area (R11.9) and asks for none.
 *
 * transition_respawn() is the Direct_Load of a respawn, New Game or Continue (R14.20, R14.21, R51.5, R51.10, R51.16): set rs_room, rs_x, rs_y (fade.h), call it once, then call
 * transition_frame every frame as above. There is no exit hook and no Area_Intro; the Player ends standing; the enter hook fires at the end. */
#include "mmc3.h"

#ifdef GAME
extern unsigned char tf_enter;          /* task 14.1: room_enter is due (rules.c sets it on the arrival frame; the game loop fires the hook at the start of the next pass and clears it) */
#endif
#define TF_GAMEPLAY   0     /* no transition is running: run the gameplay frame */
#define TF_RUNNING    1     /* a transition frame: run no gameplay */
#define TF_COMPLETED  2     /* the last frame of the transition: run no gameplay in it; the destination Room is loaded, the Player has arrived */

#ifndef IN_BANK2            /* rules.c itself calls the pieces with a plain jsr */
#pragma wrapped-call(push, call_bank, 2)
#endif
unsigned char __fastcall__ transition_frame(unsigned char pad);
/* Begin the Direct_Load fade of a respawn, New Game or Continue. Returns TF_STARTED, or TF_REFUSED when rs_room is not a Room (nothing changes). */
unsigned char transition_respawn(void);
#ifndef IN_BANK2
#pragma wrapped-call(pop)
#endif
#define TF_STARTED  0
#define TF_REFUSED  1

/* tf_mode */
#define TF_M_IDLE   0
#define TF_M_SCROLL 1       /* a Transition_Scroll runs (transition_step) */
#define TF_M_FADE   2       /* a Fade_Transition or a respawn runs (fade_step) */
/* tf_flags (set when a transition begins) */
#define TF_RESPAWN  0x01    /* a respawn, New Game or Continue: a Direct_Load, no exit hook, the Player ends standing */
#define TF_FALLBACK 0x02    /* a Transition_Scroll Doorway that transition_begin refused: it runs as a Fade_Transition (R11.8 no Area_Intro unless the Area changes) */
#define TF_ABORTED  0x04    /* the Player was in IN_TRANSITION with no Doorway or Door to go through (or its Room does not exist): nothing began, the Player stands again */
extern unsigned char tf_mode;       /* TF_M_* */
extern unsigned char tf_flags;      /* TF_* */
extern unsigned char tf_speed;      /* the Transition_Speed in pixels a frame (1, 2, 4 or 8); 0 = 4 (the Game_Config key is task 16.3's) */

/* Hook events (R8.1; design 5.14): the numbers HK_ROOM_ENTER 1 and HK_ROOM_EXIT 2 are those of hooks.h, the public header of the Game_Hooks (task 13.6), which is the one numbering of the HOOK_EVENT_*
 * constants of config_generated.h. `room` is the Room index of the outgoing Room (exit) or of the destination Room (enter). The enter hook fires after `arrive`, also for a respawn, New Game and Continue; a
 * respawn fires no exit hook. Without -D HOOKS hook_fire is supplied by the game (the stand-ins of tour.c and of the recording probe world_probe.c); with -D HOOKS (`build --hooks`) it is HOOK_FIRE. */
#include "hooks.h"
#ifdef HOOKS
#define hook_fire(event, room) HOOK_FIRE((event), (room), 0, 0)
#else
void hook_fire(unsigned char event, unsigned char room);
#endif
#endif
