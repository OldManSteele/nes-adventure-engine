#ifndef ROOM_H
#define ROOM_H
/* Horizontal_Scrolling Room, Camera follow and Streaming (task 2.4; R10.12 to R10.20, R9.15 to R9.18;
 * design 4.1, 4.4, 5.19). Code: engine/src/room.c (Room load and Camera) and engine/src/stream.s (column builder
 * and the NMI side). Data of the spike Room: engine/src/room_spike.c. */
#include "pool.h"

#define ROOM_HEIGHT_MT      12      /* Metatile rows of a Horizontal_Scrolling Room (R10.10; 13 before task 30) */
#define ROOM_RING_COLUMNS   32      /* Metatile columns of the nametable ring: 16 in NT0, 16 in NT1 */
#define SCREEN_PIXELS       256
#define CAMERA_Y            48      /* Playfield Y scroll: nametable row 6, below the HUD_Band (task 30: 48 pixels) */
#define CAMERA_LEFT_EDGE    128     /* the Camera keeps the Player's screen X on 128 (R2.13, task 13A.1) */
#define CAMERA_RIGHT_EDGE   128
#define CAMERA_MAX_STEP     16      /* Camera speed limit in pixels per frame: at most one column per frame (design 4.4) */
#define PLAYER_MAX_STEP     16      /* Player speed limit (R17.6) */
#define ROOM_BANK           1       /* bank that holds the Room map in the $A000 window */
STATIC_ASSERT_EQ(CAMERA_MAX_STEP, 16, camera_step_is_one_metatile);

/* Room_Header and Metatile_Table (room_spike.c). The map is in the data window, bank ROOM_BANK. */
extern const unsigned char room_type;
extern const unsigned int  room_width;      /* Metatiles, 32 to 256 */
extern const unsigned char room_height;
extern const unsigned char mt_tl[];
extern const unsigned char mt_tr[];
extern const unsigned char mt_bl[];
extern const unsigned char mt_br[];
extern const unsigned char mt_pal[];        /* 2-bit palette, 0 to 2 (palette 3 is the HUD's) */
extern const unsigned char room_map[];

/* Streaming state (stream.s). One entry is a Metatile column: 2 tile columns of 24 Tiles and 7 Attribute_Table
 * bytes, 57 bytes, in stream_buf. It is a slot of depth one, not part of the generic ppu_buf: the NMI writes it
 * first and the main loop cannot publish a second one before the NMI has taken the first, because wait_frame()
 * returns only after a non-lag NMI. */
#define STREAM_BUF_SIZE     74      /* the larger of a column (57 bytes) and a row (74), design 4.4 item 8 (task 2.5) */
#define STREAM_COLUMN_BYTES 57
#define STREAM_ROW_BYTES    74
STATIC_ASSERT_LE(STREAM_COLUMN_BYTES, STREAM_BUF_SIZE, stream_buf_holds_a_column);
STATIC_ASSERT_LE(STREAM_ROW_BYTES, STREAM_BUF_SIZE, stream_buf_holds_a_row);
extern unsigned char stream_buf[STREAM_BUF_SIZE];   /* column (stream_kind 0): [0] [1] PPU address of the first Tile,
                                                       [2..25] left tile column, [26..49] right tile column, [50..56] attribute
                                                       bytes. Row (stream_kind 1): [0] [1] address, [2..65] two tile rows of
                                                       32 Tiles, [66..73] eight attribute bytes. */
extern volatile unsigned char stream_pending;       /* 1: stream_buf holds an entry for the next NMI */
extern volatile unsigned char stream_queued;        /* entries published (wraps) */
extern volatile unsigned char stream_flushed;       /* entries written by the NMI (wraps) */
extern volatile unsigned char stream_active;        /* non-zero: the NMI also moves the staged Camera into camera_x/camera_nt */
extern volatile unsigned char stream_cam_x;         /* the Camera staged by the main loop; the NMI copies it in the same */
extern volatile unsigned char stream_cam_nt;        /*   vblank as the column, so the picture never shows one without the other */
extern volatile unsigned char stream_cam_y;         /* the staged PPU Y scroll (32 in a horizontal Room) */
extern volatile unsigned char stream_kind;          /* 0: stream_buf holds a column, 1: a row */
extern const unsigned char *stream_map;             /* Room map in the data window */
extern unsigned int stream_w;                       /* Room width in Metatiles */
#pragma zpsym("stream_pending")
#pragma zpsym("stream_queued")
#pragma zpsym("stream_flushed")
#pragma zpsym("stream_active")
#pragma zpsym("stream_cam_x")
#pragma zpsym("stream_cam_nt")
#pragma zpsym("stream_cam_y")
#pragma zpsym("stream_kind")
#pragma zpsym("stream_map")
#pragma zpsym("stream_w")

/* Build the entry for Room column col (0 to room_width - 1) into stream_buf. The attribute bytes are recomputed
 * from the map (both columns of the 2 x 2 group), so nothing is read back from the PPU. About 1400 cycles. */
void __fastcall__ stream_build(unsigned char col);
/* Write stream_buf to the PPU now. Only with rendering and the NMI off (Room load). */
void stream_write_now(void);

/* Room state, readable by the tests. player_x and cam_x are Room pixel positions (a Room is up to 4096 pixels wide). */
extern unsigned int player_x;
extern unsigned int cam_x;
extern unsigned char room_ready;            /* 1 once room_setup() has finished */

/* Load the spike Room with rendering off: palette, nametables, HUD rows, the first columns, the split. The Player starts at
 * pixel start_x and the Camera is centred on it, clamped. Call from the main loop only. */
void room_setup(unsigned int start_x);
/* One frame of Room logic: move the Player by dx pixels (limited to 16), move the Camera, queue the new column. */
void room_frame(signed char dx);
#endif

/* ---- Vertical_Scrolling Room (task 2.5; R10.11, R10.14, R10.18, R10.19, R45.17, R45.20; design 4.1, 4.3, 4.4) ----
 * Code: engine/src/vroom.c (load, Camera follow, row trigger), the row builder and flusher in stream.s, the second
 * split in split.s. Data: engine/src/room_vspike.c.
 * The Room is 16 Metatiles wide (one screen) and 24 to 240 tall. Its rows live in a ring of 27 slots that skips the
 * HUD rows: slots 0 to 11 are page A tile rows 6 to 29, slots 12 to 26 are page B tile rows 0 to 29. Room row r is in
 * slot (r + vring_origin) mod 27. */
#define RING_SLOTS          27
#define PAGE_A_SLOTS        12
#define PLAYFIELD_LINES     192     /* the Camera view: 12 Metatile rows */
#define RING_PIXELS         432     /* 27 slots of 16 pixels */
#define PAGE_B_PIXELS       192     /* ring pixel where page B starts */
#define VCAMERA_TOP_EDGE    96      /* the Camera keeps the Player's screen Y on 96 of the 192 lines (R2.14, task 13A.1) */
#define VCAMERA_BOTTOM_EDGE 96
#define VROOM_ROWS_AHEAD    12      /* moving down, the row that becomes visible is new_row + 12 (the 13th, partly visible) */
extern const unsigned char vroom_type;
extern const unsigned char vroom_width;     /* 16 */
extern const unsigned char vroom_height;    /* Metatile rows, 24 to 240 */
extern const unsigned char ring_partner[RING_SLOTS];    /* partner slot of each slot, 255 if none (R45.20) */
extern const unsigned char vroom_map[];
extern const unsigned char room_palette[16];
extern unsigned int vplayer_y;              /* Room pixel row of the Player (a point) */
extern unsigned int vcam_y;                 /* Room pixel row of the first Playfield scanline */
extern unsigned int vring_c;                /* the same position in the ring, 0 to 431 */
extern unsigned char vring_origin;          /* slot of Room row 0 */
extern const unsigned char *srow_ptr;       /* row builder inputs, see stream.s */
extern const unsigned char *srow_ptr2;
extern unsigned char srow_has2;
extern unsigned char srow_bottom;
#pragma zpsym("srow_ptr")
#pragma zpsym("srow_ptr2")
#pragma zpsym("srow_has2")
#pragma zpsym("srow_bottom")
/* Build the entry for the Room row whose ring slot is slot into stream_buf (about 1400 cycles). The caller has set
 * the srow_* inputs. */
void __fastcall__ stream_build_row(unsigned char slot);
/* Load the spike Vertical_Scrolling Room with rendering off. start_y is the Player's pixel row, ring_origin (0 to 26)
 * the slot of Room row 0. Call from the main loop only. */
void vroom_setup(unsigned int start_y, unsigned char ring_origin);
/* One frame of Room logic: move the Player by dy pixels (limited to 16), move the Camera, queue the new row. */
void vroom_frame(signed char dy);
