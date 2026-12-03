/* Demo mode of the spike ROM (task 4.5): the ROM for the hardware gate. Built only with -D DEMO, see build_tool/nesbuild/spike.py.
 * R49.11, R49.12, R50.2; design 9.3, 4.2, 4.3. Guide: docs/task-guides/task-04/4.5-hardware-test-kit.md.
 *
 * Nobody writes this ROM's RAM, so it does the work of the harness itself: it starts the split test or a Room, turns rendering on and
 * moves the scripted Player and the Camera. Modes, in order: 0 split test, 1 Horizontal_Scrolling Room, 2 Vertical_Scrolling Room, then
 * 0 again. The music (song 0 of engine/src/audio_data.s) plays from boot on and is never touched: the sound update runs in the NMI.
 *
 * Timed sweep (the default, "AUTO"):
 *   split test   the Playfield scrolls sideways one pixel a frame for DEMO_SPLIT_FRAMES frames, the HUD_Band stays still;
 *   horizontal   the Player walks right at 2 pixels a frame to the end of the Room, runs back at 16, rests DEMO_DWELL_FRAMES;
 *   vertical     the Player walks down at 1 pixel a frame to the end (so the Camera passes every distance 1 to 207 scanlines to the wrap
 *                point of the ring, R45.17), runs back up at 16, rests DEMO_DWELL_FRAMES.
 * Controller (the spike mapping of task 4.3, padmap.h):
 *   Select          next mode (always back to the timed sweep, not paused)
 *   A               in the timed sweep: pause or resume. In manual control: the sound effect
 *   B               in manual control: held with a direction = run (16 pixels a frame); a press of B alone plays the sound effect
 *   a direction     leaves the timed sweep for manual control of the current Room: horizontal Room Right/Left, vertical Room Down/Up,
 *                   split test Right/Left (Playfield scroll); no B = 2 pixels a frame, B held = 16
 *   Start           back to the timed sweep (also ends a pause)
 * Player marker (follow-up to 4.5): the Player has no Sprite, so without one the Rooms looked slow to answer (the Camera follows only when the
 *   Player leaves the central third, and not at all at a Room end). In both Rooms one 8x8 Sprite (tile $04, outline and inside, Sprite palette 0)
 *   shows the Player at Player minus Camera, written to Sprite 0 of the OAM_Shadow_Buffer after the Room logic of every frame and in the
 *   first picture of a Room. The horizontal Room puts it on line 128; the vertical Room puts it at X 124. The box is kept inside X 0 to 248 and
 *   lines 32 to 232, so it is whole on the screen and never in the HUD_Band. It is hidden in the split test and while a Room loads.
 *   Nothing else uses a Sprite and nothing uses Sprite 0 for a hit.
 * Every switch plays the sound effect (effect 0, pulse 2) and the music goes on. A mode switch blanks the picture (rendering off at a
 * frame boundary), loads the Room with the NMI still running (the NMI then only runs the sound update, so the music keeps its time),
 * and shows the first picture. The frames of a load are lag frames by design; demo_loading is 1 during them.
 */
/* Everything in this file is demo code: its variables go to TESTBSS and its code to TESTCODE, so that the Engine figures of ram-budget.md
 * leave it out (task 5, engine/cfg/mmc3_spike.cfg). The pragmas stay in force to the end of the file. */
#pragma bss-name(push, "TESTBSS")
#pragma code-name(push, "TESTCODE")
#pragma rodata-name(push, "TESTRODATA")
#include "demo.h"
#include "padmap.h"
#include "frame.h"
#include "split.h"
#include "room.h"
#include "audio.h"
#include "mmc3.h"
#include "ppu.h"
#include "oam.h"
#include <string.h>
#define PAD_A       0x80
#define PAD_SELECT  0x20
#define PAD_START   0x10
#define PAD_DIRS    0x0F
#ifndef DEMO_SPLIT_FRAMES
#define DEMO_SPLIT_FRAMES   300     /* the timer of the split test: 5 seconds. A build constant (-D DEMO_SPLIT_FRAMES=n) */
#endif
#define DEMO_DWELL_FRAMES   60      /* rest at the end of a Room sweep */
#define H_WALK              2       /* the horizontal Room sweep forward: the walk speed */
#define V_WALK              1       /* the vertical Room sweep forward: 1 pixel a frame, so that every wrap distance occurs */
#define BACK_RUN            16      /* the way back: the run speed, the Camera speed limit */
#define SFX_SWITCH          0       /* effect 0 of the music bank, on effect stream 0 (pulse 2) */
#define IRQ_OFF_REG         (*(volatile unsigned char *)0xE000)     /* MMC3: disable and acknowledge the scanline IRQ */
#define HUD_ROW1            0x2020  /* nametable address of HUD row 1 and 2 (rows 0 and 3 keep the stripes) */
#define HUD_ROW2            0x2040
#define COL_DIGITS          12      /* column of the five frame counter digits in row 2 */
#define PALETTE_ADDR        0x3F00
#define SPRITE_PALETTE_ADDR 0x3F10
#define MARKER_TILE         4       /* the box in the Sprite pattern table (chr.s); attribute 0: Sprite palette 0 in front of the background */
#define MARKER_LINE_H       128     /* the screen line of the marker top in the horizontal Room */
#define MARKER_X_V          124     /* the screen X of the marker in the vertical Room */
#define MARKER_MAX_X        248     /* an 8x8 box stays whole on the screen */
#define MARKER_MIN_LINE     32      /* the first Playfield line: the HUD_Band above it is not scrolled, so no Sprite is allowed in it */
#define MARKER_MAX_LINE     232
extern const unsigned char split_palette[16];   /* split.s: the palette of the split test (task 2.3) */
/* Sprite palette 0 = the marker: colour 1 (outline) black, colour 2 (inside) bright yellow, colour 3 white. Entry 0 mirrors the backdrop. The other
 * three Sprite palettes repeat it (they are not used). Written by the NMI in vblank together with the Background palette. */
static const unsigned char marker_palette[16] = {
    0x0F, 0x0F, 0x28, 0x30,
    0x0F, 0x0F, 0x28, 0x30,
    0x0F, 0x0F, 0x28, 0x30,
    0x0F, 0x0F, 0x28, 0x30
};
unsigned char demo_mode;
unsigned char demo_manual;
unsigned char demo_paused;
unsigned char demo_loading;
unsigned char demo_pad;
unsigned char demo_cycles;
unsigned char demo_switches;
unsigned int  demo_frames;
unsigned int  demo_mode_frames;
static unsigned char prev_pad;
static unsigned char phase;             /* sweep phase in a Room: 0 forward, 1 back, 2 rest */
static unsigned int  timer;             /* frames of the timed sweep that have run (not paused, not manual) */
static unsigned char hud_dirty;         /* bit 0: row 1 must be written again, bit 1: row 2 */
static unsigned char digits[5];         /* the frame counter, one decimal digit each */
static unsigned char row_buf[32];
#define HUD_ROW1_DIRTY 1
#define HUD_ROW2_DIRTY 2
#define HUD_BOTH_DIRTY 3
static const char name0[] = "1 SPLIT TEST";
static const char name1[] = "2 HORIZ ROOM";
static const char name2[] = "3 VERT ROOM";
static const char *const mode_names[DEMO_MODES] = { name0, name1, name2 };
/* Text to Tiles. cc65 code is slow (about 150 cycles a character here), so a state change writes one HUD row a frame, not both: a row costs
 * about 12,000 to 14,000 cycles and the frame loop must stay under one NMI interval (29,780 cycles) with the Room logic on top. */
static void put_text(unsigned char col, const char *s)
{
    unsigned char c;
    unsigned char i = 0;
    while ((c = (unsigned char)s[i]) != 0) {
        if (c >= '0' && c <= '9') {
            c = (unsigned char)(DEMO_TILE_DIGIT + (c - '0'));
        } else if (c >= 'A' && c <= 'Z') {
            c = (unsigned char)(DEMO_TILE_LETTER + (c - 'A'));
        } else {
            c = 0;                      /* a space and anything else: the blank Tile */
        }
        row_buf[col++] = c;
        ++i;
    }
}
static void put_two_digits(unsigned char col, unsigned char v)
{
    unsigned char tens = 0;
    while (v >= 10) {
        v -= 10;
        ++tens;
    }
    row_buf[col] = (unsigned char)(DEMO_TILE_DIGIT + tens);
    row_buf[col + 1] = (unsigned char)(DEMO_TILE_DIGIT + v);
}
static void put_digits(unsigned char col)
{
    unsigned char i;
    for (i = 0; i < 5; ++i) {
        row_buf[col + i] = (unsigned char)(DEMO_TILE_DIGIT + digits[i]);
    }
}
/* Row 1: mode, state, the Select hint. */
static void hud_write_row1(void)
{
    memset(row_buf, 0, 32);
    put_text(1, mode_names[demo_mode]);
    put_text(15, demo_manual ? "MANUAL" : (demo_paused ? "PAUSED" : "AUTO"));
    put_text(23, "SEL NEXT");
    ppu_queue(HUD_ROW1, row_buf, 32);
}
/* Row 2: cycle count, frame counter, the hint for the key that depends on the state. */
static void hud_write_row2(void)
{
    memset(row_buf, 0, 32);
    put_text(1, "CYC");
    put_two_digits(5, demo_cycles);
    put_text(8, "FRM");
    put_digits(COL_DIGITS);
    put_text(19, demo_manual ? "START AUTO" : (demo_paused ? "A RESUME" : "A PAUSE"));
    ppu_queue(HUD_ROW2, row_buf, 32);
}
static void hud_write_digits(void)
{
    put_digits(0);
    ppu_queue(HUD_ROW2 + COL_DIGITS, row_buf, 5);
}
static void count_frame(void)
{
    signed char i;
    ++demo_frames;
    ++demo_mode_frames;
    if (demo_frames == 0) {
        for (i = 0; i < 5; ++i) {
            digits[i] = 0;
        }
        return;
    }
    for (i = 4; i >= 0; --i) {
        if (++digits[i] < 10) {
            break;
        }
        digits[i] = 0;
    }
}
/* The marker: Sprite 0 of the OAM_Shadow_Buffer (the NMI's OAM DMA sends it). Called after the Room logic of the frame, so the Player and the Camera
 * it reads are the ones the NMI shows. Hidden in the split test. */
static void marker_hide(void)
{
    oam_buf[OAM_Y] = OAM_HIDDEN_Y;
}
static void marker_update(void)
{
    unsigned int x;
    unsigned int line;
    if (demo_mode == DEMO_MODE_HORIZONTAL) {
        x = player_x - cam_x;
        line = MARKER_LINE_H;
    } else if (demo_mode == DEMO_MODE_VERTICAL) {
        x = MARKER_X_V;
        line = MARKER_MIN_LINE + (vplayer_y - vcam_y);
    } else {
        marker_hide();
        return;
    }
    if (x > MARKER_MAX_X) {
        x = MARKER_MAX_X;
    }
    if (line < MARKER_MIN_LINE) {
        line = MARKER_MIN_LINE;
    }
    if (line > MARKER_MAX_LINE) {
        line = MARKER_MAX_LINE;
    }
    oam_buf[OAM_Y] = (unsigned char)(line - 1);         /* a Sprite is drawn one line below its Y byte */
    oam_buf[OAM_TILE] = MARKER_TILE;
    oam_buf[OAM_ATTR] = 0;
    oam_buf[OAM_X] = (unsigned char)x;
}
/* Blank the picture, load a mode and show its first picture. Called from the main loop only. */
static void load_mode(unsigned char mode, unsigned char with_sfx)
{
    demo_loading = 1;
    marker_hide();                      /* no marker in the blank screen of a switch (the DMA of the first picture sends the buffer) */
    if (with_sfx) {
        AUDIO_PLAY_SFX(SFX_SWITCH, AUDIO_SFX_STREAM0);
        ++demo_switches;
    }
    demo_mode = mode;
    /* 1. Rendering off at a frame boundary: the NMI writes the mask, so no frame is cut in the middle. The NMI also writes the palette of
     *    the new mode, in vblank: written with rendering off in the middle of a frame it would show as coloured lines (the PPU shows
     *    the palette entry its address points at), so the Room set-up of the demo build does not write it. */
    ppu_queue(PALETTE_ADDR, mode == DEMO_MODE_SPLIT ? split_palette : room_palette, 16);
    ppu_queue(SPRITE_PALETTE_ADDR, marker_palette, 16);
    ppu_mask = 0;
    wait_frame();
    /* 2. Stop everything that touches the PPU from the NMI or the IRQ. From here on the NMI takes its lag path and runs only the sound
     *    update (crt0.s), so the load can write the PPU without a break and the music keeps its time. */
    split_enable = 0;
    IRQ_OFF_REG = 0;
    stream_active = 0;
    stream_pending = 0;
    if (mode == DEMO_MODE_SPLIT) {
        MMC3_MIRROR = 0;                /* vertical mirroring: the picture of task 2.3 uses two nametables side by side */
        split_setup();
    } else if (mode == DEMO_MODE_HORIZONTAL) {
        room_setup(0);
    } else {
        vroom_setup(0, 0);
    }
    demo_manual = 0;
    demo_paused = 0;
    demo_mode_frames = 0;
    phase = 0;
    timer = 0;
    hud_dirty = 0;
    hud_write_row1();                   /* queued now, written by the NMI that shows the first picture (both rows fit its vblank budget) */
    hud_write_row2();
    marker_update();                    /* the marker of the first picture (hidden in the split test) */
    /* 3. The first picture: the NMI of this frame hands over, writes the HUD text and turns rendering on. */
    wait_frame();
    demo_loading = 0;
}
static void next_mode(void)
{
    unsigned char mode = (unsigned char)((demo_mode + 1) % DEMO_MODES);
    if (mode == DEMO_MODE_SPLIT) {
        ++demo_cycles;
        if (demo_cycles >= 100) {
            demo_cycles = 0;
        }
    }
    load_mode(mode, 1);
}
void demo_run(void)
{
    unsigned char pad;
    unsigned char pressed;
    signed char dx;
    unsigned char sweeping;
    unsigned int pos_max;
    load_mode(DEMO_MODE_SPLIT, 0);      /* the first picture of the demo: no effect, the music starts alone */
    for (;;) {
        pad = pad_read();
        demo_pad = pad;
        pressed = (unsigned char)(pad & (unsigned char)~prev_pad);
        prev_pad = pad;
        count_frame();
        if (pressed & PAD_SELECT) {
            next_mode();
            continue;
        }
        if (pressed & PAD_START) {
            demo_manual = 0;
            demo_paused = 0;
            phase = 0;
            hud_dirty = HUD_BOTH_DIRTY;
        }
        if ((pressed & PAD_DIRS) && !demo_manual) {
            demo_manual = 1;
            demo_paused = 0;
            hud_dirty = HUD_BOTH_DIRTY;
        }
        if (pressed & PAD_A) {
            if (demo_manual) {
                AUDIO_PLAY_SFX(SFX_SWITCH, AUDIO_SFX_STREAM0);
            } else {
                demo_paused = (unsigned char)!demo_paused;
                hud_dirty = HUD_BOTH_DIRTY;
            }
        }
        if ((pressed & PAD_B) && demo_manual && !(pad & PAD_DIRS)) {      /* B alone; with a direction B is the run key */
            AUDIO_PLAY_SFX(SFX_SWITCH, AUDIO_SFX_STREAM0);
        }
        sweeping = (unsigned char)(!demo_manual && !demo_paused);
        if (demo_mode == DEMO_MODE_SPLIT) {
            if (demo_manual) {
                camera_x = (unsigned char)(camera_x + pad_step(pad, 0));
            } else if (sweeping) {
                ++camera_x;
                ++timer;
                if (timer >= DEMO_SPLIT_FRAMES) {
                    next_mode();
                    continue;
                }
            }
        } else if (demo_mode == DEMO_MODE_HORIZONTAL) {
            dx = 0;
            if (demo_manual) {
                dx = pad_step(pad, 0);
            } else if (sweeping) {
                pos_max = (room_width << 4) - 1;
                if (phase == 0 && player_x >= pos_max) {
                    phase = 1;
                }
                if (phase == 1 && player_x == 0) {
                    phase = 2;
                    timer = 0;
                }
                if (phase == 0) {
                    dx = H_WALK;
                } else if (phase == 1) {
                    dx = -BACK_RUN;
                } else {
                    ++timer;
                    if (timer >= DEMO_DWELL_FRAMES) {
                        next_mode();
                        continue;
                    }
                }
            }
            room_frame(dx);
        } else {
            dx = 0;
            if (demo_manual) {
                dx = pad_step(pad, 1);
            } else if (sweeping) {
                pos_max = ((unsigned int)vroom_height << 4) - 1;
                if (phase == 0 && vplayer_y >= pos_max) {
                    phase = 1;
                }
                if (phase == 1 && vplayer_y == 0) {
                    phase = 2;
                    timer = 0;
                }
                if (phase == 0) {
                    dx = V_WALK;
                } else if (phase == 1) {
                    dx = -BACK_RUN;
                } else {
                    ++timer;
                    if (timer >= DEMO_DWELL_FRAMES) {
                        next_mode();
                        continue;
                    }
                }
            }
            vroom_frame(dx);
        }
        marker_update();   /* every frame */
        /* The HUD_Band text: the two rows, one a frame, when something changed, else the five digits of the frame counter. The buffer is flushed by the NMI
         * within the vblank budget; when it is not empty yet (a column is also being streamed) the update waits for the next frame. */
        if (ppu_head == ppu_tail) {
            if (hud_dirty & HUD_ROW1_DIRTY) {
                hud_dirty &= (unsigned char)~HUD_ROW1_DIRTY;
                hud_write_row1();
            } else if (hud_dirty & HUD_ROW2_DIRTY) {
                hud_dirty &= (unsigned char)~HUD_ROW2_DIRTY;
                hud_write_row2();
            } else {
                hud_write_digits();
            }
        }
        wait_frame();
    }
}
