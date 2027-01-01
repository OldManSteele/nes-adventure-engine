/* Playable stand-in demo (task 8.7). Built only with -D PLAYTEST (on top of -D VIEWER), see build_tool/nesbuild/rom.py and `nesbuild build <project> --playtest`.
 * Guide: docs/engineering-notes/task-08/8.7-playable-demo.md. R16, R17, R18.1, R19.1 to R19.4, R22.1 to R22.13, R9.21, R45.24; design 5.2, 5.4, 5.15.
 *
 * What it is: the Room loader of rload.c loads one Non_Scrolling Room (the template's `hub`, Room 2), and the main loop runs the real Player code of task 8 in a
 * real frame loop: once a frame it reads the controller (pad_read_stable), tests the hazard Metatiles under the Player_Hitbox and calls damage_player (before the
 * Physics_Step, so the invincibility frames are not one frame short), runs physics_step (the Collision_System, the state machine, Knockback, the pause on START),
 * draws the Player as a stand-in box and writes the status line into the HUD_Band. There are no Enemies, weapons, Items, saves, music, Camera or Room transitions.
 *
 * The stand-in box (the real sprite_table drawing is task 13.3). The Player_Hitbox is read from the `sprite_table` entry of the Player's Sprite_Definition
 * (the Build_Tool emits it, PLAYER_SPRITE in config_generated.h names the entry) into the four hitbox bytes that physics_step reads (ph_hbx, ph_hby, ph_hbw,
 * ph_hbh). The box covers exactly the hitbox rectangle: 8 by 8 Sprites of the solid Tile 1 (colour 2 of the Sprite palette), overlapping at the right and
 * bottom edge when the size is not a multiple of 8, and one Sprite of Tile 4 (the "eye", engine/src/chr.s) in the top row at the side the Player faces.
 * The Tiles are the engine's own, in the CHR bank that the sprite pattern table shows (R2 = 4, crt0.s), so no sprite sheet Tile is used.
 *
 * The status line is HUD tile row 2, from column 2 (the HUD_Safe_Area, R45.24): 27 characters of the HUD font, which
 * has only digits, capital letters and the space:
 *   STATE (6)  space  HP nnn  space  X nnn  space  Y nnn  space  V s nn
 *   STATE is GROUND, AIR, CLIMB (2 and 4 are reserved: RSVD2, RSVD4), HURT (KNOCKED_BACK), DEAD, FROZEN or TRANS (IN_TRANSITION), and PAUSE while the game is paused. The numbers are the Health,
 *   the Player_Position (top left corner of the sprite, in Room pixels, 0 when negative) and the vertical velocity in tenths of a pixel a frame: s is U (up), D
 *   (down) or a space, nn the tenths (at most 99).
 *
 * Everything here is test or demo code: its variables go to TESTBSS and its code to TESTCODE, as in viewer.c and demo.c, so the Engine figures of ram-budget.md
 * leave it out. */
#ifdef PLAYTEST
#pragma bss-name(push, "TESTBSS")
#ifdef ARENA
#pragma code-name(push, "BANK6")                    /* the arena (task 10.7 part B1, decision 6): code bank 6, next to spawn.s and tour_run */
#elif defined(TOUR)
#pragma code-name(push, "BANK4")                    /* the tour (task 9.6) compiles this file again: its code is in code bank 4 (DR5), the fixed bank stays free */
#else
#pragma code-name(push, "TESTCODE")
#endif
#pragma rodata-name(push, "TESTRODATA")
#include "config_generated.h"
#undef ROOM_COUNT                   /* rload.h defines its own ROOM_COUNT (the absolute symbol of game_data.s); the generated value is not used here */
#include "frame.h"
#include "split.h"
#include "rload.h"
#include "ppu.h"
#include "oam.h"
#include "mmc3.h"
#include "physics.h"
#include "collide.h"
#ifdef ARENA
#include "weapon.h"
#endif
#ifdef HUD
#include "hud.h"                /* ph_max_health, hud_new_game (task 13.1 part C2) */
#endif

#ifndef PLAYER_SPRITE
#error "the playtest ROM needs PLAYER_SPRITE in config_generated.h (game.yaml player_sprite and the Sprite_Definitions)"
#endif
#ifndef START_MAX_HEALTH
#error "the playtest ROM needs START_MAX_HEALTH in config_generated.h (starting_state.yaml max_health)"
#endif
#ifndef PHYS_HAZARD_DAMAGE
#error "the playtest ROM needs PHYS_HAZARD_DAMAGE in config_generated.h (the physics constants)"
#endif

#define HUD_LINE_ADDR       0x2042  /* tile row 2, column 2 (rload.c HUD_TEXT_ADDR) */
#ifdef ARENA
/* The arena (task 10.7 parts B2 and D2, decision 10; task 13.1 part H): no X and Y fields. STATE (6)  space  H nnn  space  V s nn, then (offsets 17 to 25, columns 19 to 27 of tile row 2) the
 * Weapon_Meter of hud_a.s (hud.yaml weapon_meter: x 19, y 2, width 4); before part H these offsets held the weapon field (a 4 letter name, three digits, NO AMMO). They stay spaces in this line. */
#define HUD_LINE_LEN        27
#define HUD_HP_AT           8
#define HUD_V_LETTER        12
#define HUD_V_AT            13
#define HUD_PIECES          3       /* the first full line is queued in 3 pieces of 9 Tiles */
#define HUD_PIECE_LEN       9
#elif defined(TOUR)
/* The tour (9.6) has Rooms wider and taller than 255 pixels, so its line has X and Y with 4 digits and the Health as H nnn: 28 characters, the width of the HUD_Safe_Area
 *   STATE (6)  space  H nnn  space  X nnnn  space  Y nnnn  space  V s nn      (for example GROUND H050 X0096 Y0168 VD00) */
#define HUD_LINE_LEN        28
#define HUD_HP_AT           8       /* offsets of the first digit of each field in the line */
#define HUD_X_AT            13
#define HUD_Y_AT            19
#define HUD_X_LETTER        12
#define HUD_V_LETTER        24
#define HUD_V_AT            25      /* the velocity sign, then two digits */
#define HUD_POS_LEN         4
#define HUD_PIECES          4       /* the first full line is queued in 4 pieces of 7 Tiles */
#define HUD_PIECE_LEN       7
#define clamp_pos           clamp9999
#define put_pos             put4
typedef unsigned int hud_pos;
#else
#define HUD_LINE_LEN        27
#define HUD_HP_AT           9
#define HUD_X_AT            14
#define HUD_Y_AT            19
#define HUD_X_LETTER        13
#define HUD_V_LETTER        23
#define HUD_V_AT            24
#define HUD_POS_LEN         3
#define HUD_PIECES          3
#define HUD_PIECE_LEN       9
#define clamp_pos           clamp255
#define put_pos             put3
typedef unsigned char hud_pos;
#endif
#define FONT_SPACE          0
#define FONT_0              16
#define PLAYFIELD_TOP       48      /* screen line of Room pixel row 0 (CAMERA_Y) */
#define BOX_TILE_BODY       1       /* sprite Tiles of engine/src/chr.s: solid colour 2, and the same with an eye */
#define BOX_TILE_EYE        4
#define BOX_MAX_SPRITES     16      /* the box is cut to 16 Sprites (a 32 by 32 hitbox is 16) */
#define PALETTE_LIVE        0
#define PALETTE_DEAD        1
#define FLICKER_MASK        2       /* invincible: the box is hidden in frames 2 and 3 of every four */
#define ROOM_HEADER_ENTRY_X 6       /* Room_Header: entry_x u16, entry_y u16 (rooms.py) */

extern const unsigned char room_dir[];
extern const unsigned char sprite_table[];          /* in the data window; the bank is the absolute symbol below */
extern const unsigned char sprite_table_bank;
#pragma zpsym("sprite_table_bank")                  /* game_data.s defines it as a constant below 256, which the assembler exports as a zero page symbol */
#define SPRITE_TABLE_BANK   ((unsigned char)(unsigned)&sprite_table_bank)
#define SPRITE_HITBOX       6       /* sprite_table entry: ... u8 hitbox width, height, s8 offset x, offset y at bytes 6 to 9 (sprites.py) */

unsigned char playtest_state;       /* 0 while booting, 1 once the picture is on and the loop runs */
unsigned int  playtest_frames;      /* frames run by the main loop since the picture came on */
unsigned int  playtest_entry_x;     /* the Room's Entry_Position: where a new game and a reset put the Player */
unsigned int  playtest_entry_y;
unsigned char playtest_pad;         /* the controller byte that the main loop read in the latest frame (the harness compares it with the recording) */
#ifdef ARENA                        /* the arena has no RAM for the three diagnostic bytes (task 10.7 part B1); the code that sets them is not built either */
#define PT_DIAG(stmt)
#define PT_RESULT(call) (void)(call)
#else
#define PT_DIAG(stmt) stmt
#define PT_RESULT(call) playtest_result = (call)
unsigned char playtest_hazard;      /* 1 in a frame in which the hitbox touched a hazard Metatile and damage_player was called */
unsigned char playtest_result;      /* the last damage_player answer (PH_DAMAGE_*) */
unsigned char playtest_resets;      /* resets since the start (wraps) */
#endif
#ifndef ARENA                       /* the arena's hazard test (arena_draw_a.s) leaves the cell in col_hb_x0 */
static unsigned int haz_x;          /* the horizontal center of the hazard cell found by touching_hazard */
#endif
#ifdef ARENA
unsigned char hud_line[HUD_LINE_LEN];               /* not static: the status line routines of arena_draw_a.s (hud_send, hud_state, hud_hp, hud_velocity) use it */
#else
static unsigned char hud_line[HUD_LINE_LEN];
#endif

/* Names of the Player_States, six HUD font Tiles each, in the order of PH_ST_*, then PAUSE (a space is Tile 0). */
#define T(c) ((unsigned char)((c) - 32))            /* hud.png: Tile n is the character with ASCII code n + 32 */
#define S ' '
#ifdef ARENA
const unsigned char state_names[PH_ST_COUNT + 1][6] = {        /* not static: arena_draw_a.s hud_state reads it */
#else
static const unsigned char state_names[PH_ST_COUNT + 1][6] = {
#endif
    {T('G'), T('R'), T('O'), T('U'), T('N'), T('D')}, {T('A'), T('I'), T('R'), T(S), T(S), T(S)}, {T('R'), T('S'), T('V'), T('D'), T('2'), T(S)},
    {T('C'), T('L'), T('I'), T('M'), T('B'), T(S)}, {T('R'), T('S'), T('V'), T('D'), T('4'), T(S)}, {T('H'), T('U'), T('R'), T('T'), T(S), T(S)},
    {T('D'), T('E'), T('A'), T('D'), T(S), T(S)}, {T('F'), T('R'), T('O'), T('Z'), T('E'), T('N')}, {T('T'), T('R'), T('A'), T('N'), T('S'), T(S)},
    {T('G'), T('R'), T('A'), T('P'), T('P'), T('L')},
#ifdef SLIDE
    {T('S'), T('L'), T('I'), T('D'), T('E'), T(S)},
#endif
    {T('P'), T('A'), T('U'), T('S'), T('E'), T(S)}
};

/* The Player_Hitbox from the sprite_table entry of the Player's Sprite_Definition, through the data window, and the window mapped as it was. */
static void load_hitbox(void)
{
    unsigned char old = bank_r7;
    unsigned int at = 1 + 2 * (unsigned int)PLAYER_SPRITE;
    const unsigned char *entry;
    mmc3_set_r7(SPRITE_TABLE_BANK);
    entry = sprite_table + (sprite_table[at] | ((unsigned int)sprite_table[at + 1] << 8));
    ph_hbw = entry[SPRITE_HITBOX];
    ph_hbh = entry[SPRITE_HITBOX + 1];
    ph_hbx = entry[SPRITE_HITBOX + 2];
    ph_hby = entry[SPRITE_HITBOX + 3];
    mmc3_set_r7(old);
}

/* The Entry_Position of the loaded Room (its Room_Header, which is in the data window after room_load). */
static void load_entry(void)
{
    unsigned int i = (unsigned int)rl_index * 3;
    const unsigned char *blob = (const unsigned char *)((unsigned int)room_dir[i + 1] | ((unsigned int)room_dir[i + 2] << 8));
    playtest_entry_x = blob[ROOM_HEADER_ENTRY_X] | ((unsigned int)blob[ROOM_HEADER_ENTRY_X + 1] << 8);
    playtest_entry_y = blob[ROOM_HEADER_ENTRY_X + 2] | ((unsigned int)blob[ROOM_HEADER_ENTRY_X + 3] << 8);
}

/* A new game, and the reset after death (no lives or Ready_Screen until task 12.4): standing at the Entry_Position with full Health, no velocity and no timer. */
static void reset_player(void)
{
    if (ph_state != PH_ST_GROUNDED) {
        (void)request_state(PH_ST_GROUNDED);        /* DEAD to GROUNDED is the move the table allows (R14.23) */
    }
    ph_x[0] = 0;
    ph_x[1] = (unsigned char)playtest_entry_x;
    ph_x[2] = (unsigned char)(playtest_entry_x >> 8);
    ph_y[0] = 0;
    ph_y[1] = (unsigned char)playtest_entry_y;
    ph_y[2] = (unsigned char)(playtest_entry_y >> 8);
    ph_vx = 0;
    ph_vy = 0;
    ph_flags = PH_STANDING;
    ph_paused = 0;
    ph_drop = 0;
    ph_coyote = 0;
    ph_buffer = 0;
    ph_land = 0;
    ph_ev = 0;
    ph_xleft = 0;
    ph_xmax = 0;                                    /* no extra airborne jumps: no Ability exists yet */
    ph_xvel = 0;
#ifdef LEVITATE
    ph_lev_ok = PH_LEVITATE_FROM_START;             /* task 28.8: the levitate Ability of the Starting_State */
    ph_lev_full();                          /* task 31.3 (R57.9): a full Levitate_Charge */
#endif
#ifdef SLIDE
    ph_slide_ok = PH_SLIDE_FROM_START;              /* task 13A.9: the slide Ability of the Starting_State (no Ability is gained in these ROMs) */
    ph_sbh = 0;
    ph_slide_t = 0;
#endif
#ifdef HUD
    ph_health = ph_max_health;                      /* the --hud ROM has a maximum Health byte (task 13.1 part C2, decision 9) */
#else
    ph_health = START_MAX_HEALTH;
#endif
    ph_inv = 0;
    ph_kb = 0;
    PT_DIAG(++playtest_resets;)
}

#ifndef ARENA                                       /* the arena's readers of the position are in assembler (arena_draw_a.s) */
static int player_x(void)
{
    return (int)(ph_x[1] | ((unsigned int)ph_x[2] << 8));
}

static int player_y(void)
{
    return (int)(ph_y[1] | ((unsigned int)ph_y[2] << 8));
}
#endif

/* Does the hitbox overlap a hazard Metatile? The cells that the hitbox covers (its first and last pixel divided by 16, as the Physics_Step's scan) are tested by
 * col_hazard_box (collide.s, -D PLAYTEST only), which reads each cell through the Collision_System lookup: a cell outside the Room is empty, so the test works in a Room
 * of any type and size (task 9.7: the first version stopped at x 255 and y 207, the 8.7 demo Room, and the hazards of a wider or taller Room did not hurt; a C loop with
 * one props_at call per cell cost about 550 cycles more on the tour's worst Camera frame). On a hit haz_x is the horizontal center of the cell (the source of the
 * Knockback). The three pt_ functions are not static so that the harness can time them by their labels. */
extern unsigned int col_hb_x0, col_hb_y0, col_hb_x1, col_hb_y1;
#ifdef ARENA
unsigned char pt_touching_hazard(void);             /* arena_draw_a.s (task 13.3 part F1b, speed): the function below and col_hazard_box in one assembler routine, the same result; on a hit col_hb_x0 is the cell */
#else
unsigned char col_hazard_box(void);
unsigned char pt_touching_hazard(void)
{
    int top = player_y() + ph_hby;
    int left = player_x() + ph_hbx;
    int last_x = left + (int)ph_hbw - 1;
    int last_y = top + (int)ph_hbh - 1;
    if (last_y < 0 || last_x < 0) {
        return 0;                                       /* wholly above or before the Room */
    }
    col_hb_x0 = (left < 0) ? 0 : ((unsigned int)left & 0xFFF0);
    col_hb_y0 = (top < 0) ? 0 : ((unsigned int)top & 0xFFF0);
    col_hb_x1 = (unsigned int)last_x;
    col_hb_y1 = (unsigned int)last_y;
    if (col_hazard_box()) {
        haz_x = col_hb_x0 + 8;
        return 1;
    }
    return 0;
}
#endif
#ifndef ARENA                                       /* task 13.3 part F1: the arena draws the Player with the OAM builder (oam_build.s): no stand-in box, no box RAM */
/* The stand-in box. Its layout depends only on the hitbox, so it is made once (box_layout): the offset of each Sprite from the top left corner of the hitbox
 * (the last column and the last row are right and bottom aligned, so the box is exactly the hitbox and its Sprites overlap when the size is not a multiple of 8).
 * Sprite 0 is the cell that holds the eye when the Player faces right (top row, last column), Sprite 1 the one for facing left (top row, first column; a box one
 * Sprite wide has only Sprite 0): they come first in OAM, so the eye is in front of the Sprites that overlap it. A box of more than 16 Sprites is cut to 16. */
#ifdef ARENA
#define BOX_LINK                                    /* the arena's box drawing is in arena_draw_a.s (task 10.7 part D3), which reads these four */
#else
#define BOX_LINK static
#endif
BOX_LINK unsigned char box_n;
BOX_LINK unsigned char box_style;                   /* palette | 0x80 when facing left, as last written to the Tile and attribute bytes; 0xFF (set by box_layout) = not written yet. Not initialised here: an initialised variable would go to the Engine's DATA segment */
static unsigned char box_cols, box_rows;
BOX_LINK unsigned char box_dx[BOX_MAX_SPRITES];
BOX_LINK unsigned char box_dy[BOX_MAX_SPRITES];

static void box_add(unsigned char r, unsigned char c)
{
    if (box_n < BOX_MAX_SPRITES) {
        box_dx[box_n] = (c == (unsigned char)(box_cols - 1)) ? (unsigned char)((ph_hbw > 8) ? ph_hbw - 8 : 0) : (unsigned char)(c << 3);
        box_dy[box_n] = (r == (unsigned char)(box_rows - 1)) ? (unsigned char)((ph_hbh > 8) ? ph_hbh - 8 : 0) : (unsigned char)(r << 3);
        ++box_n;
    }
}

static void box_layout(void)
{
    unsigned char r, c;
    box_cols = (unsigned char)((ph_hbw + 7) >> 3);
    box_rows = (unsigned char)((ph_hbh + 7) >> 3);
    if (box_cols == 0) box_cols = 1;
    if (box_rows == 0) box_rows = 1;
    box_n = 0;
    box_style = 0xFF;
    box_add(0, (unsigned char)(box_cols - 1));
    if (box_cols > 1) {
        box_add(0, 0);
    }
    for (r = 0; r < box_rows; ++r) {
        for (c = 0; c < box_cols; ++c) {
            if (!(r == 0 && (c == 0 || c == (unsigned char)(box_cols - 1)))) {
                box_add(r, c);
            }
        }
    }
}

/* The stand-in box in the OAM shadow buffer (Sprites 0 to box_n - 1; the rest stay hidden as the start-up code left them). The box is hidden in one piece when
 * any part of it would be outside the Playfield, and in the flicker frames of the invincibility. The Tile, palette and flip bytes change only when the Player turns
 * or dies (box_style), so a frame writes only the Y and X bytes. */

#ifdef ARENA
void __fastcall__ box_style_oam(unsigned int attr_left);            /* arena_draw_a.s: box_restyle below in assembler (A = attr, X = left) */
#define box_restyle(left, attr) box_style_oam((attr) | ((unsigned int)(left) << 8))
#else
static void box_restyle(unsigned char left, unsigned char attr)
{
    unsigned char n, i;
    for (n = 0; n < box_n; ++n) {
        i = (unsigned char)(n << 2);
        oam_buf[i + OAM_TILE] = BOX_TILE_BODY;
        oam_buf[i + OAM_ATTR] = attr;
    }
    n = (left && box_cols > 1) ? 1 : 0;             /* the Sprite that holds the eye */
    i = (unsigned char)(n << 2);
    oam_buf[i + OAM_TILE] = BOX_TILE_EYE;
    if (left) {
        oam_buf[i + OAM_ATTR] = attr | 0x40;        /* horizontal flip: the eye is on the left */
    }
}
#endif

void pt_draw_box(void)
{
    int sx = player_x() + ph_hbx;
    int sy = player_y() + ph_hby + (PLAYFIELD_TOP - 1);            /* a Sprite is drawn one line below its OAM Y */
    unsigned char left = (ph_flags & PH_FACING_LEFT) != 0;
    unsigned char attr = (ph_state == PH_ST_DEAD) ? PALETTE_DEAD : PALETTE_LIVE;
    unsigned char style = attr | (left ? 0x80 : 0);
    unsigned char hide = (ph_inv != 0 && (playtest_frames & FLICKER_MASK) != 0);   /* invincibility flicker (R19.2) */
    unsigned char bx = (unsigned char)sx;
    unsigned char by = (unsigned char)sy;
    unsigned char n, i = 0;
    if (sx < 0 || sx > 256 - (int)ph_hbw || sy < PLAYFIELD_TOP - 1 || sy > 239 - (int)ph_hbh) {
        hide = 1;
    }
    if (style != box_style) {
        box_style = style;
        box_restyle(left, attr);
    }
    for (n = 0; n < box_n; ++n) {
        oam_buf[i + OAM_Y] = hide ? OAM_HIDDEN_Y : (unsigned char)(by + box_dy[n]);
        oam_buf[i + OAM_X] = (unsigned char)(bx + box_dx[n]);
        i += 4;
    }
}

#endif /* !ARENA */
#ifndef ARENA                                       /* the arena's digits are in arena_draw_a.s (hud_digits3) */
/* Three decimal digits of v as HUD font Tiles at p. */
static void put3(unsigned char *p, unsigned char v)
{
    unsigned char d = 0;
    while (v >= 100) {
        v -= 100;
        ++d;
    }
    p[0] = FONT_0 + d;
    d = 0;
    while (v >= 10) {
        v -= 10;
        ++d;
    }
    p[1] = FONT_0 + d;
    p[2] = FONT_0 + v;
}
#else
void __fastcall__ hud_hp(unsigned char v);          /* arena_draw_a.s: the three digits of v at hud_line + HUD_HP_AT (put3 of the other ROMs) */
#define put3(p, v) hud_hp(v)                         /* the arena calls put3 for the Health field only */
#endif
#if defined(TOUR) && !defined(ARENA)
/* Four decimal digits of v (0 to 9999) as HUD font Tiles at p. */
static void put4(unsigned char *p, unsigned int val)
{
    static unsigned int v;                          /* static locals: absolute addressing, about half the cycles of the cc65 software stack */
    static unsigned char d, h, r;
    v = val;
    d = 0;
    h = 0;
    while (v >= 1000) {
        v -= 1000;
        ++d;
    }
    p[0] = FONT_0 + d;
    if (v >= 500) {                                 /* the hundreds in at most four 16 bit steps (a loop of nine costs about 100 cycles an iteration) */
        v -= 500;
        h = 5;
    }
    if (v >= 200) {
        v -= 200;
        h += 2;
    }
    if (v >= 200) {
        v -= 200;
        h += 2;
    }
    if (v >= 100) {
        v -= 100;
        ++h;
    }
    p[1] = FONT_0 + h;
    r = (unsigned char)v;                           /* below 100 now: the rest in 8 bits, the tens in at most four steps */
    d = 0;
    if (r >= 50) {
        r -= 50;
        d = 5;
    }
    if (r >= 20) {
        r -= 20;
        d += 2;
    }
    if (r >= 20) {
        r -= 20;
        d += 2;
    }
    if (r >= 10) {
        r -= 10;
        ++d;
    }
    p[2] = FONT_0 + d;
    p[3] = FONT_0 + r;
}
static unsigned int clamp9999(int v)
{
    return (v < 0) ? 0 : (v > 9999) ? 9999 : (unsigned int)v;
}
#elif !defined(ARENA)
static unsigned char clamp255(int v)
{
    return (v < 0) ? 0 : (v > 255) ? 255 : (unsigned char)v;
}
#endif

/* The status line is built once (letters and spaces) and queued whole over the first three frames in pieces of 9 Tiles (a whole entry of 27 bytes costs more than
 * the rest of a frame's logic); after that a frame queues only the fields whose value changed since the value that was sent (the state name, Health, X, Y, and the
 * velocity): at most 5 short entries, about 48 of the 80 budget units of the NMI, and a Player who stands still costs nothing. */
#ifdef ARENA
#define HUD_VAR                                     /* not static in the arena: the status line routines of arena_draw_a.s read and write them */
#else
#define HUD_VAR static
#endif
HUD_VAR unsigned char hud_sent_state, hud_sent_hp;
#ifndef ARENA
static hud_pos hud_sent_x, hud_sent_y;
#endif
HUD_VAR int hud_sent_vy;
HUD_VAR unsigned char hud_all;                       /* pieces of the first full line still to queue (HUD_PIECES at the start, 0 when done) */

#ifdef ARENA
void hud_arena_init(void);              /* hud_a.s */
#endif
static void hud_init(void)
{
    unsigned char i;
    for (i = 0; i < HUD_LINE_LEN; ++i) {
        hud_line[i] = FONT_SPACE;
    }
    hud_line[7] = T('H');
#ifndef TOUR
    hud_line[8] = T('P');
#endif
#ifndef ARENA
    hud_line[HUD_X_LETTER] = T('X');
    hud_line[18] = T('Y');
#endif
    hud_line[HUD_V_LETTER] = T('V');
    hud_all = HUD_PIECES;
#ifdef ARENA
    hud_arena_init();                   /* the Weapon_Meter of hud_a.s: its state clear, nothing drawn (task 13.1 part H) */
#endif
}

#ifdef ARENA
/* arena_draw_a.s (task 10.8 part 4): the same as the C versions below, in assembler. hud_send queues straight from hud_line into the PPU ring (no ppu_queue call). */
unsigned char __fastcall__ hud_send(unsigned char off, unsigned char len);
void __fastcall__ hud_velocity(int vy);
void __fastcall__ hud_state(unsigned char st);
#else
/* Queue `len` bytes of the status line from offset `off`; 1 when they were queued (a full PPU buffer drops the entry and the next frame tries again). */
static unsigned char hud_send(unsigned char off, unsigned char len)
{
    return ppu_queue(HUD_LINE_ADDR + off, hud_line + off, len);
}

/* The vertical velocity as the sign Tile and two digits of tenths of a pixel a frame (hud_line 24 to 26). */
static void hud_velocity(int vy)
{
    unsigned int a = (unsigned int)((vy < 0) ? -vy : vy);
    unsigned char v, i;
    a = ((a << 3) + (a << 1)) >> 8;                 /* tenths of a pixel a frame */
    v = (unsigned char)((a > 99) ? 99 : a);
    hud_line[HUD_V_AT] = (vy < 0) ? T('U') : (vy > 0) ? T('D') : FONT_SPACE;
    for (i = 0; v >= 10; ++i) {
        v -= 10;
    }
    hud_line[HUD_V_AT + 1] = FONT_0 + i;
    hud_line[HUD_V_AT + 2] = FONT_0 + v;
}

static void hud_state(unsigned char st)
{
    unsigned char i;
    for (i = 0; i < 6; ++i) {
        hud_line[i] = state_names[st][i];
    }
}
#endif

#ifdef ARENA
/* The weapon field of the status line (task 10.7 parts D2 and D3: the weapon name, the count, NO AMMO, assembler since 10.8 part 4) is gone since task 13.1 part H: the real Weapon_Meter of hud_a.s
 * (hud_update, called by tour.c after pt_draw_hud; hud.yaml weapon_meter at tile column 19 of row 2) shows the weapon state, with the flash of the Ammo_Warning. The status line keeps the state, the Health and the velocity. */
const unsigned char hud_cfg[1] = { PH_ST_COUNT };                                      /* the constant that arena_draw_a.s needs from the C headers */
#endif
#ifndef ARENA                                       /* the arena's look of every frame is in arena_draw_a.s (pt_draw_hud, task 10.8 part 4) */
/* Field k of the status line (0 state name, 1 Health, 2 X, 3 Y, 4 velocity): when its value differs from the one that was sent, rebuild its Tiles and queue them.
 * Returns 1 when an entry was queued. */
static unsigned char hud_field(unsigned char k, unsigned char st)
{
    hud_pos v;
    int vy;
    switch (k) {
    case 0:
        if (st != hud_sent_state) {
            hud_state(st);
            if (hud_send(0, 6)) {
                hud_sent_state = st;
                return 1;
            }
        }
        break;
    case 1:
        if (ph_health != hud_sent_hp) {
            put3(hud_line + HUD_HP_AT, ph_health);
            if (hud_send(HUD_HP_AT, 3)) {
                hud_sent_hp = ph_health;
                return 1;
            }
        }
        break;
    case 2:
        v = clamp_pos(player_x());
        if (v != hud_sent_x) {
            put_pos(hud_line + HUD_X_AT, v);
            if (hud_send(HUD_X_AT, HUD_POS_LEN)) {
                hud_sent_x = v;
                return 1;
            }
        }
        break;
    case 3:
        v = clamp_pos(player_y());
        if (v != hud_sent_y) {
            put_pos(hud_line + HUD_Y_AT, v);
            if (hud_send(HUD_Y_AT, HUD_POS_LEN)) {
                hud_sent_y = v;
                return 1;
            }
        }
        break;
    default:
        vy = ph_vy;
        if (vy != hud_sent_vy) {
            hud_velocity(vy);
            if (hud_send(HUD_V_AT, 3)) {
                hud_sent_vy = vy;
                return 1;
            }
        }
        break;
    }
    return 0;
}

HUD_VAR unsigned char hud_next;                     /* the field that the next frame looks at first (round robin, so that no field starves) */

/* Update the status line and queue what changed. At most two fields are queued in a frame (a queued entry of three Tiles costs about 1,000 cycles in
 * ppu_queue, and a hit changes all five fields at once); the others follow in the next frames. Not static: the harness times it by its label. */
void pt_draw_hud(void)
{
    unsigned char st = ph_paused ? PH_ST_COUNT : ph_state;
    unsigned char n, sent = 0;
    if (hud_all) {
        if (hud_all == HUD_PIECES) {                         /* the first frame builds the whole line; the pieces are sent in the three frames */
            hud_state(st);
            put3(hud_line + HUD_HP_AT, ph_health);
            put_pos(hud_line + HUD_X_AT, clamp_pos(player_x()));
            put_pos(hud_line + HUD_Y_AT, clamp_pos(player_y()));
            hud_velocity(ph_vy);
            hud_sent_state = st;
            hud_sent_hp = ph_health;
            hud_sent_x = clamp_pos(player_x());
            hud_sent_y = clamp_pos(player_y());
            hud_sent_vy = ph_vy;
        }
        if (hud_send((unsigned char)((HUD_PIECES - hud_all) * HUD_PIECE_LEN), HUD_PIECE_LEN)) {
            --hud_all;
        }
        return;
    }
    for (n = 0; n < 5 && sent < 2; ++n) {
        sent += hud_field(hud_next, st);
        hud_next = (hud_next == 4) ? 0 : (unsigned char)(hud_next + 1);
    }
}

#else
unsigned char hud_next;                             /* the field that the next frame looks at first (round robin, so that no field starves); arena_draw_a.s pt_draw_hud */
/* The first full line of the arena (hud_all above 0; called by pt_draw_hud of arena_draw_a.s with the state shown): the first frame builds the whole line, the pieces are sent in the three frames. */
void __fastcall__ hud_first(unsigned char st)
{
    if (hud_all == HUD_PIECES) {
        hud_state(st);
        put3(hud_line + HUD_HP_AT, ph_health);
        hud_velocity(ph_vy);
        hud_sent_state = st;
        hud_sent_hp = ph_health;
        hud_sent_vy = ph_vy;
    }
    if (hud_send((unsigned char)((HUD_PIECES - hud_all) * HUD_PIECE_LEN), HUD_PIECE_LEN)) {
        --hud_all;
    }
}
#endif
#ifdef TOUR
/* The tour (task 9.6, part 2) has its own loop in tour.c (code bank 4 too, so the calls below are plain jsr). What it needs from this file is here, because the box, the
 * hazard test and the first-frame set-up are static: the set-up of the 8.7 main up to the loop (tour_init), the hazard test with the damage call (pt_hazard_damage), and the
 * box drawn at a screen position that the caller gives (pt_draw_box_at: the Camera, or the Player_Position that a Transition_Scroll carries, or hidden in a fade). */
void tour_init(void)
{
    ppu_mask = 0;                       /* rendering stays off until the picture is ready */
    wait_frame();
    load_hitbox();
#ifndef ARENA
    box_layout();
#endif
    hud_init();
#ifdef HUD
    hud_new_game();                     /* New Game: the maximum Health, before the first Room draws the HUD (task 13.1 part C2) */
#endif
    room_load(PLAYTEST_ROOM);
    load_entry();
    reset_player();
    PT_DIAG(playtest_resets = 0;)
    playtest_state = 1;
}

/* The hazard test and the damage of 8.7, before the Physics_Step (R19.2 counts the frames from this one). */
void pt_hazard_damage(void)
{
    PT_DIAG(playtest_hazard = 0;)
    if (!ph_paused && ph_inv == 0 && pt_touching_hazard()) {
        PT_DIAG(playtest_hazard = 1;)
#ifdef ARENA
        PT_RESULT(damage_player(PHYS_HAZARD_DAMAGE, PH_DMG_HAZARD, (int)(col_hb_x0 + 8)));      /* haz_x of the C test */
#else
        PT_RESULT(damage_player(PHYS_HAZARD_DAMAGE, PH_DMG_HAZARD, (int)haz_x));
#endif
    }
}

/* The stand-in box with the Player_Position at screen position (px, py) in Playfield pixels (Room pixel minus the Camera; during a Transition_Scroll tx_px, tx_py).
 * `hidden` hides it (a fade). Same drawing as pt_draw_box, which stays as it was for the 8.7 ROM. */
#ifndef ARENA                                       /* the arena's pt_draw_box_at is in arena_draw_a.s (task 10.7 part D3) */
void pt_draw_box_at(int px, int py, unsigned char hidden)
{
    int sx = px + ph_hbx;
    int sy = py + ph_hby + (PLAYFIELD_TOP - 1);
    unsigned char left = (ph_flags & PH_FACING_LEFT) != 0;
    unsigned char attr = (ph_state == PH_ST_DEAD) ? PALETTE_DEAD : PALETTE_LIVE;
    unsigned char style = attr | (left ? 0x80 : 0);
    unsigned char hide = hidden || (ph_inv != 0 && (playtest_frames & FLICKER_MASK) != 0);
    unsigned char bx = (unsigned char)sx;
    unsigned char by = (unsigned char)sy;
    unsigned char n, i = 0;
    if (sx < 0 || sx > 256 - (int)ph_hbw || sy < PLAYFIELD_TOP - 1 || sy > 239 - (int)ph_hbh) {
        hide = 1;
    }
    if (style != box_style) {
        box_style = style;
        box_restyle(left, attr);
    }
    for (n = 0; n < box_n; ++n) {
        oam_buf[i + OAM_Y] = hide ? OAM_HIDDEN_Y : (unsigned char)(by + box_dy[n]);
        oam_buf[i + OAM_X] = (unsigned char)(bx + box_dx[n]);
        i += 4;
    }
}
#endif
#else
void main(void)
{
    unsigned char pad;
    unsigned char last = 0;
    unsigned char pressed;

    ppu_mask = 0;                       /* rendering stays off until the picture is ready */
    wait_frame();
    load_hitbox();
    box_layout();
    hud_init();
    room_load(PLAYTEST_ROOM);
    load_entry();
    reset_player();
    PT_DIAG(playtest_resets = 0;)
    playtest_state = 1;
    for (;;) {
        pad = pad_read_stable();
        playtest_pad = pad;
        pressed = pad & (unsigned char)~last;           /* buttons that went down this frame */
        last = pad;
        PT_DIAG(playtest_hazard = 0;)
        if (ph_state == PH_ST_DEAD) {
            if (pressed & PH_PAD_SELECT) {
                reset_player();
            }
        } else if (!ph_paused && ph_inv == 0 && pt_touching_hazard()) {
            PT_DIAG(playtest_hazard = 1;)
            PT_RESULT(damage_player(PHYS_HAZARD_DAMAGE, PH_DMG_HAZARD, (int)haz_x));     /* before the step: R19.2 counts the frames from this one */
        }
        physics_step(pad);
        pt_draw_box();
        pt_draw_hud();
        anim_tick();                                    /* task 13A.13 */
        wait_frame();
        ++playtest_frames;
    }
}
#endif /* TOUR */
#endif /* PLAYTEST */
