/* Hazards and the Bottomless_Pit of the game ROM (task 18.2; R19.5 to R19.9, design 5.15). Built and linked only into the --game ROM (-D GAME); code bank 7.
 * The code is hazard_a.s (hazard_frame, in assembly for the cycle budget of the gameplay frame); this file only gives it the configured hazard damage of physics.yaml
 * (PHYS_HAZARD_DAMAGE of config_generated.h, which config_generated.inc does not carry) and the table hz_rooms of hazard_generated.h: 1 for each Room (by rl_index) whose
 * Metatile_Map holds a hazard Metatile; hazard_frame skips the cell scan of the other Rooms. */
#ifdef GAME
#include "config_generated.h"
#include "hazard_generated.h"     /* hz_rooms, HZ_ROOMS */
#pragma rodata-name(push, "BANK7")
const unsigned char hz_damage = PHYS_HAZARD_DAMAGE;
#pragma rodata-name(pop)
#endif
