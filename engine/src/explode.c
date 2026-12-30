/* The arena's explosion (engine fix list item 13; -D ARENA only, code bank 2, reached from the bank 6 loop of tour.c through the bank trampoline).
 * A Player projectile with a detonation of a radius in Metatiles (BLAST_KIND, generated/arena_blast.h: the arena demo's blast weapon) is followed from the shot
 * that created it: each pass its center is copied into the blast record. When its slot is free again it has detonated (on a target, a solid Metatile or its fuse) and the explosion is
 * drawn for BLAST_FRAMES - 1 passes (11): 8 Sprites (Tile $5B, palette 1) on a ring that grows from the center to the edge of the damage square (BLAST_HALF pixels, half its side), by the OAM builder
 * (oam_build.s, effects category; task 13.3 part F2, before it in OAM entries 56 to 63). A pause holds it; a Room change ends it. A projectile that leaves the Room frees its slot the same way and shows the explosion at its last place.
 * explode_frame is in assembler (explode_a.s, same rules, about 1,000 cycles a pass instead of 10,000); this file keeps the ring table, the generated constants it reads and pool_has_free.
 * All state is the caller's record (a local of tour_run: no RAM byte, the arena keeps 8 free). */
#if defined(ARENA) || defined(GAME)
#ifdef GAME
#pragma code-name(push, "BANK8")                /* task 15 part B2: the game ROM (-D GAME) has the same explosion; code bank 2 of that ROM has no room; bank 8 since 2026-12 (bank 7 was 98 percent full), bank 7 has */
#pragma rodata-name(push, "BANK8")
#else
#pragma code-name(push, "BANK2")
#pragma rodata-name(push, "BANK2")
#endif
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
#ifdef STUN
#ifndef STRIKE_HALF
#define STRIKE_HALF 0                           /* a stun Weapon without a burst projectile: no strike ring (strike_fx stays 0) */
#endif
#define EX_R2(n)    ((STRIKE_HALF * (n) + BLAST_FRAMES / 2) / BLAST_FRAMES)
const unsigned char ex_r2[BLAST_FRAMES] = {         /* spell 4 (R64): the strike's ring, to the edge of its square (STRIKE_HALF) */
    0, EX_R2(12), EX_R2(11), EX_R2(10), EX_R2(9), EX_R2(8), EX_R2(7), EX_R2(6), EX_R2(5), EX_R2(4), EX_R2(3), EX_R2(2)
};
#endif
#ifdef GAME
#pragma rodata-name(push, "BANK8")
#else
#pragma rodata-name(push, "BANK2")
#endif
const unsigned char ex_kind = BLAST_KIND;                /* explode_a.s (explode_frame in assembler) reads the generated constants through these */
const unsigned char ex_frames = BLAST_FRAMES;
#ifdef GAME
extern blast_t game_blast;                     /* game.c */
void __fastcall__ explode_frame(blast_t *b);
void game_blast_frame(void)     /* task 15 part B2: once in a gameplay pass (game_play, code bank 8, one banked call): explode_frame (game_blast.shot is set by the caller) only on a shot, while a projectile is followed or during an explosion; */
{                                                          /* a project without a detonation (BLAST_KIND 0) never calls it: kind 0 would match a free projectile slot */
#ifdef STRIKE_WEAPON
    if (game_blast.shot || game_blast.t || game_blast.slot != EX_NONE) {        /* spell 4: also the strike's ring when no other projectile detonates (BLAST_KIND 0: shot stays 0, slot EX_NONE) */
#else
    if (BLAST_KIND && (game_blast.shot || game_blast.t || game_blast.slot != EX_NONE)) {
#endif
        explode_frame(&game_blast);
    }
}
#else                                          /* the game ROM spawns through spawn_frame alone and never asks */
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
#endif
#pragma rodata-name(pop)
#pragma code-name(pop)
#endif /* ARENA or GAME */
