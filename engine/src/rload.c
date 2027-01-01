/* Room loader (task 7.9, part C). Built with -D VIEWER (the view-only ROM and, with -D WORLD, the task 9 ROMs); task 9.1 extends it with the Camera rules
 * and the Doorway and Door triggers. Header: engine/include/rload.h. Guide: docs/engineering-notes/task-07/7.9-view-only-rom.md.
 * R2.2, R5.4, R5.5, R9.1, R12.12, R14.20; design 3.1, 4.3, 4.4, 6.1.
 *
 * What it reads (all produced by the Build_Tool, tables in the fixed bank unless noted):
 *   room_dir        3 bytes per Room: the PRG bank of its blob and the address of the blob in the $A000 window (low byte, high byte).
 *   Room blob       in that bank: the Room_Header (38 bytes, design 6.1; rooms.py emit_room_blob), then the Doors, Doorways and the Metatile_Map.
 *   area_table      28 bytes per Area: background palettes 0 to 2 (12), the four Sprite palettes (16) (palettes.py).
 *   metatile_table  1280 bytes: tile_tl, tile_tr, tile_bl, tile_br, props (256 each). viewer_mt.s names the first four for stream.s; mt_pal below is
 *                   the palette (props bits 3 and 4) as the plain 0 to 3 that stream.s wants.
 *
 * Bank switching. The Room blob is read through the data window ($A000, register R7). The only code that switches R7 is mmc3_set_r7 (mmc3.s), which
 * updates the RAM copies bank_r7 and mmc3_select before it writes the register, so the NMI and the split IRQ (which restore $8000 from the copy,
 * design 3.1, rule 2) can never leave a stale register behind. R7 is set once, in room_load; Streaming then reads the Metatile_Map through the window
 * for as long as the Room is the current one (design 3.1, rule 1). The tables in the fixed bank need no switch.
 *
 * Camera. The first screen is drawn with the NMI off and rendering off (as the spike's room_setup and vroom_setup do); after that the Camera moves by
 * a few pixels a frame and Streaming queues one column (Horizontal_Scrolling) or one row (Vertical_Scrolling) when it crosses a 16 pixel boundary.
 * A Non_Scrolling Room is drawn as 16 columns of a horizontal ring and never moves.
 *
 * Task 9.1 (-D WORLD, the task 9 test ROM): the Camera state is in world.s, room_load records the Room blob (rl_blob) for the Doorway and Door triggers, calls
 * camera_start (the Player centred, clamped) and draws the columns or rows around that Camera. Without -D WORLD this file is as it was in 7.9 and 8.1.
 *
 * Limits of this part: the Area CHR banks are the destination Area's (area_chr_table, task 13.8), the HUD text is the Room index. */
#ifdef VIEWER
#pragma bss-name(push, "TESTBSS")
#pragma code-name(push, "TESTCODE")
#pragma rodata-name(push, "TESTRODATA")
#include "config_generated.h"     /* HUD_PALETTE_1 to _3 (hud.yaml, R45.28) */
#ifdef HUD
#include "hud.h"                  /* hud_draw_all (task 13.1 part C2) */
#endif
#undef ROOM_COUNT                  /* rload.h reads the Room count from room_dir (_room_count) */
#include "rload.h"
#include "physics.h"                 /* ph_paused (anim_tick) */
#if defined(SPRITES) || defined(ARENA)
void oam_flicker_reset(void);
#endif
#include "collide.h"
#include "room.h"
#include "split.h"
#include "frame.h"
#include "mmc3.h"
#include "ppu.h"
#ifdef COMBAT
#include "enemy.h"
#endif
#ifdef ITEMS
#include "item.h"
#endif
#ifdef BOSS
#include "boss.h"                /* also in the --hud --boss-probe ROM, which has no COMBAT (task 11.1 part F) */
#endif
#ifdef WORLD
#include "world.h"
#endif

#define PALETTE_ADDR_HI     0x3F
#define HEADER_TYPE         0
#define HEADER_AREA         1
#define HEADER_WIDTH        2
#define HEADER_HEIGHT       4
#define HEADER_MAP_OFFSET   36      /* the last of the eight section offsets that start at byte 22 */
#define AREA_RECORD         28      /* bytes of one area_table record */
#define AREA_BACKGROUND     12
#define AREA_SPRITE         16
#define METATILE_PROPS      1024    /* props array inside metatile_table */
#define PROP_PALETTE_SHIFT  3
#define AREA_CHR_RECORD     4       /* bytes of one area_chr_table record (task 13A.13: 2 -> 4): the Area's background R0 bank in 1 KB units (R0 covers Tiles 0 to 127, R1 = R0 + 2 Tiles 128 to 255), the sprite window base, the Tile_Animation frame count (1 = none), its frame_time (0 = none) */
#define HUD_STRIPE_TILE     0x7E    /* chr.s: the last two Tiles of the HUD bank are the stripes */
#define HUD_TEXT_ADDR       0x2042  /* tile row 2, column 2: inside the HUD_Safe_Area (rows 2 and 3, columns 1 to 30, R45.24) */
#define FONT_TILE(c)        ((c) - 32)  /* hud.png: Tile n is the character with ASCII code n + 32 */

#ifdef HUD_BG
extern const unsigned char hud_bg[192];         /* the parchment HUD (2026-12): the band's 6 rows of 32 Tiles, from hud.yaml `background` (hud.py background_table) */
#endif
extern const unsigned char room_dir[];
extern const unsigned char area_table[];
extern const unsigned char area_chr_table[];   /* task 13.8: made by the Build_Tool from the CHR placement */
extern const unsigned char metatile_table[];

unsigned char rl_index;
#ifndef WORLD
unsigned char rl_type;      /* with -D WORLD the Camera state (rl_type, rl_cam, rl_cam_max, rl_ring, rl_blob) is Engine RAM in world.s (task 9.1) */
#endif
unsigned char rl_area;
#if (((defined(PLAYTEST) || defined(FLOW)) && !defined(FLOW_SOUND)) || defined(GAME))
unsigned char anim_timer;           /* task 13A.13: main-loop passes left to the next Tile_Animation frame (set_area_banks, anim_tick) */
#endif
unsigned int  rl_w, rl_h;
#ifndef WORLD
unsigned int  rl_cam;
unsigned int  rl_cam_max;
#endif
unsigned char rl_loads;
#ifdef ITEMS
#define MT_PAL_SIZE 128     /* the Items zero-page move after task 11.4: the Items test ROMs (boss_probe, hud_boss, boss_world, gate_world, hud_item) have fewer than 20 Metatiles with their twins; half the table frees the
                               128 bytes of test RAM that the Items pool needs now that it left zero page. cp_map (combat.s, 96 bytes) still fits */
#else
#define MT_PAL_SIZE 256
#endif
#ifndef GAME                    /* task 14.1: the game ROM reads the palettes from the ROM table mt_pal_table (viewer_mt.s); 128 bytes of RAM, and every Metatile has its palette */
unsigned char mt_pal_ram[MT_PAL_SIZE];      /* viewer_mt.s exports it as mt_pal */
#endif

static const unsigned char *rl_map;     /* the Metatile_Map, in the data window */
#ifndef WORLD
static unsigned int rl_ring;            /* Vertical_Scrolling: the ring pixel of the first Playfield scanline (design 4.3) */
#else
extern unsigned int rl_ring;            /* the same, in world.s */
#endif
#ifndef GAME
static unsigned char mt_pal_ready;
#endif
static unsigned char hud_palette[4] = { 0x0F, HUD_PALETTE_1, HUD_PALETTE_2, HUD_PALETTE_3 };   /* the HUD's own background palette 3 (R45.12), from hud.yaml
                                        (R45.28, config_generated.h); entry 0 is the Area backdrop, which every palette shares */

/* The partner of a ring slot (R45.20): the other slot that shares an Attribute_Table byte, 255 if none. Task 30: slot 0 (tile rows 6 and 7) stands alone as the lower half of
 * Attribute byte row 1 (the HUD is its upper half), slots 1 to 10 pair up as (1,2) (3,4) ..., slot 11 stands alone (tile rows 28 and 29), slots 12 to 25 pair up from 12
 * and slot 26 stands alone. The harness derives the same table from
 * the layout (harness/ring.py) and compares the Attribute_Table bytes. */
static unsigned char slot_partner(unsigned char s)
{
    if (s == 0 || s == 11 || s == 26) {
        return 0xFF;
    }
    if (s < 12) {
        return ((s - 1) ^ 1) + 1;
    }
    return ((s - 12) ^ 1) + 12;
}

#ifndef GAME
static void mt_pal_init(void)
{
#ifdef ITEMS
    unsigned char i;        /* 0 to 127: a byte counter keeps the fixed-bank code of the Items ROMs the same size */
#else
    unsigned int i;
#endif
    for (i = 0; i < MT_PAL_SIZE; ++i) {
        mt_pal_ram[i] = (metatile_table[METATILE_PROPS + i] >> PROP_PALETTE_SHIFT) & 3;
    }
    mt_pal_ready = 1;
}
#endif

/* Read the Room_Header of Room `index` and map its blob in the data window. */
static void open_room(unsigned char index)
{
    const unsigned char *blob;
    unsigned int i = (unsigned int)index * 3;
    blob = (const unsigned char *)((unsigned int)room_dir[i + 1] | ((unsigned int)room_dir[i + 2] << 8));
    mmc3_set_r7(room_dir[i]);
#ifdef WORLD
    rl_blob = blob;
#endif
    rl_index = index;
#if defined(CHECKPOINTS) && defined(WORLD)
    checkpoint_load();                  /* (fade.c, code bank 2) task 12.2: the Checkpoint of the Room, if it has one, becomes the Respawn_Location */
#endif
    rl_type = blob[HEADER_TYPE];
    rl_area = blob[HEADER_AREA];
    rl_w = blob[HEADER_WIDTH] | ((unsigned int)blob[HEADER_WIDTH + 1] << 8);
    rl_h = blob[HEADER_HEIGHT] | ((unsigned int)blob[HEADER_HEIGHT + 1] << 8);
    rl_map = blob + (blob[HEADER_MAP_OFFSET] | ((unsigned int)blob[HEADER_MAP_OFFSET + 1] << 8));
    if (rl_type == RL_HORIZONTAL) {
        rl_cam_max = (rl_w << 4) - SCREEN_PIXELS;
    } else if (rl_type == RL_VERTICAL) {
        rl_cam_max = (rl_h << 4) - PLAYFIELD_LINES;
    } else {
        rl_cam_max = 0;
    }
    rl_cam = 0;
    rl_ring = 0;
#ifdef WORLD
    rl_orig = 0;
#endif
}

/* The Area palettes (background 0 to 2, the HUD's palette 3, the four Sprite palettes), written with rendering off. */
static void write_palettes(void)
{
    const unsigned char *a = area_table + (unsigned int)RL_PAL_SET * AREA_RECORD;
    unsigned char i;
    hud_palette[0] = a[0];
    (void)PPU_STATUS;
    PPU_ADDR = PALETTE_ADDR_HI;
    PPU_ADDR = 0x00;
#ifdef GAME
    /* The game ROM loads a Room this way only at power on, under the title (game.c): the Area's colours stay off the PPU, so the screen is black (with rendering off the PPU shows the backdrop) until the
     * New Game's fade-in writes them (fade.c). Only the HUD's palette 3 is written. */
    for (i = 0; i < AREA_BACKGROUND; ++i) {
        PPU_DATA = 0x0F;
    }
    for (i = 0; i < 4; ++i) {
        PPU_DATA = hud_palette[i];
    }
    for (i = 0; i < AREA_SPRITE; ++i) {
        PPU_DATA = 0x0F;
    }
#else
    for (i = 0; i < AREA_BACKGROUND; ++i) {
        PPU_DATA = a[i];
    }
    for (i = 0; i < 4; ++i) {
        PPU_DATA = hud_palette[i];
    }
    for (i = 0; i < AREA_SPRITE; ++i) {
        PPU_DATA = a[AREA_BACKGROUND + i];
    }
#endif
}

#ifndef HUD
static void put_digit(unsigned char d)
{
    PPU_DATA = FONT_TILE('0' + d);
}
#endif

/* Clear the two nametables or pages the Room uses (`second` is the high byte of the second one), then draw the HUD_Band (6 tile rows, task 30): stripes in tile rows 0, 1
 * 3, 4 and 5, the text "ROOM n" (n = the Room index) in tile row 2, and the attribute row for palette 3. Under -D HUD (the --hud ROM of task 13.1) the stripes are the same and
 * there is no "ROOM n": the HUD elements are drawn by hud_draw_all (hud_a.s, part C2). */
static void draw_nametables(unsigned char second)
{
    unsigned int i;
    unsigned char k;                    /* task 30: the band loops (192 Tiles, 16 attribute bytes) count with a byte, which is shorter code than the int */
    unsigned char nt;
#ifndef HUD
    unsigned char n = rl_index;
#endif
    for (nt = 0x20; ; nt = second) {
        PPU_ADDR = nt;
        PPU_ADDR = 0;
        for (i = 0; i < 1024; ++i) {
            PPU_DATA = 0;               /* 960 blank Tiles and 64 attribute bytes of palette 0 */
        }
        if (nt == second) {
            break;
        }
    }
    PPU_ADDR = 0x20;
    PPU_ADDR = 0;
    for (k = 0; k < 192; ++k) {
#ifdef HUD_BG
        PPU_DATA = hud_bg[k];           /* the band's own picture instead of the stripes */
#else
        PPU_DATA = ((k >> 5) == 2) ? 0 : (unsigned char)(HUD_STRIPE_TILE + (k & 1));
#endif
    }
    PPU_ADDR = 0x23;                    /* the attribute rows of the HUD_Band: palette 3 everywhere (task 30: row 0, and the upper half of row 1; the Playfield columns that follow */
    PPU_ADDR = 0xC0;                    /* write the lower half of row 1 and keep the $0F of the upper half) */
    for (k = 0; k < 16; ++k) {
        PPU_DATA = (k & 8) ? 0x0F : 0xFF;   /* the game ROM hides the band with hud_y (split.s), not with the attributes: game.c gm_hud_off starts at 1 and shows it with the first gameplay */
    }
#ifdef HUD
    hud_draw_all();                     /* task 13.1 part C2: the name and the Health bar, rows 2 and 3 only, straight to the PPU (rendering is off) */
#endif
#ifndef HUD
    PPU_ADDR = HUD_TEXT_ADDR >> 8;
    PPU_ADDR = (unsigned char)HUD_TEXT_ADDR;
    PPU_DATA = FONT_TILE('R');
    PPU_DATA = FONT_TILE('O');
    PPU_DATA = FONT_TILE('O');
    PPU_DATA = FONT_TILE('M');
    PPU_DATA = FONT_TILE(' ');
    if (n >= 100) {
        put_digit(n / 100);
        put_digit((n / 10) % 10);
    } else if (n >= 10) {
        put_digit(n / 10);
    }
    put_digit(n % 10);
#endif
}

/* The Camera for the next NMI (stream.s copies it together with the column or row, so the picture never shows one without the other). */
static void stage_camera(void)
{
    if (rl_type == RL_VERTICAL) {
        if (rl_ring < PAGE_B_PIXELS) {
            stream_cam_y = (unsigned char)(48 + rl_ring);
            stream_cam_nt = 0;
        } else {
            stream_cam_y = (unsigned char)(rl_ring - PAGE_B_PIXELS);
            stream_cam_nt = 2;
        }
        stream_cam_x = 0;
    } else {
        stream_cam_x = (unsigned char)rl_cam;
        stream_cam_nt = (unsigned char)((rl_cam >> 8) & 1);     /* the ring is 512 pixels wide: bit 8 selects the nametable */
        stream_cam_y = CAMERA_Y;
    }
}

/* Inputs of the row builder for Room row r (see stream.s): the row, and the partner row of the Attribute_Table byte (outside the Room counts as
 * palette 0). Returns the ring slot of the row (origin 0: slot = r mod 27). */
static unsigned char prepare_row(unsigned int r)
{
    unsigned char slot = (unsigned char)(r % RING_SLOTS);
    unsigned char p = slot_partner(slot);
    unsigned int r2;
    srow_ptr = rl_map + (r << 4);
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
        if (r2 < rl_h) {
            srow_ptr2 = rl_map + (r2 << 4);
            srow_has2 = 1;
        }
    }
    return slot;
}

static void queue_column(unsigned char col)
{
    stream_build(col);
    stream_pending = 1;                 /* publish last: the NMI takes the entry only when this is set */
    ++stream_queued;
}

static void queue_row(unsigned int r)
{
    stream_build_row(prepare_row(r));
    stream_pending = 1;
    ++stream_queued;
}

/* Task 13.8 (R10.2, R13.3): the background CHR banks of the Area rl_area, from area_chr_table (4 bytes an Area since task 13A.13: R0 bank, sprite window base, frame count, frame_time), and the count of the load in rl_loads.
 * Only the two shadow bytes change; the NMI and IRQ write them at the next frame (the HUD bank is a constant of split.s). Task 13A.13 (R10.29): every call (a Room load, into another Area or the same one) restarts the
 * Tile_Animation: area_r1 is frame 0 (R0 + 2) and, in the ROMs with anim_tick (-D PLAYTEST or FLOW), anim_timer is the Area's frame_time again. Called with rendering off (room_load) or while the playfield is black (room_open_for_fade). */
static void set_area_banks(void)
{
    __asm__("lda %v", rl_area);         /* assembler: the C version (a 16 bit pointer sum) is 21 bytes and the reserved fixed-bank code area of the boss ROMs has no room for it */
    __asm__("asl a");
    __asm__("asl a");                   /* 4 bytes an Area */
    __asm__("tay");
    __asm__("lda %v,y", area_chr_table);
    __asm__("sta %v", area_r0);
    __asm__("adc #2");                  /* no clc: the second asl leaves bit 6 of rl_area in the carry, 0 because a game has 16 Areas at most (limits.py MAX_AREAS; the byte keeps the fixed bank of the boss ROMs inside its reserve) */
    __asm__("sta %v", area_r1);         /* animation frame 0 */
#if (((defined(PLAYTEST) || defined(FLOW)) && !defined(FLOW_SOUND)) || defined(GAME))                     /* the ROMs with anim_tick; the others have no Tile_Animation state (their fixed banks have no room for it) */
    __asm__("lda %v+3,y", area_chr_table);
    __asm__("sta %v", anim_timer);      /* frame_time passes to the first step (0, no animation: 256, see anim_tick) */
#endif
#ifdef GAME
    __asm__("lda %v+1,y", area_chr_table);
    __asm__("jsr _mmc3_set_chr_window");   /* task 14.1 part C (decision 3 of chr-13-8.md): the Area's sprite window, MMC3 R3 to R5 = the sprite base byte and the two banks after it; both callers run with the Playfield black */
#endif
    __asm__("inc %v", rl_loads);        /* both callers count the load: three bytes less than two `++rl_loads` */
}
#if (((defined(PLAYTEST) || defined(FLOW)) && !defined(FLOW_SOUND)) || defined(GAME))
/* Task 13A.13 (R10.28, R10.29): the Tile_Animation tick, once per main-loop pass before wait_frame (tour.c tour_run, which is also the arena's and the --hud and --sprites ROMs' loop; playtest.c main; world_probe.c flow_demo),
 * on gameplay, Transition_Scroll and Fade_Transition passes alike. Nothing happens while ph_paused is set; a Message_Screen runs its own frame loop inside one pass (message.c show), so the frame holds there too.
 * anim_timer counts the passes down; at 0 it is reloaded with frame_time (byte 3) and area_r1 steps by 2, back to R0 + 2 after the last of the frame count (byte 2) frames. The frame index is not stored: it is
 * (area_r1 - R0 - 2) / 2, and R0 is read from the table (area_r0 is the HUD bank during a fade or a Message_Screen). An Area without animation (frame count 1, frame_time 0) writes the same R0 + 2 to area_r1 once
 * every 256 passes, so its R1 never changes. 46 bytes and 1 byte of RAM: the fixed bank has no room for a stored frame index or a separate no-animation test (engine/docs/cpu-budget.md, task 13A.13 part B). */
void anim_tick(void)
{
    __asm__("lda %v", ph_paused);
    __asm__("bne %g", anim_done);       /* a pause holds the frame and the timer */
    __asm__("lda %v", rl_area);
    __asm__("asl a");
    __asm__("asl a");
    __asm__("tay");
    __asm__("dec %v", anim_timer);
    __asm__("bne %g", anim_done);
    __asm__("lda %v+3,y", area_chr_table);
    __asm__("sta %v", anim_timer);
    __asm__("lda %v+2,y", area_chr_table);
    __asm__("asl a");                   /* 2 x frame count (at most 16), carry clear */
    __asm__("adc %v,y", area_chr_table);
    __asm__("cmp %v", area_r1);         /* R0 + 2 x count = R1 of the last frame */
    __asm__("beq %g", anim_wrap);
    __asm__("inc %v", area_r1);
    __asm__("inc %v", area_r1);         /* the next frame: two 1 KB banks on */
anim_done:
    return;
anim_wrap:
    __asm__("lda %v,y", area_chr_table);
    __asm__("adc #1");                  /* carry set by the equal compare: R0 + 2, frame 0 */
    __asm__("sta %v", area_r1);
}
#endif
/* Direct_Load (R14.20): the Room is drawn from its start with rendering and the NMI off, mirroring and scroll set for its Room_Type before the first
 * frame (R12.12), then the split and the picture come on. Call from the main loop only. */
void room_load(unsigned char index)
{
    unsigned int col;
    unsigned int last;
    unsigned char vertical;

#if defined(SPRITES) || defined(ARENA)
    oam_flicker_reset();                /* task 13.3 part C2 (R30.13): the flicker counter is 0 when a Room is loaded; only the --sprites ROM has the builder */
#endif
    PPU_CTRL = 0;                       /* NMI off: nothing else may touch the PPU address while loading */
    PPU_MASK = 0;
#ifndef GAME
    if (!mt_pal_ready) {
        mt_pal_init();
    }
#endif
    open_room(index);
    vertical = (rl_type == RL_VERTICAL);
    MMC3_MIRROR = vertical;             /* 1: horizontal mirroring (page A over page B) for a Vertical_Scrolling Room, 0: vertical mirroring (R10.18) */
#ifdef WORLD
    stream_mirror = vertical;           /* the NMI writes this value to the register at every frame (stream.s), with the staged Camera */
#endif
    stream_pending = 0;
    stream_queued = 0;
    stream_flushed = 0;
    stream_active = 0;
    split_vertical = 0;
    stream_map = rl_map;
    stream_w = rl_w;
    col_set_room((unsigned char)rl_h);  /* the Metatile lookup of the Collision_System reads the same map (task 8.1) */
#if defined(GATES) && defined(WORLD)
    gate_room_open();                   /* (item.c) task 11.4 part D: the override list of this Room, so that the columns or rows below draw an open gate open */
#endif
    write_palettes();
    draw_nametables(vertical ? 0x28 : 0x24);
#ifdef WORLD
    camera_start();                     /* the Camera that centres the Player on the Scroll_Axis, clamped (task 9.1); it stages it as well */
    camera_x = stream_cam_x;
    camera_nt = stream_cam_nt;
    camera_y = stream_cam_y;
    col = rl_cam >> 4;                  /* the first unit of the Camera: the rows or columns that are at least partly visible start here */
    if (vertical) {
        last = col + VROOM_ROWS_AHEAD;
        if (last >= rl_h) {
            last = rl_h - 1;
        }
        for (; col <= last; ++col) {
            stream_build_row(prepare_row(col));
            stream_write_now();
        }
    } else {
        last = (rl_type == RL_NON_SCROLLING) ? rl_w - 1 : col + 16;
        if (last >= rl_w) {
            last = rl_w - 1;
        }
        for (; col <= last; ++col) {
            stream_build((unsigned char)col);
            stream_write_now();
        }
    }
#else
    camera_x = 0;
    camera_nt = 0;
    camera_y = CAMERA_Y;
    stage_camera();
    if (vertical) {
        last = VROOM_ROWS_AHEAD;        /* the 13 rows that are at least partly visible */
        if (last >= rl_h) {
            last = rl_h - 1;
        }
        for (col = 0; col <= last; ++col) {
            stream_build_row(prepare_row(col));
            stream_write_now();
        }
    } else {
        last = (rl_type == RL_NON_SCROLLING) ? rl_w - 1 : 16;     /* the 16 visible columns plus the one ahead of the right edge (design 4.4) */
        if (last >= rl_w) {
            last = rl_w - 1;
        }
        for (col = 0; col <= last; ++col) {
            stream_build((unsigned char)col);
            stream_write_now();
        }
    }
#endif
    stream_active = 1;
    split_vertical = vertical;
    ppu_ctrl = PPUCTRL_ENGINE & 0x7F;   /* split_start writes the shadow to PPUCTRL: keep the NMI off until the Area CHR banks are set */
    split_start();
    set_area_banks();                   /* also counts the load in rl_loads */
#ifdef COMBAT
    room_enter_enemies(index);          /* (enemy.c) design 5.19, R27.9, R29.13: the Enemies of the old Room are gone, the new Room's placements are armed */
#endif
#ifdef BOSS
    boss_room_load(index);              /* (boss.c) task 11.1 part D: the Boss and the seal of a Boss Room whose Defeated_Flag is clear */
#endif
#ifdef ITEMS
    item_room_load(index);              /* (item.c) task 11.3 part F: the Placed_Items whose Collected_Flag is clear and the Boss reward (R43.2, R43.5, R43.15) */
#endif
    (void)PPU_STATUS;                   /* clear a pending vblank flag */
    while (!(PPU_STATUS & 0x80)) {      /* 2026-12: wait for the start of a vblank (the read clears the flag), so that the NMI that this enables comes a whole frame later and the */
    }                                   /* caller reaches wait_frame first: a load that ended just before a vblank lagged since task 30 (at most one frame more of the black load) */
    ppu_ctrl = PPUCTRL_ENGINE;          /* the NMI comes on last, after the Room's Enemies, Boss and Items */
    PPU_CTRL = PPUCTRL_ENGINE;
}

#ifdef WORLD
/* Task 9.2: make Room `index` the loaded Room without drawing it, for a Transition_Scroll, which streams it in (transition.c). Maps its bank in the data window and sets
 * the Room state, the Camera extent, the Metatile lookup of the Collision_System and the map and width of Streaming. The Camera, the ring origin and the picture are the
 * caller's. */
void room_open_for_transition(unsigned char index)
{
    open_room(index);
    stream_map = rl_map;
    stream_w = rl_w;
    col_set_room((unsigned char)rl_h);
#if defined(GATES) && defined(WORLD)
    gate_room_open();                   /* task 11.4 part D: the Transition_Scroll streams the Room in, the fade draws it: both draw its open gates open */
#endif
}

/* The Room_Type of Room `index`, read through the data window, which is left as it was (task 9.2: the Transition_Scroll checks the destination before it opens it). */
unsigned char room_peek_type(unsigned char index)
{
    unsigned int i = (unsigned int)index * 3;
    unsigned char old = bank_r7;
    unsigned char type;
    const unsigned char *blob = (const unsigned char *)((unsigned int)room_dir[i + 1] | ((unsigned int)room_dir[i + 2] << 8));
    mmc3_set_r7(room_dir[i]);
    type = blob[HEADER_TYPE];
    mmc3_set_r7(old);
    return type;
}

/* Task 9.3: the Area index of Room `index` (the Room_Header byte 1), the data window left as it was. */
unsigned char room_peek_area(unsigned char index)
{
    unsigned int i = (unsigned int)index * 3;
    unsigned char old = bank_r7;
    unsigned char area;
    const unsigned char *blob = (const unsigned char *)((unsigned int)room_dir[i + 1] | ((unsigned int)room_dir[i + 2] << 8));
    mmc3_set_r7(room_dir[i]);
    area = blob[HEADER_AREA];
    mmc3_set_r7(old);
    return area;
}

/* Task 9.3: open Room `index` for a Fade_Transition or a Direct_Load while the playfield is black (R13.3): the Room state and the Metatile lookup as for a Transition_Scroll,
 * the mirroring and the second split of its Room_Type (the NMI writes stream_mirror with the staged Camera, so nothing here touches the PPU), and the Area CHR banks (the
 * destination Area's, see set_area_banks). The Camera and the picture are the caller's (fade.c). */
void room_open_for_fade(unsigned char index)
{
    room_open_for_transition(index);
    stream_mirror = (rl_type == RL_VERTICAL);
    split_vertical = stream_mirror;
    set_area_banks();                   /* also counts the load in rl_loads */
}
#endif

unsigned char room_at_end(void)
{
    return rl_cam >= rl_cam_max;
}

/* Move the Camera forward by `pixels` (at most 16, so at most one 16 pixel boundary is crossed), clamped to the end of the Room. */
void room_scroll_forward(unsigned char pixels)
{
    unsigned int old_unit = rl_cam >> 4;
    unsigned int new_unit;
    if (rl_cam_max - rl_cam < pixels) {
        pixels = (unsigned char)(rl_cam_max - rl_cam);
    }
    if (pixels == 0) {
        return;
    }
    rl_cam += pixels;
    new_unit = rl_cam >> 4;
    if (rl_type == RL_VERTICAL) {
        rl_ring += pixels;
        if (rl_ring >= RING_PIXELS) {
            rl_ring -= RING_PIXELS;
        }
        if (new_unit > old_unit && new_unit + VROOM_ROWS_AHEAD < rl_h) {
            queue_row(new_unit + VROOM_ROWS_AHEAD);
        }
    } else if (new_unit > old_unit && new_unit + 16 < rl_w) {
        queue_column((unsigned char)(new_unit + 16));
    }
    stage_camera();
}
#endif /* VIEWER */
