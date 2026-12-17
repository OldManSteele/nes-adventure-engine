/* The Collected_Flags (task 11.3 part B; R6.13, R6.16, R43.2; design 5.19, plan Q1) and the Items pool (part C; R40.3 to R40.5, R41.2 to R41.4, R41.7, R42.3 to R42.6, R42.16, R43.8).
 * Built and linked only with -D ITEMS (item.c, item_a.s, code bank 6).
 * collected_flags is a separate array of 256 bits, one per Flag_Index of flags.py (Placed_Items and Boss rewards). The Defeated_Flags stay in boss.h (flag_get, flag_set).
 * The pool: ITEM_SLOTS entries in ordinary RAM (BSS; the Items zero-page move after task 11.4 moved them out of zero page, which the Engine needs for the game). item_id 0xFF = free. Per entry: item id (a row of item_table), item_fl
 * (IF_* bits), item_cf (the Collected_Flag index, 0xFF none), x and y (16 bit, Room pixels, the Sprite_Definition origin), item_ord (the spawn order, wraps at 256; part D), the 16 bit timer
 * (frames left, Evictable_Drops only). item_frame (item_a.s) draws entry n in OAM entry ITEM_OAM_FIRST + n, the first Sprite of the first frame of the Item's Sprite_Definition (a multi Sprite Item is a part D question). */
#ifdef ITEMS
#ifndef ITEM_H
#define ITEM_H
#include "mmc3.h"
#define COLLECTED_BYTES 32
#define ITEM_SLOTS      6
#define PEND_SLOTS      4       /* pending Protected_Items (R42.15), BSS, item.c */
#define ITEM_NONE       0xFF
#define ITEM_OAM_FIRST  48      /* OAM entries 48 to 53 (probe ROMs without a free OAM category, plan Q4) */
#define IF_DROP         0x01    /* an Enemy Drop (removed with its Room, part E) */
#define IF_PROTECTED    0x02    /* a Protected_Item: never expires (R41.4) */
#define IF_FLAGGED      0x04    /* has a Collected_Flag, item_cf (Placed_Items and rewards) */
#define IF_EXPIRE       0x08    /* set by item_create: an Evictable_Drop, the timer runs (R42.3) */
extern unsigned char collected_flags[COLLECTED_BYTES];
extern unsigned char item_id[ITEM_SLOTS];
extern unsigned char item_fl[ITEM_SLOTS];
extern unsigned char item_cf[ITEM_SLOTS];
extern unsigned char item_xlo[ITEM_SLOTS];
extern unsigned char item_xhi[ITEM_SLOTS];
extern unsigned char item_ylo[ITEM_SLOTS];
extern unsigned char item_yhi[ITEM_SLOTS];
extern unsigned char item_ord[ITEM_SLOTS];
extern unsigned char item_tlo[ITEM_SLOTS];
extern unsigned char item_thi[ITEM_SLOTS];
extern unsigned char item_seq;
extern unsigned char pend_id[PEND_SLOTS];  /* the pending Protected_Items (R42.15): item id or ITEM_NONE; fl, cf, x and y arrays in item.c */
extern unsigned char item_retry;            /* part F: 1 when a flagged Item found the pending slots full; item_frame then runs item_room_load(item_room) again */
extern unsigned char item_room;
extern unsigned char item_defroom;          /* the Room of the last Boss defeat (ITEM_NONE none) and the Boss position there (boss_reward_hook) */
extern unsigned int item_defx;
extern unsigned int item_defy;
extern unsigned char player_health_max;     /* the Player's maximum Health (R40.5); START_MAX_HEALTH after item_new_game; the real Player takes it over in task 12 */
extern unsigned char lives;                 /* the Player's lives (extra life Item); START_LIVES (default 3) after item_new_game */
extern const unsigned char item_table[];    /* fixed bank (items.py): u8 count, then 6 bytes an Item */
#ifndef IN_BANK6
#pragma wrapped-call(push, call_bank, 6)
#endif
unsigned char __fastcall__ cflag_get(unsigned char index);   /* 1 when bit `index` (0 to 255) is set */
void __fastcall__ cflag_set(unsigned char index);
void cflag_clear_all(void);                                  /* every Collected_Flag clear */
void item_new_game(void);                                    /* a new game: Collected_Flags clear, pool empty, player_health_max and lives at their start values */
/* Create an Item in the first free entry; returns the entry or ITEM_NONE (pool full, or `item` not in item_table). flags: IF_* (IF_EXPIRE is added here for a Drop that is not protected, by flags or by the
 * Item's effect). item_cf of the entry is ITEM_NONE: the caller of a flagged Item (IF_FLAGGED) writes its Collected_Flag index there. Part D: makes room by Drop_Eviction (item_make_room); a refused Drop returns ITEM_NONE and takes no entry (R42.13); a refused Protected_Item (a Placed_Item, or
 * IF_PROTECTED, or a protected effect) is kept pending and created by item_frame when room appears (R42.15). */
unsigned char item_create(unsigned char item, unsigned int x, unsigned int y, unsigned char flags);
unsigned char item_create_cf(unsigned char item, unsigned int x, unsigned int y, unsigned char flags, unsigned char cf);   /* the same with the Collected_Flag index (IF_FLAGGED), kept with a pending Item */
/* R42.11 to R42.15: 1 when `sprites` pool entries (OAM entries 48 to 53) are free, after removing Evictable_Drops (IF_EXPIRE), earliest spawn order first; 0 and nothing removed when free plus evictable
 * entries are fewer than `sprites`. `protected` is the caller's kind (the removal rule is the same). Protected_Items are never removed. */
unsigned char item_make_room(unsigned char sprites, unsigned char protected);
void item_pending_clear(void);                               /* drop every pending Protected_Item (the Room unloads) */
void item_pending_retry(void);                               /* called by item_frame: create pending Protected_Items when room exists (R42.15) */
void __fastcall__ drop_roll(unsigned char e);                /* task 11.3 part E: the drop roll of the defeated Enemy of pool entry `e` (combat.s @kill; R42.1, R42.21) */
void __fastcall__ item_room_load(unsigned char index);       /* part F (R43.2, R43.5, R43.15): the Placed_Items of Room `index` and the Boss reward, idempotent; after boss_room_load at the three Room-change places */
void gate_update(void);                                       /* -D GATES (task 11.4 part C): tr_gates bit g and the state of gate g from ability_has; item_room_load and item_apply (IE_ABILITY) call it */
void gate_room_open(void);                                    /* -D GATES with -D WORLD (task 11.4 part D): ov_list of the Room just opened (rl_index), before it is drawn or streamed in (rload.c) */
void gate_blocked(void);                                      /* -D GATES (task 11.4 part D, R11.25): the caller of triggers_test calls it on TR_LOCKED: locked_door_message(gate) (an empty stub) and blocked_sound() (AEV_BLOCKED under -D SOUND_EVENTS, task 13.4 part D2) */
void item_boss_defeat(void);                                  /* boss_reward_hook: keeps the Boss position of the defeat in the loaded Room (rl_index; Reward_Position 0xFFFF), then item_room_load(rl_index) */
void item_room_unload(void);                                 /* a Room unloads: every pool entry and pending Item removed, Collected_Flags kept (room_enter_enemies; R42.9, R42.18) */
void item_probe_op(void);                                    /* the probe operations 48 to 53 (item.c; test code) */
void item_frame(void);                                       /* once per gameplay frame: timers, expiry, blink, collect, OAM entries 48 to 53 (item_a.s) */
void __fastcall__ item_apply(unsigned char item);            /* the effect of Item `item` (no requires_ability test: that is the drop roll's, R42.21, and R43.11 creates the Item anyway) */
void __fastcall__ item_collect(unsigned char slot);          /* the Player collects entry `slot`: flag set, effect applied, entry freed (same frame, R43.8) */
#ifndef IN_BANK6
#pragma wrapped-call(pop)
#endif
#endif
#endif
