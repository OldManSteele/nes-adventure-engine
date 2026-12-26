/* Light sources of the game ROM (task 28.5; R58; design 5.24). Built and linked only into the --game ROM of a project with a `lights` entry or an unlit Room (-D LIGHTS); code bank 6.
 * The code is light_a.s (the Light list, the dirty tracking and the light-aware Attribute byte builder, in assembly for the cycle budget of the gameplay frame); this file only holds the ROM data of
 * light_generated.h for it: lt_rooms (1 for each Room, by rl_index, that is unlit), lt_first (the Metatile_Table index of the first dim twin) and lt_litpal (the palette of the source Metatile of each
 * dim twin, the way back from a twin to the map palette), and, when a weapon has a light_radius, lt_wlight (the radius of the projectile Light of each Weapon id, 255 = none; part 2A). */
#ifdef LIGHTS
#pragma rodata-name(push, "BANK6")
#include "light_generated.h"
#pragma rodata-name(pop)
#endif
