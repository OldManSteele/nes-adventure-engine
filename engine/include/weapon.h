#ifndef WEAPON_H
#define WEAPON_H
/* The weapon runtime state (task 10.1 part B; R23.2, R23.3, R23.8, R23.9, R23.13 to R23.17, R23.20 to R23.23, R23.27 to R23.33, R23.41; design 5.5). Built only with -D COMBAT (the combat
 * test ROM of task 10.1). Code: engine/src/weapon.s (assembler: the C version cost about 1,800 cycles on a press frame), in code bank 0 (the $8000 window, DR5) with the Physics_Step,
 * so the combat code of parts C to E reaches it and the ph_* variables with a plain jsr; C code of the fixed bank reaches it through the bank trampoline (this header turns that on;
 * C code built into bank 0 defines IN_BANK0 first).
 * Guide: docs/engineering-notes/task-10/10.1-weapons.md, part B.
 *
 * What it holds. The Main_Weapon (a row of weapon_table), the Temporary_Weapon (a type, a 16 bit remaining value in uses or frames, and whether it is timed), the equipped cycle position, the
 * Item_Ammo of up to 6 Special_Items, the one fire timer, the Swing state, the Ammo_Warning flash timer and the stand-in Ability_Mask (16 bits, ability_has; task 11.4 replaces it).
 *
 * Weapon identity. A Weapon id is one byte: a row of weapon_table (Main_Weapons, then Special_Items) when below the row count, else the row count plus a row of temp_weapon_table. wpn_row(id)
 * returns the row; both tables share the first 18 bytes (weapons.py). The ids must add up to at most 255 (a Build_Tool check is proposed in the guide, part B).
 *
 * How the main loop calls it, once per frame in which a Physics_Step ran and no Room_Transition, pause or FROZEN state is in progress (R23.30):
 *     physics_step(pad); wpn_frame();
 *     if (select pressed) wpn_select();
 *     if (attack (B) pressed) { r = wpn_try_fire(pad); ... (unsigned char)r says what to start (WF_*), r >> 8 is the Aim_Direction, wpn_fire_id the Weapon ... }
 * The time of a timed Temporary_Weapon counts only in wpn_frame, so it stops with the Physics_Step. */
#include "mmc3.h"
#define WPN_NONE        0xFF    /* no Temporary_Weapon, no row */
#define WF_NONE         0       /* wpn_try_fire: nothing happens (gated, climbing, Swing in progress) */
#define WF_SHOT         1       /* a ranged Weapon fires: wpn_fire_id, and the Aim_Direction in the high byte of the result; the caller creates the projectiles (part C) */
#define WF_SWING        2       /* a melee Weapon starts a Swing: wpn_fire_id; the Swing state runs in wpn_frame (part D tests the hits) */
#define WF_WARNING      3       /* Ammo_Warning: play the insufficient-Ammo sound effect; wpn_warn is the HUD flash timer; the Main_Weapon (or the Temporary_Weapon) is equipped */
#define WF_UTILITY      4       /* a utility Special_Item (grapple) is selected: wpn_try_fire changes nothing; combat_frame starts it with grapple_start (task 10.6) */
/* A utility (grapple) row of weapon_table reuses three core bytes that are otherwise 0 (weapons.py, task 10.6 part A; combat-10-6 decisions 1 and 6): byte WU_RANGE_HALF = the grapple
 * range in pixels / 2 (8 to 64), byte WU_PULL_16 = the pull speed in 1/16 pixel per frame (16 to 128), byte WU_MISS_SFX = the sound effect index of the miss (default 0). The row is still 20 bytes. */
#define WU_RANGE_HALF   1       /* the damage column */
#define WU_PULL_16      7       /* the fire interval column */
#define WU_MISS_SFX     16      /* the swing pattern column (never read for a utility row: its swing projectile, column 15, is 0xFF) */
#define AIM_FORWARD       0     /* the two Aim_Directions (R4.8, R4.21; task 13A.2), in the order of the projectile table's velocities (sprites.py AIM_NAMES) */
#define AIM_UP            1
#define SW_IDLE         0       /* wpn_swing_phase */
#define SW_STARTUP      1
#define SW_ACTIVE       2       /* the Melee_Hitbox is active in these frames (part D) */
#define SW_RECOVERY     3
#define WARN_FRAMES     30      /* length of the Weapon_Meter flash (R45.15 sets the HUD's own; this is the Engine's timer) */
#ifdef MANA
#define SPECIAL_MAX     8       /* R23.1, task 28.7 (D5): a game with a `mana` entry holds up to 8 spells; every other ROM keeps 6 and its bytes */
#else
#define SPECIAL_MAX     6       /* R23.1 */
#endif
extern const unsigned char weapon_table[];          /* fixed bank (weapons.py): u8 count, then 20 bytes a row */
extern const unsigned char temp_weapon_table[];     /* fixed bank: u8 count, then 21 bytes a row */
#ifdef WEAK
#include "save_record.h"
#define WEAK_ID_BASE    16                              /* the Ability id of weak region 0 */
extern const unsigned char weak_by[];           /* fixed bank (weak.py): the weapon_table id that breaks region k */
extern const unsigned char weak_to[];           /* fixed bank: the Metatile_Table index that region k shows once broken */
#define ABILITY_BYTES   ((16 + WEAK_COUNT + 7) / 8)     /* task 29 part C3 (R63): the weak wall flags are the bits 16 and up of the Ability_Mask */
extern unsigned char ability_mask[ABILITY_BYTES];
#else
#define ABILITY_BYTES   2
extern unsigned char ability_mask[2];       /* the stand-in Ability_Mask: bit (id & 7) of byte (id >> 3), ids 0 to 15 (design 5.5, 11.4) */
#endif
extern unsigned char wpn_main;              /* weapon_table row of the Main_Weapon (test RAM of the probe, see above) */
extern unsigned char wpn_sel;               /* the SELECT cycle position: 0 = the Main_Weapon (or the Temporary_Weapon), k = the k-th Special_Item of weapon_table (1 to 6) */
extern unsigned char wpn_tmp_type;          /* temp_weapon_table row of the Temporary_Weapon, WPN_NONE for none */
extern unsigned int  wpn_tmp_val;           /* remaining uses, or remaining frames of a timed one (R23.27); bit 15 marks a time limit (the count is bits 0 to 14, at most 5,940) */
extern unsigned char wpn_ammo[SPECIAL_MAX]; /* Item_Ammo of the k-th Special_Item, index k - 1 */
#ifdef MANA
extern unsigned char wpn_mana;      /* task 28.6 (R56): the Mana, 0 to wpn_mana_max (weapon.s; a game with a `mana` entry in game.yaml, the --game ROM) */
extern unsigned char wpn_mana_max;  /* the Mana maximum: MANA_MAX at a New Game, raised by an Item, saved */
#endif
extern unsigned char wpn_since_shot;        /* frames since the previous shot of any ranged Weapon, saturating at 255: the shared fire timer (R23.3) */
extern unsigned char wpn_swing_phase;       /* SW_* */
extern unsigned char wpn_swing_timer;       /* frames left in the phase */
extern unsigned char wpn_warn;              /* frames left of the Ammo_Warning flash */
extern unsigned char wpn_fire_id;           /* the Weapon of the last WF_SHOT or WF_SWING; the Swing in progress reads its phase lengths from its row */
/* Active Player projectiles of the Weapon with this id (R23.3). Called from bank 0 with a plain jsr. A game build defines it as proj_count (proj.h, part C); the combat probe adds its
 * stand-in count cp_proj (part B's tests) to the real one. */
unsigned char __fastcall__ proj_active(unsigned char id);
#ifndef IN_BANK0
#pragma wrapped-call(push, call_bank, 0)
#endif
unsigned char __fastcall__ ability_has(unsigned char id);       /* 1 when the Ability_Mask has the bit of Ability id (0 for an id above 15, or above the weak wall ids with -D WEAK) */
void __fastcall__ ability_grant(unsigned char id);              /* sets the bit (the stand-in for the Ability pickup of task 11.4) */
void __fastcall__ wpn_new_game(unsigned char main_row);         /* New Game or Continue (R23.31): main_row equipped, no Temporary_Weapon, every Item_Ammo at its start value, no Swing, no warning */
void __fastcall__ wpn_death(void);                              /* the Player died (R23.31): the Temporary_Weapon is removed, the Special_Items and their Item_Ammo stay, a Swing ends */
void __fastcall__ wpn_pickup_temp(unsigned char type, unsigned char amount);   /* R23.28, R23.41: same type adds (capped at its maximum), another type replaces; equips it */
void __fastcall__ wpn_pickup_special(unsigned char row);        /* R23.32: Item_Ammo of the weapon_table row = its start value (the Ability_Mask is the Ability pickup's) */
unsigned char __fastcall__ wpn_select(void);                    /* the SELECT cycle (R23.16, R23.9); 1 when the position changed */
unsigned char __fastcall__ wpn_aim(unsigned char pad);          /* the Aim_Direction of R4.8 for the buttons held (AIM_UP when up is held, else AIM_FORWARD); sets the facing bit of ph_flags to the held horizontal side */
unsigned int __fastcall__ wpn_try_fire(unsigned char pad);      /* the attack gate: low byte a WF_* value (see above), high byte the Aim_Direction of a shot; spends the use or the Item_Ammo */
unsigned char __fastcall__ wpn_timed(void);                     /* 1 when a Temporary_Weapon with a time limit is active (wpn_tmp_val counts frames) */
void __fastcall__ wpn_frame(void);                              /* one frame of the timers: fire timer, Ammo_Warning flash, Swing phases, time of a timed Temporary_Weapon */
unsigned char __fastcall__ wpn_seconds(void);                   /* remaining time of a timed Temporary_Weapon in whole seconds, rounded up (R23.30); 0 for none or a use limit */
const unsigned char *__fastcall__ wpn_row(unsigned char id);    /* the table row of a Weapon id */
#ifndef IN_BANK0
#pragma wrapped-call(pop)
#endif
#endif
