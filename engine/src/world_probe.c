/* Test probe for the Camera and the Doorway and Door triggers (task 9.1). Built only with -D WORLD and entered only when the harness sets `viewer_probe` to 3
 * (viewer.c); the tour never runs it. Guide: docs/task-guides/task-09/9.1-room-load-camera-and-triggers.md. Test: test_harness/tests/test_world.py.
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
 *   - at wp_after() the script reads the results.
 * The stand-ins that the game supplies to the fade (fade.h): area_name (MEADOW for Area 0, CANYON for Area 1, AREA for any other) and ready_screen_step (wp_ready_calls counts
 * the calls; it asks for wp_ready_len more frames before it returns 0).
 * The script also puts hooks on the entry and the rts of the routines and counts the cycles between them.
 * Everything here is test code: variables in TESTBSS, code in TESTCODE, as in viewer.c, so the Engine figures of ram-budget.md leave it out. */
#ifdef WORLD
#pragma bss-name(push, "TESTBSS")
#pragma code-name(push, "TESTCODE")
#pragma rodata-name(push, "TESTRODATA")
#include "world.h"
#include "rload.h"
#include "frame.h"
#include "fade.h"
#include "rules.h"
#include "physics.h"

unsigned char wp_ready_len;     /* frames that the stand-in Ready_Screen asks for (task 9.3) */
unsigned char wp_ready_calls;   /* calls of ready_screen_step so far */
unsigned char wp_op;            /* the operation to run (see above) */
unsigned char wp_room;          /* the Room that operation 3 loads */
unsigned char wp_pad;           /* the buttons that operation 2 passes to triggers_test */
unsigned char wp_result;        /* what triggers_test, transition_begin or transition_step returned */
unsigned char wp_gameplay;      /* gameplay frames that operation 12 has run (task 9.4) */
unsigned char wp_frz[16];       /* stand-in for the Enemy, projectile and timer RAM, which does not exist yet: the gameplay frame adds 1 to each byte (task 9.4) */
unsigned char wp_hook_n;        /* hook_fire calls recorded so far; wp_hook_ev and wp_hook_room hold the first 8 */
unsigned char wp_hook_ev[8];
unsigned char wp_hook_room[8];
unsigned char wp_speed;         /* the Transition_Speed that operation 6 passes to transition_begin */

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
            unsigned char i;
            wp_result = transition_frame(wp_pad);
            if (wp_result == TF_GAMEPLAY) {
                ++wp_gameplay;
                for (i = 0; i < 16; ++i) {
                    ++wp_frz[i];
                }
            }
        } else if (wp_op == 13) {
            wp_result = transition_respawn();
        } else if (wp_op == 14) {
            wp_result = damage_player(1, 0, 0);
        }
        wp_op = 0;
        wp_after();
    }
}
#endif /* WORLD */
