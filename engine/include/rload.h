#ifndef RLOAD_H
#define RLOAD_H
/* Room loader (task 7.9, part C; R2.2, R5.4, R5.5, R9.1, R14.20, R12.12; design 3.1, 4.4, 6.1). Code: engine/src/rload.c, built only with -D VIEWER
 * for now. It reads one Room from the Room blob in the banked tables of the Build_Tool (room_dir, area_table, metatile_table) and draws it with
 * the Streaming builders of stream.s. Task 9.1 extends it with the Camera rules and the Doorway and Door triggers.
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
extern unsigned char rl_area;       /* Area index of the Room_Header */
extern unsigned int  rl_w, rl_h;    /* Room size in Metatiles */
extern unsigned int  rl_cam;        /* Camera: pixels from the start of the Room along the Scroll_Axis */
extern unsigned int  rl_cam_max;    /* the largest Camera position (0 in a Non_Scrolling Room) */
extern unsigned char rl_loads;      /* Rooms loaded since reset (wraps): lets the harness see a Direct_Load */

void room_load(unsigned char index);
void room_scroll_forward(unsigned char pixels);
unsigned char room_at_end(void);
/* Number of Rooms in room_dir (an absolute symbol that game_data.s defines). */
extern const unsigned char room_count;
#define ROOM_COUNT ((unsigned char)(unsigned)&room_count)
#endif
