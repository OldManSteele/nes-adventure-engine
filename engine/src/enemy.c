/* The Enemy_Pool and the Lifecycle_State (task 10.2 part B; R24.5 to R24.7, R24.21, R24.22, R3.15, R27.3, R27.4, R31.1 to R31.4, R31.6, R31.12, R31.13; design 5.6).
 * Built and linked only with -D COMBAT (the combat test ROM); code in code bank 4. Header: engine/include/enemy.h. State_Transition_Table: engine/docs/lifecycle.md.
 *
 * Update order per entry in enemy_frame (design 5.6; the despawn test is a later part):
 *   spawning, dying: the timer only (R31.12: no Archetype update, no damage; no gravity either).
 *   active:          the Archetype update (R31.6), then gravity and collision.
 *   stunned, knocked_back: no Archetype update (R31.7), gravity and collision; the Knockback motion (enemy_knock) and the end of the Hit_Reaction (R31.9): enemy_hit counts the frames left, and the
 *                    Enemy is active again when it reaches 0, so the update is suspended for exactly that many frames, counted from the frame after the hit (R26.5, R26.19).
 * Gravity and terminal fall velocity are the Enemy's own row values (R24.5, R24.21); a flying Enemy has gravity 0 in its row (R24.6). A solid Metatile stops an Enemy whose
 * Solid_Collision_Flag is set (R24.7): the box lands on it or stops under it. A platform Metatile is one-way (R24.23, engine fix list item 3): a falling box that entered its row from
 * above lands on it, a rising box passes, and it supports a walking Enemy's leading foot (R25.3); it never stops horizontal movement. Ladders and the other Collision_Types are
 * passable and have no effect (R24.22). Movement through vy applies to every Enemy; the Archetypes (task 10.3) move on x by their own code. */
#ifdef COMBAT
#define IN_BANK4
#include "enemy.h"
#include "collide.h"
#include "physics.h"
#include "proj.h"
#ifdef ITEMS
#include "item.h"
#endif
#pragma code-name(push, "BANK4")
unsigned char enemy_def[ENEMY_SLOTS];
unsigned char enemy_state[ENEMY_SLOTS];
unsigned char enemy_timer[ENEMY_SLOTS];
unsigned char enemy_xf[ENEMY_SLOTS];
unsigned char enemy_xl[ENEMY_SLOTS];
unsigned char enemy_xyhi[ENEMY_SLOTS];
unsigned char enemy_yf[ENEMY_SLOTS];
unsigned char enemy_yl[ENEMY_SLOTS];
unsigned char enemy_vyl[ENEMY_SLOTS];
unsigned char enemy_vyh[ENEMY_SLOTS];
unsigned char enemy_health[ENEMY_SLOTS];
unsigned char enemy_flags[ENEMY_SLOTS];
unsigned char enemy_place[ENEMY_SLOTS];
unsigned char enemy_hit[ENEMY_SLOTS];
unsigned char enemy_aphase[ENEMY_SLOTS];
unsigned char enemy_atimer[ENEMY_SLOTS];
unsigned char enemy_grace[ENEMY_SLOTS];            /* Spawn_Grace frames left (task 10.8a item 15, R29.32): loaded at the spawn from enemy_grace_table, counted down from the first frame inside the Camera_View (enemy_a.s grace_tick) */
unsigned char enemy_astate[ENEMY_SLOTS * ASTATE_SIZE];
#ifdef FREEZE
unsigned char enemy_frz_lo[ENEMY_SLOTS];            /* task 29.2 part B (R60): the frames of freeze left (u16) of an Enemy with EF_FROZEN set in enemy_flags; the Lifecycle_State and the Behavior_State are not touched */
unsigned char enemy_frz_hi[ENEMY_SLOTS];
#endif
/* The Lifecycle_State State_Transition_Table (lifecycle.md): row = from, bit = to. */
const unsigned char enemy_trans[LC_COUNT] = {
    0x02,   /* despawned:    spawning */
    0x05,   /* spawning:     despawned, active */
    0x39,   /* active:       despawned, stunned, knocked_back, dying */
    0x25,   /* stunned:      despawned, active, dying */
    0x25,   /* knocked_back: despawned, active, dying */
    0x01    /* dying:        despawned */
};
const unsigned char enemy_pool_size = ENEMY_COUNT;                 /* the pool size for spawn.s (code bank 2, which cannot read enemy_count in bank 4); fixed bank (task 10.4 part C2) */
const unsigned char enemy_pool_last = ENEMY_COUNT - 1;                /* the last pool index, for combat.s (fixed bank): its target loops run from it down to 0 */
extern const unsigned char enemy_param_table[];                  /* fixed bank (enemies.py): u8 count, 8 bytes an Enemy; byte 0 range in Tiles, 1 fire interval, 2 flags (bit 0 patrol), 3 the Enemy_Weapon's projectile index (0xFF none), 4 its damage */
unsigned char __fastcall__ eproj_spawn(unsigned char i, unsigned char aim);
#define ROW(i)  (enemy_table + 1 + (((unsigned)enemy_def[i] << 4) + ((unsigned)enemy_def[i] << 3)))   /* def * ER_SIZE (24) by shifts: cc65's multiply is slow */
/* ---- the Archetype dispatch by index (R31.18; task 10.3 part C). The index is the row's ER_ARCH: 0 the test Archetype NONE, then the built-in Archetypes in Schema table order. The
 * generated arch_enemy_* of codegen.py replace this switch in a later part; Shooter and Sine_Flyer are stubs until parts D and F. */
#define ARX_PATROL 1
#define ARX_SHOOTER 2
#define ARX_SINE_FLYER 3
#define ARX_FIREBALL 9
unsigned char __fastcall__ enemy_arch(unsigned char i);          /* enemy_a.s: ROW(i)[ER_ARCH] through the row address table (the C multiply of ROW costs more than the update) */
/* The Archetype init of a spawn (R25.2, R25.8, R25.10) is in enemy_spawn (enemy_a.s, task 10.8). */
/* Patrol, Shooter and Sine_Flyer (R25.2 to R25.12, R27.2) and the Archetype dispatch (`enemy_arch_update`, called by enemy_frame) are in enemy_a.s since task 10.8 part 3b (they were C functions with int
 * arithmetic and cost about 3,000 cycles a frame for 5 Enemies; the Models of test_enemy.py and test_enemy_shooter.py check them). They keep the rules of the C text they replaced:
 *  Patrol (R25.2 to R25.4): one step of the row's speed (enemy_walk). A step that ends on a cell without support under the leading foot is taken back (the Enemy never overhangs an edge), and a
 *   step that met a wall stops flush with it; either way the direction flips and the Enemy walks the other way from the next frame on.
 *  Shooter (R25.5 to R25.9, R27.2): a standing Shooter faces the Player; with the patrol flag it walks as a Patrol Enemy. enemy_atimer holds the frames left until the next shot is allowed (set to the
 *   fire interval at the spawn and after each shot, counted down in this update only, so a stun, Knockback, spawn or dying state freezes it and no burst follows). When it is 0, the Player's hitbox
 *   overlaps the Enemy hitbox's rows and its center is within range Tiles of the Enemy hitbox's center, the Enemy fires toward the Player's side. A refused shot (the 4 slots are full) leaves the
 *   timer at 0 and is tried again on the next frame (R27.2). The shot of a patrolling Shooter faces the Player for that call only; its walking direction is restored.
 *  Sine_Flyer (R25.10 to R25.12; engine fix list item 2): enemy_sine_h is the whole update.
 * Spawn_Grace (engine fix list item 15, R29.1, R29.32): enemy_grace[i] is loaded at the spawn from enemy_grace_table (physics.yaml spawn_grace, default 25, or the Enemy's own) and counted down by `grace_tick`
 *  (enemy_a.s) on every frame of a spawning, active, stunned or knocked_back Enemy from the first frame its origin is inside the Camera_View (EF_GRACE of enemy_flags latches the start). While it is above 0 the Shooter
 *  fires nothing (it checks it with its fire timer, so the first shot is at the later of the two); movement, damage taken and contact damage do not look at it. The melee attack (R24.16, task 17.2), the Turret
 *  (R25.31, task 17.1) and the custom Archetypes (`enemy_grace_over`, task 17.7) read the same byte. */
void __fastcall__ enemy_on_hit(unsigned char i)
{
    switch (ROW(i)[ER_ARCH]) {
    case ARX_PATROL:                               /* no reaction of its own: it keeps patrolling when the Hit_Reaction ends */
    case ARX_SHOOTER:                              /* nor does the Shooter */
    case ARX_SINE_FLYER:                           /* nor does the Sine_Flyer: its Archetype_State is not a counter */
#ifdef FIREBALL
    case ARX_FIREBALL:                             /* nor does the Fireball (invulnerable, so this is never reached); its Archetype_State holds the placement y */
#endif
        break;
    default:                                        /* ARCH_NONE (and the stubs) count the calls */
        ++enemy_astate[i * ASTATE_SIZE];
        break;
    }
}
void enemy_pool_init(void)
{
    unsigned char i;
    for (i = 0; i < ENEMY_COUNT; ++i) {
        enemy_state[i] = 0;
    }
}
/* enemy_spawn is in enemy_a.s since task 10.8 (it was a C function; prototype in enemy.h): same free-entry choice, same bytes, same 0xFF refusal. */
unsigned char __fastcall__ enemy_set_state(unsigned char i, unsigned char lc)
{
    unsigned char s = enemy_state[i], cur = s >> LC_SHIFT, behavior = s & BEHAVIOR_MASK;
    if (lc >= LC_COUNT || !(enemy_trans[cur] & (1 << lc))) {
        return 0;
    }
    if (lc == LC_ACTIVE && cur == LC_SPAWNING) {
        behavior = 0;                               /* R31.4 */
    } else if (lc == LC_DYING) {
        s = ROW(i)[ER_DYING];
        enemy_timer[i] = s ? s : 1;                 /* the Behavior_State is kept: only an active Enemy changes it (R31.26) */
    } else if (lc == LC_DESPAWNED) {
        behavior = 0;                               /* R31.13: the entry is free */
    }
    enemy_state[i] = (unsigned char)((lc << LC_SHIFT) | behavior);
    return 1;
}
/* The gravity, the terminal fall velocity, the move on y and the solid stop of one Enemy (R24.5 to R24.7, R24.21, R24.22) are `enemy_physics` in enemy_a.s (part F1b; they were a C function
 * that cost about 3,000 cycles an Enemy). The model of test_enemy.py checks it. */
void __fastcall__ enemy_physics(unsigned char i);
/* The Knockback motion of a knocked_back Enemy, or of a stunned one whose Hit_Reaction is both (R26.3, R26.4, R26.20, R26.8), is `enemy_knock` in enemy_a.s (part F1b; it was a C
 * function): horizontally at the Knockback speed, away from the Hit_Source (EF_KB_RIGHT), for the first ER_KB_FRAMES frames of the reaction (all of them for a Hit_Reaction of
 * knockback; the stun duration of a Hit_Reaction of both is longer). An Enemy with the Solid_Collision_Flag stops at the boundary of a solid Metatile, so its box never overlaps one. */
void __fastcall__ enemy_knock(unsigned char i);
/* Contact damage (R26.6, R19.1, R19.2; design 5.6 step 5): an Enemy that is active, stunned or knocked_back and whose hitbox overlaps the Player_Hitbox by at least one pixel calls
 * damage_player(contact damage, PH_DMG_HIT, the center x of the Enemy hitbox). Contact damage 0 does nothing. The Player's invincibility window (ph_inv) stops repeats inside damage_player. */
unsigned char __fastcall__ enemy_overlap(unsigned char i);     /* enemy_a.s: the same overlap test in assembler (part F1) */
unsigned char __fastcall__ enemy_step(unsigned char i);        /* enemy_a.s: the physics of the Enemy, then the overlap result (0 while the Player is invincible) */
void __fastcall__ enemy_contact(unsigned char i)                     /* called by enemy_frame (enemy_a.s) on an overlap with a Player that can be hurt */
{
    const unsigned char *row;
    int w, h, ox, oy;
    int x0, y0, px, py;
    if (!enemy_overlap(i)) {                        /* contact damage 0, or no overlap: the usual frame ends here */
        return;
    }
    row = ROW(i);
    w = row[ER_W]; h = row[ER_H]; ox = (signed char)row[ER_OX]; oy = (signed char)row[ER_OY];
    x0 = (int)enemy_xl[i] + ((int)(enemy_xyhi[i] & 15) << 8);
    x0 = (enemy_flags[i] & EF_LEFT) ? x0 - ox - w : x0 + ox;
    y0 = (int)enemy_yl[i] + ((int)(enemy_xyhi[i] >> 4) << 8) + oy;
    px = (int)ph_x[1] + ((int)ph_x[2] << 8) + (int)ph_hbx;
    py = (int)ph_y[1] + ((int)ph_y[2] << 8) + (int)ph_hby;
    if (x0 < px + (int)ph_hbw && px < x0 + w && y0 < py + (int)ph_hbh && py < y0 + h) {
        damage_player(row[ER_CONTACT], PH_DMG_HIT, x0 + (w >> 1));
    }
}
/* ---- the Enemy projectiles (task 10.3 part E; R23.24, R23.25, R27.1, R19.1; eproj.s has the per-frame update). Slots 4 to 7 of the pool of proj.s. */
extern const unsigned char projectile_table[];                   /* fixed bank (sprites.py): u8 count, u16 offsets, then the entries; entry byte 0 motion, 5 lift, 10 the first pattern */
/* Enemy i fires its ranged Enemy_Weapon in Aim_Direction aim (0 forward, 1 up; mirrored when the Enemy faces left, as for the Player): `eproj_spawn` in enemy_a.s
 * (task 10.8 part 3b; it was a C function that cost about 2,600 cycles a shot). The projectile starts at the center of the Enemy hitbox (R27.1: "the Enemy's position"; there is no muzzle
 * offset) with the velocity of the projectile_table's first (single shot) pattern for that aim, minus the lift of an arc projectile. The first free slot of 4 to 7 is used. Returns 1, or 0
 * when the Enemy has no ranged weapon, aim is above 1, or the 4 slots are full (task 10.8 decision 37: no queue) (the caller tries again on the next frame, R27.2). */
/* A hit of the Enemy projectile in slot s on the Player (called by eproj_update, eproj.s, when the Player can be hurt): damage_player with the damage of the Enemy_Weapon, whose projectile
 * index is the slot's kind - 1, and the center x of the projectile as the Hit_Source. The slot carries no owner byte (no RAM for it, ram-budget.md), so the damage is the one of the first
 * Enemy whose weapon fires that projectile. */
#ifdef PLATFORM
#pragma code-name(push, "BANK11")     /* with -D PLATFORM eproj_update (eproj.s) is in code bank 11, and so is its only caller eproj_hit */
#endif
void __fastcall__ eproj_hit(unsigned char s)
{
    unsigned char k = proj_kind[s] - 1, n = enemy_param_table[0], d;
    const unsigned char *p = enemy_param_table + 1;
    for (d = 0; d < n; ++d, p += 8) {
        if (p[3] == k && p[4]) {
            damage_player(p[4], PH_DMG_HIT, (int)(((unsigned)proj_xhi[s] << 4) | (proj_xlo[s] >> 4)));
            return;
        }
    }
}
#ifdef PLATFORM
#pragma code-name(pop)
#endif
/* R27.9: the Enemy_Random state of a Room load, ((Random_Seed + Room index * 257) mod 65535) + 1 (never 0). Part E of task 10.4 calls it from room_load. */
void enemy_random_room(unsigned int seed, unsigned char room)
{
    unsigned int s = seed + (((unsigned int)room << 8) | room);      /* room * 257 */
    if (s < seed) {
        s++;                                                       /* 65536 is 1 modulo 65535 */
    }
    if (s == 65535U) {
        s = 0;
    }
    enemy_random_set(s + 1);
}
/* ---- the spawn state of task 10.4 part C1 (R29.8, R29.29; the scan and the spawns are in spawn.s). sp_armed: one bit a placement, 1 = armed. sp_queue: 8 placement indices, 0xFF = free.
 * sp_win: the scan window sp_win[0] (sp_lo) to sp_win[1] (sp_hi, exclusive). */
#define SP_QUEUE 8
unsigned char sp_queue[SP_QUEUE];
unsigned char sp_armed[SPAWN_FLAG_BYTES];
unsigned char sp_win[2];
void spawn_room_load(void)                          /* every placement armed (the bits above the count are never scanned), the queue empty, the window empty */
{
    unsigned char i;
    for (i = 0; i < SPAWN_FLAG_BYTES; ++i) {
        sp_armed[i] = 0xFF;
    }
    for (i = 0; i < SP_QUEUE; ++i) {
        sp_queue[i] = 0xFF;
    }
    sp_win[0] = 0;
    sp_win[1] = 0;
}
/* Task 10.4 part E: the Enemy part of room_load (design 5.19, R27.9, R29.13), one banked call: reseed Enemy_Random from the Room index, clear the pool (the Enemies of the old Room are gone),
 * arm every placement and empty the queue. ENEMY_SEED_STUB stands for the Random_Seed of Game_Config (not plumbed yet: a question in the task notes). There is no flicker counter yet (task 13.3 adds it and its reset). */
#ifdef ARENA
#define ENEMY_SEED_U(v) v##u      /* the header writes the number without a suffix; cc65 types 44257 as long, 44257u as unsigned int */
#define ENEMY_SEED_X(v) ENEMY_SEED_U(v)
#define ENEMY_SEED_STUB ENEMY_SEED_X(CFG_RANDOM_SEED)     /* task 10.7 part B2b (decision 13): the arena ROM uses the physics.yaml random_seed (default 44257, R27.7), generated into config_generated.h */
#else
#define ENEMY_SEED_STUB 1
#endif
void spawn_room_enter(unsigned char room)
{
    unsigned char i;
    enemy_random_room(ENEMY_SEED_STUB, room);
    enemy_pool_init();
    spawn_room_load();
    for (i = PROJ_PLAYER_SLOTS; i < PROJ_SLOTS; ++i) {
        proj_kind[i] = 0;                                          /* R29.31, decision 43: the Enemy projectiles of the old Room are gone (the Player's own stay) */
    }
}
/* The Enemy part of a Room load (task 10.8a, R29.31, decisions 41 and 43), called by room_load, by fade.c once the destination is open (the playfield is black) and by rules.c after a
 * Transition_Scroll (the Room is on screen already; there is no Room load): spawn_room_enter, then, in a WORLD build, the entry wave: every placement within the Spawn_Margin of the
 * Camera_View, on screen or not, spawns now in one pass that ignores Max_Spawns_Per_Frame (spawn_frame with maxsp 255, called again while it spawns) and stops at the pool or the
 * Sprite_Budget; the rest is disarmed. cam_x and vcam_y are set from rl_cam as the frame loop does. rload.h cannot be included here (ROOM_COUNT), so the Room state is declared by hand. */
#ifdef WORLD
extern unsigned int rl_cam;
extern unsigned char rl_type;
extern const unsigned char *rl_blob;
extern unsigned int cam_x;
extern unsigned int vcam_y;
#ifdef ARENA
#define ENTRY_MARGIN 2                  /* Spawn_Margin in Metatiles (the physics.yaml default; tour.c ARENA_SPAWN_MARGIN) */
#else
extern unsigned char wp_margin;         /* the combat world probe's Spawn_Margin (world_probe.c) */
#define ENTRY_MARGIN wp_margin
#endif
#endif
void room_enter_enemies(unsigned char index)
{
#ifdef ITEMS
    item_room_unload();                 /* task 11.3 part E (R42.9, R42.18): the Drops and Placed_Items of the old Room are gone */
#endif
    spawn_room_enter(index);
#ifdef WORLD
    if (rl_type == 2) {                 /* RL_VERTICAL */
        vcam_y = rl_cam;
        cam_x = 0;
    } else {
        cam_x = rl_cam;
        vcam_y = 0;
    }
    while (spawn_frame(ENTRY_MARGIN, 255, rl_blob) != 0) {
    }
#endif
}
/* enemy_frame is in enemy_a.s (part F1b): the loop over the entries, the update order of the header above, with the Archetype update and the slow path of the contact in this file. */
#pragma rodata-name(push, "BANK4")
const unsigned char enemy_count = ENEMY_COUNT;                       /* the loop bound of enemy_frame (enemy_a.s cannot read config_generated.h); bank 4, read only by it */
#pragma rodata-name(pop)
#pragma code-name(pop)
#endif /* COMBAT */
