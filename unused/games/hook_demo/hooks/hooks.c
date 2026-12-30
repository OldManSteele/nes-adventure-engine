/* Task 13.6: the hook functions of the hook demo (games/hook_demo, `nesbuild build games/hook_demo --hooks`). Each one appends a 4 byte record to hook_log (event, a0, a1, the
 * number of the record) and counts in hook_n, in TESTBSS, which the harness reads by symbol; hook_frames counts frame_update calls. The log keeps the first HOOK_LOG_MAX records. */
#include <stdint.h>
#include "hooks.h"
#define HOOK_LOG_MAX 12
#pragma bss-name(push, "TESTBSS")
uint8_t hook_n;                         /* calls so far, all events (wraps at 256) */
uint8_t hook_frames;                    /* frame_update calls (wraps at 256) */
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
void __fastcall__ hook_frame_update(void) { ++hook_frames; record(HK_FRAME_UPDATE, 0, 0); }
void __fastcall__ hook_enemy_defeated(uint8_t slot, uint8_t archetype) { record(HK_ENEMY_DEFEATED, slot, archetype); }
void __fastcall__ hook_item_collected(uint8_t item, uint8_t kind) { record(HK_ITEM_COLLECTED, item, kind); }
void __fastcall__ hook_ability_acquired(uint8_t ability) { record(HK_ABILITY_ACQUIRED, ability, 0); }
void __fastcall__ hook_player_damaged(uint8_t amount, uint8_t health) { record(HK_PLAYER_DAMAGED, amount, health); }
void __fastcall__ hook_player_death(void) { record(HK_PLAYER_DEATH, 0, 0); }
/* The overrun test (part D): not registered in config/hooks.yaml. The test copies the project and names this function for frame_update; the counted loop takes about 190,000 cycles,
 * more than the 29,780 of a frame, so the frame that calls it lags. */
void __fastcall__ hook_slow_frame(void)
{
    volatile uint16_t i;
    for (i = 0; i < 2500; ++i) {
    }
}
