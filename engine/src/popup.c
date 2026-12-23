/* The Message_Popup probe (task 15A.1; R39.4, R45.25 (amended); design 3.5 and 4; docs/spec-proposals/popup-messages-15a.md and popup-15a1.md). Built only with -D POPUP (`nesbuild build <project> --popup`),
 * code bank 7. game.c calls popup_frame once a pass while the popup shows, and on SELECT; the Player, the Enemies and the Camera wait (game_play returns), the HUD, the Sprites and the music go on.
 *
 * What it proves: a framed box of 1 to 3 lines of font text over a VISIBLE Room. The box is written into the nametable cells that the Camera shows (one Tile row a frame, as message.c does), with Tiles 0 to
 * 127 of the HUD bank only (the font, the fill Tile 0 and the two frame Tiles T_TOP and T_BOT) and palette 3, and for its scanlines two MMC3 IRQs chained after the HUD split IRQ write R0 (split.s, _pop_*): R0 = the
 * HUD bank at the top and R0 = the Area bank under it. A scanline shows the HUD bank across its whole width, so the box is a full-width band of whole Tile rows: a cell beside a narrower box would show a Room
 * Tile through the wrong bank. While the cells are written or restored the band is hidden by a PPUMASK write (Background off) in the same two IRQs, so the Room is never seen through the wrong bank. At the end
 * the Room cells of the band are queued again (queue_column for the 19 Metatile columns that the Camera shows, queue_row for the slots of the band in a Vertical_Scrolling Room, as message.c does).
 *
 * Geometry. The ring Tile rows t = 0 to 55 are the Tile rows of the content ring (page A rows 4 to 29, then page B rows 0 to 29 of a Vertical_Scrolling Room; t = 0 to 25 only in a Horizontal one). The Camera
 * shows ring pixel p on the first Playfield scanline 32 (p = 0 in a Horizontal Room; stream_cam_y - 32 on page A and stream_cam_y + 208 on page B), so ring row t starts on scanline 32 + 8 t - p, and the first
 * whole Tile row is t0 = ceil(p / 8) (the box is rounded to whole Tile rows of the Camera). The band has H = 4 (one line) or 8 (two or three lines) Tile rows, starts on a Tile row that begins an Attribute_Table
 * byte of its page (nametable row 0 mod 4), lies in one page and is the candidate closest to the middle of the whole Tile rows; it never starts on the first Tile row (the chain needs 2 or more scanlines between
 * its IRQs) and never has the ring wrap (t = 0) as an edge. Rows of the band: the top rule T_TOP, the lines of text (one Tile row each, centred in the screen columns 2 to 29: row 1 for one line, 2 and 4
 * for two, 1, 3 and 5 for three), the bottom rule T_BOT, the rest fill. */
#ifdef POPUP
#include "config_generated.h"
#undef ROOM_COUNT                  /* rload.h reads the Room count from room_dir, as in game.c */
#include "frame.h"
#include "physics.h"
#include "rload.h"
#include "room.h"
#include "split.h"
#include "world.h"
#pragma code-name(push, "BANK7")
#pragma rodata-name(push, "BANK7")
#define T_FILL        0              /* HUD bank Tile 0: solid colour 2 (black) */
#define T_TOP         126            /* the frame Tiles of the HUD bank (games/popup_world/graphics/hud.png) */
#define T_BOT         127
#define KIND_WRAP     0              /* split.s POP_* */
#define KIND_R0       1
#define KIND_MASK     2
#define PAGE_A_ROWS   26
#define RING_ROWS     56
#define TEXT_FIRST    2              /* the Title_Safe_Area: screen columns 2 to 29 (message.c) */
#define TEXT_WIDTH    28
#define MASK_BG       0x08           /* PPUMASK bit: Background on */
#define PP_IDLE       0
#define PP_OPEN       1
#define PP_HOLD       2
#define PP_CLOSE      3
#define PP_DRAIN      4
#define PP_OFF        5
#define COLUMNS       19             /* the Metatile columns of the 33 cells that the Camera shows, from an even one, with the Attribute_Table bytes that they share */
extern const unsigned char pop_text_count;    /* message_text.s: the bank 7 copy of the table (message.c in bank 8 has msg_text_*) */
extern const unsigned int pop_text_ptr[];
extern unsigned char pop_on, pop_run;
extern unsigned char pop_lat[4], pop_kind[4], pop_val[4];
#pragma wrapped-call(push, call_bank, 2)
void __fastcall__ queue_column(unsigned char col);
void __fastcall__ queue_row(unsigned char row);
#pragma wrapped-call(pop)
unsigned char popup_busy;            /* non-zero from the press until the Room is back (game.c) */
unsigned char pp_cycle;              /* the next text (the harness may write it) */
unsigned char pp_state;
unsigned char pp_t, pp_h, pp_top, pp_off, pp_ncells, pp_ntbit, pp_vert, pp_lines, pp_text;      /* not static: the harness reads them */
static unsigned char pp_ev_top, pp_ev_bot;       /* the phases of the chain that are the top and the bottom edge */
static unsigned int pp_first;                    /* restore: the first Metatile column, or the Room row of the first slot */
static unsigned char pp_count;                   /* restore: the columns or the slots */
/* The band's rows that hold a line: the table of (lines - 1) gives row offsets, 0 ends it. */
static const unsigned char row_of_line[3][3] = { { 1, 0, 0 }, { 2, 4, 0 }, { 1, 3, 5 } };
static const unsigned char *line_of(unsigned char text, unsigned char k)
{
    const unsigned char *p = (const unsigned char *)pop_text_ptr[text] + 1;
    while (k) {
        p += (unsigned char)(*p + 1);
        --k;
    }
    return p;
}
static unsigned char abs_diff(signed int a)
{
    return (unsigned char)(a < 0 ? -a : a);
}
/* The place of the band. Returns 0 when no candidate fits. Sets pp_top (the ring Tile row), pp_off (the first whole Tile row's scanline offset) in p_off and T through the return of events(). */
unsigned char p_off, p_u;
static unsigned char place_t0, place_f, place_best;
static void try_row(unsigned char t)
{
    unsigned char u, d;
    u = (t >= place_t0) ? (unsigned char)(t - place_t0) : (unsigned char)(t + RING_ROWS - place_t0);
    if (u < 1 || (unsigned char)(u + pp_h) > place_f) {
        return;
    }
    if (pp_vert && (t == 0 || (unsigned char)(t + pp_h) == RING_ROWS)) {
        return;
    }
    d = abs_diff((signed int)(2 * u + pp_h) - (signed int)place_f);
    if (d < place_best) {
        place_best = d;
        pp_top = t;
        p_u = u;
    }
}
static unsigned char place(void)
{
    unsigned int p;
    unsigned char t;
    if (pp_vert) {
        p = (stream_cam_nt & 2) ? (unsigned int)stream_cam_y + 208 : (unsigned int)stream_cam_y - 32;
    } else {
        p = 0;
    }
    place_t0 = (unsigned char)((p + 7) >> 3);              /* 0 to 56 */
    if (place_t0 >= RING_ROWS) {
        place_t0 = 0;
    }
    p_off = (unsigned char)((8 - (p & 7)) & 7);
    place_f = (p & 7) ? 25 : 26;
    place_best = 0xFF;
    for (t = 0; (unsigned char)(t + pp_h) <= PAGE_A_ROWS; t += 4) {         /* page A: ring rows 0, 4, 8, .. (nametable rows 4, 8, ..), the band ends on ring row 25 at most (nametable row 29) */
        try_row(t);
    }
    if (pp_vert) {
        for (t = PAGE_A_ROWS; (unsigned char)(t - PAGE_A_ROWS + pp_h) <= 30; t += 4) {     /* page B: ring rows 26, 30, .. (nametable rows 0, 4, ..) */
            try_row(t);
        }
    }
    return (unsigned char)(place_best != 0xFF);
}
/* The chain: the edges (and the ring wrap of the Camera) in scanline order. W is the scanline whose horizontal blank takes the write; the IRQ is on W - 1. */
static void events(void)
{
    unsigned char w[3], k[3], n = 0, i, j, tw, tk, prev = 31, d;
    unsigned char top = (unsigned char)(32 + p_off + 8 * p_u);        /* the first scanline of the band */
    w[0] = (unsigned char)(top - 1);
    k[0] = 1;
    w[1] = (unsigned char)(top + 8 * pp_h - 1);
    k[1] = 2;
    n = 2;
    if (pp_vert && (stream_cam_nt & 2) && stream_cam_y >= 33) {
        d = (unsigned char)(240 - stream_cam_y);
        if (d >= 2) {                                   /* d = 1 is done inside the first handler (split.s) */
            w[2] = (unsigned char)(31 + d);
            k[2] = 0;
            n = 3;
        }
    }
    for (i = 1; i < n; ++i) {                           /* insertion sort on W */
        tw = w[i];
        tk = k[i];
        for (j = i; j > 0 && w[j - 1] > tw; --j) {
            w[j] = w[j - 1];
            k[j] = k[j - 1];
        }
        w[j] = tw;
        k[j] = tk;
    }
    for (i = 0; i < n; ++i) {
        pop_lat[i] = (unsigned char)(w[i] - prev - 1);   /* the latch written one IRQ earlier: the counter reloads on the next line, so the IRQ is on line W - 1 */
        prev = w[i];
        pop_kind[i + 1] = KIND_MASK;
        pop_val[i + 1] = (unsigned char)(ppu_mask & ~MASK_BG);
        if (k[i] == 1) {
            pp_ev_top = (unsigned char)(i + 1);
        } else if (k[i] == 2) {
            pp_ev_bot = (unsigned char)(i + 1);
        } else {
            pop_kind[i + 1] = KIND_WRAP;
        }
    }
    pop_lat[n] = 0;
    pop_val[pp_ev_bot] = ppu_mask;                       /* hidden: Background off at the top, on again at the bottom */
}
static void shown(unsigned char on)
{
    if (on) {
        pop_val[pp_ev_top] = SPLIT_HUD_R0;
        pop_kind[pp_ev_top] = KIND_R0;
        pop_val[pp_ev_bot] = area_r0;
        pop_kind[pp_ev_bot] = KIND_R0;
    } else {
        pop_kind[pp_ev_top] = KIND_MASK;
        pop_val[pp_ev_top] = (unsigned char)(ppu_mask & ~MASK_BG);
        pop_kind[pp_ev_bot] = KIND_MASK;
        pop_val[pp_ev_bot] = ppu_mask;
    }
}
/* The PPU address of the first cell of ring Tile row t: the page A cells from nametable row 4, the page B cells from row 0 at $2800 (stream.s tile_addr); a Horizontal Room has page A only, in the Camera's page. */
static unsigned int row_addr(unsigned char t)
{
    return (t < PAGE_A_ROWS) ? (unsigned int)(0x2000 + ((unsigned int)(pp_ntbit & 1) << 10) + ((unsigned int)(4 + t) << 5)) : (unsigned int)(0x2800 + ((unsigned int)(t - PAGE_A_ROWS) << 5));
}
/* One entry of the PPU ring (popup_a.s pp_seg): `len` bytes at `addr` from `src`, or `val` repeated when src is 0. */
unsigned int pps_addr;
unsigned char pps_len, pps_val;
const unsigned char *pps_src;
unsigned char __fastcall__ pp_seg(void);
unsigned int pr_base;                              /* the Tile row being drawn: the address of its column 0 in the Camera's page, */
unsigned char pr_fill, pr_tl, pr_c0, pr_k0, pr_k1;  /*   its fill Tile, and its line of text: length, first cell, the cells to queue */
const unsigned char *pr_text;                      /*   and the Tiles of the line */
void pp_cells(void);                               /* popup_a.s: queues the cells [pr_k0, pr_k1) of the row (the arguments are globals: cc65 pushes every argument, and a C version of this loop cost 2,000 cycles a frame) */
/* The draw: one run of at most 12 cells of one Tile row a frame (pp_cells), so that a frame costs 366 to 1,023 cycles (mean 694; budget 800, see the note of task 15A.1), then the Attribute_Table rows, one a frame. */
static unsigned char pp_r, pp_new, pp_a;            /* the draw cursor: the band row, 1 when the next call starts a row, and the Attribute_Table row */
static unsigned char row_line[8];                   /* the line of text that a band row holds, 0xFF for none (worked out in open_popup) */
static const unsigned char *line_text[3];           /* the Tiles of each line, and their number */
static unsigned char line_len[3];
static void draw_row(void)
{
    unsigned char n;
    if (pp_new) {
        pp_new = 0;
        if (pp_r) {
            pr_base += 32;                          /* the next Tile row of the same page (the first one is set in open_popup) */
        }
        n = row_line[pp_r];
        pr_tl = 0;
        pr_fill = T_FILL;
        if (n != 0xFF) {
            pr_text = line_text[n];
            pr_tl = line_len[n];
            pr_c0 = (unsigned char)(TEXT_FIRST + ((TEXT_WIDTH - pr_tl) >> 1));
        } else if (pp_r == 0) {
            pr_fill = T_TOP;
        } else if (pp_r == (unsigned char)(pp_h - 1)) {
            pr_fill = T_BOT;
        }
        pr_k0 = 0;
        pr_k1 = pp_ncells;
    }
    pp_cells();                                     /* one run of at most 12 cells */
    if (pr_k0 >= pr_k1) {
        ++pp_r;
        pp_new = 1;
    }
}
/* The Attribute_Table bytes of the band's `a`th group of 4 Tile rows: palette 3 in every quadrant of the groups that the cells touch. */
static unsigned int pp_abase;                       /* the address of the first Attribute_Table byte of the band's first group of 4 Tile rows (in the Camera's page) */
static unsigned char pp_g0, pp_groups1, pp_groups2; /* the first group, and the bytes in the Camera's page and in the other page */
static void draw_attr(void)
{
    pps_val = 0xFF;
    pps_src = 0;
    pps_addr = pp_abase + (unsigned int)((unsigned int)pp_a << 3) + pp_g0;
    pps_len = pp_groups1;
    (void)pp_seg();
    if (pp_groups2) {
        pps_addr = ((pps_addr - pp_g0) ^ 0x0400) & 0xFFF8;
        pps_len = pp_groups2;
        (void)pp_seg();
    }
}
static unsigned char open_popup(void)
{
    unsigned char id = pp_cycle, n;
    if (!pop_text_count) {
        return 0;
    }
    if (id >= pop_text_count) {
        id = 0;
    }
    pp_cycle = (unsigned char)(id + 1);
    pp_text = id;
    pp_lines = ((const unsigned char *)pop_text_ptr[id])[0];
    pp_h = (pp_lines == 1) ? 4 : 8;
    pp_vert = (unsigned char)(rl_type == RL_VERTICAL);
    pp_off = pp_vert ? 0 : (unsigned char)(stream_cam_x >> 3);
    pp_ncells = pp_vert ? 32 : 33;
    pp_ntbit = stream_cam_nt;
    if (!place()) {
        return 0;
    }
    events();
    for (n = 0; n < 8; ++n) {
        row_line[n] = 0xFF;
    }
    for (n = 0; n < pp_lines; ++n) {
        line_text[n] = line_of(pp_text, n);
        line_len[n] = line_text[n][0];
        ++line_text[n];
        row_line[row_of_line[pp_lines - 1][n]] = n;
    }
    pr_base = row_addr(pp_top);
    pp_g0 = (unsigned char)(pp_off >> 2);
    pp_groups1 = (unsigned char)(8 - pp_g0);
    pp_groups2 = (unsigned char)((pp_vert ? 8 : 9) - pp_groups1);
    if ((signed char)pp_groups2 < 0) {
        pp_groups1 = (unsigned char)(pp_vert ? 8 : 9);
        pp_groups2 = 0;
    }
    pp_abase = (pp_top < PAGE_A_ROWS) ? (unsigned int)(0x23C0 + ((unsigned int)(pp_ntbit & 1) << 10) + (((unsigned int)(4 + pp_top) >> 2) << 3))
                                      : (unsigned int)(0x2BC0 + (((unsigned int)(pp_top - PAGE_A_ROWS) >> 2) << 3));
    pp_r = 0;
    pp_a = 0;
    pp_new = 1;
    pop_on = 1;                                         /* the NMI of the next frame latches it: the band is hidden until the cells are written */
    pp_t = 0;
    return 1;
}
/* The restore: Metatile columns, or the Room rows of the slots of the band. */
static void restore_plan(void)
{
    unsigned char s0;
    if (pp_vert) {
        s0 = (unsigned char)(rl_ring >> 4);
        pp_count = (unsigned char)(pp_h >> 1);
        pp_first = (unsigned char)(pp_top >> 1);        /* the slot of the first Tile row of the band */
        pp_first = (unsigned int)(rl_cam >> 4) + (unsigned char)(((unsigned char)pp_first + 28 - s0) % 28);
    } else {
        pp_first = (rl_cam >> 4) & 0xFFFE;
        pp_count = (unsigned char)((rl_w - pp_first < COLUMNS) ? (rl_w - pp_first) : COLUMNS);
    }
}
void popup_end(void)                 /* an empty function: the harness reads the cycle counter at its entry to measure popup_frame (test_harness/lua/popup_probe.lua) */
{
}
static void popup_step(unsigned char pressed)
{
    switch (pp_state) {
    case PP_IDLE:
        if (!(pressed & PH_PAD_SELECT)) {
            return;
        }
        if (!open_popup()) {
            return;
        }
        popup_busy = 1;
        pp_state = PP_OPEN;
        break;
    case PP_OPEN:
        if (pp_r < pp_h) {
            draw_row();
        } else if (pp_a < (unsigned char)(pp_h >> 2)) {
            draw_attr();
            ++pp_a;
        } else {
            shown(1);                                   /* the last entry reached the PPU in the NMI that began this frame: the band shows from this frame on */
            pp_state = PP_HOLD;
            break;
        }
        ++pp_t;
        break;
    case PP_HOLD:
        if (pressed & PH_PAD_SELECT) {
            shown(0);
            restore_plan();
            pp_t = 0;
            pp_state = PP_CLOSE;
        }
        break;
    case PP_CLOSE:
        if (pp_t < pp_count) {
            if (pp_vert) {
                unsigned int r = pp_first + pp_t;
                queue_row((unsigned char)r);            /* the slot of Tile rows 2 k and 2 k + 1 of the band, one slot a frame (message.c): the Room row of ring slot s0 + k */
            } else {
                queue_column((unsigned char)(pp_first + pp_t));
            }
            ++pp_t;
        } else {
            pp_state = PP_DRAIN;
        }
        break;
    case PP_DRAIN:
        if (ppu_head == ppu_tail) {                     /* everything is in the PPU: this frame's picture is the restored Room, still hidden */
            pop_on = 0;
            pp_state = PP_OFF;
        }
        break;
    default:                                            /* the NMI of this frame latched pop_on = 0: the chain is off */
        pp_state = PP_IDLE;
        popup_busy = 0;
        break;
    }
}
void popup_frame(unsigned char pressed)
{
    popup_step(pressed);
    popup_end();
}
#pragma rodata-name(pop)
#pragma code-name(pop)
#endif /* POPUP */
