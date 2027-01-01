#ifndef PHYSICS_H
#define PHYSICS_H
/* Physics_Step of the Player (tasks 8.2 and 8.3; R16, R17; design 5.1, 5.2, 5.4, 5.15). Code: engine/src/physics.s. Guides: docs/engineering-notes/task-08/8.2-physics-step.md,
 * docs/engineering-notes/task-08/8.3-movement-and-jump-timing.md,
 * routine documentation: engine/docs/asm-routines.md.
 *
 * The code lives in code bank 0 (the $8000 window, DR5), so C reaches it through the bank trampoline (`call_bank`): one banked call per frame.
 * The Collision_System (collide.s) stays in the fixed bank. The Player state is in RAM; the physics constants are in a table of that bank (phys_cfg.c).
 *
 * Player_Position is the top left corner of the Player's sprite. The Player_Hitbox is the rectangle (ph_hbx, ph_hby, ph_hbw, ph_hbh): its offset from
 * the position and its size, the hitbox of the Sprite_Definition `player_sprite` names (R3.9). The caller sets the hitbox once; the step reads it
 * each frame. */
#include "mmc3.h"

/* Controller bits, as pad_read() returns them (frame.h). */
#define PH_PAD_RIGHT   0x01
#define PH_PAD_LEFT    0x02
#define PH_PAD_DOWN    0x04
#define PH_PAD_UP      0x08
#define PH_PAD_START   0x10
#define PH_PAD_SELECT  0x20
#define PH_PAD_B       0x40
#define PH_PAD_A       0x80

/* Bits of ph_flags. */
#define PH_STANDING     0x01    /* the Player stands on a solid or platform Metatile (ground support) */
#define PH_FACING_LEFT  0x02
#define PH_ATTACKING    0x04    /* the attacking qualifier (R22.5); set by the attack code of task 10, not by the Physics_Step */
#define PH_HOVER        0x10    /* task 31.3 (R57): the Player hovers now (under LEVITATE) */
#define PH_INVINCIBLE   0x08    /* invincibility frames are running (R19.2, ph_inv above 0); set by damage_player, cleared by the Physics_Step when ph_inv reaches 0 */

/* Bits of ph_ev, the events of the last step (task 8.3). */
#define PH_EV_JUMP      0x01    /* a jump started in this step (from the ground, through Coyote_Time or from a remembered press) */
#define PH_EV_LOST      0x02    /* ground support was lost in this step without a jump or Drop_Through (Coyote_Time started) */
#define PH_EV_PRESS     0x04    /* a new jump press that nothing used (it is remembered when the Jump_Buffer is above 0) */
#define PH_EV_LANDED    0x08    /* the Player landed on a solid or platform Metatile in this step (the landing animation started) */
#define PH_EV_XJUMP     0x10    /* the jump of this step was an extra airborne jump (PH_EV_JUMP is set as well; task 8.5, R18.1) */
#define PH_EV_KBEND     0x20    /* the Knockback timer ran out in this step: the state update ended PH_ST_KNOCKED_BACK (task 8.5, R19.3) */

/* Kinds and results of damage_player (task 8.5). */
#define PH_DMG_HIT       0      /* Enemy contact, an enemy projectile or a melee hit (R19.1) */
#define PH_DMG_HAZARD    1      /* a hazard Metatile (R19.5); task 18.2 adds the pit */
#define PH_DAMAGE_NONE   0      /* nothing happened: invincible, a held state, damage 0 or an unknown kind */
#define PH_DAMAGE_HIT    1      /* Health went down and is above 0: Knockback and invincibility started */
#define PH_DAMAGE_KILLED 2      /* Health reached 0: the state is PH_ST_DEAD */

/* Player_State, the State_Byte of the Player (task 8.4, R22; design 5.4). Documented in engine/docs/player-states.md. */
#define PH_ST_GROUNDED       0
#define PH_ST_AIRBORNE       1
/* 2 and 4 are reserved (crawl and water removed); the other numbers do not move */
#define PH_ST_CLIMBING       3
#define PH_ST_KNOCKED_BACK   5
#define PH_ST_DEAD           6
#define PH_ST_FROZEN         7
#define PH_ST_IN_TRANSITION  8
#define PH_ST_GRAPPLING      9      /* the pull of the grapple (task 10.6, R23.39) */
#ifdef SLIDE
#define PH_ST_SLIDING        10     /* the slide (task 13A.9): only in a ROM whose project has an Ability with the `slide` effect (-D SLIDE) */
#define PH_ST_COUNT          11
#else
#define PH_ST_COUNT          10
#endif

/* One Physics_Step with the buttons held this frame. Exactly one call in each frame in which gameplay is active (R17.4). */
#pragma wrapped-call(push, call_bank, 0)
unsigned char pad_read_stable(void);    /* controller 1, read again until two reads in a row are equal (task 8.4, R22.12); same bits as pad_read() */
void __fastcall__ physics_step(unsigned char pad);
/* Damage to the Player (task 8.5, R19.1 to R19.3): call between Physics_Steps with the damage, a PH_DMG_* kind and the horizontal center of the source in Room
 * pixels. Returns a PH_DAMAGE_* value. Reduces ph_health; when it stays above 0 starts the Knockback away from the source, the Knockback timer, the state
 * PH_ST_KNOCKED_BACK and the invincibility frames; at 0 requests PH_ST_DEAD and applies no Knockback. Engine/docs/asm-routines.md has the full rules. */
unsigned char __fastcall__ damage_player(unsigned char amount, unsigned char kind, int source_x);
/* Ask for a Player_State (R22.6, R22.7). Returns 1 when the state changed, 0 when the request was blocked (the table forbids it, or the Player is in that
 * state already); a blocked request changes nothing. The move to PH_ST_FROZEN keeps the old state in ph_resume. */
unsigned char __fastcall__ request_state(unsigned char new_state);
void physics_probe(void);       /* test probe (physics_probe.s): runs physics_step in a loop under the harness; never returns */
#pragma wrapped-call(pop)

/* Player_Position per axis: fraction (1/256 pixel), then the 16 bit pixel part, low byte first (R15.2). */
extern unsigned char ph_x[3];
extern unsigned char ph_y[3];
extern int ph_vx;               /* velocity, Fixed_Point_8_8 */
extern int ph_vy;
extern unsigned char ph_flags;  /* the Player_State_Flags (R22.1): PH_STANDING, PH_FACING_LEFT, PH_ATTACKING, PH_INVINCIBLE */
extern unsigned char ph_state;  /* the State_Byte: a PH_ST_* value (R22.1); written only by request_state, except at the start of a game and by the arrival of a Transition_Scroll that keeps AIRBORNE (rules.c, R14.23) */
extern unsigned char ph_gp_index; /* the index of the Grapple_Point of the pull in the Room's Grapple_Point list (task 10.6; written by grapple.s) */
extern unsigned char ph_resume; /* the state the Player had when it became PH_ST_FROZEN: the state to leave frozen to (R22.10) */
extern unsigned char ph_paused; /* 1 while the game is paused (R22.13): the main loop updates no Enemy, projectile or timer, and shows the pause text */
extern unsigned char ph_drop;   /* frames of Drop_Through left (R17.15) */
extern unsigned char ph_coyote; /* steps of Coyote_Time left: a jump is still allowed in each of the next ph_coyote steps (R16.10 to R16.13) */
extern unsigned char ph_buffer; /* steps of Jump_Buffer left: a remembered press can still start a jump (R16.14, R16.15) */
extern unsigned char ph_land;   /* steps of the landing animation left, counting the landing step itself (R16.9); the state machine (8.4) reads it */
extern unsigned char ph_ev;     /* PH_EV_* of the last step */
extern unsigned char ph_prev;   /* the buttons of the previous step: a press is a button held now and not then */
extern unsigned char ph_xleft;  /* extra airborne jumps left in this flight (task 8.5, R18.1); refilled from ph_xmax on every step in which the Player stands */
extern unsigned char ph_xmax;   /* extra airborne jumps that the Player's Abilities grant; the Ability code (not built yet) writes it */
#ifdef SLIDE
extern unsigned char ph_slide_ok;   /* task 13A.9: non-zero while the Player holds the slide Ability (the Ability code writes it; the tour and playtest loops set it from START_ABILITIES) */
extern unsigned char ph_slide_t;    /* steps of the timed part of the slide left */
extern unsigned char ph_sby;        /* the standing ph_hby while the hitbox is low */
extern unsigned char ph_sbh;        /* the standing ph_hbh while the hitbox is low; 0 = the hitbox is the standing one */
#define PH_SLIDE_FROM_START ((unsigned char)((START_ABILITIES >> SLIDE_ABILITY) & 1))     /* the slide Ability in the Starting_State (config_generated.h) */
#endif
#ifdef LEVITATE
extern unsigned char ph_lev_ok;     /* task 28.8: non-zero while the Player holds the levitate Ability (game.c each frame; the tour and playtest loops set it from START_ABILITIES) */
extern unsigned char ph_lev_charge; /* task 31.3 (R57): the Levitate_Charge in frames, 0 to LEVITATE_FRAMES; the Player hovers while PH_HOVER is set in ph_flags */
#pragma wrapped-call(push, call_bank, 0)
void ph_lev_full(void);             /* the charge is full (a new game, a Continue, a respawn: R57.9) */
#pragma wrapped-call(pop)
#define PH_LEVITATE_FROM_START ((unsigned char)((START_ABILITIES >> LEVITATE_ABILITY) & 1))     /* the levitate Ability in the Starting_State (config_generated.h) */
#endif
extern unsigned int ph_xvel;    /* the Fixed_Point_8_8 jump velocity (upward, positive) of those jumps; 0 = the Initial_Jump_Velocity (R18.2) */
extern unsigned char ph_health; /* the Player's Health, 0 to 255 (task 8.5); the maximum Health and the HUD are other tasks' */
extern unsigned char ph_inv;    /* steps of invincibility left (R19.2); damage_player ignores damage while it is above 0 */
extern unsigned char ph_kb;     /* steps of Player_Knockback left (R19.1); the state PH_ST_KNOCKED_BACK ends in the step in which it reaches 0 */
extern unsigned char ph_hbx;    /* the Player_Hitbox: offset from the position and size, in pixels */
extern unsigned char ph_hby;
extern unsigned char ph_hbw;
extern unsigned char ph_hbh;

#endif
