/* Test probe for the Camera and the Doorway and Door triggers (task 9.1). Built only with -D WORLD and entered only when the harness sets `viewer_probe` to 3
 * (viewer.c); the tour never runs it. Guide: docs/engineering-notes/task-09/9.1-room-load-camera-and-triggers.md. Test: test_harness/tests/test_world.py.
 *
 * The harness script drives it with exec hooks and no frame wait (the loop runs as fast as the emulator does):
 *   - at wp_before() it writes the inputs (the Player state in ph_*, the Camera state, the pad in wp_pad) and the operation in wp_op;
 *   - the loop runs the operation once and clears wp_op:
 *       1  camera_update()
 *       2  triggers_test(wp_pad)
 *       3  room_load(wp_room)
 *       4  camera_start()
 *       5  camera_update(), then wait_frame(): the NMI flushes the queued entry, so the nametables are the ones of a real frame
 *       6  transition_begin(wp_speed) (task 9.2); wp_result = TX_STARTED or TX_REFUSED
 *       7  transition_step(); wp_result = 1 while the transition goes on, 0 on the frame that completes it
 *       8  wait_frame(): the NMI writes the frame that op 7 staged
 *       9  fade_begin() (task 9.3); wp_result = FD_STARTED or FD_REFUSED
 *      10  fade_step(); wp_result = 1 while the fade goes on, 0 on the frame that completes it
 *      11  fade_begin_respawn(); wp_result = FD_STARTED or FD_REFUSED
 *      12  wp_result = transition_frame(wp_pad) (task 9.4); on TF_GAMEPLAY the stand-in gameplay frame runs (wp_gameplay counts it, wp_frz is updated)
 *      13  wp_result = transition_respawn()
 *      14  wp_result = damage_player(1, 0, 0): the stand-in for any damage source during a transition (R14.5)
 *   With -D COMBAT as well (the combined ROM, --combat-world, task 10.5 part C2c; combat_probe.c is not linked, wp_frz does not exist) operation 12's gameplay frame instead sets cam_x or vcam_y
 *   from rl_cam and rl_type, then runs enemy_frame(), spawn_frame(wp_margin, wp_max, rl_blob) and combat_frame(wp_pad, 0); and these operations exist (wp_a, wp_b, wp_x, wp_y are the arguments):
 *      15  enemy_pool_init()
 *      16  wp_result = enemy_spawn(wp_a, wp_x, wp_y)       (ENEMY_NONE when no entry is free)
 *      17  enemy_on_hit(wp_a)
 *      18  wp_result = eproj_spawn(wp_a, wp_b)             (Enemy wp_a fires in Aim_Direction wp_b)
 *      19  enemy_frame()
 *      20  wp_result = spawn_frame(wp_margin, wp_max, rl_blob)
 *      21  wp_n frames of the Player under the attack path (task 10.6 part E, the grapple): each frame press = the B button is held in wp_pad and was not in ph_prev, then physics_step(wp_pad), then
 *          combat_frame(wp_pad, press) (which starts the grapple on WF_UTILITY and steps the pull); wp_result = the low byte of the last combat_frame result. The Player state (ph_*), the Room (op 3),
 *          ability_mask and wpn_sel are the harness's inputs; cam_x and vcam_y stay as the harness leaves them (0).
 *   - at wp_after() the script reads the results.
 * The stand-ins that the game supplies to the fade (fade.h): area_name (MEADOW for Area 0, CANYON for Area 1, AREA for any other) and ready_screen_step (wp_ready_calls counts
 * the calls; it asks for wp_ready_len more frames before it returns 0).
 * The script also puts hooks on the entry and the rts of the routines and counts the cycles between them.
 * Everything here is test code: variables in TESTBSS, code in TESTCODE, as in viewer.c, so the Engine figures of ram-budget.md leave it out. */
#ifdef WORLD
#pragma bss-name(push, "TESTBSS")
#pragma code-name(push, "TESTCODE")
#pragma rodata-name(push, "TESTRODATA")
#ifdef COMBAT
#include "config_generated.h"
#undef ROOM_COUNT                  /* rload.h reads the Room count from room_dir, as in rload.c */
#include "enemy.h"
#include "combat.h"
#endif
#include "world.h"
#include "rload.h"
#include "frame.h"
#include "fade.h"
#include "rules.h"
#include "physics.h"
#ifdef COMBAT
#include "enemy.h"
#include "combat.h"
#endif

unsigned char wp_ready_len;     /* frames that the stand-in Ready_Screen asks for (task 9.3) */
unsigned char wp_ready_calls;   /* calls of ready_screen_step so far */
unsigned char wp_op;            /* the operation to run (see above) */
unsigned char wp_room;          /* the Room that operation 3 loads */
unsigned char wp_pad;           /* the buttons that operation 2 passes to triggers_test */
unsigned char wp_result;        /* what triggers_test, transition_begin or transition_step returned */
unsigned char wp_gameplay;      /* gameplay frames that operation 12 has run (task 9.4) */
#ifndef COMBAT
unsigned char wp_frz[16];       /* stand-in for the Enemy, projectile and timer RAM, which does not exist yet: the gameplay frame adds 1 to each byte (task 9.4) */
#endif
unsigned char wp_hook_n;        /* hook_fire calls recorded so far; wp_hook_ev and wp_hook_room hold the first 8 */
unsigned char wp_hook_ev[8];
unsigned char wp_hook_room[8];
unsigned char wp_speed;         /* the Transition_Speed that operation 6 passes to transition_begin */
#ifdef COMBAT
/* Task 10.5 part C2a: the stand-ins that combat_probe.c supplies in the combat ROM and that the combined ROM (--combat-world) does not link (the Camera_View, the Main_Weapon row, the Boss_Vulnerable_Flag
 * and the projectile count of the gate). Part C2c adds the probe operations that use them. */
unsigned char wpn_main;
unsigned int cam_x;
unsigned int vcam_y;
unsigned char tgt_boss_vuln;
unsigned char wp_a;             /* the arguments of operations 16 to 18 (Enemy definition or entry, Aim_Direction) */
unsigned char wp_b;
unsigned char wp_n;             /* the frame count of operation 21 */
unsigned int wp_x;              /* the origin of operation 16, in Room pixels */
unsigned int wp_y;
unsigned char wp_margin;        /* the Spawn_Margin in Metatiles and the Max_Spawns_Per_Frame that the gameplay frame (operation 12) and operation 20 pass to spawn_frame */
unsigned char wp_max;
unsigned char __fastcall__ proj_count_direct(unsigned char id);
unsigned char __fastcall__ proj_active(unsigned char id)
{
    return proj_count_direct(id);
}
#endif

static const unsigned char name_meadow[] = "MEADOW";
static const unsigned char name_canyon[] = "CANYON";
static const unsigned char name_other[] = "AREA";

const unsigned char *area_name(unsigned char area)
{
    return (area == 0) ? name_meadow : (area == 1) ? name_canyon : name_other;
}

unsigned char ready_screen_step(void)
{
    ++wp_ready_calls;
    if (wp_ready_len != 0) {
        --wp_ready_len;
        return 1;
    }
    return 0;
}

/* Stand-in for the Game_Hooks of task 13.6: records the call order */
void hook_fire(unsigned char event, unsigned char room)
{
    if (wp_hook_n < 8) {
        wp_hook_ev[wp_hook_n] = event;
        wp_hook_room[wp_hook_n] = room;
    }
    ++wp_hook_n;
}

void wp_before(void)
{
}

void wp_after(void)
{
}

void world_probe(void)
{
    for (;;) {
        wp_before();
        if (wp_op == 1) {
            camera_update();
        } else if (wp_op == 2) {
            wp_result = triggers_test(wp_pad);
        } else if (wp_op == 3) {
            room_load(wp_room);
        } else if (wp_op == 4) {
            camera_start();
        } else if (wp_op == 5) {
            camera_update();
            wait_frame();
        } else if (wp_op == 6) {
            wp_result = transition_begin(wp_speed);
        } else if (wp_op == 7) {
            wp_result = transition_step();
        } else if (wp_op == 8) {
            wait_frame();
        } else if (wp_op == 9) {
            wp_result = fade_begin();
        } else if (wp_op == 10) {
            wp_result = fade_step();
        } else if (wp_op == 11) {
            wp_result = fade_begin_respawn();
        } else if (wp_op == 12) {
#ifndef COMBAT
            unsigned char i;
#endif
            wp_result = transition_frame(wp_pad);
            if (wp_result == TF_GAMEPLAY) {
                ++wp_gameplay;
#ifdef COMBAT
                if (rl_type == RL_VERTICAL) {
                    vcam_y = rl_cam;
                } else {
                    cam_x = rl_cam;
                }
                enemy_frame();
                spawn_frame(wp_margin, wp_max, rl_blob);
                combat_frame(wp_pad, 0);
#else
                for (i = 0; i < 16; ++i) {
                    ++wp_frz[i];
                }
#endif
            }
        } else if (wp_op == 13) {
            wp_result = transition_respawn();
        } else if (wp_op == 14) {
            wp_result = damage_player(1, 0, 0);
#ifdef COMBAT
        } else if (wp_op == 15) {
            enemy_pool_init();
        } else if (wp_op == 16) {
            wp_result = enemy_spawn(wp_a, wp_x, wp_y);
        } else if (wp_op == 17) {
            enemy_on_hit(wp_a);
        } else if (wp_op == 18) {
            wp_result = eproj_spawn(wp_a, wp_b);
        } else if (wp_op == 19) {
            enemy_frame();
        } else if (wp_op == 20) {
            wp_result = spawn_frame(wp_margin, wp_max, rl_blob);
        } else if (wp_op == 21) {
            unsigned char i;
            for (i = wp_n; i != 0; --i) {
                unsigned char press = wp_pad & ~ph_prev & PH_PAD_B;
                physics_step(wp_pad);
                wp_result = (unsigned char)combat_frame(wp_pad, press);
            }
#endif
        }
        wp_op = 0;
        wp_after();
    }
}
#endif /* WORLD */
