/* Task 15F.4 (R52.12): the Save_Points that a game turns off (save_on_enter, save, save_on_defeat; build_tool/nesbuild/saves.py writes SAVE_AREA_OFF, SAVE_CHECKPOINT_OFF and SAVE_BOSS_OFF to
 * config_generated.h only when one is off). A game whose Save_Points are all on has none of them, so its code and its bytes are those of before the keys. sv_req (fade.c) is the request for a Save_Record:
 *   1 a Checkpoint's or an Area entry's (fade.c, set by rs_record); SV_BOSS a Boss defeat (boss.c); SV_STAND an Item's (item.c).
 * With a Save_Point off flow_frame (flow.c) hands the request to save_request (save.c, code bank 7), which drops the ones that are off: a 1 whose Room's Checkpoint is not a Save_Point (save_rooms) or whose
 * Area has no save_on_enter, and a SV_BOSS of a Boss without save_on_defeat. */
#ifndef SAVE_POINTS_H
#define SAVE_POINTS_H
#include "config_generated.h"
#if defined(SAVE_AREA_OFF) || defined(SAVE_CHECKPOINT_OFF) || defined(SAVE_BOSS_OFF)
#define SAVE_FILTER 1
#define SV_STAND    5       /* a request that stands */
#else
#define SV_STAND    1
#endif
#ifdef SAVE_BOSS_OFF
#define SV_BOSS     6       /* a Boss defeat: dropped when the Boss has no save_on_defeat */
#else
#define SV_BOSS     SV_STAND
#endif
#endif
