#ifndef ENEMY_H
#define ENEMY_H
/* The Enemy_Pool and the Lifecycle_State of an Enemy (task 10.2 part B; R24.5 to R24.7, R24.21, R24.22, R3.15, R27.3, R27.4, R31.1 to R31.4, R31.6, R31.12, R31.13; design 5.6).
 * Built only with -D COMBAT. Code: engine/src/enemy.c, code bank 4 (DR5); the pool arrays are plain RAM, so code of bank 0 (the damage function, part C) reads and writes them directly.
 * Guide and State_Transition_Table: engine/docs/lifecycle.md. Machine-readable copy of the table: test_harness/harness/lifecycle_states.py.
 *
 * The entry is a structure of arrays, 17 shared bytes plus 8 Archetype_State bytes (design 5.6, ram-budget.md; the 17th is the Spawn_Grace counter of item 15: 5 x 25 = 125). The position is the Sprite_Definition origin: 12 bit pixel
 * (X in enemy_xl and the low nibble of enemy_xyhi, Y in enemy_yl and the high nibble) and an 8 bit fraction. The hitbox is the `enemy_table` row's, facing right at origin + offset, and
 * mirrored about the origin when the Enemy faces left (R3.15): the box starts at origin - offset - width.
 * enemy_table (fixed bank, nesbuild/enemies.py): u8 count, then 24 bytes a row; ER_* are the offsets. */
#include "config_generated.h"
#include "mmc3.h"
#define ENEMY_COUNT     MAX_ACTIVE_ENEMIES
#ifdef BOSS
#define ENEMY_SLOTS     (ENEMY_COUNT + 1)   /* task 11.2 part C: the pool arrays have one more entry, index ENEMY_COUNT, the Boss's scratch entry (boss_a.s boss_block; 17 + 8 bytes, never spawned, no loop reaches it) */
#else
#define ENEMY_SLOTS     ENEMY_COUNT         /* the array size: the pool only, the same bytes as before */
#endif
#define ENEMY_NONE      0xFF    /* enemy_spawn: no free entry, or no such Enemy definition */
#define ASTATE_SIZE     8       /* Archetype_State bytes of an entry (limits.py ENEMY_ARCHETYPE_STATE) */
/* Lifecycle_State: the upper 3 bits of enemy_state; the Behavior_State is the lower 5 bits (R31.2). 0 is a free entry. */
#define LC_DESPAWNED    0
#define LC_SPAWNING     1
#define LC_ACTIVE       2
#define LC_STUNNED      3
#define LC_KNOCKED_BACK 4
#define LC_DYING        5
#define LC_COUNT        6
#define LC_SHIFT        5
#define BEHAVIOR_MASK   0x1F
/* enemy_flags */
#define EF_LEFT         0x01    /* faces left */
#define EF_KB_RIGHT     0x02    /* the Knockback direction: set = to the right (part C) */
#define EF_SWUNG        0x04    /* hit_by_swing (R23.12) */
#define EF_PLACED       0x08    /* armed-placement owner (R29) */
#define EF_GRACE        0x20    /* Spawn_Grace (R29.32): the counter has started, the Enemy has been inside the Camera_View */
#define EF_FROZEN       0x80    /* task 29.2 part B (-D FREEZE, R60): frozen: no Archetype update, no physics, no contact, drawn with the frozen palette; the time left is enemy_frz_lo/hi */
#define EF_BOSS         0x10    /* a Boss in the pool: the Boss_Vulnerable_Flag guards it (combat.s, R32.8; the Boss_Slot of task 11.1 replaces it) */
/* enemy_table row offsets */
#define ER_HEALTH   0
#define ER_CONTACT  1
#define ER_SPEED    2
#define ER_W        4
#define ER_H        5
#define ER_OX       6
#define ER_OY       7
#define ER_GRAVITY  8
#define ER_TERMINAL 10
#define ER_MOVE     12
#define ER_SOLID    13
#define ER_ARMOR    14
#define ER_INVULN   15
#define ER_REACT    16
#define ER_KB_FRAMES 17
#define ER_KB_SPEED 18
#define ER_STUN     20
#define ER_SOUND    21
#define ER_DYING    22
#define ER_ARCH     23
#define ER_SIZE     24
#define ARCH_NONE   0       /* the test Archetype: update does nothing; init sets astate byte 1 to ARCH_NONE_MARK; on-hit counts calls in astate byte 0 */
#define ARCH_NONE_MARK 0x5A
extern const unsigned char enemy_table[];
extern unsigned char enemy_def[ENEMY_SLOTS];
extern unsigned char enemy_state[ENEMY_SLOTS];
extern unsigned char enemy_timer[ENEMY_SLOTS];      /* spawning and dying: frames left */
extern unsigned char enemy_xf[ENEMY_SLOTS];
extern unsigned char enemy_xl[ENEMY_SLOTS];
extern unsigned char enemy_xyhi[ENEMY_SLOTS];
extern unsigned char enemy_yf[ENEMY_SLOTS];
extern unsigned char enemy_yl[ENEMY_SLOTS];
extern unsigned char enemy_vyl[ENEMY_SLOTS];        /* vertical velocity, 8.8 signed */
extern unsigned char enemy_vyh[ENEMY_SLOTS];
extern unsigned char enemy_health[ENEMY_SLOTS];
extern unsigned char enemy_flags[ENEMY_SLOTS];
extern unsigned char enemy_place[ENEMY_SLOTS];
extern unsigned char enemy_hit[ENEMY_SLOTS];        /* Stun and Knockback frames left (part C): stunned = stun frames, stunned = the stun frames (also for a Hit_Reaction of both) (the Knockback moves the Enemy in the first ER_KB_FRAMES of them) */
extern unsigned char enemy_aphase[ENEMY_SLOTS];
extern unsigned char enemy_atimer[ENEMY_SLOTS];
extern unsigned char enemy_grace[ENEMY_SLOTS];      /* Spawn_Grace frames left (R29.32, task 10.8a item 15): above 0 the Enemy starts no attack and fires no shot; 0 = the grace is over (the custom API's enemy_grace_over, task 17.7) */
extern const unsigned char enemy_grace_table[];     /* fixed bank (enemies.py): one byte an Enemy definition, the Spawn_Grace in frames */
extern unsigned char enemy_astate[ENEMY_SLOTS * ASTATE_SIZE];   /* entry i: bytes i * ASTATE_SIZE ... */
/* bit t of enemy_trans[s] is set when a move from Lifecycle_State s to t is allowed (lifecycle.md). Fixed bank: bank 0 code may read it. */
extern const unsigned char enemy_trans[LC_COUNT];
#ifndef IN_BANK4
#pragma wrapped-call(push, call_bank, 4)
#endif
void enemy_pool_init(void);                                 /* every entry free */
/* R27.3, R27.4, R31.4: the first free entry is zeroed, set spawning (timer 1) with the Health of its row, the Archetype's init runs; the next enemy_frame sets it active (Behavior_State 0).
 * x and y are the origin in Room pixels (0 to 4095). Returns the entry, or ENEMY_NONE (pool full, or def not below the row count of enemy_table). */
unsigned char __fastcall__ enemy_spawn(unsigned char def, unsigned int x, unsigned int y);
/* The one way to change a Lifecycle_State: 1 when the move is in the table (and done), else 0 (a Blocked_Transition; nothing changes). Entering dying loads the timer with the row's dying
 * frames (at least 1) and keeps the Behavior_State; entering despawned frees the entry (the state byte becomes 0). */
unsigned char __fastcall__ enemy_set_state(unsigned char i, unsigned char lifecycle);
void enemy_frame(void);                                     /* one gameplay frame of every entry (update order of design 5.6, steps 1 to 4) */
/* Task 10.3 part B (enemy_a.s): one horizontal step of Enemy i by its row's ER_SPEED (8.8) to the left when EF_LEFT is set, else to the right, stopping flush against a solid Metatile
 * (the Knockback's leading-column test) or the end of the world. Returns EW_BLOCKED when it stopped, and EW_EDGE when the Enemy has gravity and no solid Metatile is under its leading
 * foot (the cell of the pixel row under the box, at the leading column of the mirrored box), for the Patrol and Shooter Archetypes. Callable from C, and from assembler as _enemy_walk. */
#define EW_BLOCKED  1
#define EW_EDGE     2
unsigned char __fastcall__ enemy_walk(unsigned char i);
/* Enemy_Random (task 10.4 part B; R27.6 to R27.14, enemy_a.s): a 16 bit xorshift with a 2 byte state. enemy_random_set is the public setter of R27.11 (tests fix the seed with it);
 * enemy_random_next advances the state once and returns a byte; enemy_random_room sets the state of a Room load (R27.9). Nothing else advances it. */
void __fastcall__ enemy_random_set(unsigned int state);
unsigned char enemy_random_next(void);
void enemy_random_room(unsigned int seed, unsigned char room);
/* Task 10.3 part E (enemy.c, eproj.s): Enemy i fires its ranged Enemy_Weapon in Aim_Direction aim (0 or 1, as proj_spawn); 1 when a projectile was made, 0 with no weapon or all 4 Enemy slots (4 to 7
 * of the proj.h pool) in use. enemy_frame updates the live ones once a frame (after the Enemy loop). Engine/docs: the update order is at the top of eproj.s. */
unsigned char __fastcall__ eproj_spawn(unsigned char i, unsigned char aim);
void __fastcall__ enemy_on_hit(unsigned char i);            /* the Archetype's on-hit function (a stub until task 10.3) */
/* Task 10.4 part C1 (enemy.c, spawn.s): the spawn scan and the Spawn_Queue. spawn_room_load() arms every placement (all bits) and empties the queue; spawn_frame(margin, maxsp, blob) runs
 * one frame: blob the Room blob in the data window (the placements and their count are read from its header), margin the Spawn_Margin in Metatiles (0 to 15), maxsp the
 * Max_Spawns_Per_Frame; returns the Enemies spawned. State: sp_armed bits (1 = armed), sp_queue (8 placement indices, 0xFF free), sp_win (sp_lo, sp_hi: the scan window). The view is cam_x or
 * vcam_y and rl_type; a placement that joins the queue is disarmed until a spawn or part C2 (the drop at the Despawn_Margin) arms it again. */
extern unsigned char sp_queue[8];
extern unsigned char sp_armed[SPAWN_FLAG_BYTES];
extern unsigned char sp_win[2];
void spawn_room_load(void);
void spawn_room_enter(unsigned char room);        /* room_load (task 10.4 part E): reseed Enemy_Random, clear the pool, arm every placement, empty the queue; task 10.8a (decision 43): clear the Enemy projectiles (slots 4 to 7). room_enter_enemies (rload.h) adds the entry wave */
#ifndef IN_BANK4
#pragma wrapped-call(pop)
#endif
/* spawn_frame is in code bank 2 (task 10.4 part C2; bank 4 is full): the same call, through the trampoline with bank 2. */
#ifndef IN_BANK2
#ifdef GAME             /* task 14.1: the game ROM has spawn.s in code bank 9 */
#pragma wrapped-call(push, call_bank, 9)
#elif defined(SPAWN_BANK6)      /* the combined test ROM (task 10.5 part C2a): spawn.s is in code bank 6 */
#pragma wrapped-call(push, call_bank, 6)
#else
#pragma wrapped-call(push, call_bank, 2)
#endif
#endif
unsigned char __fastcall__ spawn_frame(unsigned char margin, unsigned char maxsp, const unsigned char *blob);
/* Task 10.4 part D (spawn.s): the despawn test of design 5.6 step 6, once a frame after enemy_frame. margin is the Despawn_Margin in Metatiles. Despawns the Enemies beyond it (a placement index of
 * 0xFF, a Summoner Minion, is exempt), drops the queued placements beyond it (armed again), and arms again the disarmed placements beyond it that no live Enemy owns. Returns the Enemies despawned. */
unsigned char __fastcall__ spawn_despawn(unsigned char margin, const unsigned char *blob);
#ifndef IN_BANK2
#pragma wrapped-call(pop)
#endif
#endif
