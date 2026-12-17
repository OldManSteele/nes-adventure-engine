/* The arena's explosion (engine fix list item 13; -D ARENA only, code bank 2, reached from the bank 6 loop of tour.c through the bank trampoline).
 * A Player projectile with a detonation of a radius in Metatiles (BLAST_KIND, generated/arena_blast.h: the arena's grenade, thrown by dynamite_blast) is followed from the shot
 * that created it: each pass its center is copied into the blast record. When its slot is free again it has detonated (on a target, a solid Metatile or its fuse) and the explosion is
 * drawn for BLAST_FRAMES - 1 passes (11): 8 Sprites (Tile $5B, palette 1) on a ring that grows from the center to the edge of the damage square (BLAST_HALF pixels, half its side), by the OAM builder
 * (oam_build.s, effects category; task 13.3 part F2, before it in OAM entries 56 to 63). A pause holds it; a Room change ends it. A projectile that leaves the Room frees its slot the same way and shows the explosion at its last place.
 * explode_frame is in assembler (explode_a.s, same rules, about 1,000 cycles a pass instead of 10,000); this file keeps the ring table, the generated constants it reads and pool_has_free.
 * All state is the caller's record (a local of tour_run: no RAM byte, the arena keeps 8 free). */
#ifdef ARENA
#pragma code-name(push, "BANK2")
#pragma rodata-name(push, "BANK2")
#include "oam.h"
#include "proj.h"
#include "config_generated.h"          /* MAX_ACTIVE_ENEMIES; rload.h and room.h are not included (ROOM_COUNT differs) */
#include "physics.h"
#include "explode.h"
#include "arena_blast.h"
extern unsigned char enemy_state[];
extern unsigned char rl_index;
extern unsigned int cam_x, vcam_y;
#define EX_FIRST    56
#define EX_TILE     1
#define EX_ATTR     1
#define EX_TOP      31          /* OAM Y of Room pixel row 0 (arena_draw.c AD_TOP) */
#define EX_R(n)     ((BLAST_HALF * (n) + BLAST_FRAMES / 2) / BLAST_FRAMES)
#pragma rodata-name(pop)                        /* task 13.3 part F2: ex_r is in the fixed bank: the OAM builder (oam_build.s, code bank 6) draws the explosion */
const unsigned char ex_r[BLAST_FRAMES] = {          /* the ring radius at t (index t, after the decrement): the edge of the damage square at t = 1 */
    0, EX_R(12), EX_R(11), EX_R(10), EX_R(9), EX_R(8), EX_R(7), EX_R(6), EX_R(5), EX_R(4), EX_R(3), EX_R(2)
};
#pragma rodata-name(push, "BANK2")
const unsigned char ex_kind = BLAST_KIND;                /* explode_a.s (explode_frame in assembler) reads the generated constants through these */
const unsigned char ex_frames = BLAST_FRAMES;
unsigned char pool_has_free(void)              /* tour.c (moved here from bank 6 with item 13): 1 when an entry of the Enemy_Pool is free (state 0) */
{
    unsigned char i;
    for (i = 0; i < MAX_ACTIVE_ENEMIES; ++i) {
        if (enemy_state[i] == 0) {
            return 1;
        }
    }
    return 0;
}
#pragma rodata-name(pop)
#pragma code-name(pop)
#endif /* ARENA */
