#ifndef DEMO_H
#define DEMO_H
/* Demo build of the spike ROM (task 4.5; R49.11, R49.12, R50.2; design 9.3). The ROM that is copied to the flash cartridge for the
 * hardware gate. It runs with no harness: nothing writes its RAM, so it starts the Rooms itself, turns rendering on and cycles through
 * the split test, the Horizontal_Scrolling Room and the Vertical_Scrolling Room. Code: engine/src/demo.c. Guide:
 * docs/engineering-notes/task-04/4.5-hardware-test-kit.md. Only built with `-D DEMO` (build_spike(demo=True)). */
#define DEMO_MODES          3
#define DEMO_MODE_SPLIT     0       /* the split test: the 2.3 picture, the Playfield scrolls sideways */
#define DEMO_MODE_HORIZONTAL 1      /* the Horizontal_Scrolling spike Room */
#define DEMO_MODE_VERTICAL  2       /* the Vertical_Scrolling spike Room */
/* HUD font Tiles (engine/src/demo_font.inc has the same numbers; a host test compares them). */
#define DEMO_TILE_DIGIT     0x10
#define DEMO_TILE_LETTER    0x20
/* Read by the tests, never written by them. */
extern unsigned char demo_mode;         /* 0 to 2, set at the start of a switch */
extern unsigned char demo_manual;       /* 1: the controller drives the Room (a direction was pressed) */
extern unsigned char demo_paused;       /* 1: the timed sweep is paused (A in the timed sweep) */
extern unsigned char demo_loading;      /* 1 from the start of a mode switch until the first picture of the new mode */
extern unsigned char demo_pad;          /* the controller byte read in this frame */
extern unsigned char demo_cycles;       /* completed passes through the three modes, 0 to 99 */
extern unsigned char demo_switches;     /* mode switches done (wraps) */
extern unsigned int  demo_frames;       /* frames since boot (wraps at 65536), the counter in the HUD_Band */
extern unsigned int  demo_mode_frames;  /* frames since the first picture of this mode */
/* Never returns. */
void demo_run(void);
#endif
