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
 *   With -D FLOW as well (task 12.4, `build --flow`) only these operations exist (the fixed bank of that ROM is full): 3, 8, 31 wp_result = flow_probe(wp_a): wp_a 0xFF is flow_start_game() (a New Game, then the fade to rs_room/rs_x/rs_y with the Ready_Screen), 0xFE flow_title() (the title), another value applies that Item (item_apply); 32 wp_result = flow_frame(wp_pad), then wait_frame(). flow_demo (below) is the free-running ROM until the harness sets viewer_probe.
 *   With -D GATES as well: 22  gate_update() (task 11.4 part D; the harness has written ability_mask), which queues the picture of a gate whose state changed.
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
#ifdef GATES
#include "item.h"
#endif
#ifdef FLOW
#include "flow.h"
#include "oam.h"
#include "mmc3.h"
#ifdef FLOW_SOUND
#include "audio.h"
#include "audio_events.h"      /* generated: AUDIO_SONG_TITLE, AUDIO_SONG_READY, AUDIO_SONG_OVER */
#include "tour_music.h"        /* generated: TOUR_SONG_INTRO, TOUR_SFX_DEATH, tour_area_song() */
#endif
#endif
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

/* Stand-in for the Game_Hooks of task 13.6: records the call order (not in a --hooks ROM: rules.h maps hook_fire to the real dispatcher) */
#ifndef HOOKS
void hook_fire(unsigned char event, unsigned char room)
{
    if (wp_hook_n < 8) {
        wp_hook_ev[wp_hook_n] = event;
        wp_hook_room[wp_hook_n] = room;
    }
    ++wp_hook_n;
}

#endif
#ifdef FLOW
/* Task 12.4 part B: the free-running --flow ROM (Mesen and the cartridge; viewer.c calls it before world_probe). Until the harness sets viewer_probe: 9 frames of the Room that viewer.c loaded, then the title
 * (flow_title), then once a frame flow_frame with the controller. While the flow plays (FL_PLAY) the frame is the gameplay frame of the tour without combat: transition_frame, the Physics_Step, the Camera
 * and the Doorway and Door test, and the Player drawn as Sprites of the solid Tile 1 over its hitbox. SELECT is the stand-in death (this ROM has no hazard the Player can touch). */
extern const unsigned char sprite_table[];
extern const unsigned char sprite_table_bank;
#pragma zpsym("sprite_table_bank")
extern unsigned char viewer_probe;
#ifdef FLOW_SOUND
/* Task 13.4 part E (R51.1 to R51.3, R51.16, R46.1; docs/spec-proposals/audio-13-4.md): the music requests of fade.c and flow.c (fade.h) as Sound_Engine requests, once a frame after flow_frame. MU_TITLE starts the title
 * song once (flow.c asks once for the title and the Story_Scroll, so it plays on), MU_READY and MU_OVER their jingles, MU_AREA the Area song at the first fade-in frame, MU_STOP the silence of the black screen,
 * and MU_DEATH the death effect (the sound `death` of audio.yaml on stream 0). The sound events with priorities (-D SOUND_EVENTS, sound.inc and the hooks of physics.s, weapon.s and grapple.s) do not fit this ROM: its banks 0 and 4 have 31 and 13
 * bytes free and the hooks and the event half need 75 and 11 more, so the effect is a plain request. */
static unsigned char fm_done;                   /* mu_seq as of the last request handled */
static void flow_music(void)
{
    if (mu_seq == fm_done) {
        return;
    }
    fm_done = mu_seq;
    switch (mu_req) {
    case MU_STOP:
        AUDIO_STOP_MUSIC();
        break;
    case MU_JINGLE:
        AUDIO_PLAY_MUSIC(TOUR_SONG_INTRO);
        break;
    case MU_AREA:
        AUDIO_PLAY_MUSIC(tour_area_song(mu_area));
        break;
    case MU_TITLE:
        AUDIO_PLAY_MUSIC(AUDIO_SONG_TITLE);
        break;
    case MU_READY:
        AUDIO_PLAY_MUSIC(AUDIO_SONG_READY);
        break;
    case MU_OVER:
        AUDIO_PLAY_MUSIC(AUDIO_SONG_OVER);
        break;
    case MU_DEATH:
        AUDIO_PLAY_SFX(TOUR_SFX_DEATH, AUDIO_SFX_STREAM0);
        break;
    default:
        break;
    }
}
#endif
void flow_demo(void)
{
    static unsigned char n, pad, i, x, y, ph, sx, sy;     /* static: smaller code in the full fixed bank */
    static const unsigned char *e;
    mmc3_set_r7((unsigned char)(unsigned)&sprite_table_bank);          /* the Player_Hitbox from the Player's sprite_table entry (playtest.c load_hitbox; bytes 6 to 9) */
    e = sprite_table + *(const unsigned int *)(sprite_table + 1 + 2 * PLAYER_SPRITE);
    ph_hbw = e[6];
    ph_hbh = e[7];
    ph_hbx = e[8];
    ph_hby = e[9];
#ifdef FLOW_SOUND
    audio_init();                       /* the converted tracks of audio.yaml (bank 5); song 0 plays until the title music starts */
#endif
    while (viewer_probe == 0) {
        pad = pad_read();
        if (n < 9) {
            if (++n == 9) {
                flow_title();
            }
        } else {
            ph = flow_frame(pad);
            oam_clear();
            if (ph == FL_PLAY) {
                if (pad & PH_PAD_SELECT) {
                    ph_state = PH_ST_DEAD;
                }
                if (transition_frame(pad) == TF_GAMEPLAY && ph_state != PH_ST_DEAD) {
                    physics_step(pad);
                    camera_update();
                    (void)triggers_test(pad);
                }
            }
            if (ph <= FL_DEATH && tf_mode != TF_M_FADE) {   /* 8-bit screen position: the Camera keeps the Player on the screen */
                sx = (unsigned char)(ph_x[1] + ph_hbx);
                sy = (unsigned char)(ph_y[1] + ph_hby + 31);
                if (rl_type == RL_VERTICAL) {
                    sy -= (unsigned char)rl_cam;
                } else {
                    sx -= (unsigned char)rl_cam;
                }
                i = 0;
                for (y = 0; y < ph_hbh; y += 8) {
                    for (x = 0; x < ph_hbw; x += 8) {
                        oam_buf[i] = (unsigned char)(sy + y);
                        oam_buf[i + 1] = 1;
                        oam_buf[i + 2] = ph_state == PH_ST_DEAD;
                        oam_buf[i + 3] = (unsigned char)(sx + x);
                        i += 4;
                    }
                }
            }
        }
#ifdef FLOW_SOUND
        flow_music();
#endif
#ifndef FLOW_SOUND                      /* the flow music ROM has no RAM byte for the timer */
        anim_tick();                    /* task 13A.13: the Tile_Animation, once a pass (held by a pause) */
#endif
        wait_frame();
    }
}
#endif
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
#ifdef FLOW
        if (wp_op == 3) {                       /* task 12.4 part B: the --flow ROM keeps only the operations of test_flow.py (its fixed bank is full; the other ROMs keep the whole list below) */
            room_load(wp_room);
        } else if (wp_op == 8) {
            wait_frame();
        } else if (wp_op == 31) {
            wp_result = flow_probe(wp_a);       /* task 12.4, the game flow (flow.c): wp_a 0xFF is a New Game (flow_start_game: flow_new_game, then the Ready_Screen and the Direct_Load of rs_room, rs_x and rs_y, which the harness sets first),
                                                   0xFE the title (flow_title), any other value is the Item whose effect item_apply applies (the extra life Item of the cap test) */
        } else if (wp_op == 32) {
            wp_result = flow_frame(wp_pad);     /* one flow frame, then the frame is shown (the PPU queue is flushed) */
            wait_frame();
#else
        if (wp_op == 1) {
            camera_update();
        } else if (wp_op == 2) {
            wp_result = triggers_test(wp_pad);
#ifdef GATES
            if (wp_result == TR_LOCKED) {
                gate_blocked();                 /* task 11.4 part D (R11.25): the blocked sound */
            }
#endif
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
#ifdef GATES
        } else if (wp_op == 22) {
            gate_update();                      /* task 11.4 part D: the gate states of the Ability_Mask the harness wrote (the call item_apply makes on the frame of a grant) */
#endif
#endif
#endif
        }
        wp_op = 0;
        wp_after();
    }
}
#endif /* WORLD */
