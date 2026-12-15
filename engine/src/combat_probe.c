/* Test probe for the combat code (task 10.1 part B; parts C to E add operations). Built only with -D COMBAT and entered only when the harness sets `viewer_probe` to 4 (viewer.c).
 * Same pattern as world_probe.c: the harness script writes the inputs (cp_a, cp_b, any Engine variable) at cp_before(), the loop runs the operation in cp_op once and clears it, and the
 * script reads the results at cp_after(). It also times the routines from their first instruction to cp_after (the return half of the banked call included: an upper bound).
 *   1  wpn_new_game(cp_a)
 *   2  wpn_death()
 *   3  wpn_pickup_temp(cp_a, cp_b)
 *   4  wpn_pickup_special(cp_a)
 *   5  cp_r = wpn_select()
 *   6  cp_r = wpn_aim(cp_a)
 *   7  cp_r, cp_aim = the low and high byte of wpn_try_fire(cp_a)
 *   8  wpn_frame()
 *   9  ability_grant(cp_a)
 *  10  cp_r = wpn_seconds()
 *  11  one frame of play without a Physics_Step: wpn_frame(); then a SELECT press when bit 1 of cp_b is set (cp_sel = its result, else 0), then the attack press when bit 0 is set
 *      (cp_r, cp_aim as in 7; WF_NONE when there was none)
 *  12  cp_r = ability_has(cp_a)
 *  13  cp_r = wpn_timed()
 *  14  proj_init()
 *  15  cp_n = proj_spawn(cp_a, cp_b)               (Weapon id, Aim_Direction)
 *  16  proj_update()
 *  17  cp_r = proj_count(cp_a)
 *  18  col_set_room(cp_a): the Room is the 16 wide map at cp_map (the harness writes stream_map = &cp_map, stream_w = 16) of cp_a rows
 *  19  one frame of play: wpn_frame(); the attack press when bit 0 of cp_b is set (cp_r, cp_aim as in 7; cp_n = the projectiles created); proj_update()
 *  20  cp_r = apply_player_damage_to_target(cp_a, cp_b, cp_src)      (target, Weapon id, Hit_Source x)
 *  21  swing_step()
 *  22  proj_hit_targets()
 *  23  one frame of the main loop (part D): wpn_frame(); the attack press when bit 0 of cp_b is set (a shot is spawned; cp_r, cp_aim, cp_n as in 19); swing_step(); proj_update();
 *      proj_hit_targets()
 *  24  fire = combat_frame(cp_a, cp_b & 1): the whole frame of part E (cp_r, cp_aim as in 7)
 *  25  proj_draw()
 *  26  enemy_pool_init()                                              (task 10.2 part B; the pool arrays of enemy.h are read back by the harness)
 *  27  cp_r = enemy_spawn(cp_a, cp_x, cp_y)                          (cp_x, cp_y: the origin in Room pixels, 16 bit; ENEMY_NONE when no entry is free)
 *  28  enemy_frame()
 *  29  cp_r = enemy_set_state(cp_a, cp_b)                            (entry, Lifecycle_State; 1 done, 0 Blocked_Transition)
 *  30  enemy_on_hit(cp_a)
 *  31  cp_r = 1 and the Behavior_State of entry cp_a becomes cp_b & 31, only when its Lifecycle_State is active (what an Archetype update does); else cp_r = 0
 *  32  cp_r = enemy_walk(cp_a)                                       (task 10.3 part B: bit 0 blocked, bit 1 edge; x is read back from the pool arrays)
 *  33  cp_r = eproj_spawn(cp_a, cp_b)                               (task 10.3 part E: Enemy cp_a fires its Enemy_Weapon in Aim_Direction cp_b; the slots 4 to 11 of proj_* are read back by the harness)
 *  34  proj_draw_enemy()                                             (the OAM entries 16 to 23)
 *  35  enemy_random_set(cp_x)                                         (task 10.4 part B; the state is read back as enemy_rand_state)
 *  36  cp_r = enemy_random_next()
 *  37  enemy_random_room(cp_x, cp_a)                                  (the seed and the Room index of R27.9)
 *  38  (cp_b = 1: room_load(cp_a) first, the real load path of task 10.4 part E, which arms the placements itself; cp_b = 0: spawn_room_load() instead) map the Room blob of Room cp_a in the data window (cp_blob, cp_pbank); spawn_room_load() arms every placement   (task 10.4 part C1; cp_r = the placement count)
 *  39  cp_r = spawn_frame(cp_a, cp_b, cp_blob)                  (Spawn_Margin in Metatiles, Max_Spawns_Per_Frame; with cp_b = 0 spawn_frame runs spawn_despawn(cp_a, blob) instead, task 10.4 part D: cp_a the Despawn_Margin, cp_r the Enemies despawned; the view is cam_x, vcam_y and rl_type, written by the harness)
 * With -D BOSS (task 11.1 part B, the --boss-probe ROM) these operations exist as well (boss.c; cp_a, cp_b, cp_x, cp_y are the arguments):
 *  40  boss_new_game()
 *  41  cp_r = boss_spawn(cp_a, cp_x, cp_y, cp_b)                    (Boss definition, origin, Defeated_Flag index; BOSS_NONE when refused)
 *  42  boss_frame()
 *  43  cp_r = flag_get(cp_a)
 *  44  flag_set(cp_a)
 *  45  boss_defeat()
 *  46  cp_r = boss_card_seen(cp_a)
 *  47  boss_card_mark(cp_a)
 * With -D ITEMS as well (task 11.3 part B, item.c; the boss probe ROMs of a project with items.yaml):
 *  48  cp_r = cflag_get(cp_a)                                        (Collected_Flag index 0 to 255)
 *  49  cflag_set(cp_a)
 *  50  cflag_clear_all()
 * Task 11.3 part C (the Items pool, item.c and item_a.s; the Player_Hitbox, cam_x and vcam_y are written by the harness):
 *  51  cp_r = item_create(cp_a, cp_x, cp_y, cp_b)                    (item id, origin, IF_* flags; ITEM_NONE when refused; the harness writes item_cf[cp_r] of a flagged Item after the step)
 *  52  item_apply(cp_a)
 *  53  item_frame()
 *  (item_new_game runs in op 40, boss_new_game.)
 *  The pool and its timers (item_id, item_fl, item_cf, item_x*, item_y*, item_ord, item_t*, RAM) are read by the harness directly after each step, so no read operation is needed.
 * With -D GATES as well (task 11.4 part B, collide.s; a boss probe ROM of a project with an Ability_Gate in a Room; the override list ov_list is read by the harness directly):
 *  54  cp_r = props_at(cp_x, cp_y)                                   (the props byte of the Metatile at the pixel, the gate lookup included)
 *  55  cp_a frames of physics_step(cp_b)                             (cp_b = the buttons; the Player position, hitbox and state are written by the harness)
 * wpn_main (the Main_Weapon row, weapon.h) is defined here: in a game build it is the Starting_State's constant.
 * proj_active adds the stand-in count of part B, cp_proj[id], to the real count of part C (proj_count); the part B tests write cp_proj, the part C tests leave it 0.
 * Everything here is test code: variables in TESTBSS, code in TESTCODE, so the Engine figures of ram-budget.md leave it out. */
#ifdef COMBAT
#pragma bss-name(push, "TESTBSS")
#pragma code-name(push, "TESTCODE")
#pragma rodata-name(push, "TESTRODATA")
#include "weapon.h"
#include "proj.h"
#include "collide.h"
#include "combat.h"
#include "enemy.h"
#include "mmc3.h"
#ifdef BOSS
#include "boss.h"
#endif
#ifdef ITEMS
#include "item.h"
#endif
void room_load(unsigned char index);       /* rload.c (rload.h cannot be included here: its macros clash with combat.h) */
unsigned char cp_op;
unsigned char cp_a;
unsigned char cp_b;
unsigned char cp_r;
unsigned char cp_sel;
unsigned char cp_aim;
unsigned char wpn_main;
static unsigned int fire;
unsigned int cp_x;                  /* the origin of op 27 */
unsigned int cp_y;
unsigned int cp_src;                /* the Hit_Source x of op 20 */
unsigned char cp_n;                 /* the number of projectiles that op 15 or 19 created */
#ifdef GATES
unsigned char cp_proj[8];           /* task 11.4 part B: 8 entries in the gate ROM (6 Weapons in the boss_probe project; no boss test writes it), which frees 24 bytes of RAM for the override list */
#define CP_PROJ_MASK 7
#else
unsigned char cp_proj[32];
#define CP_PROJ_MASK 31
#endif
const unsigned char *cp_blob;
/* op 38: the Room blob (in the data window) and its PRG bank */
unsigned char cp_pbank;
extern const unsigned char room_dir[];
/* The Camera_View (combat.h): the combat ROM links neither room.c nor vroom.c, so the probe supplies cam_x and vcam_y; a game build has the real ones (room.c, vroom.c). */
unsigned int cam_x;
unsigned int vcam_y;
extern unsigned char cp_map[96];    /* a 16 x 6 Room map in RAM for the solid Metatile tests (op 18); an alias of mt_pal_ram in combat.s (the test RAM window is full) */
/* The stand-in Boss_Vulnerable_Flag of the Boss_Slot (combat.h); the harness writes it. The targets are the pool Enemies (enemy.h). */
unsigned char tgt_boss_vuln;
/* The gate's count (weapon.h): the real projectiles of part C plus the stand-in count of part B (cp_proj, which the harness writes). Called from bank 0 by weapon.s, so bank 0 is
 * mapped and proj_count_direct is a plain call (the same routine as proj_count, without the trampoline, so the cycles of part B's figures stay the gate's own). */
unsigned char __fastcall__ proj_count_direct(unsigned char id);
unsigned char __fastcall__ proj_active(unsigned char id)
{
    return (unsigned char)(cp_proj[id & CP_PROJ_MASK] + proj_count_direct(id));
}
void cp_before(void)
{
}
void cp_after(void)
{
}
void combat_probe(void)
{
    proj_init();
    for (;;) {
        cp_before();
        if (cp_op == 1) {
            wpn_new_game(cp_a);
        } else if (cp_op == 2) {
            wpn_death();
        } else if (cp_op == 3) {
            wpn_pickup_temp(cp_a, cp_b);
        } else if (cp_op == 4) {
            wpn_pickup_special(cp_a);
        } else if (cp_op == 5) {
            cp_r = wpn_select();
        } else if (cp_op == 6) {
            cp_r = wpn_aim(cp_a);
        } else if (cp_op == 7) {
            fire = wpn_try_fire(cp_a);
            cp_r = (unsigned char)fire;
            cp_aim = (unsigned char)(fire >> 8);
        } else if (cp_op == 8) {
            wpn_frame();
        } else if (cp_op == 9) {
            ability_grant(cp_a);
        } else if (cp_op == 10) {
            cp_r = wpn_seconds();
        } else if (cp_op == 11) {
            wpn_frame();
            cp_sel = 0;
            fire = WF_NONE;
            if (cp_b & 2) {
                cp_sel = wpn_select();
            }
            if (cp_b & 1) {
                fire = wpn_try_fire(cp_a);
            }
            cp_r = (unsigned char)fire;
            cp_aim = (unsigned char)(fire >> 8);
        } else if (cp_op == 12) {
            cp_r = ability_has(cp_a);
        } else if (cp_op == 13) {
            cp_r = wpn_timed();
        } else if (cp_op == 14) {
            proj_init();
        } else if (cp_op == 15) {
            cp_n = proj_spawn(cp_a, cp_b);
        } else if (cp_op == 16) {
            proj_update();
        } else if (cp_op == 17) {
            cp_r = proj_count(cp_a);
        } else if (cp_op == 18) {
            col_set_room(cp_a);
        } else if (cp_op == 19) {
            wpn_frame();
            fire = WF_NONE;
            cp_n = 0;
            if (cp_b & 1) {
                fire = wpn_try_fire(cp_a);
                if ((unsigned char)fire == WF_SHOT) {
                    cp_n = proj_spawn(wpn_fire_id, (unsigned char)(fire >> 8));
                }
            }
            cp_r = (unsigned char)fire;
            cp_aim = (unsigned char)(fire >> 8);
            proj_update();
        } else if (cp_op == 20) {
            cp_r = apply_player_damage_to_target(cp_a, cp_b, cp_src);
        } else if (cp_op == 21) {
            swing_step();
        } else if (cp_op == 22) {
            proj_hit_targets();
        } else if (cp_op == 23) {
            wpn_frame();
            fire = WF_NONE;
            cp_n = 0;
            if (cp_b & 1) {
                fire = wpn_try_fire(cp_a);
                if ((unsigned char)fire == WF_SHOT) {
                    cp_n = proj_spawn(wpn_fire_id, (unsigned char)(fire >> 8));
                }
            }
            cp_r = (unsigned char)fire;
            cp_aim = (unsigned char)(fire >> 8);
            swing_step();
            proj_update();
            proj_hit_targets();
        } else if (cp_op == 24) {
            fire = combat_frame(cp_a, (unsigned char)(cp_b & 1));
            cp_r = (unsigned char)fire;
            cp_aim = (unsigned char)(fire >> 8);
        } else if (cp_op == 25) {
            proj_draw();
        } else if (cp_op == 26) {
            enemy_pool_init();
        } else if (cp_op == 27) {
            cp_r = enemy_spawn(cp_a, cp_x, cp_y);
        } else if (cp_op == 28) {
            enemy_frame();
        } else if (cp_op == 29) {
            cp_r = enemy_set_state(cp_a, cp_b);
        } else if (cp_op == 30) {
            enemy_on_hit(cp_a);
        } else if (cp_op == 31) {
            cp_r = 0;
            if ((enemy_state[cp_a] >> LC_SHIFT) == LC_ACTIVE) {
                enemy_state[cp_a] = (unsigned char)((enemy_state[cp_a] & 0xE0) | (cp_b & BEHAVIOR_MASK));
                cp_r = 1;
            }
        } else if (cp_op == 32) {
            cp_r = enemy_walk(cp_a);
        } else if (cp_op == 33) {
            cp_r = eproj_spawn(cp_a, cp_b);
        } else if (cp_op == 34) {
            proj_draw_enemy();
        } else if (cp_op == 35) {
            enemy_random_set(cp_x);
        } else if (cp_op == 36) {
            cp_r = enemy_random_next();
        } else if (cp_op == 37) {
            enemy_random_room(cp_x, cp_a);
        } else if (cp_op == 38) {
            const unsigned char *d = room_dir + cp_a * 3;
            if (cp_b) {
                room_load(cp_a);                                /* the real load path (task 10.4 part E): reseeds, clears the pool and the queue, arms the placements */
            }
            cp_pbank = d[0];
            mmc3_set_r7(cp_pbank);
            cp_blob = *(const unsigned char *const *)(d + 1);   /* the blob address, little endian */
            cp_r = cp_blob[14];                                 /* the placement count */
            if (!cp_b) {
                spawn_room_load();
            }
        } else if (cp_op == 39) {
            mmc3_set_r7(cp_pbank);
            cp_r = spawn_frame(cp_a, cp_b, cp_blob);
#ifdef BOSS
        } else if (cp_op == 40) {
            boss_new_game();
        } else if (cp_op == 41) {
            cp_r = boss_spawn(cp_a, cp_x, cp_y, cp_b);
        } else if (cp_op == 42) {
            boss_frame();
        } else if (cp_op == 43) {
            cp_r = flag_get(cp_a);
        } else if (cp_op == 44) {
            flag_set(cp_a);
        } else if (cp_op == 45) {
            boss_defeat();
        } else if (cp_op == 46) {
            cp_r = boss_card_seen(cp_a);
        } else if (cp_op == 47) {
            boss_card_mark(cp_a);
#endif
#ifdef ITEMS
#ifdef GATES
        } else if (cp_op >= 48 && cp_op <= 55) {
#else
        } else if (cp_op >= 48 && cp_op <= 53) {
#endif
            item_probe_op();                                    /* task 11.3 part E: one banked call for the six Items operations (item.c, bank 6; with -D GATES also 54 and 55), which saves five stubs of the full fixed bank */
#endif
        }
        cp_op = 0;
        cp_after();
    }
}
#pragma rodata-name(pop)
#pragma code-name(pop)
#pragma bss-name(pop)
#endif /* COMBAT */
