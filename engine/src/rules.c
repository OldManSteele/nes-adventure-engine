/* The common transition rules and the frame-loop driver (task 9.4; R14.1 to R14.16, R14.20, R14.21, R14.23; design 5.19). Built only with -D WORLD (the task 9 test ROM and
 * the tour of task 9.6). Code in code bank 2 (the $8000 window, DR5) with world.s, transition.c and fade.c, called through the bank trampoline (rules.h).
 * Guide: docs/engineering-notes/task-09/9.4-common-transition-rules.md. The rules and the way to call this are in rules.h.
 *
 * Why it is a driver. The rules of R14 are mostly "nothing happens": no Physics_Step, no Enemy, projectile or timer update, no damage, no input, no pause, no save. They hold
 * because the frame loop does not run that code while a transition runs, and because this function is the one place that decides that: it returns TF_GAMEPLAY on a frame
 * of play and something else on every frame of a transition, from the frame after the trigger to the last frame of the scroll or the fade. The pieces (transition.c, fade.c)
 * are called from here only, so the order of the hooks, the dropped input and the arrival are in one function.
 *
 * Calls inside this bank are plain jsr (IN_BANK2 turns the banked-call pragma of world.h and fade.h off); request_state is in bank 0 and goes through the trampoline. */
#ifdef WORLD
#define IN_BANK2
#pragma code-name(push, "BANK2")
#pragma rodata-name(push, "BANK2")
#include "rules.h"
#include "world.h"
#include "fade.h"
#include "physics.h"
#include "collide.h"
#ifdef ITEMS
#include "item.h"
#endif
#ifdef BOSS
#include "boss.h"
#undef ROOM_COUNT                  /* rload.h reads the Room count from room_dir (_room_count), as in rload.c */
#endif
#include "rload.h"

unsigned char tf_mode;
unsigned char tf_flags;
unsigned char tf_speed;

#define DEFAULT_SPEED 4     /* Transition_Speed in pixels a frame (R12.1); tf_speed overrides it */
#define MODE_FADE     1     /* the mode byte of a Doorway record (rooms.py): 0 Transition_Scroll, 1 Fade_Transition */
#ifdef LIGHTS
#pragma wrapped-call(push, call_bank, 6)
unsigned char light_exit(void);     /* light_a.s (task 28.5 part 2B-1, code bank 6): at a Transition_Scroll Doorway hit (IN_TRANSITION), every Light ends and its cells are queued dim; 1 while the bytes are not all written */
#pragma wrapped-call(pop)
#endif

/* The Player_Hitbox at the Player_Position overlaps a ladder Metatile (R14.23). The hitbox is at most a few Metatiles wide and tall, so this is a handful of lookups, once per
 * transition. The position is a Room pixel (the Entry_Position is inside the destination Room), the lookup is the destination's (the Room is open). */
static unsigned char ladder_at_player(void)
{
    unsigned int x0 = (((unsigned int)ph_x[2] << 8) | ph_x[1]) + ph_hbx;
    unsigned int y0 = (((unsigned int)ph_y[2] << 8) | ph_y[1]) + ph_hby;
    unsigned int x1 = x0 + ph_hbw - 1;
    unsigned int y1 = y0 + ph_hbh - 1;
    unsigned int x, y;
    for (y = y0; y <= y1; y = (y | 15) + 1) {
        for (x = x0; x <= x1; x = (x | 15) + 1) {
            if ((props_at(x, y) & COL_TYPE_MASK) == COL_LADDER) {
                return 1;
            }
        }
    }
    return 0;
}

/* The arrival after a Room_Transition (R14.16, R14.23) or a Direct_Load (R14.21). The three timers of the jump code and the landing animation are 0 after every kind.
 * A Fade_Transition and a Direct_Load (scroll 0): the Player has the Entry_Position, velocity 0, and stands. A Transition_Scroll (scroll 1) kept the Player's position on
 * the other axis (transition.c): the velocity and the state stay, standing stays standing and airborne stays airborne, so a jump arc goes on. A Player that left a Doorway
 * climbing keeps climbing, with zero velocity, when its hitbox overlaps a ladder Metatile at the Entry_Position, and otherwise stands with zero velocity; so does a Player that
 * left knocked back (shortcut: R14.23 names only standing, airborne and climbing; the others stand, the velocity 0). The state of the piece before this call
 * is GROUNDED (transition_step asks for it; fade_step sets it). */
#ifdef GAME
unsigned char tf_enter;                 /* task 14.1: 1 from the arrival frame of a Room_Transition until the game loop has fired room_enter (game.c) */
#endif
static void arrive(unsigned char direct, unsigned char scroll)
{
    if (!scroll || (tr_from != PH_ST_GROUNDED && tr_from != PH_ST_AIRBORNE)) {
        ph_vx = 0;
        ph_vy = 0;
    }
    ph_coyote = 0;
    ph_buffer = 0;
    ph_drop = 0;
    ph_land = 0;
#if defined(COMBAT) && defined(WORLD)
    if (scroll) {
        room_enter_enemies(rl_index);                   /* R14.12, R29.24, R27.9, R29.13: a Transition_Scroll has no Room load: the Room change takes effect here, after the last transition frame (R14.3 froze the pool until now), and the entry wave spawns now, in one pass, with the Room already on screen. A Fade_Transition and a Direct_Load did it in fade.c, while the playfield was black */
    }
#endif
#if defined(BOSS) && defined(WORLD)
    if (scroll) {
        boss_room_load(rl_index);                       /* task 11.1 part F (R32.1, R32.4 to R32.7, R14.12): a Transition_Scroll has no Room load, so the Boss and the seal of a Boss Room are created here, as the Enemies are above: no Boss update ran during the transition (boss_frame does nothing while IN_TRANSITION), the seal takes effect with the Player in the new Room */
    }
#endif
#if defined(ITEMS) && defined(WORLD)
    if (scroll) {
        item_room_load(rl_index);                       /* task 11.3 part F (R43.2, R43.5, R43.15): the Placed_Items and the Boss reward of the new Room, after boss_room_load */
    }
#endif
    if (scroll && tr_from == PH_ST_AIRBORNE) {
        (void)request_state(PH_ST_AIRBORNE);            /* a move the table allows (player-states.md) */
    } else if (!direct && tr_from == PH_ST_CLIMBING && ladder_at_player()) {
        (void)request_state(PH_ST_CLIMBING);            /* GROUNDED to CLIMBING is a move the table allows (player-states.md) */
    }
}
/* The first frame: the Doorway or Door that triggers_test found (tr_kind, tr_rec) becomes a Transition_Scroll or a Fade_Transition. Returns 1 when one began, 0 when nothing
 * did: there is nothing to go through (the state was asked for by something else) or the destination Room does not exist, so the game never stays in IN_TRANSITION. */
static unsigned char begin(void)
{
    const unsigned char *rec = tr_rec;
    unsigned char doorway = (tr_kind == TR_DOORWAY);
    unsigned char dest;
    tf_flags = 0;
    if (!doorway && tr_kind != TR_DOOR) {
        tf_flags = TF_ABORTED;
        (void)request_state(PH_ST_GROUNDED);
        return 0;
    }
    dest = doorway ? rec[10] : rec[9];                  /* the destination Room of the record (the offsets of fade_begin and transition_begin) */
    if (dest >= ROOM_COUNT) {
        tf_flags = TF_ABORTED;
        (void)request_state(PH_ST_GROUNDED);
        return 0;
    }
    hook_fire(HK_ROOM_EXIT, rl_index);                  /* R14.1: before the first frame, with the outgoing Room still the loaded one */
    if (doorway && rec[16] != MODE_FADE) {              /* a Transition_Scroll Doorway */
        if (transition_begin(tf_speed ? tf_speed : DEFAULT_SPEED) == TX_STARTED) {
            tf_mode = TF_M_SCROLL;
            return 1;
        }
        tf_flags = TF_FALLBACK;                         /* refused (TX_BAD_PHASE, TX_ODD_COLUMN, a speed, the Room_Types): a Fade_Transition for that Doorway */
    }
    (void)fade_begin();                                 /* cannot refuse: tr_kind and the destination were checked above */
    tf_mode = TF_M_FADE;
    return 1;
}

unsigned char __fastcall__ transition_frame(unsigned char pad)
{
    unsigned char running;
    if (tf_mode == TF_M_IDLE) {
#ifdef LIGHTS
        /* task 28.5 part 2B-1 (R58.5, R58.6): before a Transition_Scroll begins, the Lights end and the outgoing screen is made dim, so that no cell is lit outside a Light in any frame of the
         * slide; the frames this takes (none with no lit cell, one for a radius 1 Light) are frames of the transition (no input, no gameplay), before the exit hook */
        if (ph_state == PH_ST_IN_TRANSITION && light_exit()) {      /* the state here, so a gameplay frame pays no banked call; light_exit tests the Doorway and its mode */
            ph_prev = pad;
            tr_prev = pad;
            return TF_RUNNING;
        }
#endif
        if (ph_state != PH_ST_IN_TRANSITION || !begin()) {
            return TF_GAMEPLAY;
        }
    }
    ph_prev = pad;                                      /* R14.2, R14.7: no input; the buttons held now are "not new" when play resumes */
    tr_prev = pad;
    running = (tf_mode == TF_M_SCROLL) ? transition_step() : fade_step();
    if (running) {
        return TF_RUNNING;
    }
    arrive(tf_flags & TF_RESPAWN, tf_mode == TF_M_SCROLL);
    tf_mode = TF_M_IDLE;
#ifdef GAME
    tf_enter = 1;                                       /* task 14.1: the game loop fires room_enter at the start of its next pass, before any game logic: the arrival frame of a Boss Room (the Boss, the seal, the reward) has no room for a hook call (cpu-budget.md, "Game ROM (task 14.1)") */
#else
    hook_fire(HK_ROOM_ENTER, rl_index);                 /* R14.13, R14.20: after the Player has arrived, the destination Room is the loaded one */
#endif
    return TF_COMPLETED;
}

unsigned char transition_respawn(void)
{
    if (fade_begin_respawn() != FD_STARTED) {
        return TF_REFUSED;
    }
    tf_flags = TF_RESPAWN;
    tf_mode = TF_M_FADE;
    return TF_STARTED;
}
#pragma rodata-name(pop)
#pragma code-name(pop)
#endif /* WORLD */
