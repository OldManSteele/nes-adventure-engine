/* The Boss_Slot and the Defeated_Flags (task 11.1 part B; R31.1 to R31.4, R31.12, R32.3, R33.3; design 5.7). Built and linked only with -D BOSS; code in code bank 4. Header: engine/include/boss.h.
 * boss_frame: spawning counts the title card timer down and then the Boss is active (Behavior_State 0, R31.4); active runs the Phase_Runner (task 11.2 part B: the phase check and the patrol of boss_a.s; the building-block attacks are part C); stunned and knocked_back
 * count boss_hit down and the Boss is active again at 0 (R31.9). No Archetype update outside active (R31.7, R31.12). dying is part E's. Parts C to G (damage, room_load, seal, title card, defeat, bar) are later. */
#ifdef BOSS
#define IN_BANK4
#include "boss.h"
#include "sound.h"              /* task 13.4 part D2: SOUND_EVENT(AEV_BOSS_DEFEAT) in boss_defeat; ((void)0) without -D SOUND_EVENTS */
#ifdef SOUND_EVENTS
#include "audio_events.h"
#endif
#include "physics.h"
#include "enemy.h"               /* ENEMY_COUNT: the Boss_Slot index of enemy_defeated (task 13.6) */
#include "hooks.h"               /* task 13.6: HOOK_FIRE is ((void)0) without -D HOOKS */
#ifdef ITEMS
#include "item.h"
#include "fade.h"                /* sv_req (-D FLOW) */
#endif
#ifdef WORLD
#undef ROOM_COUNT                  /* world.h reads the Room count from room_dir */
#include "world.h"
#endif
extern const unsigned char room_dir[];
#pragma code-name(push, "BANK4")
unsigned char boss_state;
unsigned char boss_def;
unsigned char boss_health;
unsigned int boss_x;
unsigned int boss_y;
unsigned char boss_flags;
unsigned char boss_timer;
unsigned char boss_hit;
unsigned char boss_armor;
unsigned char boss_flag_idx;
unsigned char boss_bar_value;
unsigned char boss_reserve[BOSS_RESERVE];       /* 12 shared bytes above + boss_bar_value + this = 64 */
unsigned char boss_bar;
unsigned char boss_seen;                        /* only BS_CARD: the title card is on screen now (not per Boss) */
unsigned char boss_seen_flags[DEFEATED_BYTES];  /* one bit per Defeated_Flag index: that Boss's title card was shown this game */
unsigned char defeated_flags[DEFEATED_BYTES];
unsigned char boss_mu_req;                      /* the last music request (BM_*); the main loop turns each new boss_mu_seq into AUDIO_PLAY_MUSIC / AUDIO_STOP_MUSIC (audio.h), as tour.c does for the fade's mu_req */
unsigned char boss_mu_seq;
unsigned char boss_mu_song;                     /* the song of the last BM_BOSS request (BR_MUSIC, 0xFF none) */
unsigned char boss_victory_seq;                 /* counts the victory sound requests; the main loop plays the effect (a stub until the sound design of task 13 or later) */
#ifndef WORLD
unsigned char tr_sealed;                        /* the test ROM has no world.s: the input of the Doorway and Door tests is a plain byte here */
#endif
void boss_new_game(void)
{
    unsigned char i;
    boss_seen = 0;
    for (i = 0; i < DEFEATED_BYTES; ++i) {      /* one loop for both arrays (the same size): bank 4 of the combined ROM with Items is full (task 11.3 part F) */
        defeated_flags[i] = 0;
        boss_seen_flags[i] = 0;
    }
#ifdef ITEMS
    item_new_game();                   /* the Collected_Flags clear, the Items pool empty, max Health and lives at their start values (item.c) */
#endif
    boss_state = 0;
    tr_sealed = 0;
}
unsigned char __fastcall__ boss_card_seen(unsigned char index)
{
    return (boss_seen_flags[index >> 3] >> (index & 7)) & 1;
}
void __fastcall__ boss_card_mark(unsigned char index)
{
    boss_seen_flags[index >> 3] |= (unsigned char)(1 << (index & 7));
}
unsigned char __fastcall__ flag_get(unsigned char index)
{
    return (defeated_flags[index >> 3] >> (index & 7)) & 1;
}
void __fastcall__ flag_set(unsigned char index)
{
    defeated_flags[index >> 3] |= (unsigned char)(1 << (index & 7));
}
/* The Phase_Runner (task 11.2 part B). boss_init copies what the frame needs from the table row into boss_reserve (BRS_*, boss.h): a pointer to the Boss's first boss_phase_table entry, the
 * phase count, the hitbox size and the speed of phase 0. boss_phase_update and boss_walk are in boss_a.s, code bank 6 (bank 4 is full). */
#pragma wrapped-call(push, call_bank, 6)
void boss_phase_update(void);
void boss_active(void);             /* boss_phase_update, the block attack (task 11.2 part C), boss_walk */
void boss_knock(void);
#pragma wrapped-call(pop)
#if defined(GAME) && BOSS_DEF_COUNT > 0
#pragma wrapped-call(push, call_bank, 7)
void game_boss_contact(void);       /* task 29.4 (R33.1): game.c, code bank 7: the Boss's contact damage (the game ROM of a project with a Boss only) */
#pragma wrapped-call(pop)
#endif
static void boss_init(void)
{
    const unsigned char *r = boss_table + 1 + (unsigned int)boss_def * BR_SIZE;
    const unsigned char *t = boss_phase_table + (unsigned int)r[BR_PHASE0] * BP_SIZE;
    *(const unsigned char **)(boss_reserve + BRS_PTR) = t;
    boss_reserve[BRS_COUNT] = r[BR_PHASES];
    boss_reserve[BRS_W] = r[BR_HB_W];
    boss_reserve[BRS_H] = r[BR_HB_H];
    boss_reserve[BRS_SPEED] = t[BP_SPEED];              /* phase 0 (a Boss with no phase list: a byte of no use) */
}
unsigned char boss_spawn(unsigned char def, unsigned int x, unsigned int y, unsigned char flag_index)
{
    const unsigned char *r;
    unsigned char i;
    if (boss_state || def >= boss_table[0]) {
        return BOSS_NONE;
    }
    r = boss_table + 1 + def * BR_SIZE;
    boss_def = def;
    boss_health = r[BR_HEALTH];
    boss_bar_value = r[BR_HEALTH];
    boss_x = x;
    boss_y = y;
    boss_flags = BF_VULNERABLE;
    boss_timer = r[BR_FRAMES];
    boss_hit = 0;
    boss_armor = r[BR_ARMOR];
    boss_flag_idx = flag_index;
    for (i = 0; i < BOSS_RESERVE; ++i) {
        boss_reserve[i] = 0;
    }
    boss_init();
    boss_state = LC_SPAWNING << LC_SHIFT;
    return 1;
}
void boss_frame(void)
{
    unsigned char lc = boss_state >> LC_SHIFT;
    if (ph_state == PH_ST_IN_TRANSITION || ph_paused) {
        return;
    }
    if (lc == LC_SPAWNING) {
        if (boss_timer) {
            --boss_timer;
        }
        if (!boss_timer) {
            boss_state = LC_ACTIVE << LC_SHIFT;
            boss_seen &= (unsigned char)~BS_CARD;       /* the title card is over (R31.5) */
        }
    } else if (lc == LC_DYING) {
        if (!(boss_flags & BF_DEFEAT_ANIM)) {           /* the first frame of dying: start the defeat animation placeholder */
            boss_flags |= BF_DEFEAT_ANIM;
            boss_timer = BOSS_DEFEAT_FRAMES;
        }
        if (boss_timer) {
            --boss_timer;
        }
        if (!boss_timer) {
            boss_defeat();                              /* despawned, the flag, the sound, the unseal, the music, the reward (R32.3) */
        }
    } else if (lc == LC_STUNNED || lc == LC_KNOCKED_BACK) {
        if (lc == LC_KNOCKED_BACK && boss_hit) {
            boss_knock();                               /* away from the hit while boss_hit runs, at the Enemy default speed, stopping at a wall (boss_a.s) */
        }
        if (boss_hit) {
            --boss_hit;
        }
        if (!boss_hit) {
            boss_state = (unsigned char)((LC_ACTIVE << LC_SHIFT) | (boss_state & BEHAVIOR_MASK));
        }
    }
    if (lc == LC_ACTIVE && boss_reserve[BRS_COUNT]) {     /* active at the start of the frame: the frame that ends the title card or a Hit_Reaction runs no update */
        boss_active();
    }
#if defined(GAME) && BOSS_DEF_COUNT > 0
    if (boss_state >= (LC_ACTIVE << LC_SHIFT) && boss_state < (LC_DYING << LC_SHIFT)) {
        game_boss_contact();                            /* task 29.4: the contact damage of a Boss that is active, stunned or knocked_back (none during a Room_Transition or a pause: the return
                                                         * above); the test keeps the two banked calls (about 200 cycles) out of every frame of a Room with no live Boss */
    }
#endif
}
void boss_on_hit(void)
{
    ++boss_reserve[BRS_HITS];       /* counts the calls for the harness */
    if (boss_reserve[BRS_COUNT]) {
        boss_phase_update();        /* the Phase_Runner on-hit: the phase of the new Health, on the frame of the hit */
    }
}
/* Task 11.3 part F (R32.3, R43.7, R43.8): the defeat position is kept for a Reward_Position of 0xFFFF, then item_room_load of the Room creates the reward when its Collected_Flag is clear. item_room_load
 * removes any flagged entry first, so a reward that exists is not made twice. A full pool or pending list is retried by item_frame (item_retry). */
void __fastcall__ boss_reward_hook(unsigned char def)
{
    (void)def;
#ifdef ITEMS
    item_boss_defeat();
#endif
}
void boss_defeat(void)
{
    if (boss_state) {
        boss_state = 0;                                 /* despawned (R31.14) */
        flag_set(boss_flag_idx);
#ifdef FLOW
        sv_req = SV_BOSS;                               /* task 13A.5 part B: flow_frame writes a Save_Record (the flag is in it); task 15F.4: save_request drops it for a Boss without `save_on_defeat` */
#endif
#ifndef SOUND_EVENTS
        ++boss_victory_seq;                             /* the victory sound */
#endif
        SOUND_EVENT(AEV_BOSS_DEFEAT);                   /* task 13.4 part D2 (R46.1): the Boss defeat effect, priority 6; under -D SOUND_EVENTS it replaces boss_victory_seq (part E: nothing reads the counter there) */
        tr_sealed = 0;                                  /* the exits open */
        boss_seen &= (unsigned char)~BS_CARD;
#ifndef SOUND_EVENTS
        boss_mu_req = BM_STOP;                          /* the Boss music stops, the Area music is restored */
        ++boss_mu_seq;
#endif
        boss_mu_req = BM_AREA;                          /* task 13.4 part E: with the Sound_Engine one request, BM_AREA: a song start replaces the Boss song, and a consumer that reads boss_mu_seq once a frame would see only the last of two writes */
        ++boss_mu_seq;
#if !defined(COMBAT)                              /* task 14.1: a ROM with -D COMBAT fires the Boss's enemy_defeated at the killing hit (combat.s hk_boss_defeated, bank 0); this despawn site is for the ROMs without it, so that it never fires twice */
        HOOK_FIRE(HK_ENEMY_DEFEATED, ENEMY_COUNT, 0x80 | boss_def, 0);   /* task 13.6: the Boss_Slot (the index after the pool) and the Boss id with the high bit set; before the reward's item_collected */
#endif
        boss_reward_hook(boss_def);                     /* once: the slot is free from here on */
    }
}
/* room_load calls this once per load, after the Room is mapped (rload.c, task 11.1 part D). The Boss section of the blob (header byte 34 to 35 is its offset, 36 to 37 the map's) is 6 bytes: Boss definition,
 * x, y, Defeated_Flag index. A Boss Room with the flag clear gets a new Boss at full Health and sealed exits; with the flag set nothing is created and the exits are open (R32.4, R32.5). A load always starts
 * from a free slot, so a death in the fight leaves the flag clear and the next load recreates the Boss (R32.6). */
void boss_room_load(unsigned char index)
{
    const unsigned char *blob;
    const unsigned char *b;
    unsigned int at;
    boss_state = 0;
    tr_sealed = 0;
    boss_seen &= (unsigned char)~BS_CARD;
    blob = (const unsigned char *)((unsigned int)room_dir[(unsigned int)index * 3 + 1] | ((unsigned int)room_dir[(unsigned int)index * 3 + 2] << 8));
    at = (unsigned int)blob[34] | ((unsigned int)blob[35] << 8);
    if (((unsigned int)blob[36] | ((unsigned int)blob[37] << 8)) - at < BOSS_SECTION_SIZE) {
        return;
    }
    b = blob + at;
    if (flag_get(b[5])) {
        return;
    }
    if (boss_spawn(b[0], (unsigned int)b[1] | ((unsigned int)b[2] << 8), (unsigned int)b[3] | ((unsigned int)b[4] << 8), b[5]) != 1) {
        return;
    }
    tr_sealed = 1;
    boss_mu_req = BM_BOSS;
    boss_mu_song = boss_table[1 + b[0] * BR_SIZE + BR_MUSIC];
    ++boss_mu_seq;
    if (boss_card_seen(b[5])) {
        boss_timer = 0;
        boss_state = LC_ACTIVE << LC_SHIFT;             /* not the first entry: no title card, the Boss is active at once */
    } else {
        boss_card_mark(b[5]);
        boss_seen |= BS_CARD;                 /* BS_CARD: the title card (text BR_CARD of the table) is on screen for boss_timer frames; task 13 or later draws it */
    }
}
#pragma code-name(pop)
#endif /* BOSS */
