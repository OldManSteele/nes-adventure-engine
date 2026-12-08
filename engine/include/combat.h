#ifndef COMBAT_H
#define COMBAT_H
/* Targets, the shared damage function and the melee Swing (task 10.1 part D; R23.4, R23.11, R23.12, R23.19, R23.36, R23.37, R26.11 to R26.13, R26.24, R26.25, R32.8; design 5.5, 5.17).
 * Built only with -D COMBAT (the combat test ROM of task 10.1). Code: engine/src/combat.s (assembler), in code bank 0 with the Physics_Step, weapon.s and proj.s; C code of the fixed bank
 * calls it through the bank trampoline (this header turns that on; C code built into bank 0 defines IN_BANK0 first). The rules, the Melee_Hitbox geometry and the order of a frame
 * are in the comment at the top of combat.s. Guide: docs/engineering-notes/task-10/10.1-weapons.md, part D.
 *
 * The targets (task 10.2 part C): the Enemy_Pool entries of enemy.h, read directly by combat.s (no mirror, no tgt_* arrays). A target is hit while its Lifecycle_State is active, stunned or
 * knocked_back. Target index TGT_BOSS (= ENEMY_COUNT) is reserved for the Boss_Slot of task 11.1: the loops of combat.s will run to TGT_COUNT, and tgt_boss_vuln is the stand-in of its
 * Boss_Vulnerable_Flag (the probe defines it; EF_BOSS of enemy_flags marks the pool Enemy that it guards until the slot exists). The damage function applies the Hit_Reaction (stun, Knockback,
 * both; R26.3 to R26.10, R31.8, R31.10, R31.11) and the death (Lifecycle_State dying), and requests the deflect sound (audio_sfx_req) of an armored or invulnerable Enemy that defines one.
 *
 * How the main loop calls it (task 10.1 part E), once per frame in which a Physics_Step ran (R23.30), after physics_step(pad) and the SELECT press (wpn_select()):
 *     r = combat_frame(pad, attack_pressed);      wpn_frame; the attack press (wpn_try_fire, proj_spawn); swing_step; proj_update (homing, moves, targets, walls, fuse, detonation)
 *     proj_draw();                               the OAM entries of the Player projectiles, once per frame after the Camera moved
 * (r: the WF_* result and the Aim_Direction of weapon.h; the caller plays the Ammo_Warning sound on WF_WARNING.) The Camera_View of homing and of the screen detonation is cam_x and vcam_y
 * (256 x 208 pixels); a game build keeps the one that its Room does not scroll on at 0. */
#include "mmc3.h"
#include "enemy.h"
#define TGT_COUNT   ENEMY_COUNT /* combat.s has the value 5 of the Reference_Game and the probe */
#define TGT_BOSS    ENEMY_COUNT /* reserved for the Boss_Slot (task 11.1) */
#define HIT_NONE    0       /* the target is not active */
#define HIT_DAMAGE  1       /* Health reduced, Hit_Reaction applied */
#define HIT_DEFLECT 2       /* invulnerable, Boss_Vulnerable_Flag clear, or the Armor_Level is above the Armor_Piercing_Level: nothing changes but the deflect feedback */
#define HIT_KILL    3       /* Health reached 0 */
extern unsigned char tgt_boss_vuln;             /* stand-in Boss_Vulnerable_Flag of the Boss_Slot (1 = set), guarding the pool Enemies with EF_BOSS */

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
