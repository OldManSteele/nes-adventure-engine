/* The Enemy_Pool and the Lifecycle_State (task 10.2 part B; R24.5 to R24.7, R24.21, R24.22, R3.15, R27.3, R27.4, R31.1 to R31.4, R31.6, R31.12, R31.13; design 5.6).
 * Built and linked only with -D COMBAT (the combat test ROM); code in code bank 4. Header: engine/include/enemy.h. State_Transition_Table: engine/docs/lifecycle.md.
 *
 * Update order per entry in enemy_frame (design 5.6; the despawn test is a later part):
 *   spawning, dying: the timer only (R31.12: no Archetype update, no damage; no gravity either).
 *   active:          the Archetype update (R31.6), then gravity and collision.
 *   stunned, knocked_back: no Archetype update (R31.7), gravity and collision; the Knockback motion (enemy_knock) and the end of the Hit_Reaction (R31.9): enemy_hit counts the frames left, and the
 *                    Enemy is active again when it reaches 0, so the update is suspended for exactly that many frames, counted from the frame after the hit (R26.5, R26.19).
 * Gravity and terminal fall velocity are the Enemy's own row values (R24.5, R24.21); a flying Enemy has gravity 0 in its row (R24.6). A solid Metatile stops an Enemy whose
 * Solid_Collision_Flag is set (R24.7): the box lands on it or stops under it. Water, ladders and every other Collision_Type are passable and have no effect (R24.22): only
 * COL_SOLID is tested. Movement through vy applies to every Enemy; the Archetypes (task 10.3) move on x by their own code. */
#ifdef COMBAT
#define IN_BANK4
#include "enemy.h"
#include "collide.h"
#include "physics.h"
#include "proj.h"
#pragma code-name(push, "BANK4")
unsigned char enemy_def[ENEMY_COUNT];
unsigned char enemy_state[ENEMY_COUNT];
unsigned char enemy_timer[ENEMY_COUNT];
unsigned char enemy_xf[ENEMY_COUNT];
unsigned char enemy_xl[ENEMY_COUNT];
unsigned char enemy_xyhi[ENEMY_COUNT];
unsigned char enemy_yf[ENEMY_COUNT];
unsigned char enemy_yl[ENEMY_COUNT];
unsigned char enemy_vyl[ENEMY_COUNT];
unsigned char enemy_vyh[ENEMY_COUNT];
unsigned char enemy_health[ENEMY_COUNT];
unsigned char enemy_flags[ENEMY_COUNT];
unsigned char enemy_place[ENEMY_COUNT];
unsigned char enemy_hit[ENEMY_COUNT];
unsigned char enemy_aphase[ENEMY_COUNT];
unsigned char enemy_atimer[ENEMY_COUNT];
unsigned char enemy_astate[ENEMY_COUNT * ASTATE_SIZE];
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
extern const unsigned char enemy_param_table[];                  /* fixed bank (enemies.py): u8 count, 8 bytes an Enemy; byte 0 range in Tiles, 1 fire interval, 2 flags (bit 0 patrol), 3 the Enemy_Weapon's projectile index (0xFF none), 4 its damage */
unsigned char __fastcall__ eproj_spawn(unsigned char i, unsigned char aim);
#define ROW(i)  (enemy_table + 1 + (((unsigned)enemy_def[i] << 4) + ((unsigned)enemy_def[i] << 3)))   /* def * ER_SIZE (24) by shifts: cc65's multiply is slow */
/* ---- the Archetype dispatch by index (R31.18; task 10.3 part C). The index is the row's ER_ARCH: 0 the test Archetype NONE, then the built-in Archetypes in Schema table order. The
 * generated arch_enemy_* of codegen.py replace this switch in a later part; Shooter and Sine_Flyer are stubs until parts D and F. */
#define ARX_PATROL 1
#define ARX_SHOOTER 2
#define ARX_SINE_FLYER 3
unsigned char __fastcall__ enemy_arch(unsigned char i);          /* enemy_a.s: ROW(i)[ER_ARCH] through the row address table (the C multiply of ROW costs more than the update) */
static void arch_init(unsigned char i)
{
    unsigned char *a;
    switch (ROW(i)[ER_ARCH]) {
    case ARX_PATROL:                               /* R25.2: starts toward the left; no Archetype_State, one Behavior_State */
        enemy_flags[i] |= EF_LEFT;
        break;
    case ARX_SHOOTER:                              /* R25.8: the first shot is a fire interval plus 7 frames a pool index after the spawn; enemy_atimer counts the frames down; a patrolling Shooter starts toward the left like a Patrol Enemy */
        {   /* stagger: 7 frames a pool index (at most 49) so Shooters spawned together do not all fire on one frame; the timer is a byte, so it stops at 255 */
            unsigned t = (unsigned)enemy_param_table[2 + ((unsigned)enemy_def[i] << 3)] + (unsigned)i * 7;
            enemy_atimer[i] = t > 255 ? 255 : (unsigned char)t;
        }
        if (enemy_param_table[3 + ((unsigned)enemy_def[i] << 3)] & 1) {
            enemy_flags[i] |= EF_LEFT;
        }
        break;
    case ARX_SINE_FLYER:                           /* R25.10 to R25.12: Archetype_State 0..1 the spawn y (the centre line), 2..3 the Player x of the previous frame (the Player's now), 4..5 the phase; enemy_atimer the frame count */
        a = enemy_astate + (i << 3);
        a[0] = enemy_yl[i];
        a[1] = enemy_xyhi[i] >> 4;
        a[2] = ph_x[1];
        a[3] = ph_x[2];
        break;
    default:                                        /* ARCH_NONE, and the Archetypes not built yet (the Shooter stub: part F) */
        enemy_astate[i * ASTATE_SIZE + 1] = ARCH_NONE_MARK;
        break;
    }
}
/* Patrol (R25.2 to R25.4): one step of the row's speed. A step that ends on a cell without support under the leading foot is taken back (the Enemy never overhangs an edge), and a
 * step that met a wall stops flush with it; either way the direction flips and the Enemy walks the other way from the next frame on. */
static void patrol_update(unsigned char i)
{
    unsigned char xl = enemy_xl[i], xh = enemy_xyhi[i], xf = enemy_xf[i], r;
    r = enemy_walk(i);
    if (r) {
        if (r & 2) {
            enemy_xl[i] = xl;
            enemy_xyhi[i] = xh;
            enemy_xf[i] = xf;
        }
        enemy_flags[i] ^= EF_LEFT;
    }
}
/* Shooter (R25.5 to R25.9, R27.2): a standing Shooter faces the Player; with the patrol flag it walks as a Patrol Enemy. enemy_atimer holds the frames left until the next shot is allowed (set to the
 * fire interval at the spawn and after each shot, counted down in this update only, so a stun, Knockback, spawn or dying state freezes it and no burst follows). When it is 0, the Player's hitbox
 * overlaps the Enemy hitbox's rows and its center is within range Tiles of the Enemy hitbox's center, the Enemy fires toward the Player's side. A refused shot (the 8 slots are full) leaves the
 * timer at 0 and is tried again on the next frame (R27.2). The shot of a patrolling Shooter faces the Player for that call only; its walking direction is restored. */
static void shooter_update(unsigned char i)
{
    const unsigned char *row = ROW(i), *pr = enemy_param_table + 1 + ((unsigned)enemy_def[i] << 3);
    unsigned char left, f;
    int w = row[ER_W], h = row[ER_H], ox = (signed char)row[ER_OX], oy = (signed char)row[ER_OY], x0, y0, px, py, d;
    if (pr[2] & 1) {
        patrol_update(i);
    }
    if (enemy_atimer[i]) {
        --enemy_atimer[i];
    }
    x0 = (int)enemy_xl[i] + ((int)(enemy_xyhi[i] & 15) << 8);
    px = (int)ph_x[1] + ((int)ph_x[2] << 8) + (int)ph_hbx;
    d = px + ((int)ph_hbw >> 1) - (((enemy_flags[i] & EF_LEFT) ? x0 - ox - w : x0 + ox) + (w >> 1));       /* Player center minus Enemy center */
    left = d < 0;
    if (!(pr[2] & 1)) {
        enemy_flags[i] = (enemy_flags[i] & ~EF_LEFT) | left;
    }
    if (enemy_atimer[i]) {
        return;
    }
    if ((left ? -d : d) > (int)pr[0] * 16) {
        return;
    }
    y0 = (int)enemy_yl[i] + ((int)(enemy_xyhi[i] >> 4) << 8) + oy;
    py = (int)ph_y[1] + ((int)ph_y[2] << 8) + (int)ph_hby;
    if (!(y0 < py + (int)ph_hbh && py < y0 + h)) {
        return;
    }
    f = enemy_flags[i];
    enemy_flags[i] = (f & ~EF_LEFT) | left;
    if (eproj_spawn(i, 0)) {
        enemy_atimer[i] = pr[1];
    }
    enemy_flags[i] = f;
}
/* Sine_Flyer (R25.10 to R25.12): horizontally toward the Player x recorded on the previous frame at the row's speed (a wall stops it flush, it does not turn back; it holds on arrival, without
 * overshooting), then the vertical sine in enemy_sine_v (enemy_a.s). Then the Player's x is recorded for the next frame. */
void __fastcall__ enemy_sine_v(unsigned char i);
static void sine_update(unsigned char i)
{
    unsigned char *a = enemy_astate + (i << 3), left;
    unsigned int x = enemy_xl[i] | ((unsigned int)(enemy_xyhi[i] & 15) << 8), tx = a[2] | ((unsigned int)a[3] << 8);
    if (x != tx) {
        left = tx < x;
        enemy_flags[i] = (enemy_flags[i] & ~EF_LEFT) | left;
        enemy_walk(i);
        x = enemy_xl[i] | ((unsigned int)(enemy_xyhi[i] & 15) << 8);
        if (left ? x < tx : x > tx) {
            enemy_xl[i] = (unsigned char)tx;
            enemy_xyhi[i] = (enemy_xyhi[i] & 0xF0) | (unsigned char)(tx >> 8);
            enemy_xf[i] = 0;
        }
    }
    a[2] = ph_x[1];
    a[3] = ph_x[2];
    enemy_sine_v(i);
}
void __fastcall__ enemy_arch_update(unsigned char i)                 /* called by enemy_frame (enemy_a.s), active entries only: stunned and knocked_back ones never get here (R31.7) */
{
    switch (enemy_arch(i)) {
    case ARX_PATROL:
        patrol_update(i);
        break;
    case ARX_SHOOTER:
        shooter_update(i);
        break;
    case ARX_SINE_FLYER:
        sine_update(i);
        break;
    default:                                        /* NONE, the stubs and the Archetypes of later tasks: nothing */
        break;
    }
}
void __fastcall__ enemy_on_hit(unsigned char i)
{
    switch (ROW(i)[ER_ARCH]) {
    case ARX_PATROL:                               /* no reaction of its own: it keeps patrolling when the Hit_Reaction ends */
    case ARX_SHOOTER:                              /* nor does the Shooter */
    case ARX_SINE_FLYER:                           /* nor does the Sine_Flyer: its Archetype_State is not a counter */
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
unsigned char __fastcall__ enemy_spawn(unsigned char def, unsigned int x, unsigned int y)
{
    unsigned char i, k;
    const unsigned char *row;
    if (def >= enemy_table[0]) {
        return ENEMY_NONE;
    }
    for (i = 0; i < ENEMY_COUNT; ++i) {
        if ((enemy_state[i] >> LC_SHIFT) == LC_DESPAWNED) {
            break;
        }
    }
    if (i == ENEMY_COUNT) {
        return ENEMY_NONE;
    }
    enemy_timer[i] = 0;                             /* R27.4: the state byte, timer, Hit_Reaction timers, attack bytes and Archetype_State are 0 */
    enemy_xf[i] = 0;
    enemy_yf[i] = 0;
    enemy_vyl[i] = 0;
    enemy_vyh[i] = 0;
    enemy_flags[i] = 0;
    enemy_place[i] = 0;
    enemy_hit[i] = 0;
    enemy_aphase[i] = 0;
    enemy_atimer[i] = 0;
    for (k = 0; k < ASTATE_SIZE; ++k) {
        enemy_astate[i * ASTATE_SIZE + k] = 0;
    }
    enemy_def[i] = def;
    row = ROW(i);
    enemy_health[i] = row[ER_HEALTH];
    enemy_xl[i] = (unsigned char)x;
    enemy_yl[i] = (unsigned char)y;
    enemy_xyhi[i] = (unsigned char)(((x >> 8) & 15) | ((y >> 4) & 0xF0));
    enemy_state[i] = LC_SPAWNING << LC_SHIFT;
    enemy_timer[i] = 1;
    arch_init(i);
    return i;
}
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
/* ---- the Enemy projectiles (task 10.3 part E; R23.24, R23.25, R27.1, R19.1; eproj.s has the per-frame update). Slots 4 to 11 of the pool of proj.s. */
extern const unsigned char projectile_table[];                   /* fixed bank (sprites.py): u8 count, u16 offsets, then the entries; entry byte 0 motion, 5 lift, 10 the first pattern */
/* Enemy i fires its ranged Enemy_Weapon in Aim_Direction aim (0 forward, 1 up-forward, 2 up, 3 down-forward; mirrored when the Enemy faces left, as for the Player). The projectile starts at
 * the center of the Enemy hitbox (R27.1: "the Enemy's position"; there is no muzzle offset) with the velocity of the projectile_table's first (single shot) pattern for that aim, minus the
 * lift of an arc projectile. The first free slot of 4 to 11 is used. Returns 1, or 0 when the Enemy has no ranged weapon, aim is above 3, or the 8 slots are full (the caller tries
 * again on the next frame, R27.2). */
unsigned char __fastcall__ eproj_spawn(unsigned char i, unsigned char aim)
{
    const unsigned char *row = ROW(i), *e;
    unsigned char s, idx = enemy_param_table[1 + ((unsigned)enemy_def[i] << 3) + 3];
    int x, y, v;
    signed char vx, vy;
    if (idx == 0xFF || aim > 3) {
        return 0;
    }
    for (s = PROJ_PLAYER_SLOTS; s < PROJ_SLOTS; ++s) {
        if (!proj_kind[s]) {
            break;
        }
    }
    if (s == PROJ_SLOTS) {
        return 0;
    }
    x = (int)enemy_xl[i] + ((int)(enemy_xyhi[i] & 15) << 8);
    y = (int)enemy_yl[i] + ((int)(enemy_xyhi[i] >> 4) << 8) + (int)(signed char)row[ER_OY];
    x = (enemy_flags[i] & EF_LEFT) ? x - (int)(signed char)row[ER_OX] - (int)row[ER_W] : x + (int)(signed char)row[ER_OX];
    x += row[ER_W] >> 1;
    y += row[ER_H] >> 1;
    if (x < 0) {
        x = 0;
    }
    if (y < 0) {
        y = 0;
    }
    e = projectile_table + (projectile_table[1 + ((unsigned)idx << 1)] | ((unsigned)projectile_table[2 + ((unsigned)idx << 1)] << 8));
    vx = (signed char)e[11 + (aim << 1)];
    vy = (signed char)e[12 + (aim << 1)];
    if (enemy_flags[i] & EF_LEFT) {
        vx = -vx;
    }
    if (e[0] == 1) {                                /* arc: the lift is subtracted from vy, saturating at -128 */
        v = (int)vy - (int)e[5];
        vy = v < -128 ? -128 : (signed char)v;
    }
    x <<= 4;
    y <<= 4;
    proj_kind[s] = idx + 1;
    proj_age[s] = 0;
    proj_xlo[s] = (unsigned char)x;
    proj_xhi[s] = (unsigned char)((unsigned)x >> 8);
    proj_ylo[s] = (unsigned char)y;
    proj_yhi[s] = (unsigned char)((unsigned)y >> 8);
    proj_vx[s] = vx;
    proj_vy[s] = vy;
    return 1;
}
/* A hit of the Enemy projectile in slot s on the Player (called by eproj_update, eproj.s, when the Player can be hurt): damage_player with the damage of the Enemy_Weapon, whose projectile
 * index is the slot's kind - 1, and the center x of the projectile as the Hit_Source. The slot carries no owner byte (no RAM for it, ram-budget.md), so the damage is the one of the first
 * Enemy whose weapon fires that projectile. */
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
#define ENEMY_SEED_STUB 1
void spawn_room_enter(unsigned char room)
{
    enemy_random_room(ENEMY_SEED_STUB, room);
    enemy_pool_init();
    spawn_room_load();
}
/* enemy_frame is in enemy_a.s (part F1b): the loop over the entries, the update order of the header above, with the Archetype update and the slow path of the contact in this file. */
#pragma rodata-name(push, "BANK4")
const unsigned char enemy_count = ENEMY_COUNT;                       /* the loop bound of enemy_frame (enemy_a.s cannot read config_generated.h); bank 4, read only by it */
#pragma rodata-name(pop)
#pragma code-name(pop)
#endif /* COMBAT */
