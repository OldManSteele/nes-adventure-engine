#ifndef HUD_H
#define HUD_H
/* The HUD of the --hud ROM (task 13.1 parts C2 and D, -D HUD only; hud_a.s and hud.c; design 5.10, R45). The elements are read from the `hud` table of config/hud.yaml (hud.py) and drawn as
 * background Tiles in the HUD_Band. This part has the PPU ring writer, the dirty-flag redraw, the PLAYER label (static), the Health bar (R45.3), the Weapon_Meter (R45.4: two digits or blank), its flash (R45.15, R45.23), the weapon icon (13A.12, 2 x 2 Tiles) and the key item icons (R45.22). */
#define HUD_D_HEALTH    0x01    /* hud_dirty bits, in the order that hud_update draws them (design 5.10); the bits above are the hooks of later parts */
#define HUD_D_WICON     0x02    /* the weapon icon (task 13A.12; the bit was the player name) */
#define HUD_D_FLASH     0x04
#define HUD_D_METER     0x08
#define HUD_D_ICONS     0x10
#define HUD_D_BOSS      0x20
#define HUD_FRAME_UNITS 40      /* flush units that hud_update may queue in a frame: PPU_FLUSH_BUDGET 80 minus PPU_STREAM_COST 40 (frame.h, R45.13); an entry costs its bytes + PPU_ENTRY_OVERHEAD */
extern unsigned char ph_max_health;     /* the Player's maximum Health (decision 9): set to START_MAX_HEALTH by hud_new_game */
extern unsigned char hud_dirty;
extern unsigned char hud_msel;          /* the wpn_sel that the Weapon_Meter's Item_Ammo and weapon icon look-up (hud_mam, hud_mrow) is for; 0 = none (cleared by hud_new_game) */
extern unsigned char hud_mk;            /* the Weapon_Meter as drawn: kind (0 blank, 1 uses, 2 seconds, 3 Item_Ammo) and value; hud_nk and hud_nv are the kind and value now (made each frame by hud_update) */
extern unsigned char hud_mv;
extern unsigned char hud_nk;
extern unsigned char hud_nv;
extern unsigned int  hud_shi;           /* the cached bound of the Weapon_Meter's seconds (60 x the seconds shown); 0 = nothing cached (cleared by hud_new_game) */
extern unsigned char hud_thf;           /* 1 while the Temporary_Weapon is at the flash threshold */
extern unsigned char hud_fl;            /* the Weapon_Meter flash (part E): frames left of an Ammo_Warning flash, frames left in the phase, the phase that should show (0 normal, 1 highlight) and the one that palette 3 colour 1 holds */
extern unsigned char hud_fiv;
extern unsigned char hud_fph;
extern unsigned char hud_fcur;
extern unsigned char hud_wsel;          /* the weapon icon (13A.12): the wpn_sel and the wpn_tmp_type that it was drawn for */
extern unsigned char hud_wtmp;
extern unsigned char hud_im[2];         /* the key item icons (part E): the Abilities drawn (bit id & 7 of byte id >> 3) */
extern unsigned char hud_units;         /* the flush units that the latest hud_update queued (at most HUD_FRAME_UNITS) */
/* New Game: ph_max_health = START_MAX_HEALTH, everything dirty. Call before the first room_load. */
void hud_new_game(void);
/* Once a frame, before wait_frame: mark Health dirty when ph_health or ph_max_health differs from what is drawn, then queue the dirty elements in design 5.10 order, as many as the
 * frame's HUD units and the ring allow (an element that does not fit stays dirty). */
#if defined(GAME) && !defined(IN_BANK8)
#include "mmc3.h"
#pragma wrapped-call(push, call_bank, 8)               /* task 14.1: in the game ROM hud_a.s is in code bank 8 (game.c is there too and defines IN_BANK8) */
#endif
void hud_update(void);
/* Room load and Direct_Load (rload.c draw_nametables, rendering off): draw every element straight to the PPU and mark them as drawn. */
void hud_draw_all(void);
#if defined(GAME) && !defined(IN_BANK8)
#pragma wrapped-call(pop)
#endif
/* The writer: queue len (1 to 32) bytes from a ROM or RAM pointer for PPU address addr straight into the ring. 1 when queued, 0 when the ring has no room. */
unsigned char __fastcall__ hud_queue(unsigned int addr, const unsigned char *src, unsigned char len);
#endif
