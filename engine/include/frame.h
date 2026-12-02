#ifndef FRAME_H
#define FRAME_H
/* Frame loop: NMI handshake, lag flag and PPU update buffer (design 3.3, task 2.1).
 * The NMI code and the buffer flush are in engine/src/crt0.s and engine/src/frame.s. */

/* PPU update buffer: a ring of PPU_BUF_SIZE bytes holding entries of [len][addr hi][addr lo][len data bytes].
 * The main loop appends at ppu_tail, the NMI consumes at ppu_head. Only the NMI writes ppu_head and
 * only the main loop writes ppu_tail, so no lock is needed. */
#define PPU_BUF_SIZE        128
#define PPU_BUF_MASK        0x7F
#define PPU_ENTRY_MAX       32      /* most data bytes in one entry */
/* One cost unit is one data byte, about 18 CPU cycles in the flush loop. An entry costs its data bytes plus
 * PPU_ENTRY_OVERHEAD (about 100 cycles of loop setup). The budget is sized so that OAM DMA (513 cycles), the
 * flush and the register setup end inside the 2273 cycles of vblank; task 2.1 measures this. */
#define PPU_ENTRY_OVERHEAD  6
#define PPU_FLUSH_BUDGET    80
/* A Streaming column (room.h) is written before the generic entries and takes PPU_STREAM_COST of the budget units
 * (frame.s), so on a frame with a column the generic entries have 40 units. An entry of more than 34 data bytes
 * cannot fit then; with Camera speed 16 there is a column on every frame (task 2.4 guide, open items). */
#define PPU_STREAM_COST     40

extern unsigned char ppu_buf[PPU_BUF_SIZE];

extern volatile unsigned char lag_flag;        /* 1 if the latest NMI found the main loop still busy */
extern volatile unsigned char lag_count;       /* lag frames so far, saturates at 255 */
extern volatile unsigned char frame_ready;     /* set by the NMI once it has handed a frame over */
extern volatile unsigned char main_waiting;    /* set by wait_frame(): logic done, buffers consistent */
extern volatile unsigned char ppu_head;
extern volatile unsigned char ppu_tail;
extern volatile unsigned char ppu_last_bytes;  /* data bytes the latest NMI wrote to the PPU */
extern volatile unsigned char ppu_deferred;    /* NMIs that left entries in the buffer (wraps) */
extern unsigned char ppu_ctrl;                 /* shadows written by the NMI each frame */
extern unsigned char ppu_mask;
extern unsigned char scroll_x;
extern unsigned char scroll_y;
#pragma zpsym("lag_flag")
#pragma zpsym("lag_count")
#pragma zpsym("frame_ready")
#pragma zpsym("main_waiting")
#pragma zpsym("ppu_head")
#pragma zpsym("ppu_tail")
#pragma zpsym("ppu_last_bytes")
#pragma zpsym("ppu_deferred")
#pragma zpsym("ppu_ctrl")
#pragma zpsym("ppu_mask")
#pragma zpsym("scroll_x")
#pragma zpsym("scroll_y")

/* Read controller 1 (task 4.1): A = 0x80, B = 0x40, Select = 0x20, Start = 0x10, Up = 0x08, Down = 0x04, Left = 0x02, Right = 0x01. */
unsigned char pad_read(void);

/* Declare the logic of this frame finished and wait for the NMI to take the frame. */
void wait_frame(void);

/* Queue len (1..PPU_ENTRY_MAX) bytes for PPU address addr. Returns 1, or 0 if the buffer is full. */
unsigned char ppu_queue(unsigned int addr, const unsigned char *src, unsigned char len);
#endif
