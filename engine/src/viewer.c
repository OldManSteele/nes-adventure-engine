/* View-only ROM (task 7.9). Built only with -D VIEWER, see build_tool/nesbuild/rom.py. Guide: docs/engineering-notes/task-07/7.9-view-only-rom.md.
 * R1.3, R2.2, R2.3, R5.3, R5.4, R9.1, R14.20; design 2.2, 2.3, 2.4.
 *
 * Part A: boots on the MMC3 (crt0.s), HUD_Band, Area palettes. Part C: the tour. The ROM loads Room 0 (rload.c) and then walks through the Rooms by
 * itself, in Room index order, and returns to Room 0 after the last one:
 *   a Horizontal_Scrolling or Vertical_Scrolling Room: TOUR_HOLD frames of the first screen, then the Camera scrolls to the end of the Room at
 *     SCROLL_SPEED pixels a frame (Streaming keeps up), then TOUR_HOLD frames of the last screen;
 *   a Non_Scrolling Room: NON_SCROLLING_HOLD frames;
 *   then a Direct_Load of the next Room (R14.20): a hard cut, no Transition_Scroll and no Fade_Transition (those are tasks 9.2 and 9.3).
 * START pauses and unpauses the tour. SELECT skips to the next Room at once. There is no Player, no Enemy, no collision and no sound (audio_init is
 * never called, so the NMI skips the Sound_Engine).
 *
 * The harness reads viewer_state (1 once the picture is on), viewer_frames (frames run by the main loop), viewer_paused and viewer_phase by symbol.
 *
 * Everything in this file is test or viewer code: its variables go to TESTBSS and its code to TESTCODE, as in demo.c, so that the Engine
 * figures of ram-budget.md leave it out. The pragmas stay in force to the end of the file. */
#ifdef VIEWER
#pragma bss-name(push, "TESTBSS")
#pragma code-name(push, "TESTCODE")
#pragma rodata-name(push, "TESTRODATA")
#include "frame.h"
#include "split.h"
#include "rload.h"
#include "ppu.h"
#include "physics.h"

#define PAD_SELECT          0x20
#define PAD_START           0x10
#define SCROLL_SPEED        1       /* pixels a frame: the Camera crosses a 16 pixel boundary every 16th frame, so Streaming always keeps up */
#define TOUR_HOLD           60      /* frames of the first screen and of the last screen of a scrolling Room */
#define NON_SCROLLING_HOLD  300     /* frames of a Non_Scrolling Room */
#define PHASE_START         0       /* showing the first screen */
#define PHASE_SCROLL        1       /* the Camera is moving */
#define PHASE_END           2       /* showing the last screen */

unsigned char viewer_state;         /* 0 while booting, 1 once the picture is on */
unsigned int  viewer_frames;        /* frames run by the main loop since the picture came on */
unsigned char viewer_probe;         /* the harness sets it to 1 to run the Metatile lookup probe (lookup_probe.c, task 8.1) or to 2 to run the Physics_Step probe
                                     * (physics_probe.s, task 8.2) instead of the tour */
unsigned char viewer_paused;        /* 1 while START has paused the tour */
unsigned char viewer_phase;         /* PHASE_* of a scrolling Room */
#ifndef FLOW
static unsigned int hold;           /* frames spent in the current phase */
#endif

void lookup_probe(void);            /* lookup_probe.c: never returns */
#ifdef WORLD
void world_probe(void);             /* world_probe.c (task 9.1): never returns */
#endif

#ifdef FLOW
void flow_demo(void);               /* world_probe.c (task 12.4 part B): the free-running game flow; returns when the harness sets viewer_probe */
#endif
#ifdef COMBAT
void combat_probe(void);            /* combat_probe.c (task 10.1 part B): never returns */
#endif
#ifndef FLOW
static void next_room(void)
{
    unsigned char next = rl_index + 1;
    if (next >= ROOM_COUNT) {
        next = 0;
    }
    room_load(next);
    viewer_phase = PHASE_START;
    hold = 0;
}

/* One frame of the tour. */
static void tour_step(void)
{
    if (rl_type == RL_NON_SCROLLING) {
        if (++hold >= NON_SCROLLING_HOLD) {
            next_room();
        }
    } else if (viewer_phase == PHASE_START) {
        if (++hold >= TOUR_HOLD) {
            viewer_phase = PHASE_SCROLL;
        }
    } else if (viewer_phase == PHASE_SCROLL) {
        room_scroll_forward(SCROLL_SPEED);
        if (room_at_end()) {
            viewer_phase = PHASE_END;
            hold = 0;
        }
    } else if (++hold >= TOUR_HOLD) {
        next_room();
    }
}

#endif
void main(void)
{
#ifndef FLOW
    unsigned char pad;
    unsigned char last = 0;
    unsigned char pressed;
#endif

    ppu_mask = 0;                       /* rendering stays off until the picture is ready */
    wait_frame();
    room_load(0);
    wait_frame();                       /* 2026-12: room_load turns the NMI on at its end; the boot work that followed it ran into the next vblank (a lag frame since task 30). One handover first */
    viewer_state = 1;
#ifdef FLOW
    flow_demo();                        /* task 12.4 part B: the --flow ROM runs the game flow (title, Ready_Screen, play, death) with the controller until the harness sets viewer_probe (world_probe.c), */
    world_probe();                      /* then the harness probe; the tour and the other probes are left out of this ROM (its fixed bank is full) */
#else
    for (;;) {
        if (viewer_probe == 1) {
            lookup_probe();
        } else if (viewer_probe == 2) {
#ifndef COMBAT                          /* the combat ROM leaves the physics probe out (rom.py): its test RAM does not fit with the projectile pool */
            physics_probe();
#endif
#ifdef WORLD
        } else if (viewer_probe == 3) {
            world_probe();
#endif
#if defined(COMBAT) && !defined(WORLD)
        } else if (viewer_probe == 4) {
            combat_probe();
#endif
        }
        pad = pad_read();
        pressed = pad & (unsigned char)~last;       /* buttons that went down this frame */
        last = pad;
        if (pressed & PAD_START) {
            viewer_paused ^= 1;
        }
        if (pressed & PAD_SELECT) {
            next_room();
        } else if (!viewer_paused) {
            tour_step();
        }
        wait_frame();
        ++viewer_frames;
    }
#endif
}
#endif /* VIEWER */
