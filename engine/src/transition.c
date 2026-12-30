/* Transition_Scroll (task 9.2; R12.1 to R12.17, R11.6 to R11.8, R10.18, R14.11; design 4.1, 4.3, 4.4, 4.5). Built only with -D WORLD (the task 9 test ROM and the tour of task 9.6).
 * Code in code bank 2 (the $8000 window, DR5), called through the bank trampoline (world.h). Guide: docs/engineering-notes/task-09/9.2-transition-scroll.md.
 *
 * What it does. The outgoing Room's screen stays where it is in the nametables. The PPU scrolls along the Transition_Axis by Transition_Speed pixels a frame, and the
 * destination Room is streamed into the ring, unit by unit (a Metatile column or row), directly after the outgoing screen, so the two are adjacent with no seam. After
 * 256 / speed frames (192 / speed vertically) the window has moved exactly one screen and shows only the destination Room. The Camera is then the destination bound that
 * adjoins the Doorway (R12.16) and the Player is at the Entry_Position on the Transition_Axis (R12.17).
 *
 * The ring origin. A Room's Metatile column c is at ring column (c + rl_orig) mod 32, its row r in slot (r + rl_orig) mod 27 (design 4.3, 4.5). A Direct_Load has origin 0.
 * The destination origin is the one that puts its first visible unit right after the last visible unit of the outgoing screen, in the direction of the scroll.
 * With w0u the ring unit of the first visible unit of the outgoing screen, L = 16 columns or 12 rows, M = 32 or 27:
 *   forward (right, down):  the destination Camera is 0,          origin = (w0u + L) mod M
 *   backward (left, up):    the destination Camera is cam_max,    origin = (w0u - L - cam_max / 16) mod M
 * so the screen at the end starts at ring unit (w0u +- L) mod M, whatever the origin is.
 *
 * Mirroring (R12.12, R12.13). The transition uses vertical mirroring along a horizontal axis and horizontal mirroring along a vertical axis. A Non_Scrolling Room that
 * the Player leaves along the other axis has the other mirroring, so the transition switches it. The NMI writes the mirroring (stream_mirror) together with the Camera and the
 * Streaming entry, so the switch is in one vblank with the scroll registers (stream.s). The picture stays only when the Non_Scrolling Room rests inside one nametable page:
 * ring origin 0 or 16 in the horizontal ring (NT0 or NT1), 0 or 15 in the vertical ring (page A or page B; task 30: a 12 row Room fits page A in slots 0 to 11 and page B in slots 15 to 26). For any other origin transition_begin refuses with TX_BAD_PHASE
 * (the guide, open items, has the cases and a proposal).
 *
 * The Player (R12.10). The Player's screen position (Room pixel minus the Camera) goes from the position at the start to the Entry_Position minus the destination Camera
 * on the Transition_Axis; on the other axis the start position is kept, clamped to the span of the Doorway,
 * with an incremental division (Bresenham) per axis: position = start + floor(D * n / N) on frame n of N, which is exact on the last frame. transition_step leaves it in
 * tx_px, tx_py for the caller to draw; the Player_Position (ph_x, ph_y) is set at the end.
 *
 * The outgoing Room's Sprites (R12.7). The caller names a range of OAM entries (tx_oam_first, tx_oam_count) that hold the outgoing Room's Enemy and projectile Sprites, drawn
 * as of the first frame of the transition. Each frame the step moves them with the scroll and hides those that have left the Playfield (an OAM Sprite cannot be cut at
 * the left edge or at the HUD_Band, so it vanishes whole when its top left corner leaves).
 *
 * The Player_State is IN_TRANSITION from triggers_test until the last step, which asks for GROUNDED; the velocity is kept, and rules.c arrive then gives the arrival state
 * (airborne, climbing or standing, R14.23). */
#ifdef WORLD
#pragma code-name(push, "BANK2")
#pragma rodata-name(push, "BANK2")
#include "world.h"
#include "physics.h"
#include "rload.h"
#include "room.h"
#include "split.h"
#include "oam.h"

#define TX_ACTIVE       0x01    /* tx_flags: a Transition_Scroll is running */
#define TX_DIR_MASK     0x06    /*   bits 1 and 2: the Transition_Direction (left 0, right 1, up 2, down 3) */
#define TX_BAD_PHASE    0x08    /*   refused: the Non_Scrolling Room that the Player leaves does not rest in one nametable page, so the mirroring switch cannot keep the picture */
#define TX_UNALIGNED    0x10    /*   refused: the outgoing Camera is not on a 16 pixel line, so the scroll would start with a picture jump of up to 15 pixels (a Doorway region deeper than 8 pixels, R11.21) */
#define TX_SPEED_SHIFT  5       /*   bits 5 and 6: log2 of the Transition_Speed (1, 2, 4, 8) */
#define TX_ODD_COLUMN   0x80    /*   refused: the destination's horizontal ring origin would be odd (an Attribute_Table byte covers two columns) */
#define ST_GROUNDED     0       /* Player_State codes (physics.h) */

extern unsigned char ph_x[3];
extern unsigned char ph_y[3];
/* request_state (physics.h) is in bank 0: from this bank it is a banked call (task 9.4) */
void __fastcall__ queue_column(unsigned char col);                     /* world.s, bank 2: build and publish a Metatile column or row at the ring place of the origin */
void __fastcall__ queue_row(unsigned char row);
void __fastcall__ queue_row_edge(unsigned char row);                   /* world.s: the first row of a vertical scroll, with the outgoing edge row as an outside partner */
void __fastcall__ edge_capture(unsigned char row);                     /* world.s: the palettes of a row of the current Room into srow_edge */
extern unsigned char srow_erow;                                         /* stream.s: the row + 1 that srow_edge holds, 0 none */

unsigned char tx_flags;         /* TX_* */
unsigned int  tx_s;             /* pixels scrolled so far, 0 to 256 (192) */
unsigned char tx_w0u;           /* the ring unit of the first visible unit of the outgoing screen */
int tx_px, tx_py;               /* the Player's screen position in Playfield pixels (0, 0 is the top left of the Playfield) */
signed char tx_qx, tx_qy;       /* Bresenham: the whole part of the step per frame, */
unsigned char tx_rx, tx_ry;     /*   the remainder, */
unsigned char tx_errx, tx_erry; /*   and the running error, per axis */
unsigned char tx_oam_first;     /* the OAM entries (4 bytes each) of the outgoing Room's Sprites, set by the caller before transition_begin */
unsigned char tx_oam_count;

/* One Bresenham axis: D = end - start over n frames (26 to 256). Returns floor(D / n) and puts D - n * floor(D / n) (0 to n - 1) in *rem. |D| is a few hundred pixels at
 * most (the end is on the screen, the start at most a hitbox off it) and n at least 26, so the quotient is small: repeated subtraction, no division or multiplication
 * routine of the cc65 library. */
static signed char split_step(int d, unsigned int n, unsigned char *rem)
{
    unsigned int a = (d < 0) ? (unsigned int)-d : (unsigned int)d;
    unsigned int n4 = n << 2;
    signed char q = 0;
    while (a >= n4) {
        a -= n4;
        q += 4;
    }
    while (a >= n) {
        a -= n;
        ++q;
    }
    if (d < 0) {
        q = -q;
        if (a != 0) {
            a = n - a;
            --q;
        }
    }
    *rem = (unsigned char)a;
    return q;
}
/* Put the outgoing Room back (a refusal after the destination was opened). */
static void refuse(unsigned char index, unsigned int cam, unsigned int ring, unsigned char orig)
{
    room_open_for_transition(index);
    rl_cam = cam;
    rl_ring = ring;
    rl_orig = orig;
}

/* Begin the Transition_Scroll of the Doorway that triggers_test found (tr_rec), at Transition_Speed `speed` (1, 2, 4 or 8). Returns 0 when it began, 1 when it was refused: the
 * Doorway is a Fade_Transition Doorway, the speed is not allowed, the Room_Types do not fit the Transition_Axis (R11.6, R11.7), the Entry_Position is not within a byte of the
 * destination's screen (R11.17 is the Build_Tool's check), the outgoing Non_Scrolling Room is not in one nametable page (TX_BAD_PHASE) or the horizontal ring origin of the
 * destination would be odd (TX_ODD_COLUMN). A refused call leaves the Room, the Camera and the Player as they were (the reason is in tx_flags). */
unsigned char __fastcall__ transition_begin(unsigned char speed)
{
    const unsigned char *rec = tr_rec;
    unsigned char dir, dest, axis_v, fwd, scode, out_type, dest_type, cm, w0u, saved_index, saved_orig, flags, i;
    unsigned char kept = srow_erow;                     /* 2026-12 (task 30.7): not 0 when the trigger frame (tr_hit) kept the outgoing edge row; read once, so a refused start leaves none */
    unsigned char L, M;
    unsigned int saved_cam, saved_ring, win, cu, entry_x, entry_y, n;
    int sx0, sy0, ex, ey, t;
    srow_erow = 0;
    tx_flags = 0;                                       /* not running; a refusal leaves its reason here (TX_BAD_PHASE, TX_ODD_COLUMN, or 0) */
    if (speed == 1) {
        scode = 0;
    } else if (speed == 2) {
        scode = 1;
    } else if (speed == 4) {
        scode = 2;
    } else if (speed == 8) {
        scode = 3;
    } else {
        return 1;
    }
    dir = rec[9];
    dest = rec[10];
    entry_x = rec[12] | ((unsigned int)rec[13] << 8);
    entry_y = rec[14] | ((unsigned int)rec[15] << 8);
    if (rec[16] != 0 || dir > 3) {                      /* mode 0 is the Transition_Scroll, 1 the Fade_Transition */
        return 1;
    }
    axis_v = dir >> 1;
    fwd = dir & 1;
    L = axis_v ? 12 : 16;
    M = axis_v ? 27 : 32;
    out_type = rl_type;
    dest_type = room_peek_type(dest);
    if ((out_type == RL_HORIZONTAL && axis_v) || (out_type == RL_VERTICAL && !axis_v) || (dest_type == RL_HORIZONTAL && axis_v) || (dest_type == RL_VERTICAL && !axis_v)) {
        return 1;
    }
    saved_index = rl_index;
    saved_cam = rl_cam;
    saved_ring = rl_ring;
    saved_orig = rl_orig;
    cm = stream_mirror;
    sx0 = (int)((unsigned int)ph_x[1] | ((unsigned int)ph_x[2] << 8));
    sy0 = (int)((unsigned int)ph_y[1] | ((unsigned int)ph_y[2] << 8));
    flags = TX_ACTIVE | (dir << 1) | (scode << TX_SPEED_SHIFT);
    /* the ring unit of the first visible unit of the outgoing screen, and the Player's screen position */
    if (out_type == RL_HORIZONTAL) {
        win = (saved_cam + ((unsigned int)saved_orig << 4)) & 511;
        w0u = (unsigned char)(win >> 4);
        sx0 -= (int)saved_cam;
        if (win & 15) {
            flags |= TX_UNALIGNED;
        }
    } else if (out_type == RL_VERTICAL) {
        w0u = (unsigned char)(saved_ring >> 4);
        sy0 -= (int)saved_cam;
        if (saved_ring & 15) {
            flags |= TX_UNALIGNED;
        }
    } else if (cm == axis_v) {                          /* a Non_Scrolling Room rests in the ring of the mirroring it has */
        w0u = saved_orig;
    } else if (cm == 0) {                               /* horizontal ring to vertical ring: page A is slot 0, page B is slot 15 */
        if (saved_orig == 0) {
            w0u = 0;
        } else if (saved_orig == 16) {
            w0u = 15;
        } else {
            flags |= TX_BAD_PHASE;
        }
    } else {                                            /* vertical ring to horizontal ring */
        if (saved_orig == 0) {
            w0u = 0;
        } else if (saved_orig == 15) {
            w0u = 16;
        } else {
            flags |= TX_BAD_PHASE;
        }
    }
    if (flags & TX_BAD_PHASE) {                         /* checked before anything is changed */
        tx_flags = TX_BAD_PHASE;
        return 1;
    }
    if (flags & TX_UNALIGNED) {                         /* the window would start up to 15 pixels from the picture on the screen: the frame loop runs a Fade_Transition instead */
        tx_flags = TX_UNALIGNED;
        return 1;
    }
    if (axis_v && !kept) {                              /* 2026-12 (task 30.7 decision 1): the outgoing edge row (the top row going up, the bottom row going down), whose Attribute byte the */
        edge_capture((unsigned char)((saved_cam >> 4) + (fwd ? 11 : 0)));     /* destination's first row can share (27 slots, an odd ring); triggers_test (world.s tr_hit) keeps it in the */
    }                                                   /* trigger frame, so only a caller without a trigger frame (the probes) pays for it here */
    room_open_for_transition(dest);                     /* rl_type, rl_w, rl_h, rl_cam_max, rl_blob, stream_map and stream_w are the destination's from here on */
    cu = fwd ? 0 : (rl_cam_max >> 4);                   /* the destination Camera at the end, in units (R12.16) */
    i = (unsigned char)cu;                              /* cu mod M (cu is at most 240) */
    if (!axis_v) {
        i &= 31;                                        /* M is 32 */
    } else {
        while (i >= M) {
            i -= M;
        }
    }
    t = (int)w0u + (fwd ? (int)L : -(int)L) - (int)i;
    while (t < 0) {
        t += M;
    }
    while (t >= (int)M) {
        t -= M;
    }
    ex = (int)entry_x - (axis_v ? 0 : (int)(cu << 4));
    ey = (int)entry_y - (axis_v ? (int)(cu << 4) : 0);
    /* The other axis keeps the start value p, clamped so that the Player_Hitbox lies in the span of the Doorway (R12.10, R12.17): h is the hitbox's first pixel, e its last,
     * lo and the last pixel of the span are low bytes (a Room is at most 256 pixels across; len 256 is 0 and still gives the right last pixel). 8 bit arithmetic, and the
     * common case (the hitbox inside the span) is two compares, because a call with 16 bit math cost 1,200 cycles. A span shorter than the hitbox gives the low end.
     * A one-way Doorway has no reciprocal, so its own span stands in for the destination's; for a reciprocal pair the two are equal (R11.19). */
    {
        unsigned char h, e, lo;
        if (axis_v) {
            ex = sx0;
            h = (unsigned char)sx0 + ph_hbx;
            lo = rec[1];
            if (h < lo) {
                ex += lo - h;                           /* move up by the gap */
            } else {
                e = h + ph_hbw - 1;
                h = lo + rec[5] - 1;                    /* the last pixel of the span */
                if (e > h) {
                    ex -= e - h;                        /* move back by the overhang */
                }
            }
        } else {
            ey = sy0;
            h = (unsigned char)sy0 + ph_hby;
            lo = rec[3];
            if (h < lo) {
                ey += lo - h;
            } else {
                e = h + ph_hbh - 1;
                h = lo + rec[7] - 1;
                if (e > h) {
                    ey -= e - h;
                }
            }
        }
    }
    if ((!axis_v && (t & 1)) || (unsigned int)ex > 255 || (unsigned int)ey > 255) {
        refuse(saved_index, saved_cam, saved_ring, saved_orig);
        tx_flags = (!axis_v && (t & 1)) ? TX_ODD_COLUMN : 0;
        return 1;
    }
    n = ((unsigned int)L << 4) >> scode;                /* frames */
    if (ex == sx0) {                                    /* the kept axis (or a Player already at the Entry_Position): no division */
        tx_qx = 0;
        tx_rx = 0;
    } else {
        tx_qx = split_step(ex - sx0, n, &tx_rx);
    }
    if (ey == sy0) {
        tx_qy = 0;
        tx_ry = 0;
    } else {
        tx_qy = split_step(ey - sy0, n, &tx_ry);
    }
    tx_errx = 0;
    tx_erry = 0;
    tx_px = sx0;
    tx_py = sy0;
    tx_s = 0;
    tx_w0u = w0u;
    tx_flags = flags;
    rl_orig = (unsigned char)t;
    return 0;
}

/* One frame of the Transition_Scroll: call once per frame while it runs, then draw the Player at (tx_px, tx_py) and call wait_frame. Returns 1 while the transition goes on
 * and 0 on the call that completes it: the Camera, the ring position and the Player_Position are the destination's, and the Player_State is GROUNDED. */
unsigned char transition_step(void)
{
    unsigned char fl = tx_flags;
    unsigned char dir, axis_v, fwd, L, sp, sh, e, i, cu;
    unsigned int total, n, s_prev, win, ring_size, t, px, py;
    unsigned char *p;
    int v;
    if (!(fl & TX_ACTIVE)) {
        return 0;
    }
    dir = (fl & TX_DIR_MASK) >> 1;
    axis_v = dir >> 1;
    fwd = dir & 1;
    L = axis_v ? 12 : 16;
    total = (unsigned int)L << 4;
    sh = (fl >> TX_SPEED_SHIFT) & 3;
    sp = 1 << sh;
    n = total >> sh;
    cu = fwd ? 0 : (unsigned char)(rl_cam_max >> 4);
    s_prev = tx_s;
    tx_s = s_prev + sp;
    /* Streaming (R12.11): a new destination unit becomes visible when the scroll starts from a 16 pixel line */
    if ((s_prev & 15) == 0) {
        e = (unsigned char)(s_prev >> 4);
        e = fwd ? (unsigned char)(cu + e) : (unsigned char)(cu + L - 1 - e);
        if (axis_v) {
            if (s_prev == 0) {
                queue_row_edge(e);                      /* the destination's edge row: its partner half may be the outgoing Room's */
            } else {
                queue_row(e);
            }
        } else {
            queue_column(e);
        }
    } else if (tx_s >= total && fwd && rl_type != RL_NON_SCROLLING) {
        if (axis_v) {                                   /* the unit ahead of the screen, for the Camera that follows the Player (R10.19): column 16 or row 12 */
            queue_row(L);
        } else {
            queue_column(L);
        }
    }
    /* the Camera of this frame: the window of the ring, staged with the mirroring for the NMI */
    ring_size = axis_v ? 432 : 512;
    win = (unsigned int)tx_w0u << 4;
    if (fwd) {
        win += tx_s;
        if (win >= ring_size) {
            win -= ring_size;
        }
    } else if (win >= tx_s) {
        win -= tx_s;
    } else {
        win = win + ring_size - tx_s;
    }
    if (axis_v) {
        stream_cam_x = 0;
        if (win >= PAGE_B_PIXELS) {
            stream_cam_nt = 2;
            stream_cam_y = (unsigned char)(win - PAGE_B_PIXELS);
        } else {
            stream_cam_nt = 0;
            stream_cam_y = (unsigned char)(48 + win);
        }
    } else {
        stream_cam_x = (unsigned char)win;
        stream_cam_nt = (unsigned char)((win >> 8) & 1);
        stream_cam_y = 48;
    }
    stream_mirror = axis_v;
    split_vertical = axis_v;
    /* the Player (R12.10) */
    t = (unsigned int)tx_errx + tx_rx;
    v = tx_qx;
    if (t >= n) {
        t -= n;
        ++v;
    }
    tx_errx = (unsigned char)t;
    tx_px += v;
    t = (unsigned int)tx_erry + tx_ry;
    v = tx_qy;
    if (t >= n) {
        t -= n;
        ++v;
    }
    tx_erry = (unsigned char)t;
    tx_py += v;
    /* the outgoing Room's Sprites (R12.7) */
    p = oam_buf + ((unsigned int)tx_oam_first << 2);
    for (i = 0; i < tx_oam_count; ++i, p += 4) {
        if (p[OAM_Y] == OAM_HIDDEN_Y) {
            continue;
        }
        /* byte compares only: cc65 2.19 computed (int)byte - byte in a ?: with 8 bits and lost the borrow */
        if (axis_v) {                                   /* hidden above the Playfield (the HUD_Band covers lines 0 to 47, Y 47 is line 48) or below it */
            e = p[OAM_Y];
            if (fwd) {
                p[OAM_Y] = (e < (unsigned char)(47 + sp)) ? OAM_HIDDEN_Y : (unsigned char)(e - sp);
            } else {
                p[OAM_Y] = (e > (unsigned char)(238 - sp)) ? OAM_HIDDEN_Y : (unsigned char)(e + sp);
            }
        } else {                                        /* hidden past the left or the right edge of the screen */
            e = p[OAM_X];
            if (fwd) {
                if (e < sp) {
                    p[OAM_Y] = OAM_HIDDEN_Y;
                } else {
                    p[OAM_X] = (unsigned char)(e - sp);
                }
            } else if (e > (unsigned char)(255 - sp)) {
                p[OAM_Y] = OAM_HIDDEN_Y;
            } else {
                p[OAM_X] = (unsigned char)(e + sp);
            }
        }
    }
    if (tx_s < total) {
        return 1;
    }
    /* the last frame: the destination's Camera, ring position and Player_Position (R12.16, R12.17, R14.11) */
    rl_cam = (unsigned int)cu << 4;
    rl_ring = axis_v ? win : 0;
    px = (axis_v ? 0 : rl_cam) + (unsigned int)tx_px;          /* after N steps the sum is exactly the Entry_Position minus the destination Camera */
    py = (axis_v ? rl_cam : 0) + (unsigned int)tx_py;
    if (axis_v) {                                       /* the sub-pixel of the kept axis stays (the jump arc goes on), that of the Transition_Axis is 0 */
        ph_y[0] = 0;
    } else {
        ph_x[0] = 0;
    }
    ph_x[1] = (unsigned char)px;
    ph_x[2] = (unsigned char)(px >> 8);
    ph_y[1] = (unsigned char)py;
    ph_y[2] = (unsigned char)(py >> 8);
    (void)request_state(ST_GROUNDED);                   /* rules.c arrive keeps the velocity and an airborne state (R14.23) */
    tx_flags = fl & (unsigned char)~TX_ACTIVE;
    return 0;
}
#pragma rodata-name(pop)
#pragma code-name(pop)
#endif /* WORLD */
