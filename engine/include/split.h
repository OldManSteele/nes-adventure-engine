#ifndef SPLIT_H
#define SPLIT_H
/* Scroll_Split: HUD on top, Playfield below, switched by the MMC3 scanline IRQ (R45.10 to R45.12, design 4.2).
 * The code is in engine/src/split.s. One frame:
 *   NMI: latches the Camera, sets scroll (0, 0), the HUD bank in R0, and loads, reloads and enables the IRQ.
 *   IRQ: scanline SPLIT_IRQ_LINE. Acknowledges, waits for the horizontal blank of the last HUD scanline, then
 *        writes the Playfield scroll and the Area bank in R0. */

#define SPLIT_HUD_LINES       32    /* HUD_Band: nametable rows 0 to 3 */
#define SPLIT_LAST_HUD_LINE   31
#define SPLIT_IRQ_LINE        30    /* the IRQ is requested one scanline early; the handler waits for the blank */
#define SPLIT_HUD_R0          0     /* HUD CHR bank in R0: 128 background tiles ($00-$7F). R1 stays on the Area bank. */

/* The Camera as the Playfield scroll position. camera_y is the PPU Y scroll of the first Playfield scanline:
 * 32 for a horizontal Room (nametable row 4). camera_nt (0 to 3) is the base nametable. The NMI copies all three
 * once per frame, so the main loop may change them at any time and the change shows on the next frame. */
extern unsigned char camera_x;
extern unsigned char camera_y;
extern unsigned char camera_nt;
/* Area CHR banks (2 KB banks, numbers in 1 KB units, so even values). area_r1 is written by the NMI and holds for
 * the whole frame; area_r0 is written by the IRQ for the Playfield. */
extern unsigned char area_r0;
extern unsigned char area_r1;
/* Non-zero once split_setup() has run: the NMI then runs the split every frame. */
extern unsigned char split_enable;
/* Number of IRQs handled (wraps). */
extern unsigned char irq_count;
#pragma zpsym("camera_x")
#pragma zpsym("camera_y")
#pragma zpsym("camera_nt")
#pragma zpsym("area_r0")
#pragma zpsym("area_r1")
#pragma zpsym("split_enable")
#pragma zpsym("irq_count")

/* Spike only: loads the test palette and nametables with rendering off, sets the Camera to (0, 32) and the
 * default constants, turns rendering on and starts the split. Call once from the main loop. */
void split_setup(void);
/* Second half of split_setup(): default constants and Area banks, split on, rendering on, NMI on, interrupts enabled.
 * The caller has loaded the nametables and set the Camera (the Room load of task 2.4 does). */
void split_start(void);
#endif
