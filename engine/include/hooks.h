#ifndef HOOKS_H
#define HOOKS_H
/* Game_Hooks: the public header of the hook functions (task 13.6; R8.1 to R8.10, design 5.14). A game registers one C function per event in config/hooks.yaml and defines it in
 * the files of the hooks directory, which include this header. The Build_Tool compiles those files into one code bank, writes generated/hook_table.c (one switch, hook_call) and generated/hook_table.h
 * (hook_mask, the bit of each registered event), and builds the Engine call sites only with -D HOOKS (`nesbuild build <project> --hooks`). Without -D HOOKS every call site is
 * ((void)0) and the ROM has no hook code (every other ROM keeps its bytes); an event with no registered function costs one bit test of hook_mask at its call site and calls nothing (R8.6).
 *
 * Signature of every hook function (decision 1): `void __fastcall__ name(uint8_t a0, uint8_t a1, uint8_t a2)` with only the arguments of its event, all one byte (table below).
 * Return: none, for every event (decision 2): a hook cannot cancel or change what the Engine does next.
 * Calling bank: the hooks of a game are in ONE switchable code bank at $8000 chosen by the Build_Tool (HOOK_BANK in hook_table.h), mapped by call_bank for the call. A hook may call
 * the fixed-bank API and functions of its own bank; it must not call a function of another switchable bank (the link check is task 16.4). It runs in the main loop, not in the NMI, with
 * the 128 byte cc65 software stack of the Engine, so it keeps its locals small. A hook that runs long lags the frame that called it (the Engine's tests report it by function name, R8.9).
 *
 * Event      number  prototype                                      when (the Engine state a hook may read is the state after the event)
 *  game_start      0  void game_start(void)                          New Game, before the first room_enter
 *  room_enter      1  void room_enter(uint8_t room)                  after the Player has arrived in the destination Room `room` (rl_index); also after a respawn, New Game or Continue
 *  room_exit       2  void room_exit(uint8_t room)                   before the first frame of a transition, the outgoing Room `room` still loaded; not after a respawn
 *  frame_update    3  void frame_update(void)                        once a frame, after the game logic, before the OAM is built
 *  enemy_defeated  4  void enemy_defeated(uint8_t slot, uint8_t archetype)  an Enemy or Boss was killed (arguments below)
 *  item_collected  5  void item_collected(uint8_t item, uint8_t kind)       an Item was collected (once per Item, after its effect): its Item index (row of the item table) and its effect kind
 *  ability_acquired 6 void ability_acquired(uint8_t ability)         an Ability Item was collected: the Ability index (0 to 15), after item_collected of the same Item
 *  player_damaged  7  void player_damaged(uint8_t amount, uint8_t health)   after the Health was reduced: the damage taken and the Health left
 *  player_death    8  void player_death(void)                        the Player's Health reached 0
 * enemy_defeated arguments: an Enemy (ROMs with -D COMBAT; fires when the killing hit lands, the dying animation still to run) gives its Enemy_Pool slot (0 to MAX_ACTIVE_ENEMIES - 1) and its Archetype
 * index (0 to 127). A Boss (ROMs with -D BOSS; fires in boss_defeat, when the defeat animation is over and the Boss is despawned) gives the Boss_Slot (= MAX_ACTIVE_ENEMIES, the index after the pool)
 * and its Boss index with bit 7 set (0x80 | boss index). The game tells the two apart by bit 7 of `archetype` (set: Boss).
 * item_collected: `kind` is the IE_* effect of the item table (0 restore, 1 temporary weapon, 2 ammo, 3 raise Health, 4 Ability, 5 extra life). It fires from item_apply, so for every collection by
 * the Player and for a Boss reward; an Item that does not exist (index past the table) fires nothing. ability_acquired fires only from an Ability Item (item.c), not from the arena's Special_Item pickup.
 * Order rules (decision 8): room_exit before room_enter; game_start before the first room_enter; player_damaged before player_death in the same hit; enemy_defeated before the
 * item_collected of its drop; item_collected before ability_acquired for an Ability Item; frame_update last in a frame's game logic, before the OAM is built. The numbers are those of the HOOK_EVENT_* constants of config_generated.h (one numbering).
 *
 * In a game file:  #include "hooks.h"   then   void __fastcall__ on_room_enter(uint8_t room) { ... }
 * Engine call sites:  HOOK_FIRE(HK_ROOM_ENTER, rl_index, 0, 0);   (unused arguments are 0) */
#define HK_GAME_START       0
#define HK_ROOM_ENTER       1
#define HK_ROOM_EXIT        2
#define HK_FRAME_UPDATE     3
#define HK_ENEMY_DEFEATED   4
#define HK_ITEM_COLLECTED   5
#define HK_ABILITY_ACQUIRED 6
#define HK_PLAYER_DAMAGED   7
#define HK_PLAYER_DEATH     8
#ifdef HOOKS
#include "hook_table.h"
/* One bit of the registered mask (hook_mask, 2 bytes in the fixed bank) is tested before any argument is copied: an unregistered event costs that test and nothing else. */
#define HOOK_FIRE(event, a0, a1, a2) do { if (hook_mask & (1u << (event))) { hook_call((event), (a0), (a1), (a2)); } } while (0)
#else
#define HOOK_FIRE(event, a0, a1, a2) ((void)0)
#endif
#endif
