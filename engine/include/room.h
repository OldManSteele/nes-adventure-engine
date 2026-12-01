#ifndef ROOM_H
#define ROOM_H
/* Horizontal_Scrolling Room, Camera follow and Streaming (task 2.4; R10.12 to R10.20, R9.15 to R9.18;
 * design 4.1, 4.4, 5.19). Code: engine/src/room.c (Room load and Camera) and engine/src/stream.s (column builder
 * and the NMI side). Data of the spike Room: engine/src/room_spike.c. */
#include "pool.h"

#define ROOM_HEIGHT_MT      13      /* Metatile rows of a Horizontal_Scrolling Room (R10.10) */
#define ROOM_RING_COLUMNS   32      /* Metatile columns of the nametable ring: 16 in NT0, 16 in NT1 */
#define SCREEN_PIXELS       256
#define CAMERA_Y            32      /* Playfield Y scroll: nametable row 4, below the HUD_Band */
#define CAMERA_LEFT_EDGE    86      /* central third of the screen: Player screen X from 86 to 170 (R10.13) */
#define CAMERA_RIGHT_EDGE   170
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

/* Streaming state (stream.s). One entry is a Metatile column: 2 tile columns of 26 Tiles and 7 Attribute_Table
 * bytes, 61 bytes, in stream_buf. It is a slot of depth one, not part of the generic ppu_buf: the NMI writes it
 * first and the main loop cannot publish a second one before the NMI has taken the first, because wait_frame()
 * returns only after a non-lag NMI. */
#define STREAM_BUF_SIZE     61
extern unsigned char stream_buf[STREAM_BUF_SIZE];   /* [0] [1] PPU address of the first Tile, [2..27] left tile column,
                                                       [28..53] right tile column, [54..60] attribute bytes */
extern volatile unsigned char stream_pending;       /* 1: stream_buf holds an entry for the next NMI */
extern volatile unsigned char stream_queued;        /* entries published (wraps) */
extern volatile unsigned char stream_flushed;       /* entries written by the NMI (wraps) */
extern volatile unsigned char stream_active;        /* non-zero: the NMI also moves the staged Camera into camera_x/camera_nt */
extern volatile unsigned char stream_cam_x;         /* the Camera staged by the main loop; the NMI copies it in the same */
extern volatile unsigned char stream_cam_nt;        /*   vblank as the column, so the picture never shows one without the other */
extern const unsigned char *stream_map;             /* Room map in the data window */
extern unsigned int stream_w;                       /* Room width in Metatiles */
#pragma zpsym("stream_pending")
#pragma zpsym("stream_queued")
#pragma zpsym("stream_flushed")
#pragma zpsym("stream_active")
#pragma zpsym("stream_cam_x")
#pragma zpsym("stream_cam_nt")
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
