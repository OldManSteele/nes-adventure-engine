#ifndef COMBAT_H
#define COMBAT_H
/* Targets, the shared damage function and the melee Swing (task 10.1 part D; R23.4, R23.11, R23.12, R23.19, R23.36, R23.37, R26.11 to R26.13, R26.24, R26.25, R32.8; design 5.5, 5.17).
 * Built only with -D COMBAT (the combat test ROM of task 10.1). Code: engine/src/combat.s (assembler), in code bank 0 with the Physics_Step, weapon.s and proj.s; C code of the fixed bank
 * calls it through the bank trampoline (this header turns that on; C code built into bank 0 defines IN_BANK0 first). The rules, the Melee_Hitbox geometry and the order of a frame
 * are in the comment at the top of combat.s. Guide: docs/task-guides/task-10/10.1-weapons.md, part D.
 *
 * The target seam: the tgt_* arrays below are what the damage function and the two hit routines read. The probe of task 10.1 defines TGT_COUNT stand-in targets in test RAM; task 10.2 replaces
 * them with the Enemy_Pool and the Boss_Slot (and the stand-in Hit_Reaction and death in apply_core with the real ones) and keeps the three functions.
 *
 * How the main loop calls it (task 10.1 part E), once per frame in which a Physics_Step ran (R23.30), after physics_step(pad) and the SELECT press (wpn_select()):
 *     r = combat_frame(pad, attack_pressed);      wpn_frame; the attack press (wpn_try_fire, proj_spawn); swing_step; proj_update (homing, moves, targets, walls, fuse, detonation)
 *     proj_draw();                               the OAM entries of the Player projectiles, once per frame after the Camera moved
 * (r: the WF_* result and the Aim_Direction of weapon.h; the caller plays the Ammo_Warning sound on WF_WARNING.) The Camera_View of homing and of the screen detonation is cam_x and vcam_y
 * (256 x 208 pixels); a game build keeps the one that its Room does not scroll on at 0. */
#include "mmc3.h"
#define TGT_COUNT   5
#define TF_ACTIVE   0x01    /* alive and in play */
#define TF_SWUNG    0x02    /* hit by the Swing in progress (R23.12, R23.19); cleared on the first active frame */
#define TF_INVULN   0x04    /* Invulnerable_Flag (R26.11) */
#define TF_BOSS     0x08    /* a Boss or Miniboss: the Boss_Vulnerable_Flag applies (R32.8) */
#define TF_DEAD     0x10    /* stand-in death (task 10.2 replaces it) */
#define HIT_NONE    0       /* the target is not active */
#define HIT_DAMAGE  1       /* Health reduced, Hit_Reaction applied */
#define HIT_DEFLECT 2       /* invulnerable, Boss_Vulnerable_Flag clear, or the Armor_Level is above the Armor_Piercing_Level: nothing changes but the deflect feedback */
#define HIT_KILL    3       /* Health reached 0 */
extern unsigned char tgt_flags[TGT_COUNT];
extern unsigned char tgt_xlo[TGT_COUNT];        /* the top left pixel of the hitbox, 16 bit */
extern unsigned char tgt_xhi[TGT_COUNT];
extern unsigned char tgt_ylo[TGT_COUNT];
extern unsigned char tgt_yhi[TGT_COUNT];
extern unsigned char tgt_w[TGT_COUNT];          /* hitbox size in pixels, 1 or more */
extern unsigned char tgt_h[TGT_COUNT];
extern unsigned char tgt_armor[TGT_COUNT];      /* Armor_Level 0 to 3 */
extern unsigned char tgt_health[TGT_COUNT];
extern unsigned char tgt_boss_vuln;             /* stand-in Boss_Vulnerable_Flag of the Boss_Slot */
extern unsigned char tgt_react[TGT_COUNT];      /* stand-in Hit_Reaction: how many reactions were applied */
extern unsigned char tgt_deflect[TGT_COUNT];    /* stand-in deflect feedback: how many hits were deflected */
extern unsigned char tgt_srclo[TGT_COUNT];      /* the Hit_Source x of the last damaging hit */
extern unsigned char tgt_srchi[TGT_COUNT];
#ifndef IN_BANK0
#pragma wrapped-call(push, call_bank, 0)
#endif
unsigned char __fastcall__ apply_player_damage_to_target(unsigned char target, unsigned char weapon, unsigned int hit_source_x);   /* returns HIT_* */
void swing_step(void);              /* the Melee_Hitbox of the Swing in progress; the first active frame also creates the swing projectile */
void proj_hit_targets(void);        /* the hit pass alone over every live Player projectile (proj_update runs the same pass per projectile, before its wall test) */
unsigned int __fastcall__ combat_frame(unsigned char pad, unsigned char press);   /* part E: the whole combat frame in one call, see below; returns wpn_try_fire's result */
#ifndef IN_BANK0
#pragma wrapped-call(pop)
#endif
#endif
