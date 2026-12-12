#ifndef PROJ_H
#define PROJ_H
/* The Player projectiles (task 10.1 part C; R23.3, R23.5, R23.21, R23.23, R23.24, R23.25, R23.35, R7.3; design 5.5). Built only with -D COMBAT (the combat test ROM of task 10.1).
 * Code: engine/src/proj.s (assembler), in code bank 0 with the Physics_Step and weapon.s; C code of the fixed bank calls it through the bank trampoline (this header turns that on;
 * C code built into bank 0 defines IN_BANK0 first). The slot layout, the spawn point and the update order are in the comment at the top of proj.s.
 * Guide: docs/engineering-notes/task-10/10.1-weapons.md, part C.
 *
 * How the main loop calls it, once per frame in which a Physics_Step ran (R23.30), after wpn_frame():
 *     r = wpn_try_fire(pad); if ((unsigned char)r == WF_SHOT) proj_spawn(wpn_fire_id, r >> 8);
 *     proj_update();
 * proj_count(id) is what weapon.s's gate needs (the weapon.h hook proj_active): a game build defines proj_active as proj_count; the combat probe adds its stand-in counts. */
#include "mmc3.h"
#define PROJ_PLAYER_SLOTS  4        /* slots 0 to 3 */
#define PROJ_ENEMY_SLOTS   4        /* slots 4 to 7, driven by task 10.3 */
#define PROJ_SLOTS         8
extern unsigned char proj_kind[PROJ_SLOTS];     /* 0 = free, else the projectile_table index plus 1 */
extern unsigned char proj_age[PROJ_SLOTS];      /* updates run since it was created */
extern unsigned char proj_xlo[PROJ_SLOTS];      /* x of the center of the hitbox, 12.4 fixed point: 1/16 pixel */
extern unsigned char proj_xhi[PROJ_SLOTS];
extern unsigned char proj_ylo[PROJ_SLOTS];
extern unsigned char proj_yhi[PROJ_SLOTS];
extern signed char   proj_vx[PROJ_SLOTS];       /* signed 4.4 velocity, 1/16 pixel a frame */
extern signed char   proj_vy[PROJ_SLOTS];
extern unsigned char proj_owner[PROJ_PLAYER_SLOTS];     /* the Weapon id that fired a Player projectile */
extern unsigned char proj_head[8];              /* the heading of a homing projectile, 0 to 63 of the 64-step circle (0 right, 16 up); set on its first update (part E) */
extern unsigned char proj_tgt[PROJ_PLAYER_SLOTS]; /* a Player homing projectile: bits 0-6 the target found on its last search ($7F none), bit 7 the last searcher (design 5.5) */
#ifndef IN_BANK0
#pragma wrapped-call(push, call_bank, 0)
#endif
void proj_init(void);                                                       /* every slot free */
unsigned char __fastcall__ proj_spawn(unsigned char weapon_id, unsigned char aim);   /* creates the projectiles of one shot (aim 0 to 3, weapon.h AIM_*); returns how many */
unsigned char __fastcall__ proj_spawn_swing(unsigned char weapon_id);                /* the swing projectile of a melee Weapon, forward (R23.36); returns how many */
void proj_update(void);                                                     /* one frame of the Player projectiles (part E: homing, moves, targets, walls, fuse, detonation; combat.h) */
#ifndef ARENA
void proj_draw(void);                                                       /* part E: the OAM entries of the live Player projectiles (stand-in for task 13.3); uses cam_x and vcam_y */
void proj_draw_enemy(void);                                                 /* task 10.3 part E: the OAM entries 16 to 23 of the live Enemy projectiles (slots 4 to 7), the same way (stand-in for task 13.3) */
#endif
unsigned char __fastcall__ proj_count(unsigned char id);                    /* active Player projectiles of the Weapon with this id */
#ifndef IN_BANK0
#pragma wrapped-call(pop)
#endif
#ifdef ARENA                                                                /* the arena's two draws are in code bank 6 (proj.s, task 10.8 part 4): a plain call from tour_run */
void proj_draw(void);
void proj_draw_enemy(void);
#endif
#endif
