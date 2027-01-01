#ifndef BOSS_H
#define BOSS_H
/* The Boss_Slot, the Defeated_Flags and the Boss lifecycle (task 11.1 part B; R31.1 to R31.4, R31.12, R32.1, R32.3, R32.4, R33.3; design 5.7).
 * Built only with -D BOSS (the `--boss-probe` ROM). Code: engine/src/boss.c, code bank 4 (DR5). The Boss_Slot is 64 bytes of plain RAM (ram-budget.md: 24 shared, 32 Boss_State, 8 building-block
 * state): the shared bytes below, boss_bar_value (the Segmented sum of part Health, task 11.2 fills it; part F draws the bar from it) and the reserve that the Archetypes use from task 11.2.
 * boss_state is the Lifecycle_State in the upper 3 bits (LC_*, enemy.h) and the Behavior_State in the lower 5 (R31.2). The position is the Sprite_Definition origin in Room pixels.
 * boss_table (fixed bank, nesbuild/bosses.py): u8 count, then 16 bytes a row (task 11.2 part A); BR_* are the offsets. boss_phase_table (4 bytes a phase) and boss_param_pool follow the layout of nesbuild/bosses.py. */
#include "enemy.h"
#define BR_HEALTH   0
#define BR_CONTACT  1
#define BR_CARD     2       /* title card text index, 0xFF none */
#define BR_FRAMES   3       /* title card frames */
#define BR_MUSIC    4       /* 0xFF none */
#define BR_DEFLECT  5       /* 0xFF none */
#define BR_ARMOR    6
#define BR_ARCH     7       /* Boss_Archetype id (0xFF none) */
#define BR_PHASES   8       /* phase count (0 for an Archetype with no phase list) */
#define BR_HB_W     9       /* hitbox width in pixels (used from part D) */
#define BR_HB_H     10
#define BR_HIT_MODE 11      /* Hit_Reaction: 0 none, 1 knockback, 2 stun, 3 both (used from part D) */
#define BR_HIT_FRAMES 12
#define BR_GRAVITY  13      /* 1/256 px per frame squared */
#define BR_TERMINAL 14      /* 1/16 px per frame */
#define BR_PHASE0   15      /* index of the first entry of the Boss in boss_phase_table */
#define BR_SIZE     16
#define BP_THRESHOLD 0      /* boss_phase_table entry */
#define BP_ARCH     1       /* building-block Enemy_Archetype id (enemy_table index; 0 none) */
#define BP_SPEED    2       /* 1/16 px per frame */
#define BP_PARAMS   3       /* offset in boss_param_pool */
#define BP_SIZE     4
#define BOSS_SLOT_SIZE  64
#define BOSS_RESERVE    51
/* boss_reserve use (task 11.2 part B; the Phase_Runner) */
#define BRS_HITS    0       /* calls of boss_on_hit (the harness reads it) */
#define BRS_PHASE   1       /* the current phase index, never decreases (R34.4) */
#define BRS_DIR     2       /* walking direction: 0 right, 1 left */
#define BRS_FRAC    3       /* the 1/16 pixel remainder of the walk */
#define BRS_SPEED   4       /* the current phase's speed, 1/16 px per frame (0 stands still) */
#define BRS_PTR     5       /* 2 bytes: the address of the Boss's first boss_phase_table entry (BR_PHASE0), set at the spawn */
#define BRS_COUNT   7       /* the phase count (BR_PHASES) */
#define BRS_W       8       /* the hitbox size (BR_HB_W, BR_HB_H) */
#define BRS_H       9
#define BRS_LEAD    10      /* 2 bytes, scratch of boss_walk (boss_a.s): the x of the leading column */
#define BRS_OFF     12      /* scratch: the row offset in the hitbox */
#define BRS_STEPS   13      /* scratch: pixels left in this frame */
#define BRS_KBDIR   14      /* the Knockback direction set by apply_boss_t (combat.s): 0 right, 1 left */
#define BRS_BDEF    15      /* task 11.2 part C: the Enemy definition number of the phase's block row (boss_block_table), 0xFF none; set by block_init (boss_a.s) */
#define BRS_BINIT   16      /* 1 once block_init ran for this Boss; the block's Archetype_State is the 8 enemy_astate bytes of the scratch entry ENEMY_COUNT (enemy.h ENEMY_SLOTS) */
#define BRS_TOUCH   50      /* task 29.4: the contact damage that boss_touch (boss_a.s) found; the last byte of the reserve */
#define BRS_USED    17      /* boss_reserve bytes 0 to 16 are the Phase_Runner's; 17 to 50 are free */
/* Task 13.3 part E2 (R30.20): where the OAM builder (oam_build.s, -D BOSS_SPRITES) reads the Boss_Parts of a Segmented Boss. The Segmented Archetype has no runtime yet; the code that gives it one writes these bytes
 * (and keeps BRS_USED above them). BRS_PARTN: parts after the first (0 to 5, 0 = one part, the Boss's own origin boss_x, boss_y). BRS_PARTS: the origin of part 1 to 5, 4 bytes each, x u16 then y u16, Room pixels. */
#define BRS_PARTN   17
#define BRS_PARTS   18
#define BOSS_NONE       0xFF    /* boss_spawn: no such Boss definition */
/* boss_flags */
#define BF_VULNERABLE   0x01    /* the Boss_Vulnerable_Flag (R33.3): set at the spawn, the Archetype clears and sets it (11.2) */
#define BF_DEFEAT_ANIM  0x02    /* dying: the defeat animation has started (boss_timer counts it) */
#define BS_CARD         0x02    /* boss_seen: the title card is on screen now (spawning from a first entry); the hook of task 13 or later draws text BR_CARD while it is set */
#define BOSS_DEFEAT_FRAMES 60   /* the defeat animation placeholder: frames of dying before the despawn */
#define BOSS_SECTION_SIZE 6
#define BM_BOSS         1       /* boss_mu_req: start the Boss music boss_mu_song */
#define BM_STOP         2       /* stop the Boss music */
#define BM_AREA         3       /* start the music of the Area of the loaded Room again */
#define DEFEATED_BYTES  4       /* 32 Defeated_Flags (Max_Defeated_Flags); task 11.3 extends this array into the whole Flag_Bitfield with the item flags */
extern const unsigned char boss_table[];
extern const unsigned char boss_phase_table[];   /* only with a Phase_Runner Boss (the table is not emitted otherwise): nothing reads it before part B */
extern const unsigned char boss_param_pool[];
extern const unsigned char boss_block_table[];   /* task 11.2 part C (combat ROMs): u8 count, then the block Enemy definition of each boss_phase_table entry (0xFF none; bosses.py emit_boss_blocks) */
extern unsigned char boss_state;
extern unsigned char boss_def;
extern unsigned char boss_health;
extern unsigned int boss_x;
extern unsigned int boss_y;
extern unsigned char boss_flags;
extern unsigned char boss_timer;        /* spawning: frames of the title card left */
extern unsigned char boss_hit;          /* stunned or knocked_back: frames left */
extern unsigned char boss_armor;
extern unsigned char boss_flag_idx;     /* the Defeated_Flag index of the Room */
extern unsigned char boss_bar_value;
extern unsigned char boss_reserve[BOSS_RESERVE];
extern unsigned char boss_bar;          /* the bar as drawn (part F) */
extern unsigned char boss_seen;         /* only BS_CARD (bit 1): the title card is on screen now */
extern unsigned char boss_seen_flags[DEFEATED_BYTES];   /* bit per Defeated_Flag index: that Boss's card was shown this game; cleared by boss_new_game only */
extern unsigned char defeated_flags[DEFEATED_BYTES];
extern unsigned char boss_mu_req, boss_mu_seq, boss_mu_song, boss_victory_seq;   /* the audio hooks (boss.c): the main loop plays them */
#ifndef WORLD
extern unsigned char tr_sealed;         /* the test ROM without world.s; world.h declares it otherwise */
#endif
#ifndef IN_BANK4
#pragma wrapped-call(push, call_bank, 4)
#endif
void boss_new_game(void);                                   /* every Defeated_Flag clear, the title card bit clear, the slot free */
unsigned char __fastcall__ flag_get(unsigned char index);   /* 1 when bit `index` (0 to 31) is set */
void __fastcall__ flag_set(unsigned char index);
unsigned char __fastcall__ boss_card_seen(unsigned char index);
void __fastcall__ boss_card_mark(unsigned char index);      /* the per-Boss title card bit of Defeated_Flag index `index` */
/* Creates the Boss in the slot: spawning, full Health, boss_vulnerable set, the title card timer from the table. Returns 1, or BOSS_NONE (no such definition, or the slot is in use). */
unsigned char boss_spawn(unsigned char def, unsigned int x, unsigned int y, unsigned char flag_index);
void boss_frame(void);                                      /* one gameplay frame: spawning and active (active: the Phase_Runner phase check and patrol, boss_a.s); nothing during a Room_Transition or a pause */
void boss_on_hit(void);                                     /* the Archetype's on-hit function after a hit that left Health above 0 (combat.s, R31.8); counts in boss_reserve[BRS_HITS] and re-checks the Phase_Runner phase (task 11.2 part B) */
void boss_room_load(unsigned char index);                  /* room_load (rload.c): free slot, then the Boss and the seal of Room `index` when its Defeated_Flag is clear (R32.4 to R32.6) */
void boss_defeat(void);                                     /* sets the Defeated_Flag, asks for the reward once, frees the slot and every other step of R32.3: victory sound, unseal, music, reward; boss_frame calls it at the end of dying */
void __fastcall__ boss_reward_hook(unsigned char def);      /* with -D ITEMS (task 11.3 part F): item_boss_defeat keeps the defeat position and creates the reward unless it exists or its flag is set (R32.3, R43.7); else empty */
#ifndef IN_BANK4
#pragma wrapped-call(pop)
#endif
#endif
