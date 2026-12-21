/* Task 14.1 part D: the hook functions of games/game_hooks (`nesbuild build games/game_hooks --game`). Each one appends a 4 byte record to hook_log (event, a0, a1, the number of the record) and counts in hook_n,
 * both in TESTBSS, which the harness reads by symbol. The log keeps the first HOOK_LOG_MAX records. Code bank 0 of the game ROM has about 600 bytes free, so the functions are small. */
#include <stdint.h>
#include "hooks.h"
#define HOOK_LOG_MAX 10
#pragma bss-name(push, "TESTBSS")
uint8_t hook_n;                         /* calls so far, all events (wraps at 256) */
uint8_t hook_log[HOOK_LOG_MAX * 4];     /* records: event, a0, a1, hook_n at the call */
#pragma bss-name(pop)
static void record(uint8_t event, uint8_t a0, uint8_t a1)
{
    uint8_t i;
    if (hook_n < HOOK_LOG_MAX) {
        i = hook_n << 2;
        hook_log[i] = event;
        hook_log[i + 1] = a0;
        hook_log[i + 2] = a1;
        hook_log[i + 3] = hook_n;
    }
    ++hook_n;
}
void __fastcall__ hook_game_start(void) { record(HK_GAME_START, 0, 0); }
void __fastcall__ hook_room_enter(uint8_t room) { record(HK_ROOM_ENTER, room, 0); }
void __fastcall__ hook_room_exit(uint8_t room) { record(HK_ROOM_EXIT, room, 0); }
void __fastcall__ hook_enemy_defeated(uint8_t slot, uint8_t archetype) { record(HK_ENEMY_DEFEATED, slot, archetype); }
