/* The HUD of the --hud ROM, the C part (task 13.1 parts C2 and D): New Game. The writer, the redraw and the drawing are in hud_a.s. Fixed bank (TESTCODE), only linked into the --hud ROM. */
#pragma code-name(push, "TESTCODE")
#pragma rodata-name(push, "TESTRODATA")
#include "config_generated.h"
#include "hud.h"
#include "weapon.h"          /* wpn_new_game (part D: weapon.s is linked into the --hud ROM, code bank 0, through the bank trampoline) */
#ifndef START_MAX_HEALTH
#error "the HUD needs START_MAX_HEALTH in config_generated.h (starting_state.yaml max_health)"
#endif
extern const unsigned char hud_name_init[9];     /* ROM table of the Build_Tool (hud.py hud_name_table), only in the --hud ROM */
void hud_new_game(void)
{
    unsigned char i;
    ph_max_health = START_MAX_HEALTH;
    for (i = 0; i < 9; ++i) {
        hud_name[i] = hud_name_init[i];
    }
    wpn_new_game(0);                    /* the Main_Weapon is row 0 (weapon.s wpn_main, defined in hud_a.s), no Temporary_Weapon, Item_Ammo at its start (R23.31) */
    hud_msel = 0;                       /* no Special_Item looked up yet */
    hud_shi = 0;                        /* no seconds cached */
    hud_thf = 0;
    hud_fl = 0;                         /* no flash: palette 3 colour 1 is the normal colour (the Room load writes it) */
    hud_fiv = 0;
    hud_fph = 0;
    hud_fcur = 0;
    hud_isel = 0;                       /* the Main_Weapon: no highlight */
    hud_ia = 0xFF;
    hud_mst = 0;                        /* no message asked for, none shows, no time running (part F) */
    hud_mon = 0;
    hud_mtm = 0;
    hud_dirty = HUD_D_HEALTH | HUD_D_NAME | HUD_D_METER | HUD_D_ICONS;
}
#pragma rodata-name(pop)
#pragma code-name(pop)
