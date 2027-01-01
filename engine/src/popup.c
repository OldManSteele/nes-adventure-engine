/* The Message_Popup (task 15A.1 probe, task 15A.2 game ROM; R39.4, R45.25 (amended), R2.10; design 3.5 and 4; docs/spec-proposals/popup-messages-15a.md and popup-15a1.md). Built with -D POPUP, code bank 7: the game ROM
 * links it whenever its content has an Ability or key item message or a Boss title card (build.py popup_in_use), and item.c shows the Ability message with popup_ability. The probe (`nesbuild build <project> --popup`)
 * adds -D POPUP_PROBE: game.c calls popup_frame once a pass while the popup shows, and on SELECT; the Player, the Enemies and the Camera wait (game_play returns), the HUD, the Sprites and the music go on.
 *
 * What it proves: a framed box of 1 to 3 lines of font text over a VISIBLE Room. The box is written into the nametable cells that the Camera shows (one Tile row a frame, as message.c does), with Tiles 0 to
 * 127 of the HUD bank only (the font, the fill Tile 0 and the six border Tiles 120 to 125) and palette 3, and for its scanlines two MMC3 IRQs chained after the HUD split IRQ write R0 (split.s, _pop_*): R0 = the
 * HUD bank at the top and R0 = the Area bank under it. A scanline shows the HUD bank across its whole width, so the box is a full-width band of whole Tile rows: a cell beside a narrower box would show a Room
 * Tile through the wrong bank. While the cells are written or restored the band is hidden by a PPUMASK write (Background off) in the same two IRQs, so the Room is never seen through the wrong bank. At the end
 * the Room cells of the band are queued again (queue_column for the 19 Metatile columns that the Camera shows, queue_row for the slots of the band in a Vertical_Scrolling Room, as message.c does).
 *
 * Geometry. The ring Tile rows t = 0 to 53 are the Tile rows of the content ring (page A rows 6 to 29, then page B rows 0 to 29 of a Vertical_Scrolling Room; t = 0 to 23 only in a Horizontal one). The Camera
 * shows ring pixel p on the first Playfield scanline 48 (p = 0 in a Horizontal Room; stream_cam_y - 48 on page A and stream_cam_y + 192 on page B), so ring row t starts on scanline 48 + 8 t - p, and the first
 * whole Tile row is t0 = ceil(p / 8) (the box is rounded to whole Tile rows of the Camera). The band has H = 4 (one line) or 8 (two or three lines) Tile rows, starts on a Tile row that begins an Attribute_Table
 * byte of its page (nametable row 0 mod 4), lies in one page and is the candidate closest to the middle of the whole Tile rows; it never starts on the first Tile row (the chain needs 2 or more scanlines between
 * its IRQs) and never has the ring wrap (t = 0) as an edge. Rows of the band: the top rule T_RULE with the corners, the lines of text (one Tile row each, centred in the screen columns 3 to 28: row 1 for one line, 2 and 4
 * for two, 1, 3 and 5 for three), the bottom rule, the rest fill; every row except the rules has T_SIDE in the screen columns 2 and 29, and Tile 0 in the cells outside the border (task 15A.2). */
#ifdef POPUP
#include "config_generated.h"
#undef ROOM_COUNT                  /* rload.h reads the Room count from room_dir, as in game.c */
#include "boss.h"
#include "frame.h"
#define IN_BANK7
#include "message.h"
#undef IN_BANK7
#include "physics.h"
#include "rload.h"
#include "room.h"
#include "split.h"
#include "world.h"
#pragma code-name(push, "BANK7")
#pragma rodata-name(push, "BANK7")
#define T_FILL        0              /* HUD bank Tile 0: solid colour 2 (black) */
#define T_TL          120            /* the border Tiles of the HUD bank (task 15A.2): the Build_Tool draws them (popup_frame.py) and refuses a hud.yaml that names them; the line is 2 pixels wide through the middle of the Tile, */
#define T_TR          121            /*   so one rule Tile and one side Tile serve the top and the bottom, the left and the right; Tiles 126 and 127 are the HUD stripes (chr.s) */
#define T_BL          122
#define T_BR          123
#define T_SIDE        124
#define T_RULE        125
#define KIND_WRAP     0              /* split.s POP_* */
#define KIND_R0       1
#define KIND_MASK     2
#define POP_CLOSE     2              /* split.s POP_CLOSE: pop_on asks the NMI to turn the chain off */
#define PAGE_A_ROWS   24             /* task 30: the HUD_Band is 6 tile rows, so page A has 24 Playfield rows (nametable rows 6 to 29) */
#define RING_ROWS     54
#define TEXT_FIRST    3              /* the border takes the screen columns 2 and 29 (the Title_Safe_Area is pixels 16 to 239: columns 2 to 29): the text is in columns 3 to 28 (popup_a.s knows 3 and 29) */
#define TEXT_WIDTH    26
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
#ifdef POPUP_PROBE
unsigned char pp_cycle;              /* the next text (the harness may write it) */
#endif
unsigned char pp_state;
/* Task 15A.2 part 2a-fix (RAM, .kiro/specs/nes-adventure-engine/ram-budget.md): the other variables of the popup take no RAM of their own. popup_a.s defines them as overlays: the ones that the draw and the hold use
 * lie in stream_buf (stream.s), which nothing writes while a popup is open (the main loop waits, the NMI only reads it while stream_pending is set, and the popup opens only with no entry pending);
 * the restore's queue_column and queue_row build into stream_buf, so the 5 bytes that the close still uses (pp_t, pp_vert, pp_first, pp_count) lie on message.c's draw variables, which only
 * that file's Message_Screen uses while it runs. popup_busy and pp_state keep their own bytes: game.c and the next popup read them between popups. */
extern unsigned char pp_t, pp_h, pp_top, pp_off, pp_ncells, pp_ntbit, pp_vert, pp_lines, pp_text;      /* not static: the harness reads them */
extern unsigned char pp_ev_top, pp_ev_bot;       /* the phases of the chain that are the top and the bottom edge */
extern unsigned int pp_first;                    /* restore: the first Metatile column, or the Room row of the first slot */
extern unsigned char pp_count;                   /* restore: the columns or the slots */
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
extern unsigned char p_off, p_u;
extern unsigned char place_t0, place_f, place_best;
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
        p = (stream_cam_nt & 2) ? (unsigned int)stream_cam_y + 192 : (unsigned int)stream_cam_y - 48;
    } else {
        p = 0;
    }
    place_t0 = (unsigned char)((p + 7) >> 3);              /* 0 to 54 */
    if (place_t0 >= RING_ROWS) {
        place_t0 = 0;
    }
    p_off = (unsigned char)((8 - (p & 7)) & 7);
    place_f = (p & 7) ? 23 : 24;
    place_best = 0xFF;
    for (t = 2; (unsigned char)(t + pp_h) <= PAGE_A_ROWS; t += 4) {         /* page A: ring rows 2, 6, 10, .. (nametable rows 8, 12, ..: not row 6, whose Attribute byte row is shared with the HUD), the band ends on ring row 23 at most (nametable row 29) */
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
    unsigned char w[3], k[3], n = 0, i, j, tw, tk, prev = 47, d;
    unsigned char top = (unsigned char)(48 + p_off + 8 * p_u);        /* the first scanline of the band */
    w[0] = (unsigned char)(top - 1);
    k[0] = 1;
    w[1] = (unsigned char)(top + 8 * pp_h - 1);
    k[1] = 2;
    n = 2;
    if (pp_vert && (stream_cam_nt & 2) && stream_cam_y >= 49) {
        d = (unsigned char)(240 - stream_cam_y);
        if (d >= 2) {                                   /* d = 1 is done inside the first handler (split.s) */
            w[2] = (unsigned char)(47 + d);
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
/* The PPU address of the first cell of ring Tile row t: the page A cells from nametable row 6, the page B cells from row 0 at $2800 (stream.s tile_addr); a Horizontal Room has page A only, in the Camera's page. */
static unsigned int row_addr(unsigned char t)
{
    return (t < PAGE_A_ROWS) ? (unsigned int)(0x2000 + ((unsigned int)(pp_ntbit & 1) << 10) + ((unsigned int)(6 + t) << 5)) : (unsigned int)(0x2800 + ((unsigned int)(t - PAGE_A_ROWS) << 5));
}
/* One entry of the PPU ring (popup_a.s pp_seg): `len` bytes at `addr` from `src`, or `val` repeated when src is 0. */
extern unsigned int pps_addr;
extern unsigned char pps_len, pps_val;
extern const unsigned char *pps_src;
unsigned char __fastcall__ pp_seg(void);
extern unsigned int pr_base;                           /* the Tile row being drawn: the address of its column 0 in the Camera's page, */
extern unsigned char pr_fill, pr_tl, pr_c0, pr_k0, pr_k1;  /*   its fill Tile, and its line of text: length, first cell, the cells to queue */
extern const unsigned char *pr_text;                   /*   and the Tiles of the line */
extern unsigned char pr_kind;                           /* the row kind: 0 a text, blank or fill row, 1 the top row, 2 the bottom row; popup_a.s holds the tables of the cells 0 to 2 and 29 on (the border and the Tile 0 cells outside it) */
void pp_cells(void);                               /* popup_a.s: queues the cells [pr_k0, pr_k1) of the row (the arguments are globals: cc65 pushes every argument, and a C version of this loop cost 2,000 cycles a frame) */
/* The draw: draw_row queues one run of at most 12 cells of one Tile row (pp_cells). The open (popup_step PP_OPEN) queues a whole Tile row a frame (PP_OPEN calls draw_row until the row is done: about 5 to 8 runs, 62 to 80 flush units of the budget of 80; an NMI that cannot write it all finishes it in the next frame),
 * then both Attribute_Table rows in one frame (task 31 speed-up; before it: one run a frame, 42 to 53 frames for an 8-row band). The Teleport_Menu redraw (desk_text) still calls draw_row, one run a frame. */
extern unsigned char pp_r, pp_new, pp_a;            /* the draw cursor: the band row, 1 when the next call starts a row, and the Attribute_Table row */
extern const unsigned char *line_text[3];           /* the Tiles of each line; the byte before them is the length (message_text.s) */
static const unsigned char line_at_row[24] = {     /* the line of text that band row r holds (0xFF none), by the line count: rows 1; 2 and 4; 1, 3 and 5; in ROM (the slice game ROM had 17 bytes of RAM free; a loop cost 300 cycles in a draw frame) */
    0xFF, 0, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,  0xFF, 0xFF, 0, 0xFF, 1, 0xFF, 0xFF, 0xFF,  0xFF, 0, 0xFF, 1, 0xFF, 2, 0xFF, 0xFF };
static void draw_row(void)
{
    unsigned char n;
    if (pp_new) {
        pp_new = 0;
        if (pp_r) {
            pr_base += 32;                          /* the next Tile row of the same page (the first one is set in open_popup) */
        }
        n = line_at_row[(unsigned char)((unsigned char)(pp_lines << 3) + pp_r - 8)];      /* one 8-bit index (a two-dimensional one cost 16-bit arithmetic) */
        pr_tl = 0;
        pr_fill = T_FILL;
        pr_kind = (unsigned char)(pp_r == 0 ? 1 : pp_r == (unsigned char)(pp_h - 1) ? 2 : 0);
        if (n != 0xFF) {
            pr_text = line_text[n];
            pr_tl = line_text[n][-1];
            pr_c0 = (unsigned char)(TEXT_FIRST + ((TEXT_WIDTH - pr_tl) >> 1));
        } else if (pr_kind) {
            pr_fill = T_RULE;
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
extern unsigned int pp_abase;                       /* the address of the first Attribute_Table byte of the band's first group of 4 Tile rows (in the Camera's page) */
extern unsigned char pp_g0, pp_groups1, pp_groups2; /* the first group, and the bytes in the Camera's page and in the other page */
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
static unsigned char open_popup(unsigned char id)
{
    unsigned char n;
    if (id >= pop_text_count) {
        return 0;
    }
    pp_text = id;
    pp_lines = ((const unsigned char *)pop_text_ptr[id])[0];
    pp_h = (pp_lines == 1) ? 4 : 8;
    pp_vert = (unsigned char)(rl_type == RL_VERTICAL);
    pp_off = pp_vert ? 0 : (unsigned char)(stream_cam_x >> 3);
    pp_ncells = (rl_type == RL_HORIZONTAL) ? 33 : 32;     /* 2026-12 (task 29.3): 33 cells (a fine-scrolled Camera shows part of a 33rd column) only in a Horizontal Room; a Non_Scrolling Room shows exactly 32, and a 33rd cell and a 9th
                                                         * Attribute_Table byte went into the other nametable, which the restore (16 columns) never wrote back: a later Horizontal Room showed them in palette 3 during its black load */
    pp_ntbit = stream_cam_nt;
    if (!place()) {
        return 0;
    }
    events();
    for (n = 0; n < pp_lines; ++n) {
        line_text[n] = line_of(pp_text, n) + 1;
    }
    pr_base = row_addr(pp_top);
    pp_g0 = (unsigned char)(pp_off >> 2);
    pp_groups1 = (unsigned char)(8 - pp_g0);
    pp_groups2 = (unsigned char)((unsigned char)(pp_ncells - 24) - pp_groups1);     /* 9 Attribute_Table bytes for 33 cells, 8 for 32 */
    if ((signed char)pp_groups2 < 0) {
        pp_groups1 = (unsigned char)(pp_ncells - 24);
        pp_groups2 = 0;
    }
    pp_abase = (pp_top < PAGE_A_ROWS) ? (unsigned int)(0x23C0 + ((unsigned int)(pp_ntbit & 1) << 10) + (((unsigned int)(6 + pp_top) >> 2) << 3))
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
        pp_first = (unsigned int)(rl_cam >> 4) + (unsigned char)(((unsigned char)pp_first + 27 - s0) % 27);
    } else {
        pp_first = (rl_cam >> 4) & 0xFFFE;
        pp_count = (unsigned char)((rl_w - pp_first < COLUMNS) ? (rl_w - pp_first) : COLUMNS);
    }
}
void popup_end(void)                 /* an empty function: the harness reads the cycle counter at its entry to measure popup_frame (test_harness/lua/popup_probe.lua) */
{
}
void popup_step(unsigned char pressed)   /* not static: the harness measures it (popup_step to popup_end) */
{
    switch (pp_state) {
#ifdef POPUP_PROBE
    case PP_IDLE:
        if (!(pressed & PH_PAD_SELECT)) {
            return;
        }
        {
            unsigned char id = pp_cycle;
            if (stream_pending) {
                return;                                 /* a Streaming entry is still waiting for the NMI: the popup's variables lie in stream_buf (see the top), so it opens on a later press */
            }
            if (id >= pop_text_count) {
                id = 0;
            }
            pp_cycle = (unsigned char)(id + 1);
            if (!open_popup(id)) {
                return;
            }
        }
        popup_busy = 1;
        pp_state = PP_OPEN;
        break;
#endif
    case PP_OPEN:
        if (ppu_head != ppu_tail) {
            break;                                      /* the NMI has not written everything of the last frame (a HUD entry took part of its budget): wait, so that no run finds the ring full and every row fits it */
        }
        if (pp_r < pp_h) {
            unsigned char r = pp_r;                     /* one whole Tile row in one frame: draw_row until it moves to the next row. It is 5 to 8 runs of at most 12 cells, about 62 to 80 flush units of the budget of 80 and at most about 60 ring bytes of 127;
                                                         * the ring is empty (above), so every run fits; a row of more than 80 units is finished by the next NMI and the check above waits for it */
            do {
                draw_row();
            } while (pp_r == r);
        } else if (pp_a < (unsigned char)(pp_h >> 2)) {
            do {
                draw_attr();                            /* both Attribute_Table rows of an 8-row band in one frame: 2 entries each, 42 flush units in all */
                ++pp_a;
            } while (pp_a < (unsigned char)(pp_h >> 2));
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
            pop_on = POP_CLOSE;                         /* task 15A.2 part 2a-lag: the NMI turns the chain off (_pop_run and _pop_on 0) and so pays nothing in a frame without a popup (split.s) */
            pp_state = PP_OFF;
        }
        break;
    default:                                            /* the NMI of this frame latched pop_on = 0: the chain is off */
        pp_state = PP_IDLE;
        popup_busy = 0;
        break;
    }
    popup_end();
}
#ifdef POPUP_PROBE
void popup_frame(unsigned char pressed)
{
    popup_step(pressed);
}
#endif
/* The game ROM's Ability or key item message (task 15A.2, called from item.c ability_message in code bank 6; message.h): the text of Ability `ability` (its ability_table row names an id of pop_text_ptr, the same as msg_text_ptr) as a
 * popup, shown until the Player has been frozen for POPUP_FROZEN_FRAMES frames in all (the draw, the hold and the restore).
 * The routine runs its own frame loop, one wait_frame a frame, so nothing lags and the Player, the Enemies, the Camera and the HUD wait where they were; the Sprites stay (popup-messages-15a decision 4). The Player is frozen
 * for the whole display (R22.8) and goes back to the state it left at the end (R22.10). The Room is restored cell by cell (popup_step PP_CLOSE) before the state is given back. */
#define POPUP_FROZEN_FRAMES 184                         /* task 15A.2 part 2a-fix: the frames that the Player is frozen in all (the draw, the hold and the restore of the Room; the old Message_Screen froze it for 180 to 204, the whole is at most 200) */
#define POPUP_CLOSE_EXTRA   3                           /* the frames of the close besides the one a Metatile column or slot: the switch to PP_DRAIN, the drain and PP_OFF to PP_IDLE */
extern const unsigned char ability_table[];             /* data bank (abilities.py): u8 count, then id, effect, message id */
extern const unsigned char ability_table_bank;          /* game_data.s defines it as a constant below 256 */
#pragma zpsym("ability_table_bank")
extern const unsigned char pop_ab_id[];                 /* popup_a.s: ability_table - 2, so that pop_ab_id[i] is the id of the row whose message id is ability_table[i] (one absolute,Y load each) */
static unsigned char pp_f;                              /* task 15A.3: the frames frozen so far (one a frame_f; before popup_run starts, the id of the text) */
static unsigned char pp_card;                           /* BS_CARD for the Boss title card (so that boss_seen & pp_card is the card's countdown), 0 for the Ability message; the 2 bytes are RAM of their own (message.c gives up 5 in a ROM with the popup) */
static void frame_f(void)
{
    if (boss_seen & pp_card) {
        boss_frame();                                   /* the card's countdown runs in the draw frames too: the card lasts BR_FRAMES from its first frame (the old message.c show()) */
    }
    wait_frame();
    ++pp_f;
}
static void card_countdown(void)
{
    while (boss_seen & BS_CARD) {
        frame_f();                                      /* frame_f calls boss_frame */
    }
}
/* The one display of both messages (task 15A.3 shares it to keep bank 7 small). The Ability message (pp_card 0): the hold is what remains of POPUP_FROZEN_FRAMES after the draw and before the restore.
 * The Boss title card (pp_card BS_CARD): every frame_f of the open and the draw calls boss_frame, so the card lasts BR_FRAMES from its first frame, the draw included; the hold calls boss_frame each frame until it clears BS_CARD (no frame counter: the hold has no fixed
 * length). If BS_CARD clears during the draw, the draw finishes and the hold is empty. boss_frame in the spawning state writes only boss_state, boss_timer and boss_seen, so it leaves the overlays (stream_buf and message.c's show() variables) alone. */
static void __fastcall__ popup_run(unsigned char text)
{
    pp_f = 0;
    if (!request_state(PH_ST_FROZEN)) {
        return;                                         /* the table forbids the move (dead, in a transition): no display (a card is tried again on the next frame, as message_card did) */
    }
    while (stream_pending) {
        frame_f();                                      /* the popup's variables lie in stream_buf (see the top): the NMI takes the waiting Streaming entry first */
    }
    if (open_popup(text)) {
        popup_busy = 1;
        pp_state = PP_OPEN;
        frame_f();                                      /* the NMI latches pop_on: the band is hidden before the first cell is written (as the probe's open frame) */
        while (pp_state != PP_HOLD) {
            popup_step(0);
            frame_f();
        }
        if (pp_card) {
            card_countdown();                           /* the hold of the card: boss_timer counts down, one frame each */
        } else {
            restore_plan();                             /* the restore's length (pp_count frames, a column or a slot each); popup_step computes the same again at the close */
            while ((unsigned char)(pp_f + pp_count) < (unsigned char)(POPUP_FROZEN_FRAMES - POPUP_CLOSE_EXTRA)) {
                frame_f();                              /* the hold: what remains of POPUP_FROZEN_FRAMES after the draw and before the restore */
            }
        }
        popup_step(PH_PAD_SELECT);                      /* HOLD to CLOSE: the band is hidden again, then the cells of the Room are queued one a frame (PP_CLOSE), the PPU queue drains and the chain goes off */
        while (pp_state != PP_IDLE) {
            wait_frame();
            popup_step(0);                              /* PP_OFF to PP_IDLE: the NMI of this frame latched pop_on = 0, the chain is off */
        }
    } else if (pp_card) {
        card_countdown();                               /* no band could be placed: the countdown only, nothing drawn */
    }
    (void)request_state(ph_resume);                     /* R22.10 */
}
void __fastcall__ popup_ability(unsigned char ability)
{
    unsigned char old = bank_r7, i;
    mmc3_set_r7((unsigned char)(unsigned)&ability_table_bank);      /* the id of the text of the Ability (message.c text_of); the data window holds the Room, so its bank is put back */
    pp_f = 0xFF;                                        /* pp_f holds the id of the text until popup_run starts its count */
    for (i = (unsigned char)(ability_table[0] * 3); i; i -= 3) {    /* the rows from the last: id at i - 2, the message id at i (the ids are unique, abilities.py) */
        if (pop_ab_id[i] == ability) {
            pp_f = ability_table[i];
            break;
        }
    }
    mmc3_set_r7(old);
    if (pp_f < pop_text_count) {                        /* no text (0xFF) or none in the table: nothing is shown */
        pp_card = 0;
        popup_run(pp_f);
    }
}
/* The Boss title card (task 15A.3; game.c and tour.c call it in place of message_card while boss_seen & BS_CARD is set): the text BR_CARD of the Boss as a popup over the Boss Room, the Player frozen (R22.8).
 * A Boss without a card text keeps the old behaviour: the countdown, nothing drawn, no freeze. boss_table is in the fixed bank (message.c reads it the same way). */
void popup_card(void)
{
    pp_f = boss_table[(unsigned char)(1 + BR_CARD + (boss_def << 4))];    /* 8-bit: at most 16 Bosses, so the offset is at most 243 (bosses.py MAX_BOSSES);  the id of the text (BR_SIZE is 16); pp_f holds it until popup_run starts its count */
    if (pp_f < pop_text_count) {
        pp_card = BS_CARD;
        popup_run(pp_f);
    } else {
        card_countdown();
    }
}
#ifdef STUDIES
/* Task 28.9 (R59.2, D16): the bank 7 half of the Desk's Teleport_Menu, called by game.c (code bank 8, where the menu logic is: desk_use) with banked calls. The menu is the Message_Popup opened once (desk_open: open_popup and
 * the draw, as popup_run does) and then redrawn in place (desk_text): all the menu texts have 2 lines (studies.py popup_texts), so the band is the same, and a change of text draws its two text rows (band rows 2 and 4) again
 * over the visible band, 3 frames a row (the draw is 12 cells a frame as in the open); measured 12 frames from the press to the end of the draw (the press is 2 of them), and the band never hides. The open takes 52 frames from the press (the Player is frozen from frame 3) and the close 18. desk_close restores the Room as popup_run does. The popup's variables lie in stream_buf (see the top). */
#define MENU_ROW_1    2              /* the band rows of the two lines of a 2-line text (line_at_row) */
#define MENU_ROW_2    4
/* Returns 1 when the menu text `STUDY_TEXT_SAVE` is shown, 0 when no band could be placed (nothing was drawn). The Player is frozen by the caller. */
unsigned char desk_open(void)
{
    while (stream_pending) {
        wait_frame();                                   /* the popup's variables lie in stream_buf (see the top): the NMI takes the waiting Streaming entry first */
    }
    if (!open_popup(STUDY_TEXT_SAVE)) {
        return 0;
    }
    popup_busy = 1;
    pp_state = PP_OPEN;
    wait_frame();                                       /* the NMI latches pop_on: the band is hidden before the first cell is written */
    while (pp_state != PP_HOLD) {
        popup_step(0);
        wait_frame();
    }
    return 1;
}
/* Draw the menu text `id` over the open band: the two text rows only (the rest of the band is the same in every text). `last` is the pad of the pass before; returns the buttons that went down during the
 * draw (about 6 frames), so that a quick second press is not lost. */
unsigned char desk_text(unsigned char id, unsigned char last)
{
    unsigned char n, pad, acc = 0, row = MENU_ROW_1;
    pp_text = id;
    for (n = 0; n < pp_lines; ++n) {
        line_text[n] = line_of(id, n) + 1;
    }
    pr_base = row_addr(pp_top) + 32 * (MENU_ROW_1 - 1);     /* draw_row adds 32 at the start of a row whose pp_r is not 0: this is the row before band row 2 */
    pp_new = 1;
    for (;;) {
        pp_r = row;
        do {
            draw_row();
            wait_frame();
            pad = pad_read_stable();
            acc |= (unsigned char)(pad & ~last);
            last = pad;
        } while (pp_r == row);
        if (row == MENU_ROW_2) {
            return acc;
        }
        row = MENU_ROW_2;
        pr_base += 32;                                  /* draw_row adds 32 more at the start of the row: the row after the next */
    }
}
void desk_close(void)
{
    popup_step(PH_PAD_SELECT);                          /* HOLD to CLOSE (as popup_run): the Room is restored cell by cell, the chain goes off */
    while (pp_state != PP_IDLE) {
        wait_frame();
        popup_step(0);
    }
}
#endif /* STUDIES */
#pragma rodata-name(pop)
#pragma code-name(pop)
#endif /* POPUP */
