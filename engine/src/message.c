/* The Message_Screen of the --message ROM (task 13.5 part F; R39.4, R22.8, R22.10, R32.5, R45.25; design 3.5, 5.13; decisions 1, 2, 4 and 9 of docs/spec-proposals/text-13-5.md). Built only with -D MESSAGES; code in bank 4 (with boss.c; bank 6 overflowed by 212 bytes).
 *
 * The method is the flow screens' (flow_screen.c, fade.c intro_draw): the background palettes 0 to 2 go black (the HUD palette 3 is never written), the Playfield CHR bank is the HUD bank (area_r0 = SPLIT_HUD_R0, which holds the font),
 * and the rows of text go into the PPU ring buffer one entry a frame. The HUD band is not touched: this ROM keeps it (the flow ROMs have none), so the recorded deviation of decision 2 ("the HUD band is hidden") does not arise here.
 * What differs from the flow screens is the way back, because the Room is on screen when the display starts and has to be there again: the text goes into the nametable cells that the Camera shows (the Camera is moved to a
 * multiple of 32 pixels, so that the Attribute_Table blocks line up), and afterwards the Metatile columns that those cells belong to are queued again (queue_column, as a Direct_Load does) with the Camera put back.
 * A Vertical_Scrolling Room (task 14.1 part C) is drawn in the ring slots: the Camera is moved to the next ring pixel that is a multiple of 16 (so a slot starts on the first Playfield line, and its two Tile rows are one Attribute_Table
 * quadrant row), a line of text owns one slot (the text Tile row, then the blank row under it), the lines start at slot a + (13 - lines) / 2 of the 13 that the Playfield shows, and afterwards the Metatile rows of those slots are queued
 * again (queue_row) with the Camera put back. The ROMs without a vertical Room (every ROM but the game ROM and the message demo) never reach this code.
 *
 * The text. message_text.s (generated, text.yaml `strings` through the character map, file order): u8 line count (1 to 3), then per line a length byte (1 to 28) and its font Tiles. A line is centred in screen columns 2 to 29
 * (first column 2 + (28 - length) / 2). The lines are two Tile rows apart, row r0 + 2k with r0 = (15 - lines) & 0xFE, so a block lies in rows 12 to 17 at most, inside the Title_Safe_Area rows 3 to 26, and each line owns one
 * row of 2 x 2 Tile Attribute_Table quadrants (palette 3: the HUD palette); the row below the text is written blank, so no Room tile is seen in palette 3. */
#ifdef MESSAGES
#ifdef GAME
#define IN_BANK8                   /* task 14.1 part C: the game ROM has this file in code bank 8 (code bank 4 is full there); boss.h then wraps boss_frame */
#else
#define IN_BANK4
#endif
#include "boss.h"
#undef ROOM_COUNT                  /* rload.h reads the Room count from room_dir, as in fade.c */
#include "frame.h"
#include "message.h"
#include "oam.h"
#include "physics.h"
#include "rload.h"
#include "room.h"
#include "split.h"
#ifdef GAME
#ifdef LIGHTS
#pragma wrapped-call(push, call_bank, 6)
void light_force(void);                         /* light_a.s (task 28.5, code bank 6) */
#pragma wrapped-call(pop)
#endif
#pragma code-name(push, "BANK8")
#pragma rodata-name(push, "BANK8")
#else
#pragma code-name(push, "BANK4")
#pragma rodata-name(push, "BANK4")
#endif
#define PAL_BG          0x3F00
#define AREA_RECORD     28          /* bytes of one area_table record (rload.c) */
#define COLUMNS_MAX     18          /* the 32 Tile columns that the text rows cover start at the Camera x rounded down to 32 pixels: up to 31 pixels (2 Metatile columns) left of the Camera, so 16 + 2 columns */
#define SCREEN_COLS     32
#define MODE_TEXT       0
#define MODE_FILL       1
#define TEXT_FIRST_COL  2           /* the Title_Safe_Area: columns 2 to 29 */
#define TEXT_WIDTH      28
#define ROW_UNIT        2           /* Tile rows from one line to the next */
#define NO_MESSAGE      0xFF
extern const unsigned char ability_table[];             /* data bank (abilities.py): u8 count, then id, effect, message id */
extern const unsigned char ability_table_bank;          /* game_data.s defines it as a constant below 256 */
#pragma zpsym("ability_table_bank")
extern const unsigned char area_table[];
extern const unsigned char msg_text_count;              /* message_text.s: the C names of the labels (the Build_Tool exports both) */
extern const unsigned int msg_text_ptr[];
#pragma wrapped-call(push, call_bank, 2)
void __fastcall__ queue_column(unsigned char col);      /* world.s (bank 2): build and queue a Metatile column at the ring place of the origin */
#ifdef GAME
void __fastcall__ queue_row(unsigned char row);         /* world.s (bank 2): the same for a Metatile row of a Vertical_Scrolling Room */
#endif
#pragma wrapped-call(pop)
#ifdef POPUP
#define MSG_SHARED              /* task 15A.2 part 2a-fix: not static, popup_a.s lays the popup's close variables over s_txt, s_c0, s_len and s_vfirst (they are draw variables of show() only) */
#else
#define MSG_SHARED static
#endif
MSG_SHARED const unsigned char *s_txt;                  /* the line being drawn: its Tiles, its first column and its length */
MSG_SHARED unsigned char s_c0, s_len;
#ifdef GAME
MSG_SHARED unsigned char s_vfirst;
#ifndef POPUP
static unsigned char s_vrow, s_cy, s_cnt;     /* Vertical_Scrolling: the ring slot of the first line, the Room row of that slot, and the staged Camera that is put back */
#endif
#endif
#ifndef POPUP                  /* task 15A.3: a game ROM that links the popup draws nothing here (popup.c shows the Ability message and the Boss title card); only the overlay variables above stay */
static unsigned char s_off, s_nt;                       /* the Tile column of the first screen column on its page, and the page that the screen starts on */
/* One entry of `len` bytes for the PPU address `addr`; returns the ring index of its first data byte or 0xFF when it does not fit (fade.c qopen). */
static unsigned char qopen(unsigned int addr, unsigned char len)
{
    unsigned char t = ppu_tail;
    if ((unsigned char)((ppu_head - t - 1) & PPU_BUF_MASK) < (unsigned char)(len + 3)) {
        return 0xFF;
    }
    ppu_buf[t] = len;
    t = (unsigned char)((t + 1) & PPU_BUF_MASK);
    ppu_buf[t] = (unsigned char)(addr >> 8);
    t = (unsigned char)((t + 1) & PPU_BUF_MASK);
    ppu_buf[t] = (unsigned char)addr;
    return (unsigned char)((t + 1) & PPU_BUF_MASK);
}
/* `len` bytes at `addr`: from screen column `x0` on, the Tiles of the current line (MODE_TEXT; Tile 0, the space, outside it) or `val` in each byte (MODE_FILL). */
static void emit(unsigned int addr, unsigned char len, unsigned char x0, unsigned char mode, unsigned char val)
{
    unsigned char t = qopen(addr, len);
    unsigned char u, i, x, b;
    if (t == 0xFF) {
        return;
    }
    u = t;
    for (i = 0; i < len; ++i) {
        x = (unsigned char)(x0 + i);
        b = val;
        if (mode == MODE_TEXT && x >= s_c0 && (unsigned char)(x - s_c0) < s_len) {
            b = s_txt[x - s_c0];
        }
        ppu_buf[u] = b;
        u = (unsigned char)((u + 1) & PPU_BUF_MASK);
    }
    ppu_tail = u;
}
static unsigned int page_base(unsigned char other)
{
    return (unsigned int)0x2000 + ((unsigned int)((s_nt ^ other) & 1) << 10);
}
/* Tile row `row` across the screen: the part on the first page from column s_off on, then the part on the other page from column 0. */
static void put_row(unsigned char row, unsigned char mode)
{
    unsigned char first = (unsigned char)(SCREEN_COLS - s_off);
    emit(page_base(0) + ((unsigned int)row << 5) + s_off, first, 0, mode, 0);
    if (s_off) {
        emit(page_base(1) + ((unsigned int)row << 5), s_off, first, mode, 0);
    }
}
/* The Attribute_Table row of Tile row `row` (4 Tile rows a byte row): `val` in each of the 8 bytes across the screen. s_off is a multiple of 4, so the bytes line up with the screen. */
static void put_attr(unsigned char row, unsigned char val)
{
    unsigned char b0 = (unsigned char)(s_off >> 2);
    unsigned char first = (unsigned char)(8 - b0);
    unsigned int a = (unsigned int)0x3C0 + ((unsigned int)(row >> 2) << 3);
    emit(page_base(0) + a + b0, first, 0, MODE_FILL, val);
    if (b0) {
        emit(page_base(1) + a, b0, first, MODE_FILL, val);
    }
}
#ifdef GAME
/* Vertical_Scrolling Room: the PPU address of the first Tile row of ring slot `slot` (stream.s tile_addr: page A from nametable row 4, page B from row 0). */
static unsigned int slot_addr(unsigned char slot)
{
    return (slot < 13) ? (unsigned int)(0x2080 + ((unsigned int)slot << 6)) : (unsigned int)(0x2800 + ((unsigned int)(slot - 13) << 6));
}
static unsigned char slot_of_line(unsigned char k)
{
    unsigned char sl = (unsigned char)(s_vfirst + k);
    return (sl >= 28) ? (unsigned char)(sl - 28) : sl;
}
/* Line k of a Vertical_Scrolling Room: its text row (`text`), or the blank row under it and the Attribute_Table row of its slot (palette 3 for the quadrants of the lines of that row so far). */
static void put_vline(unsigned char k, unsigned char text)
{
    unsigned int base = slot_addr(slot_of_line(k)), b;
    unsigned char v = 0, j;
    if (text) {
        emit(base, SCREEN_COLS, 0, MODE_TEXT, 0);
        return;
    }
    emit(base + SCREEN_COLS, SCREEN_COLS, 0, MODE_FILL, 0);
    for (j = 0; j <= k; ++j) {
        b = slot_addr(slot_of_line(j));
        if ((b & 0x2800) == (base & 0x2800) && ((b & 0x3FF) >> 7) == ((base & 0x3FF) >> 7)) {
            v |= (b & 0x40) ? 0xF0 : 0x0F;     /* the slot's Tile row is 2 (mod 4) when bit 6 of the address is set: the lower quadrants */
        }
    }
    emit((base & 0x2800) + 0x3C0 + (((base & 0x3FF) >> 7) << 3), 8, 0, MODE_FILL, v);
}
#endif
static const unsigned char *line_of(unsigned char text, unsigned char k)
{
    const unsigned char *p = (const unsigned char *)msg_text_ptr[text] + 1;
    while (k) {
        p += (unsigned char)(*p + 1);
        --k;
    }
    return p;
}
#ifndef POPUP                  /* task 15A.2: a game ROM that links the popup shows the Ability message with popup.c popup_ability (item.c calls it); task 15A.3: popup.c popup_card shows the Boss title card too) */
/* The id of the text of Ability `ability`, 0xFF when it has none (the data window holds the Room, so its bank is put back). */
static unsigned char text_of(unsigned char ability)
{
    unsigned char old = bank_r7, i, n, m = NO_MESSAGE;
    const unsigned char *t = ability_table;
    mmc3_set_r7((unsigned char)(unsigned)&ability_table_bank);
    n = t[0];
    for (i = 0; i < n; ++i) {
        if (t[1 + 3 * i] == ability) {
            m = t[3 + 3 * i];
            break;
        }
    }
    mmc3_set_r7(old);
    return m;
}
#endif
static void palette_entry(const unsigned char *src)
{
    unsigned char t = qopen(PAL_BG, 12), i;
    if (t == 0xFF) {
        return;
    }
    for (i = 0; i < 12; ++i) {
        ppu_buf[t] = src ? src[i] : 0x0F;
        t = (unsigned char)((t + 1) & PPU_BUF_MASK);
    }
    ppu_tail = t;
}
/* One call of the display. `text` is the id of the text; the display lasts `frames` frames (the Ability message) or, when `frames` is 0, until boss_timer has run out (the title card).
 * The routine runs its own frame loop: one wait_frame a frame, so nothing lags and the Player, the Enemies and the HUD wait where they were. */
static void show(unsigned char text, unsigned int frames)
{
    unsigned char lines = ((const unsigned char *)msg_text_ptr[text])[0];
    unsigned char r0 = (unsigned char)((15 - lines) & 0xFE);
    unsigned char cx = stream_cam_x;
    unsigned char r0save = area_r0;
    unsigned char k, v, j, i, n;
    unsigned int f = 0;
    unsigned int u0;
    unsigned char vertical = (rl_type == RL_VERTICAL);
#ifdef GAME
    unsigned int a;
#endif                                  /* the vertical code is under GAME: the --message ROM keeps its bytes (no vertical Room is drawn there) */
    if (!request_state(PH_ST_FROZEN)) {
        return;                                         /* the table forbids the move (dead, in a transition): no display */
    }
#ifdef GAME
    if (vertical) {
        for (i = 0; i < OAM_SPRITES; ++i) {
            oam_buf[(unsigned char)(i << 2)] = OAM_HIDDEN_Y;
        }
        area_r0 = SPLIT_HUD_R0;
        a = (unsigned int)((rl_ring + 15) >> 4);                        /* the first slot that starts on or after the Camera's first line */
        s_vrow = (unsigned char)((rl_cam >> 4) + (a - (rl_ring >> 4)) + ((13 - lines) >> 1));    /* the Room row of line 0: Room row (rl_cam >> 4) is in the slot of rl_ring >> 4 */
        if (a >= 28) {
            a -= 28;
        }
        s_vfirst = (unsigned char)(a + ((13 - lines) >> 1));
        s_cy = stream_cam_y;
        s_cnt = stream_cam_nt;
        a <<= 4;                                                        /* the ring pixel of that slot, staged as world.s cam_stage does */
        if (a < PAGE_B_PIXELS) {
            stream_cam_y = (unsigned char)(32 + a);
            stream_cam_nt = 0;
        } else {
            stream_cam_y = (unsigned char)(a - PAGE_B_PIXELS);
            stream_cam_nt = 2;
        }
        palette_entry(0);
    } else
#else
    if (!vertical)
#endif
    {
        for (i = 0; i < OAM_SPRITES; ++i) {
            oam_buf[(unsigned char)(i << 2)] = OAM_HIDDEN_Y;            /* no Sprite shows over the text; the OAM builder fills the buffer again on the next frame of gameplay */
        }
        stream_cam_x = (unsigned char)(cx & 0xE0);
        s_off = (unsigned char)(stream_cam_x >> 3);
        s_nt = stream_cam_nt;
        area_r0 = SPLIT_HUD_R0;
        palette_entry(0);
    }
    for (;;) {
        if (frames ? f >= frames : !(boss_seen & BS_CARD)) {
            break;
        }
#ifdef GAME
        if (vertical && f >= 1 && f <= (unsigned int)(2 * lines)) {      /* frame 1 + 2k: the text row of line k; frame 2 + 2k: the blank row under it and the Attribute_Table row */
            k = (unsigned char)((f - 1) >> 1);
            if (f & 1) {
                const unsigned char *p = line_of(text, k);
                s_len = p[0];
                s_txt = p + 1;
                s_c0 = (unsigned char)(TEXT_FIRST_COL + ((TEXT_WIDTH - s_len) >> 1));
            }
            put_vline(k, (unsigned char)(f & 1));
        }
#endif
        if (!vertical && f >= 1 && f <= (unsigned int)(2 * lines)) {      /* frame 1 + 2k: the text row of line k; frame 2 + 2k: the blank row under it and the Attribute_Table row */
            k = (unsigned char)((f - 1) >> 1);
            n = (unsigned char)(r0 + ROW_UNIT * k);
            if (f & 1) {
                const unsigned char *p = line_of(text, k);
                s_len = p[0];
                s_txt = p + 1;
                s_c0 = (unsigned char)(TEXT_FIRST_COL + ((TEXT_WIDTH - s_len) >> 1));
                put_row(n, MODE_TEXT);
            } else {
                put_row((unsigned char)(n + 1), MODE_FILL);
                v = 0;
                for (j = 0; j <= k; ++j) {
                    i = (unsigned char)(r0 + ROW_UNIT * j);
                    if ((i >> 2) == (n >> 2)) {
                        v |= (i & 2) ? 0xF0 : 0x0F;
                    }
                }
                put_attr(n, v);
            }
        }
        if (!frames) {
            boss_frame();                               /* counts boss_timer down and clears BS_CARD at 0 (bank 4) */
        }
        wait_frame();
        ++f;
    }
#ifdef GAME
    if (vertical) {
        stream_cam_y = s_cy;
        stream_cam_nt = s_cnt;
        area_r0 = r0save;
        for (k = 0; k < lines; ++k) {
            queue_row((unsigned char)(s_vrow + k));     /* the Room's rows in the slots of the lines: the Tiles and the Attribute_Table row of each, as a Direct_Load queues them */
            wait_frame();
        }
        palette_entry(area_table + (unsigned int)rl_area * AREA_RECORD);
        wait_frame();
    }
#endif
    if (!vertical) {
        stream_cam_x = cx;
        area_r0 = r0save;
        u0 = (rl_cam & 0xFFE0) >> 4;       /* from the Metatile column at the rounded Camera x, the first cell the text touched */
        n = (unsigned char)((rl_w - u0 < COLUMNS_MAX) ? (rl_w - u0) : COLUMNS_MAX);
        for (i = 0; i < n; ++i) {
            queue_column((unsigned char)(u0 + i));      /* the Room's columns that the Camera shows, as a Direct_Load queues them: every cell and Attribute_Table byte the text touched */
            wait_frame();
        }
        palette_entry(area_table + (unsigned int)rl_area * AREA_RECORD);
        wait_frame();
    }
#ifdef LIGHTS
    light_force();                                      /* task 28.5 part 2A: the Room's columns were queued dim again; the Lights are rebuilt from the list */
#endif
    (void)request_state(ph_resume);                     /* R22.10: back to the state the Player left; the Physics_Steps resume with the next frame of the loop */
}
#ifndef POPUP
void __fastcall__ message_ability(unsigned char ability)
{
    unsigned char id = text_of(ability);
    if (id == NO_MESSAGE || id >= msg_text_count) {
        return;
    }
    show(id, MSG_SCREEN_FRAMES);
}
#endif
#ifndef POPUP                  /* task 15A.3: a game ROM that links the popup shows the Boss title card with popup.c popup_card */
void message_card(void)
{
    unsigned char id = boss_table[1 + (unsigned int)boss_def * BR_SIZE + BR_CARD];
    if (id == NO_MESSAGE || id >= msg_text_count) {
        while (boss_seen & BS_CARD) {                   /* a Boss without a card text: the countdown still ends the state, nothing is drawn or frozen */
            boss_frame();
            wait_frame();
        }
        return;
    }
    show(id, 0);
}
#endif
#endif /* !POPUP */
#pragma rodata-name(pop)
#pragma code-name(pop)
#endif /* MESSAGES */
