#ifndef RLOAD_H
#define RLOAD_H
/* Room loader (task 7.9, part C; R2.2, R5.4, R5.5, R9.1, R14.20, R12.12; design 3.1, 4.4, 6.1). Code: engine/src/rload.c, built with -D VIEWER
 * (the view-only ROM and the task 9 ROMs). It reads one Room from the Room blob in the banked tables of the Build_Tool (room_dir, area_table, metatile_table) and draws it with
 * the Streaming builders of stream.s. With -D WORLD it also keeps the Camera rules and the Doorway and Door triggers (task 9.1, engine/include/world.h).
 *
 * The three functions below are the interface:
 *   room_load(i)            Direct_Load of Room i with the Camera at the start of the Room, the Area palettes and the HUD_Band.
 *   room_scroll_forward(n)  move the Camera n pixels (1 to 16) along the Scroll_Axis, clamped to the Room; queue the column or row that
 *                           becomes visible. Call once per frame, before wait_frame().
 *   room_at_end()           1 once the Camera has reached the end of the Scroll_Axis (always 1 in a Non_Scrolling Room).
 * The state is readable by the harness: rl_index, rl_type, rl_w, rl_h, rl_cam, rl_cam_max. */

#define RL_NON_SCROLLING    0       /* the Room_Type codes of the Room_Header (rooms.py, ROOM_TYPE_CODE) */
#define RL_HORIZONTAL       1
#define RL_VERTICAL         2

extern unsigned char rl_index;      /* the Room index of the loaded Room (R5.8) */
extern unsigned char rl_type;       /* Room_Type code */
extern unsigned char anim_timer;    /* task 13A.13, -D PLAYTEST or FLOW: passes left to the next Tile_Animation frame (rload.c) */
void anim_tick(void);               /* -D PLAYTEST or FLOW: once per main-loop pass, before wait_frame: steps the Area's Tile_Animation (area_r1) unless paused */
extern unsigned char rl_area;       /* Area index of the Room_Header */
#ifdef ROOM_PALETTES
extern const unsigned char room_palette_table[];    /* task 29.3 (R10.32): one byte per Room (Room index order, fixed bank): the area_table record of its palettes (its Area's, or a `room_palettes` set); no RAM */
#define RL_PAL_SET room_palette_table[rl_index]
#else
#define RL_PAL_SET rl_area          /* the record of the Room's Area: every ROM without `room_palettes` keeps its bytes */
#endif
extern unsigned int  rl_w, rl_h;    /* Room size in Metatiles */
extern unsigned int  rl_cam;        /* Camera: pixels from the start of the Room along the Scroll_Axis */
extern unsigned int  rl_cam_max;    /* the largest Camera position (0 in a Non_Scrolling Room) */
extern unsigned char rl_loads;      /* Rooms loaded since reset (wraps): lets the harness see a Direct_Load */

#ifdef WORLD
extern const unsigned char *rl_blob; /* task 9.1 (-D WORLD): the Room blob of the loaded Room in the data window (world.s) */
extern unsigned int rl_ring;         /* Vertical_Scrolling: the ring pixel of the first Playfield scanline (world.s) */
#endif
#if defined(CHECKPOINTS) && defined(WORLD)
extern unsigned char rl_cp;         /* task 12.2 (-D CHECKPOINTS): 1 when the Room opened last holds a Checkpoint, which then is the Respawn_Location (R44.6, R44.30) */
void call_bank(void);                                   /* mmc3.h */
#pragma wrapped-call(push, call_bank, 2)                /* fade.c, code bank 2 */
void checkpoint_load(void);                             /* task 12.2: called by open_room with rl_blob and rl_index set: a Room with a Checkpoint overwrites rs_room, rs_x, rs_y; a Room without one leaves them */
#pragma wrapped-call(pop)
#endif
#ifdef COMBAT
void call_bank(void);                                   /* mmc3.h */
#pragma wrapped-call(push, call_bank, 4)                /* enemy.c, code bank 4 */
void room_enter_enemies(unsigned char index);           /* task 10.8a (R29.31): the Enemy part of a Room load: reseed, clear the pool and the Enemy projectiles, arm the placements and, in a WORLD build, spawn the entry wave in one pass */
#pragma wrapped-call(pop)
#endif
#ifdef WORLD
void room_open_for_transition(unsigned char index);     /* task 9.2: make Room `index` the loaded Room without drawing it (the Transition_Scroll streams it in) */
unsigned char room_peek_type(unsigned char index);      /* the Room_Type code of Room `index`, the data window left as it was */
unsigned char room_peek_area(unsigned char index);      /* task 9.3: the Area index of Room `index`, the data window left as it was */
void room_open_for_fade(unsigned char index);           /* task 9.3: make Room `index` the loaded Room for a Fade_Transition or a Direct_Load while the playfield is black:
                                                           room_open_for_transition plus the mirroring and the second split of its Room_Type and the Area CHR banks; draws nothing */
#endif
void room_load(unsigned char index);
void room_scroll_forward(unsigned char pixels);
unsigned char room_at_end(void);
/* Number of Rooms in room_dir (an absolute symbol that game_data.s defines). */
extern const unsigned char room_count;
#define ROOM_COUNT ((unsigned char)(unsigned)&room_count)
#endif
