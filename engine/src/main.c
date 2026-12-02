/* Milestone 1 spike: exercises the bank layout. The harness reads these variables by symbol. */
#include "spike.h"
#include "frame.h"
#include "oam.h"
#include "split.h"
#include "room.h"
#include "audio.h"

extern unsigned char nmi_frames;
extern unsigned char nmi_flag;
extern unsigned char nmi_errors;
#pragma zpsym("nmi_frames")
#pragma zpsym("nmi_flag")
#pragma zpsym("nmi_errors")

#define WIN8000 (*(volatile unsigned char *)0x8000)
#define WINA000 (*(volatile unsigned char *)0xA000)

unsigned char t_ret0;           /* bank0_add(41) -> 42 */
unsigned int  t_ret2;           /* bank2_mix(0x1234) -> 0x486E */
unsigned char t_ret0b;          /* bank0_add(1) while bank 2 is mapped -> 2 */
unsigned char t_r6_before;
unsigned char t_r6_after;
unsigned char t_r6_after2;      /* must be 2: the previous bank is restored */
unsigned char t_r6_in0;
unsigned char t_r6_in2;
unsigned char t_sig_in0;        /* signature read at $8000 while bank0_add ran (hardware view) */
unsigned char t_data3;          /* first table byte of bank 3, read with R7 = 3 */
unsigned char t_done;
unsigned int  t_iters;          /* stress loop iterations */
unsigned char t_errors;         /* stress loop mismatches between expected and mapped bank */

/* Frame loop test controls (task 2.1). The harness writes these. The ROM starts in the bank stress loop
 * and enters the frame loop when t_frame_mode becomes non-zero. */
volatile unsigned char t_frame_mode;
volatile unsigned int  t_delay;         /* busy-wait iterations added to every frame's logic */
volatile unsigned char t_q_req;         /* number of PPU writes to queue in the next frame */
volatile unsigned char t_q_len;         /* data bytes per write, 1 to 16; 0 means 16 */
unsigned char t_q_queued;               /* how many of them the buffer accepted */
volatile unsigned char t_oam_clear;     /* non-zero: call oam_clear() in the next frame (task 2.2) */
volatile unsigned char t_split_mode;    /* non-zero: start the Scroll_Split when the frame loop starts (task 2.3) */
volatile unsigned char t_room_mode;     /* 1: load the Horizontal_Scrolling spike Room (task 2.4), 2: the Vertical_Scrolling spike Room (task 2.5) */
volatile unsigned char t_ring_origin;   /* slot of Room row 0 in the vertical Room, 0 to 27 */
volatile unsigned int  t_room_start;    /* Player start position in the Room, pixels */
volatile signed char   t_player_dx;     /* Player movement requested for the next frame, pixels (limited to 16) */
volatile unsigned char t_pad_mode;      /* non-zero: read controller 1 once per frame (task 4.1) */
unsigned char t_pad;                    /* the latest controller 1 byte, see pad_read() */
unsigned char t_pad_reads;              /* controller reads so far (wraps) */
unsigned int  t_logic_frames;           /* frames of logic run in the frame loop */

/* Spike controller mapping (task 4.3; only the spike has it, the real Player gets its speed from physics in task 5).
 * With t_pad_mode set, each frame's controller byte sets the scripted Player's step t_player_dx:
 *   Horizontal Room (t_room_mode 1): Right = +step, Left = -step.   Vertical Room (t_room_mode 2): Down = +step, Up = -step.
 *   B held = run (PAD_RUN pixels a frame, the Camera speed limit), otherwise walk (PAD_WALK).
 *   Both directions of one axis, the other axis and A, Select, Start do nothing.
 * t_pad_mode 0 (the default of every other test) does not touch t_player_dx: the harness sets it. */
#define PAD_B       0x40
#define PAD_WALK    2
#define PAD_RUN     16
static signed char pad_step(unsigned char pad, unsigned char vertical)
{
    /* Right = bit 0, Left = bit 1; Down = bit 2, Up = bit 3: a Vertical Room reads the pair two bits up, so 1 = forward, 2 = back */
    signed char step = (pad & PAD_B) ? PAD_RUN : PAD_WALK;
    if (vertical) {
        pad >>= 2;
    }
    pad &= 3;
    if (pad == 2) {
        step = -step;
    } else if (pad != 1) {
        step = 0;
    }
    return step;
}
static void spin(unsigned int n)
{
    volatile unsigned int i;
    for (i = 0; i < n; ++i) {
    }
}

static void queue_test_writes(void)
{
    unsigned char data[16];
    unsigned char k;
    unsigned char i;
    unsigned char want = t_q_req;
    unsigned char len = t_q_len ? t_q_len : 16;
    t_q_req = 0;
    t_q_queued = 0;
    for (k = 0; k < want; ++k) {
        for (i = 0; i < len; ++i) {
            data[i] = (unsigned char)(0x10 + k);
        }
        if (!ppu_queue(0x2000 + (unsigned int)k * len, data, len)) {
            break;
        }
        ++t_q_queued;
    }
}

void main(void)
{
    audio_init();                   /* start song 0; the NMI runs the Sound_Engine from here on (task 3.1) */
    t_r6_before = bank_r6;
    t_ret0 = bank0_add(41);
    t_r6_in0 = bank0_which_r6;
    t_ret2 = bank2_mix(0x1234);
    t_r6_in2 = bank2_which_r6;
    t_r6_after = bank_r6;

    mmc3_set_r6(2);                 /* previous bank 2 must survive a call into bank 0 */
    t_ret0b = bank0_add(1);
    t_r6_after2 = bank_r6;
    mmc3_set_r6(0);

    mmc3_set_r7(3);
    t_data3 = bank3_table[0];
    mmc3_set_r7(1);

    t_done = 1;

    /* Stress: switch banks continuously while the NMI also switches R7 at unrelated moments. */
    while (!t_frame_mode) {
        mmc3_set_r6(0);
        if (WIN8000 != 0xB0) ++t_errors;
        mmc3_set_r7(3);
        if (WINA000 != 0xA3) ++t_errors;
        mmc3_set_r6(2);
        if (WIN8000 != 0xB2) ++t_errors;
        mmc3_set_r7(1);
        if (WINA000 != 0xA1) ++t_errors;
        if (bank0_add(3) != 4) ++t_errors;     /* wrapped call, switches R6 to 0 and back */
        if (bank_r6 != 2 || WIN8000 != 0xB2) ++t_errors;
        ++t_iters;
    }

    /* Frame loop: one iteration of logic per NMI, handed over through wait_frame(). */
    if (t_room_mode == 2) {
        vroom_setup(t_room_start, t_ring_origin);
    } else if (t_room_mode) {
        room_setup(t_room_start);
    } else if (t_split_mode) {
        split_setup();
    }
    lag_count = 0;
    lag_flag = 0;
    for (;;) {
        wait_frame();
        if (t_pad_mode) {
            t_pad = pad_read();
            ++t_pad_reads;
            t_player_dx = pad_step(t_pad, t_room_mode == 2);
        }
        if (t_delay) {
            spin(t_delay);
        }
        if (t_oam_clear) {
            t_oam_clear = 0;
            oam_clear();
        }
        if (t_room_mode == 2) {
            vroom_frame(t_player_dx);
        } else if (t_room_mode) {
            room_frame(t_player_dx);
        }
        if (t_q_req) {
            queue_test_writes();
        }
        ++t_logic_frames;
    }
}
