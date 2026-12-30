/* The Player physics constants that the Physics_Step reads (task 8.2; R15, R17; design 5.1, 5.15). They are in code bank 0, beside the code that reads
 * them (physics.s), so they take no space in the fixed bank and no RAM. The values come from config_generated.h (the Build_Tool, R15.4); a project
 * without a physics file gets zeros here and no usable Player (the Build_Tool reports the missing fields, codegen.py). Layout, in 16 bit words,
 * low byte first (physics.s has the offsets): walking speed, terminal fall velocity, Gravity, Initial_Jump_Velocity, released-jump Gravity, ground
 * acceleration, ground deceleration, air acceleration (task 8.3). The frame counts follow as single bytes: Drop_Through, Coyote_Time, Jump_Buffer,
 * landing-animation duration (task 8.3). Task 8.5 adds the Player_Knockback velocities and duration and the invincibility frames. */
#include "config_generated.h"
#include "oam.h"
#include "pool.h"
/* R30.3: the Sprite_Budget categories add up to at most the 64 OAM entries. A typedef generates no code; every generated ROM compiles this file. */
STATIC_ASSERT_LE(SPRITE_BUDGET_TOTAL, OAM_SPRITES, sprite_budget_total_at_most_64);
#ifndef PHYS_WALKING_SPEED
#define PHYS_WALKING_SPEED 0
#define PHYS_TERMINAL_FALL_VELOCITY 0
#define PHYS_GRAVITY 0
#define PHYS_INITIAL_JUMP_VELOCITY 0
#define PHYS_RELEASE_GRAVITY 0
#define PHYS_DROP_THROUGH_FRAMES 0
#define PHYS_GROUND_ACCELERATION 0
#define PHYS_GROUND_DECELERATION 0
#define PHYS_AIR_ACCELERATION 0
#define PHYS_COYOTE_FRAMES 0
#define PHYS_JUMP_BUFFER_FRAMES 0
#define PHYS_KNOCKBACK_X 0
#define PHYS_KNOCKBACK_Y 0
#define PHYS_KNOCKBACK_FRAMES 0
#endif
#ifndef CFG_LANDING_FRAMES
#define CFG_LANDING_FRAMES 0
#endif
#ifndef CFG_INVINCIBILITY_FRAMES
#define CFG_INVINCIBILITY_FRAMES 0                      /* physics.yaml gives none: no invincibility frames (R19.2 names the Game_Config value; the Schema has no default) */
#endif
#if CFG_INVINCIBILITY_FRAMES > 255
#error "invincibility_frames above 255 does not fit the one byte counter (the range check of R19.2 and R19.4 is task 7.1's)"
#endif
#pragma rodata-name(push, "BANK0")
const unsigned int phys_cfg[8] = {PHYS_WALKING_SPEED, PHYS_TERMINAL_FALL_VELOCITY, PHYS_GRAVITY, PHYS_INITIAL_JUMP_VELOCITY, PHYS_RELEASE_GRAVITY,
                                  PHYS_GROUND_ACCELERATION, PHYS_GROUND_DECELERATION, PHYS_AIR_ACCELERATION};
const unsigned char phys_cfg_drop = PHYS_DROP_THROUGH_FRAMES;       /* Drop_Through duration in frames (R15.5: 2 to 30) */
const unsigned char phys_cfg_coyote = PHYS_COYOTE_FRAMES;           /* Coyote_Time in frames (0 to 15) */
const unsigned char phys_cfg_buffer = PHYS_JUMP_BUFFER_FRAMES;      /* Jump_Buffer in frames (0 to 15) */
const unsigned char phys_cfg_land = CFG_LANDING_FRAMES;             /* landing-animation duration in frames (R16.9) */
const unsigned int phys_cfg_kbx = PHYS_KNOCKBACK_X;                 /* Player_Knockback horizontal velocity, positive, Fixed_Point_8_8 (R19.1; task 8.5) */
const unsigned int phys_cfg_kby = PHYS_KNOCKBACK_Y;                 /* Player_Knockback vertical velocity, positive = upward, Fixed_Point_8_8 */
const unsigned char phys_cfg_kbframes = PHYS_KNOCKBACK_FRAMES;      /* Player_Knockback duration in frames (R19.1, 0 to 60) */
const unsigned char phys_cfg_inv = CFG_INVINCIBILITY_FRAMES;        /* invincibility frames after damage (R19.2) */
#ifdef SLIDE
const unsigned char phys_cfg_slide_frames = SLIDE_FRAMES;           /* task 13A.9: the timed part of the slide in steps (the `slide` Ability's frames) */
const unsigned int phys_cfg_slide_speed = SLIDE_SPEED;              /* the slide speed, Fixed_Point_8_8, positive */
const unsigned char phys_cfg_slide_h = SLIDE_HEIGHT;                /* the height of the low hitbox in pixels (below the standing height: the Build_Tool checks it) */
#endif
#ifdef LEVITATE
const unsigned char phys_cfg_lev_frames = LEVITATE_FRAMES;          /* task 28.8: the hover duration in steps (the `levitate` Ability's frames, 1 to 255) */
#endif
#pragma rodata-name(pop)
#ifdef LADDER
#pragma rodata-name(push, "BANK6")
const unsigned int phys_cfg_climb[2] = {PHYS_CLIMB_UP_SPEED, PHYS_CLIMB_DOWN_SPEED};   /* task 18.3: the climb up and down speeds, Fixed_Point_8_8, positive (R20.4); code bank 6, beside ladder_a.s */
#pragma rodata-name(pop)
#endif
