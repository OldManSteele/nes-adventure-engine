/* Horizontal_Scrolling spike Room: load, Player stand-in, Camera follow and Streaming trigger (task 2.4).
 * R10.12 to R10.20, R9.15 to R9.18; design 4.1, 4.4, 5.19. The column builder and the NMI side are in stream.s. */
#include "room.h"
#include "split.h"
#include "frame.h"
#include "mmc3.h"
#include "ppu.h"

unsigned int player_x;      /* Room pixel position of the Player (a point; the spike has no hitbox) */
unsigned int cam_x;         /* Room pixel position of the left edge of the screen */
unsigned char room_ready;

/* Background palettes. Palettes 0 to 2 colour the Metatiles; palette 3 is the HUD's (design 4.2). */
const unsigned char room_palette[16] = {
    0x0F, 0x16, 0x2A, 0x30,
    0x0F, 0x12, 0x28, 0x20,
    0x0F, 0x19, 0x27, 0x10,
    0x0F, 0x06, 0x11, 0x30
};

static unsigned int camera_max(void)
{
    return (room_width << 4) - SCREEN_PIXELS;       /* the Room's extent minus one screen (R10.16) */
}

static unsigned int player_max(void)
{
    return (room_width << 4) - 1;
}

/* The Camera that centres the Player, clamped to the Room (Room load and Direct_Load). */
static unsigned int centred_camera(unsigned int px)
{
    unsigned int c = (px > 128) ? px - 128 : 0;
    if (c > camera_max()) {
        c = camera_max();
    }
    return c;
}

/* Stage the Camera for the next NMI (see stream.s: the NMI copies it with the column). */
static void stage_camera(void)
{
    stream_cam_x = (unsigned char)cam_x;
    stream_cam_nt = (unsigned char)((cam_x >> 8) & 1);      /* the ring is 512 pixels: bit 8 selects the nametable */
    stream_cam_y = CAMERA_Y;
}

static void fill_nametables(void)
{
    unsigned int i;
    unsigned char nt;
    for (nt = 0x20; nt <= 0x24; nt += 4) {
        PPU_ADDR = nt;
        PPU_ADDR = 0;
        for (i = 0; i < 1024; ++i) {
            PPU_DATA = 0;               /* 960 Tiles and 64 attribute bytes */
        }
    }
    PPU_ADDR = 0x20;                    /* HUD_Band: rows 0 to 5 of nametable 0 (task 30) */
    PPU_ADDR = 0;
    for (i = 0; i < 192; ++i) {
        PPU_DATA = (unsigned char)(1 + (i & 1));
    }
    PPU_ADDR = 0x23;                    /* its attribute rows: palette 3 everywhere (row 1: its upper half; the columns write the lower half) */
    PPU_ADDR = 0xC0;
    for (i = 0; i < 8; ++i) {
        PPU_DATA = 0xFF;
    }
    for (i = 0; i < 8; ++i) {
        PPU_DATA = 0x0F;
    }
}

void room_setup(unsigned int start_x)
{
#ifndef DEMO
    unsigned char i;                    /* only the palette loop uses it */
#endif
    unsigned int col;
    unsigned int last;

#ifndef DEMO
    PPU_CTRL = 0;                       /* NMI off: nothing else may touch the PPU address while loading */
#endif
    /* Demo build (task 4.5): the NMI stays on so that the sound update runs on every frame of the load. The caller (demo.c) has turned the
     * split off, so the NMI does not touch the PPU while the load writes it: the lag path of the NMI only runs the sound update. */
    PPU_MASK = 0;
    MMC3_MIRROR = 0;                    /* vertical mirroring: NT0 left, NT1 right (R10.18) */
    mmc3_set_r7(ROOM_BANK);             /* the data window holds the current Room (design 3.1, rule 1) */
    room_ready = 0;
    stream_pending = 0;
    stream_queued = 0;
    stream_flushed = 0;
    stream_active = 0;
    split_vertical = 0;                 /* no second split in a horizontal Room */
    stream_map = room_map;
    stream_w = room_width;

    (void)PPU_STATUS;
#ifndef DEMO
    PPU_ADDR = 0x3F;
    PPU_ADDR = 0x00;
    for (i = 0; i < 16; ++i) {
        PPU_DATA = room_palette[i];
    }
#endif
    /* Demo build (task 4.5): no palette write here. With rendering off the PPU shows the palette entry that its address points at while
     * the palette is written, which would flash coloured lines on the blank screen; demo.c has the NMI write the palette in vblank. */
    fill_nametables();

    player_x = (start_x > player_max()) ? player_max() : start_x;
    cam_x = centred_camera(player_x);
    camera_x = (unsigned char)cam_x;
    camera_nt = (unsigned char)((cam_x >> 8) & 1);
    camera_y = CAMERA_Y;
    stage_camera();

    /* The visible columns, plus the one ahead of the right edge (design 4.4, item 5). */
    col = cam_x >> 4;
    last = col + 16;
    if (last >= room_width) {
        last = room_width - 1;
    }
    for (; col <= last; ++col) {
        stream_build((unsigned char)col);
        stream_write_now();
    }

    stream_active = 1;
    room_ready = 1;
    (void)PPU_STATUS;                   /* clear a pending vblank flag so that the NMI does not fire at once */
    split_start();
}

static void queue_column(unsigned char col)
{
    stream_build(col);
    stream_pending = 1;                 /* publish last: the NMI takes the entry only when this is set */
    ++stream_queued;
}

void room_frame(signed char dx)
{
    unsigned int old = cam_x;
    unsigned int want;
    unsigned int step;
    unsigned int old_col;
    unsigned int new_col;
    unsigned char m;

    /* Player stand-in: moves by dx, at most 16 pixels a frame, inside the Room. */
    if (dx > PLAYER_MAX_STEP) {
        dx = PLAYER_MAX_STEP;
    }
    if (dx < -PLAYER_MAX_STEP) {
        dx = -PLAYER_MAX_STEP;
    }
    if (dx >= 0) {
        player_x += (unsigned char)dx;
        if (player_x > player_max()) {
            player_x = player_max();
        }
    } else {
        m = (unsigned char)(-dx);
        player_x = (player_x > m) ? player_x - m : 0;
    }

    /* Camera: keep the Player on screen x 128 (R2.13, task 13A.1), clamp to the Room (R10.15, R10.16), move at most
     * 16 pixels a frame (design 5.19). A clamped Camera lets the Player walk on to the Room edge (R10.17). */
    want = cam_x;
    if (player_x < cam_x + CAMERA_LEFT_EDGE) {
        want = (player_x > CAMERA_LEFT_EDGE) ? player_x - CAMERA_LEFT_EDGE : 0;
    } else if (player_x > cam_x + CAMERA_RIGHT_EDGE) {
        want = player_x - CAMERA_RIGHT_EDGE;
    }
    if (want > camera_max()) {
        want = camera_max();
    }
    if (want > cam_x) {
        step = want - cam_x;
        if (step > CAMERA_MAX_STEP) {
            step = CAMERA_MAX_STEP;
        }
        cam_x += step;
    } else {
        step = cam_x - want;
        if (step > CAMERA_MAX_STEP) {
            step = CAMERA_MAX_STEP;
        }
        cam_x -= step;
    }

    /* Streaming (R10.19): when the Camera crosses a 16-pixel boundary, queue the Metatile column that becomes
     * visible: on the right the column 16 past the new left column (one ahead of the screen edge), on the left the
     * new left column. A step of at most 16 pixels crosses at most one boundary, so there is at most one entry. */
    old_col = old >> 4;
    new_col = cam_x >> 4;
    if (new_col > old_col) {
        if (new_col + 16 < room_width) {
            queue_column((unsigned char)(new_col + 16));
        }
    } else if (new_col < old_col) {
        queue_column((unsigned char)new_col);
    }
    stage_camera();
}
