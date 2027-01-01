/* Fade_Transition and Direct_Load (task 9.3; R13.1 to R13.9, R14.17 to R14.21, R11.8, R11.22, R51.5, R51.10, R51.16, R45.25, R46.1; design 4.6, 4.7). Built only with -D WORLD
 * (the task 9 test ROM and the tour of task 9.6). Code in code bank 2 (the $8000 window, DR5), called through the bank trampoline (fade.h).
 * Guide: docs/engineering-notes/task-09/9.3-fade-transition-and-direct-load.md.
 *
 * The palettes. The fade has 4 levels; level k lowers the luma of every colour of the background palettes 0 to 2 and the four Sprite palettes by k steps (luma is the high
 * nibble of an NES colour, so $2A goes to $1A, $0A, $0F), and level 4 is black. The HUD palette 3 ($3F0C to $3F0F) is never written: the Sprite palette 3 entry 0 is the
 * mirror of $3F0C, so $3F1C is skipped as well. The palettes are built straight into the PPU buffer (ppu_buf), one byte at a time from area_table: there is no 32 byte
 * palette buffer (DR6). A level change is three entries (12 + 12 + 3 bytes, 45 of the 80 budget units of the NMI), written on the first frame of each level.
 *
 * The Area_Intro comes before the load. The black playfield still shows the outgoing nametable, so the intro points the Camera at page A / nametable 0 (mirroring-neutral:
 * $2000 is the same in both mirrorings), switches the Playfield CHR bank to the HUD bank (the font is Tiles $00 to $7F of it), clears the tile rows 16 to 19 and sets their
 * Attribute_Table row to palette 3, which is not faded, and writes the Area name centred in tile row 17 (pixels 136 to 143, inside the Title_Safe_Area R45.25: lines 24 to 215,
 * columns 16 to 239 for at most 28 characters). The load that follows rewrites every nametable unit that the destination's Camera can show, so no text is left.
 *
 * The load. room_open_for_fade opens the destination (Room state, Metatile lookup, mirroring, CHR banks), the Player is put at the Entry_Position standing with zero
 * velocity, camera_start centres the Camera on it, and then one Metatile column (Horizontal_Scrolling and Non_Scrolling Rooms: the 16 visible columns and the one ahead,
 * R10.19) or row (Vertical_Scrolling: the 13 rows at least partly visible) is queued a frame, as Streaming does; U frames in all (17, 16 or 13 for a Room that is not
 * larger). The NMI writes the mirroring, the Camera and the unit in one vblank, while every palette is black.
 *
 * The music is requested, not played: the task 9 ROM has no Sound_Engine (fade.h, mu_*). Nothing in this file writes SRAM. */
#ifdef WORLD
#pragma code-name(push, "BANK2")
#pragma rodata-name(push, "BANK2")
#include "fade.h"
#ifdef ITEMS
#include "item.h"
#endif
#ifdef FLOW
#include "flow.h"
#define ready_screen_step flow_ready_step       /* task 12.4: the real Ready_Screen and Game Over screen (flow.c, code bank 6) */
#endif
#ifdef BOSS
#include "boss.h"
#undef ROOM_COUNT                  /* rload.h reads the Room count from room_dir (_room_count), as in rload.c */
#endif
#include "rload.h"
extern const unsigned char area_chr_table[];   /* rload.c set_area_banks: 4 bytes an Area, byte 0 the R0 bank (task 13.8) */
#include "room.h"
#include "split.h"
STATIC_ASSERT_EQ(SPLIT_HUD_R0, 0, the_hud_bank_is_0);   /* FP_LOAD keeps the HUD bank by testing area_r0 for 0 */
#include "frame.h"

#define TR_DOORWAY  1       /* world.h */
#define TR_DOOR     2
#define ST_GROUNDED 0       /* Player_State codes (physics.h) */
#define AREA_RECORD 28      /* bytes of one area_table record (rload.c) */
#define PAL_BG      0x3F00
#define PAL_SPR     0x3F10
#define PAL_SPR_3   0x3F1D  /* Sprite palette 3 without entry 0, which mirrors the HUD palette entry $3F0C */
/* The band is nametable 0, tile rows 16 to 19 (BAND_ROW_16 $2200, _17 $2220, _18 $2240, _19 $2260) and its Attribute_Table row ($23E0). */
#define NAME_MAX    28      /* the Title_Safe_Area is 224 pixels wide */
#define LOAD_COLUMNS 17     /* a horizontal load: the 16 visible columns and the one ahead */
#define LOAD_ROWS    13     /* a vertical load: the rows at least partly visible (task 30: the Playfield shows 12) */

extern const unsigned char area_table[];
extern unsigned char ph_x[3];
extern unsigned char ph_y[3];
extern int ph_vx;
extern int ph_vy;
extern unsigned char ph_state;
extern unsigned char ph_drop;
extern unsigned char ph_coyote;
extern unsigned char ph_buffer;
extern unsigned char ph_land;
extern const unsigned char *tr_rec;
extern unsigned char tr_kind;
extern unsigned char stream_mirror;
void camera_start(void);                                    /* world.s, bank 2: a plain call from this bank */
void __fastcall__ queue_column(unsigned char col);          /* world.s: build and queue a Metatile column or row at the ring place of the origin */
void __fastcall__ queue_row(unsigned char row);

unsigned char fd_phase;
unsigned int  fd_t;
unsigned char fd_flags;
unsigned char fd_dest;
unsigned char fd_area;
unsigned int  fd_ex, fd_ey;
unsigned char fd_fade;
unsigned int  fd_intro;
unsigned char mu_req;
unsigned char mu_area;
unsigned char mu_seq;
unsigned char rs_room;
unsigned int  rs_x, rs_y;
#ifdef FLOW
unsigned char sv_req;               /* task 13A.5 part B: 1 when a Checkpoint changed the Respawn_Location (or a Boss was defeated, boss.c); flow_frame writes the Save_Record and clears it */
/* The Respawn_Location becomes room/x/y: a change asks for a Save_Record, the same value again (a respawn, a Direct_Load of the Checkpoint Room) does not. */
static void rs_record(unsigned char room, unsigned int x, unsigned int y)
{
    if (rs_room != room || rs_x != x || rs_y != y) {
        sv_req = 1;
    }
    rs_room = room;
    rs_x = x;
    rs_y = y;
}
#else
#define rs_record(room, x, y) (rs_room = (room), rs_x = (x), rs_y = (y))
#endif
#ifdef CHECKPOINTS
#define HEADER_CHECKPOINTS  21      /* the count of the Checkpoint section (rooms.py, emit_room_blob): 4 bytes a Checkpoint, x u16 and y u16, just before the Metatile_Map */
#define HEADER_MAP_OFFSET   36
unsigned char rl_cp;
/* Task 12.2 (R44.6, R44.30, design 5.21): a Room that holds a Checkpoint records it as the Respawn_Location when it is opened (room_load, a Transition_Scroll, a Fade_Transition or a respawn);
 * a Room without one leaves the record as it was. The respawn Direct_Load of the Room whose Checkpoint is the record writes the same value again. */
void checkpoint_load(void)
{
    const unsigned char *p = rl_blob;
    rl_cp = p[HEADER_CHECKPOINTS] != 0;
    if (rl_cp) {
        p += (p[HEADER_MAP_OFFSET] | ((unsigned int)p[HEADER_MAP_OFFSET + 1] << 8)) - 4;
        rs_record(rl_index, p[0] | ((unsigned int)p[1] << 8), p[2] | ((unsigned int)p[3] << 8));
    }
}
#endif

/* Open a PPU buffer entry of `len` data bytes for `addr`: returns the buffer index of its first data byte, or $FF when it does not fit. The entry is published by
 * `ppu_tail = t` once the bytes are in (the NMI never sees half an entry). */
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

/* `len` palette bytes of area_table at `src`, at fade level `lvl` (0 as they are, 4 black), straight into the PPU buffer. A colour is below `lvl` steps of luma when it is
 * below lvl x 16 (the high nibble is the luma), and then it is black. */
static void pal_entry(unsigned int addr, const unsigned char *src, unsigned char len, unsigned char lvl)
{
    unsigned char t = qopen(addr, len);
    unsigned char i, c;
    unsigned char sh = (unsigned char)(lvl << 4);
    if (t == 0xFF) {
        return;
    }
    for (i = 0; i < len; ++i) {
        c = src[i];
        if (sh != 0) {
            c = (c < sh) ? 0x0F : (unsigned char)(c - sh);
        }
        ppu_buf[t] = c;
        t = (unsigned char)((t + 1) & PPU_BUF_MASK);
    }
    ppu_tail = t;
}

static void write_palettes(unsigned char lvl)
{
    const unsigned char *a = area_table + (unsigned int)RL_PAL_SET * AREA_RECORD;
    pal_entry(PAL_BG, a, 12, lvl);
    pal_entry(PAL_SPR, a + 12, 12, lvl);
    pal_entry(PAL_SPR_3, a + 25, 3, lvl);
}

static void request(unsigned char what, unsigned char area)
{
    mu_req = what;
    mu_area = area;
    ++mu_seq;
}

static unsigned char fade_len(void)
{
    unsigned char f = fd_fade ? fd_fade : FADE_FRAMES;
    return (f < 4) ? 4 : f;
}

static void enter(unsigned char ph)
{
    fd_phase = ph;
    fd_t = 0;
}

static unsigned char start(void)
{
    enter(FP_OUT);
    return FD_STARTED;
}

unsigned char fade_begin(void)
{
    const unsigned char *r = tr_rec;
    unsigned char dest;
    if (tr_kind == TR_DOORWAY) {                        /* Doorway record: dest Room at 10, Entry_Position at 12 and 14 (rooms.py) */
        r += 10;
    } else if (tr_kind == TR_DOOR) {                    /* Door record: dest Room at 9, Entry_Position at 11 and 13: the same offsets from the Room */
        r += 9;
    } else {
        return FD_REFUSED;
    }
    dest = r[0];
    if (dest >= ROOM_COUNT) {
        return FD_REFUSED;
    }
    fd_dest = dest;
    fd_ex = r[2] | ((unsigned int)r[3] << 8);
    fd_ey = r[4] | ((unsigned int)r[5] << 8);
    fd_area = room_peek_area(dest);
    fd_flags = (fd_area != rl_area) ? (FD_INTRO | FD_MUSIC | FD_CHECK) : 0;
    return start();
}

unsigned char fade_begin_respawn(void)
{
    if (rs_room >= ROOM_COUNT) {
        return FD_REFUSED;
    }
    fd_dest = rs_room;
    fd_ex = rs_x;
    fd_ey = rs_y;
    fd_area = room_peek_area(rs_room);
    fd_flags = FD_MUSIC | FD_READY;
    return start();
}

/* The Area_Intro's nametable writes, one entry a frame on frames 0 to 4: blank tile rows 16, 18 and 19, tile row 17 with the name centred, and last the Attribute_Table row of
 * the band (palette 3) (a Tile of the HUD bank is the character code minus 32). */
static const unsigned char band_lo[5] = { 0x00, 0x40, 0x60, 0x20, 0xE0 };      /* low bytes of BAND_ROW_16, _18, _19, _17 and BAND_ATTR: the attributes (palette 3, never faded) last, so no Tile of the Room shows in palette 3 */

static void intro_draw(unsigned char step)
{
    unsigned char t, u, i, c, n = 0, c0 = 0, len = 32, fill = 0;
    const unsigned char *p = 0;
    if (step == 4) {
        len = 8;
        fill = 0xFF;
    } else if (step == 3) {
        p = area_name(fd_area);
        while (n < NAME_MAX && p[n] != 0) {
            ++n;
        }
        c0 = (unsigned char)((32 - n) >> 1);
    }
    t = qopen(((step == 4) ? 0x2300 : 0x2200) + band_lo[step], len);
    if (t == 0xFF) {
        return;
    }
    u = t;
    for (i = 0; i < len; ++i) {
        ppu_buf[u] = fill;
        u = (unsigned char)((u + 1) & PPU_BUF_MASK);
    }
    u = (unsigned char)((t + c0) & PPU_BUF_MASK);
    for (i = 0; i < n; ++i) {
        c = p[i];
        ppu_buf[u] = (c >= 32) ? (unsigned char)(c - 32) : 0;
        u = (unsigned char)((u + 1) & PPU_BUF_MASK);
    }
    ppu_tail = (unsigned char)((t + len) & PPU_BUF_MASK);
}

/* The load frames of the loaded destination: the units at least partly visible from its Camera. */
static unsigned char load_frames(void)
{
    unsigned int left = ((rl_type == RL_VERTICAL) ? rl_h : rl_w) - (rl_cam >> 4);
    unsigned int most = (rl_type == RL_VERTICAL) ? LOAD_ROWS : LOAD_COLUMNS;
    return (unsigned char)((left < most) ? left : most);
}

/* Direct_Load of the destination (R14.18 to R14.21, R13.3): the Room, the Player at the Entry_Position standing still (the state itself changes on the last frame), the Camera. */
static void open_destination(void)
{
    room_open_for_fade(fd_dest);
    ph_x[0] = 0;
    ph_x[1] = (unsigned char)fd_ex;
    ph_x[2] = (unsigned char)(fd_ex >> 8);
    ph_y[0] = 0;
    ph_y[1] = (unsigned char)fd_ey;
    ph_y[2] = (unsigned char)(fd_ey >> 8);
    ph_vx = 0;
    ph_vy = 0;
    camera_start();
#ifdef GAME
    /* task 15 part B1: the game ROM runs the three below at the start of the next two passes (game.c game_run, FP_LOAD with fd_t 1 and 2), still in the black load: this pass already opens the Room and its gates */
#else
#ifdef COMBAT
    room_enter_enemies(fd_dest);                        /* R14.12, R29.24, R27.9, R29.13, R29.31: the Room change takes effect here, while the playfield is black (R14.3 froze the pool until now): reseed, clear the pool and the Enemy shots, spawn the entry wave */
#endif
#ifdef BOSS
    boss_room_load(fd_dest);                            /* task 11.1 part F (R32.1, R32.4 to R32.7, R14.12): the Boss and the seal of a Boss Room, while the playfield is black, as room_load does for a Direct_Load */
#endif
#ifdef ITEMS
    item_room_load(fd_dest);                            /* task 11.3 part F (R43.2, R43.5, R43.15): the Placed_Items and the Boss reward of the destination, while the playfield is black */
#endif
#endif
}

unsigned char fade_step(void)
{
    unsigned char ph = fd_phase;
    unsigned char f, s, lvl, m, u;
    if (ph == FP_IDLE) {
        return 0;
    }
    f = fade_len();
    s = f >> 2;
    if (ph == FP_OUT) {
        m = (unsigned char)fd_t;
        lvl = 1;
        while (m >= s) {
            m -= s;
            ++lvl;
        }
        if (m == 0 && lvl <= 4) {
            write_palettes(lvl);
            if (lvl == 4 && (fd_flags & FD_MUSIC)) {    /* the playfield is black: the outgoing music stops (R13.6) */
                request(MU_STOP, 0);
            }
        }
        if (++fd_t >= f) {
            enter((fd_flags & FD_INTRO) ? FP_INTRO : (fd_flags & FD_READY) ? FP_READY : FP_LOAD);
        }
        return 1;
    }
    if (ph == FP_INTRO) {
        if (fd_t == 0) {
            request(MU_JINGLE, 0);
            stream_cam_x = 0;                           /* nametable 0, scrolled to its tile row 6: the picture of the band below */
            stream_cam_nt = 0;
            stream_cam_y = CAMERA_Y;
            stream_mirror = 0;
            split_vertical = 0;
            area_r0 = SPLIT_HUD_R0;                     /* the Playfield shows the HUD bank, which holds the font */
        }
        if (fd_t < 5) {
            intro_draw((unsigned char)fd_t);
        }
        if (++fd_t >= (fd_intro ? fd_intro : AREA_INTRO_FRAMES)) {
            enter((fd_flags & FD_READY) ? FP_READY : FP_LOAD);
        }
        return 1;
    }
    if (ph == FP_READY) {
        if (ready_screen_step()) {
            return 1;
        }
        enter(FP_LOAD);
        ph = FP_LOAD;
    }
    if (ph == FP_LOAD) {
        if (fd_t == 0) {
            u = area_r0;                                /* 0 (SPLIT_HUD_R0): a text screen (the Ready_Screen, the Area_Intro) showed in the HUD bank */
            open_destination();
            if (!u) {
                area_r0 = u;                            /* its text (palette 3, never faded) is still in the nametable: it keeps the HUD bank, its font, until the load has drawn over it */
            }
        }
        u = (unsigned char)((rl_cam >> 4) + fd_t);
        if (rl_type == RL_VERTICAL) {
            queue_row(u);
        } else {
            queue_column(u);
        }
        if (++fd_t >= load_frames()) {
            /* area_r0 = area_chr_table[rl_area << 2]: the Area's bank (byte 0 of its area_chr_table record, as set_area_banks reads it); the Room's own Tiles were black so far. The game ROM
             * has it in assembler (2026-12): cc65's pointer form takes 17 bytes and code bank 2 of a game ROM (the mage budget fixture) was 3 bytes over its 98 percent; the other ROMs keep their bytes */
#ifdef GAME
            __asm__("lda %v", rl_area);
            __asm__("asl a");
            __asm__("asl a");
            __asm__("tay");
            __asm__("lda %v,y", area_chr_table);
            __asm__("sta %v", area_r0);
#else
            area_r0 = area_chr_table[(unsigned char)(rl_area << 2)];
#endif
            enter(FP_IN);
        }
        return 1;
    }
    /* FP_IN: the destination's palettes step up from level 3 to 0 */
    m = (unsigned char)fd_t;
    lvl = 3;
    while (m >= s) {
        m -= s;
        if (lvl != 0) {
            --lvl;
        }
    }
    if (m == 0) {
        write_palettes(lvl);
    }
    if (fd_t == 0 && (fd_flags & FD_MUSIC)) {           /* the first fade-in frame: the Area's music starts (R13.7, R14.14) */
        request(MU_AREA, fd_area);
    }
    if (++fd_t < f) {
        return 1;
    }
#ifdef CHECKPOINTS
    if ((fd_flags & FD_CHECK) && !rl_cp) {              /* task 12.2: the Checkpoint of the destination Room, recorded when it was opened, is the more specific record and stays (R44.6, R44.30) */
#else
    if (fd_flags & FD_CHECK) {                          /* the entry to an Area is its own Checkpoint (R13.8); RAM only */
#endif
        rs_record(fd_dest, fd_ex, fd_ey);
    }
    ph_state = ST_GROUNDED;                             /* Direct_Load: standing with zero velocity, the timers at zero (R14.16, R14.21) */
    ph_drop = 0;
    ph_coyote = 0;
    ph_buffer = 0;
    ph_land = 0;
    fd_phase = FP_IDLE;
    return 0;
}
#pragma rodata-name(pop)
#pragma code-name(pop)
#endif /* WORLD */
