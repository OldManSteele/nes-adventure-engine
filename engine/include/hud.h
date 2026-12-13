#ifndef HUD_H
#define HUD_H
/* The HUD of the --hud ROM (task 13.1 parts C2 and D, -D HUD only; hud_a.s and hud.c; design 5.10, R45). The elements are read from the `hud` table of config/hud.yaml (hud.py) and drawn as
 * background Tiles in the HUD_Band. This part has the PPU ring writer, the dirty-flag redraw, the player name (R45.21), the Health bar (R45.3), the Weapon_Meter (R45.4, part D), its flash (R45.15, R45.23) and the item icons (R45.22, part E). */
#define HUD_D_HEALTH    0x01    /* hud_dirty bits, in the order that hud_update draws them (design 5.10); the bits above are the hooks of later parts */
#define HUD_D_NAME      0x02
#define HUD_D_FLASH     0x04
#define HUD_D_METER     0x08
#define HUD_D_ICONS     0x10
#define HUD_D_BOSS      0x20
#define HUD_D_BREATH    0x40
#define HUD_FRAME_UNITS 40      /* flush units that hud_update may queue in a frame: PPU_FLUSH_BUDGET 80 minus PPU_STREAM_COST 40 (frame.h, R45.13); an entry costs its bytes + PPU_ENTRY_OVERHEAD */
extern unsigned char ph_max_health;     /* the Player's maximum Health (decision 9): set to START_MAX_HEALTH by hud_new_game */
extern unsigned char hud_dirty;
extern unsigned char hud_name[9];       /* the player name as HUD font Tiles: 8 characters, the space Tile 0 as padding, then 0xFF */
extern unsigned char hud_msel;          /* the wpn_sel that the Weapon_Meter's Item_Ammo look-up (hud_mam) is for; 0 = none (cleared by hud_new_game) */
extern unsigned char hud_mk;            /* the Weapon_Meter as drawn: kind (0 infinity, 1 uses, 2 seconds, 3 Item_Ammo) and value; hud_nk and hud_nv are the kind and value now (made each frame by hud_update) */
extern unsigned char hud_mv;
extern unsigned char hud_nk;
extern unsigned char hud_nv;
extern unsigned int  hud_shi;           /* the cached bound of the Weapon_Meter's seconds (60 x the seconds shown); 0 = nothing cached (cleared by hud_new_game) */
extern unsigned char hud_thf;           /* 1 while the Temporary_Weapon is at the flash threshold */
extern unsigned char hud_fl;            /* the Weapon_Meter flash (part E): frames left of an Ammo_Warning flash, frames left in the phase, the phase that should show (0 normal, 1 highlight) and the one that palette 3 colour 1 holds */
extern unsigned char hud_fiv;
extern unsigned char hud_fph;
extern unsigned char hud_fcur;
extern unsigned char hud_ia;            /* the item icons (part E): the Ability of the equipped Special_Item (0xFF none), the wpn_sel that it is for, the Abilities drawn (2 bytes) and the one drawn highlighted (2 bytes) */
extern unsigned char hud_isel;
extern unsigned char hud_im[2];
extern unsigned char hud_ih[2];
extern unsigned char hud_mst;           /* the HUD_Message_Line (part F): work flags (1 new message, 2 time up, 4 redraw), the message asked for, the one that shows, the Tiles it covers, the frames left (2 bytes) */
extern unsigned char hud_mid;
extern unsigned char hud_msid;
extern unsigned char hud_mon;
extern unsigned int  hud_mtm;
extern unsigned char hud_units;         /* the flush units that the latest hud_update queued (at most HUD_FRAME_UNITS) */
/* Show message id (the position in text.yaml `hud_messages`) in the HUD_Message_Line (R45.27): left aligned, in the HUD palette and the HUD bank font, for message_frames frames, then the line is cleared and the elements
 * that it covered are drawn again. A newer message replaces the one that shows and restarts the time; an id that is not a message is ignored. Gameplay goes on (no freeze, no input lock). The message is queued as
 * entries of at most 10 Tiles, one a frame, in frames in which no element is dirty (a message waits for them), so it is on the screen a few frames after the call. */
void __fastcall__ hud_message(unsigned char id);
/* New Game: ph_max_health = START_MAX_HEALTH, hud_name from the Starting_State's player_name (the ROM table hud_name_init), everything dirty. Call before the first room_load. */
void hud_new_game(void);
/* Once a frame, before wait_frame: mark Health dirty when ph_health or ph_max_health differs from what is drawn, then queue the dirty elements in design 5.10 order, as many as the
 * frame's HUD units and the ring allow (an element that does not fit stays dirty). */
void hud_update(void);
/* Room load and Direct_Load (rload.c draw_nametables, rendering off): draw every element straight to the PPU and mark them as drawn. */
void hud_draw_all(void);
/* The writer: queue len (1 to 32) bytes from a ROM or RAM pointer for PPU address addr straight into the ring. 1 when queued, 0 when the ring has no room. */
unsigned char __fastcall__ hud_queue(unsigned int addr, const unsigned char *src, unsigned char len);
#endif
