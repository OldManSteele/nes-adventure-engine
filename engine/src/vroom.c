/* Vertical_Scrolling spike Room: load, Player stand-in, Camera follow and row Streaming (task 2.5).
 * R10.11, R10.14 to R10.19, R45.17, R45.20; design 4.1, 4.3, 4.4. The row builder and the NMI side are in stream.s, the
 * second Scroll_Split at the wrap point of the ring is in split.s.
 *
 * Ring. Horizontal mirroring gives page A ($2000) over page B ($2800), 30 tile rows each. Rows 0 to 5 of page A are the
 * HUD (task 30), so the content ring is page A rows 6 to 29 and page B rows 0 to 29: 27 slots of one Metatile row. Room row r is in
 * slot (r + vring_origin) mod 27. vring_c is the ring pixel of the first Playfield scanline (0 to 431, slot * 16 + the
 * pixels into the slot). In page A the PPU Y scroll is 48 + c, in page B it is c - 192. When the 192 lines of the
 * window reach the end of page B (c > 240 - 192 + ...) the split handler points the PPU at page A row 6 after 432 - c lines. */
#include "room.h"
#include "split.h"
#include "frame.h"
#include "mmc3.h"
#include "ppu.h"

unsigned int vplayer_y;     /* Room pixel row of the Player */
unsigned int vcam_y;        /* Room pixel row of the first Playfield scanline */
unsigned int vring_c;       /* ring pixel of the first Playfield scanline, 0 to 431 */
unsigned char vring_origin; /* slot of Room row 0 */
extern unsigned char room_ready;

static unsigned int vcamera_max(void)
{
    return ((unsigned int)vroom_height << 4) - PLAYFIELD_LINES;     /* the Room's extent minus one Playfield (R10.16) */
}

static unsigned int vplayer_max(void)
{
    return ((unsigned int)vroom_height << 4) - 1;
}

/* Stage the Camera for the next NMI (see stream.s). Page A: Y = 48 + c, page B: Y = c - 192, base nametable 2. */
static void vstage_camera(void)
{
    if (vring_c < PAGE_B_PIXELS) {
        stream_cam_y = (unsigned char)(48 + vring_c);
        stream_cam_nt = 0;
    } else {
        stream_cam_y = (unsigned char)(vring_c - PAGE_B_PIXELS);
        stream_cam_nt = 2;
    }
    stream_cam_x = 0;
}

/* Fill the srow_* inputs of the row builder for Room row r and return its slot. The partner of the slot (R45.20) is the
 * other slot of the same Attribute_Table byte; its Room row is r + 1 (this row is the upper one) or r - 1. A partner
 * row outside the Room counts as palette 0, like the bottom row of a horizontal Room. */
static unsigned char prepare_row(unsigned int r)
{
    unsigned char slot = (unsigned char)((r + vring_origin) % RING_SLOTS);
    unsigned char p = ring_partner[slot];
    unsigned int r2;

    srow_ptr = vroom_map + (r << 4);
    srow_has2 = 0;
    srow_bottom = 0;
    if (slot == 0) {
        srow_bottom = 1;                /* task 30: slot 0 is the lower half of Attribute byte row 1, whose upper half is the HUD's palette 3 (world.s @slot0; the row builder's shift_hud path) */
    } else if (p != 0xFF) {
        if (p < slot) {
            srow_bottom = 1;
            r2 = r - 1;                 /* r = 0 gives 65535: outside the Room */
        } else {
            r2 = r + 1;
        }
        if (r2 < vroom_height) {
            srow_ptr2 = vroom_map + (r2 << 4);
            srow_has2 = 1;
        }
    }
    return slot;
}

static void queue_row(unsigned int r)
{
    stream_build_row(prepare_row(r));
    stream_pending = 1;                 /* publish last: the NMI takes the entry only when this is set */
    ++stream_queued;
}

/* Page A and page B are filled with blank Tiles; the HUD rows (page A rows 0 to 5) get the HUD Tiles and palette 3. */
static void fill_pages(void)
{
    unsigned int i;
    unsigned char nt;
    for (nt = 0x20; nt <= 0x28; nt += 8) {
        PPU_ADDR = nt;
        PPU_ADDR = 0;
        for (i = 0; i < 1024; ++i) {
            PPU_DATA = 0;
        }
    }
    PPU_ADDR = 0x20;                    /* HUD_Band: rows 0 to 5 of page A (task 30) */
    PPU_ADDR = 0;
    for (i = 0; i < 192; ++i) {
        PPU_DATA = (unsigned char)(1 + (i & 1));
    }
    PPU_ADDR = 0x23;                    /* its attribute rows: palette 3 everywhere (row 1: its upper half; slot 0 of the ring writes the lower half), as room.c */
    PPU_ADDR = 0xC0;
    for (i = 0; i < 8; ++i) {
        PPU_DATA = 0xFF;
    }
    for (i = 0; i < 8; ++i) {
        PPU_DATA = 0x0F;
    }
}

void vroom_setup(unsigned int start_y, unsigned char ring_origin)
{
#ifndef DEMO
    unsigned char i;                    /* only the palette loop uses it */
#endif
    unsigned int r;
    unsigned int last;

#ifndef DEMO
    PPU_CTRL = 0;                       /* NMI off: nothing else may touch the PPU address while loading */
#endif
    /* Demo build (task 4.5): the NMI stays on so that the sound update runs on every frame of the load. The caller (demo.c) has turned the
     * split off, so the NMI does not touch the PPU while the load writes it: the lag path of the NMI only runs the sound update. */
    PPU_MASK = 0;
    MMC3_MIRROR = 1;                    /* horizontal mirroring: page A over page B (R10.18) */
    mmc3_set_r7(ROOM_BANK);             /* the data window holds the current Room (design 3.1, rule 1) */
    room_ready = 0;
    stream_pending = 0;
    stream_queued = 0;
    stream_flushed = 0;
    stream_active = 0;
    split_vertical = 0;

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
    fill_pages();

    vring_origin = (unsigned char)(ring_origin % RING_SLOTS);
    vplayer_y = (start_y > vplayer_max()) ? vplayer_max() : start_y;
    vcam_y = (vplayer_y > VCAMERA_TOP_EDGE) ? vplayer_y - VCAMERA_TOP_EDGE : 0;   /* the Camera that centres the Player on line 104, clamped (task 13A.1; it was 128) */
    if (vcam_y > vcamera_max()) {
        vcam_y = vcamera_max();
    }
    vring_c = (vcam_y + 16u * vring_origin) % RING_PIXELS;
    camera_x = 0;
    camera_y = 32;
    camera_nt = 0;
    vstage_camera();
    camera_y = stream_cam_y;
    camera_nt = stream_cam_nt;

    /* The rows that are at least partly visible: the first one and the 13 after it (design 4.4, item 5). */
    r = vcam_y >> 4;
    last = r + VROOM_ROWS_AHEAD;
    if (last >= vroom_height) {
        last = vroom_height - 1;
    }
    for (; r <= last; ++r) {
        stream_build_row(prepare_row(r));
        stream_write_now();
    }

    stream_active = 1;
    room_ready = 1;
    split_vertical = 1;
    (void)PPU_STATUS;                   /* clear a pending vblank flag so that the NMI does not fire at once */
    split_start();
}

void vroom_frame(signed char dy)
{
    unsigned int old = vcam_y;
    unsigned int want;
    unsigned int step;
    unsigned int old_row;
    unsigned int new_row;
    unsigned char m;

    /* Player stand-in: moves by dy, at most 16 pixels a frame, inside the Room. */
    if (dy > PLAYER_MAX_STEP) {
        dy = PLAYER_MAX_STEP;
    }
    if (dy < -PLAYER_MAX_STEP) {
        dy = -PLAYER_MAX_STEP;
    }
    if (dy >= 0) {
        vplayer_y += (unsigned char)dy;
        if (vplayer_y > vplayer_max()) {
            vplayer_y = vplayer_max();
        }
    } else {
        m = (unsigned char)(-dy);
        vplayer_y = (vplayer_y > m) ? vplayer_y - m : 0;
    }

    /* Camera: keep the Player on line 96 of the 192 (R2.14, task 13A.1), clamp to the Room (R10.15, R10.16),
     * move at most 16 pixels a frame (design 5.19). */
    want = vcam_y;
    if (vplayer_y < vcam_y + VCAMERA_TOP_EDGE) {
        want = (vplayer_y > VCAMERA_TOP_EDGE) ? vplayer_y - VCAMERA_TOP_EDGE : 0;
    } else if (vplayer_y > vcam_y + VCAMERA_BOTTOM_EDGE) {
        want = vplayer_y - VCAMERA_BOTTOM_EDGE;
    }
    if (want > vcamera_max()) {
        want = vcamera_max();
    }
    if (want > vcam_y) {
        step = want - vcam_y;
        if (step > CAMERA_MAX_STEP) {
            step = CAMERA_MAX_STEP;
        }
        vcam_y += step;
        vring_c += step;
        if (vring_c >= RING_PIXELS) {
            vring_c -= RING_PIXELS;
        }
    } else {
        step = vcam_y - want;
        if (step > CAMERA_MAX_STEP) {
            step = CAMERA_MAX_STEP;
        }
        vcam_y -= step;
        vring_c = (vring_c >= step) ? vring_c - step : vring_c + RING_PIXELS - step;
    }

    /* Streaming (R10.19): when the Camera crosses a 16-pixel boundary, queue the Metatile row that becomes visible:
     * moving down the row 12 below the new top row (the 13th, partly visible), moving up the new top row. A step of
     * at most 16 pixels crosses at most one boundary, so there is at most one entry. */
    old_row = old >> 4;
    new_row = vcam_y >> 4;
    if (new_row > old_row) {
        if (new_row + VROOM_ROWS_AHEAD < vroom_height) {
            queue_row(new_row + VROOM_ROWS_AHEAD);
        }
    } else if (new_row < old_row) {
        queue_row(new_row);
    }
    vstage_camera();
}
