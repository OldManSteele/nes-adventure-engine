/* The Collected_Flags (task 11.3 part B) and the Items pool (part C). Built and linked only with -D ITEMS; code in bank 6. Header: engine/include/item.h (the layout of the pool).
 * item_frame is assembler (item_a.s). The pool variables are ordinary RAM (BSS, the Items zero-page move after task 11.4): 98 bytes here and 22 of scratch in item_a.s; no zero page of their own. The boot clears RAM to 0, which reads as
 * six live entries of Item 0: item_new_game (called by boss_new_game) empties the pool, so a game calls it first. */
#ifdef ITEMS
#define IN_BANK6
#include "item.h"
#include "hooks.h"              /* task 13.6: HOOK_FIRE is ((void)0) without -D HOOKS */
#ifdef GATES
#include "collide.h"
#endif
#include "physics.h"
#include "weapon.h"
#ifdef COMBAT
#include "enemy.h"
#endif
#ifdef BOSS
#include "boss.h"
#endif
#include "config_generated.h"
#include "sound.h"              /* task 13.4 part D2: SOUND_EVENT(id) is ((void)0) without -D SOUND_EVENTS, so a ROM without the Sound_Engine keeps its bytes */
#ifdef SOUND_EVENTS
#include "audio_events.h"
extern const unsigned char item_jingle[];       /* sound.inc (audio_events.inc): the jingle song of each Item, 0xFF none (decision 5; one byte per Item, in the Items' name order like item_table) */
#endif
#ifdef FLOW
#include "flow.h"
#if defined(SAVE_ITEM) && defined(FLOW)
#include "fade.h"         /* task 15F.4 (R52.12): sv_req, set when an Item with save_on_collect is collected */
#endif
#endif
#ifndef START_MAX_HEALTH
#error "item.c needs START_MAX_HEALTH in config_generated.h (starting_state.yaml max_health)"
#endif
#ifndef START_LIVES
#define START_LIVES 3           /* starting_state.yaml has no lives yet (R40.1 names it): the Player of task 12 sets it */
#endif
#define IE_RESTORE      0       /* item_table effects (items.py) */
#define IE_TEMP         1
#define IE_AMMO         2
#define IE_RAISE        3
#define IE_ABILITY      4
#define IE_LIFE         5
#define IE_UPGRADE      6       /* task 13A.3: upgrade_main_weapon, r[2] is the weapon_table row of the replacement Main_Weapon */
#define IE_MANA         7       /* task 28.6 (R56.6): refill the Mana by r[1], capped at the maximum */
#define IE_RAISE_MANA   8       /* task 28.6 (R56.6): raise the Mana maximum by r[1], at most 255 (the Build_Tool keeps max + raises within 255, R39.9) */
#define IR_ROW          6
#define W_ROW           20      /* weapon_table row (weapons.py) */
#define W_ABILITY       3
#define W_AMMO_MAX      18
extern const unsigned char room_dir[];
#ifdef GATES
#ifdef WEAK
#include "save_record.h"        /* task 29 part C4: OV_ENTRIES = the most override regions in one Room of the game (Build_Tool), so ov_list is OV_ENTRIES * 7 bytes */
#else
#define OV_ENTRIES 4
#endif
extern unsigned char ov_list[OV_ENTRIES * 7];       /* the override list (collide.s): 4 entries (OV_ENTRIES under -D WEAK) of x, y, w, h (Metatiles), replacement Metatile, Ability id (0xFF unused), state */
#define OV_SIZE 7
#ifdef WORLD
extern unsigned char tr_gates;         /* world.s */
#else
unsigned char tr_gates;                 /* the boss probe ROM has no world.s: the input of the locked Doorway and Door test is a plain byte here (world.s owns it in a ROM with WORLD) */
#endif
#endif
#pragma code-name(push, "BANK6")
#ifdef SOUND_EVENTS
/* Task 13.4 part D2 (R46.1, R46.5): the sound of an Item collection: the event `ev` (item collection, extra life or Ability acquisition) and, with the jingles (-D SOUND_JINGLES), the Item's own
 * jingle (the `jingle` of items.yaml) over the music, after which the Area song restarts. The Item index is below item_table[0], so it is below the length of item_jingle. */
static void item_sound(unsigned char item, unsigned char ev)
{
    SOUND_EVENT(ev);
#ifdef SOUND_JINGLES
    if (item_jingle[item] != 0xFF) {
        sound_jingle(item_jingle[item]);
    }
#else
    (void)item;                         /* task 13.4 part E: a ROM with the events only (the flow music ROM) has no jingles */
#endif
}
#endif
#if defined(GATES) || defined(GAME)       /* task 14.2 part A: the game ROM shows the Ability message and plays the jingle with or without an Ability_Gate; the other ROMs only under -D GATES (their bytes stay) */
#ifdef MESSAGES
#include "message.h"
#include "message_text.h"
#endif
/* Hook points (task 11.4 part D), empty until their tasks: 13.5 draws the full-screen acquisition message and freezes the game in ability_message (R39.4), 13.4 plays the pickup jingle in
 * ability_jingle; the blocked sound (R11.25) is gate_blocked below. gate_redraw (part D) is the picture of a gate that changes: stream.s in a ROM with world.s. */
#ifdef MESSAGES
#if defined(GAME) && defined(ENV)
extern unsigned char env_pal;           /* env.c (BSS in the game ROM) */
/* Task 15 part B6: message.c ends by writing the Area's lit palettes. In a dark Room without the key item that left the Room lit while env_pal still said 1 (dimmed set on the PPU), so env_frame never dimmed it again; env_pal = 0 makes the next env_frame write the dimmed set (one lit frame at most). */
#ifdef POPUP
static void __fastcall__ ability_message(unsigned char id) { popup_ability(id); }      /* task 15A.2: the popup (bank 7) is called from here, one banked call less on the hardware stack than through message.c; it writes no palette, so env_pal stays true (a 0 here would leave a dark Room dimmed after the Lantern) */
#else
static void __fastcall__ ability_message(unsigned char id) { message_ability(id); env_pal = 0; }
#endif
#else
#ifdef POPUP
static void __fastcall__ ability_message(unsigned char id) { popup_ability(id); }        /* task 15A.2 */
#else
static void __fastcall__ ability_message(unsigned char id) { message_ability(id); }       /* task 13.5 part F (R39.4, R22.8, R22.10): the full-screen message of message.c, the Player frozen for its time */
#endif
#endif
#else
static void __fastcall__ ability_message(unsigned char id) { (void)id; }
#endif
#ifdef SOUND_EVENTS
static void __fastcall__ ability_jingle(unsigned char item) { item_sound(item, AEV_ABILITY_ACQUIRED); }       /* task 13.4 part D2: the Ability effect and the Item's jingle */
#else
static void __fastcall__ ability_jingle(unsigned char item) { (void)item; }
#endif
#endif
#ifdef GATES
#ifdef WORLD
#ifdef MESSAGES
#ifdef GAME
#pragma wrapped-call(push, call_bank, 8)              /* task 14.2 part B2: the game ROM's code bank 0 is full; stream.s puts gate_redraw in code bank 8 */
#else
#pragma wrapped-call(push, call_bank, 0)              /* task 13.5 part D: stream.s puts gate_redraw in code bank 0 (the fixed code area is full) */
#endif
void __fastcall__ gate_redraw(unsigned char g);
#pragma wrapped-call(pop)
#else
void __fastcall__ gate_redraw(unsigned char g);       /* stream.s (fixed bank, task 11.4 part D): the visible cells of gate g drawn again through the PPU queue */
#endif
extern unsigned char gate_room;                       /* stream.s: the Room that ov_list was filled for; the builders draw its open gates open */
extern unsigned char rl_index;
#else
static void __fastcall__ gate_redraw(unsigned char g) { (void)g; }       /* the boss probe ROM has no world.s and no Streaming of a Room of its own: the hook stays empty */
#endif
/* R11.25 hook, called by gate_blocked (the caller of triggers_test calls it when the answer is TR_LOCKED): the blocked sound, the event AEV_BLOCKED (task 13.4 part D2) under -D SOUND_EVENTS, empty otherwise. A locked Door shows no message and changes no HUD row (task 13A.11). */
static void blocked_sound(void) { SOUND_EVENT(AEV_BLOCKED); }    /* task 13.4 part D2 (R11.25, decision 3): empty without -D SOUND_EVENTS */
void gate_blocked(void)
{
    blocked_sound();
}
#endif
unsigned char item_id[ITEM_SLOTS];
unsigned char item_fl[ITEM_SLOTS];
unsigned char item_cf[ITEM_SLOTS];
unsigned char item_xlo[ITEM_SLOTS];
unsigned char item_xhi[ITEM_SLOTS];
unsigned char item_ylo[ITEM_SLOTS];
unsigned char item_yhi[ITEM_SLOTS];
unsigned char item_ord[ITEM_SLOTS];
unsigned char item_tlo[ITEM_SLOTS];
unsigned char item_thi[ITEM_SLOTS];
unsigned char item_seq;
unsigned char pend_id[PEND_SLOTS];      /* the pending Protected_Items (R42.15): item id, ITEM_NONE = free */
unsigned char pend_fl[PEND_SLOTS];
unsigned char pend_cf[PEND_SLOTS];
unsigned char pend_xlo[PEND_SLOTS];
unsigned char pend_xhi[PEND_SLOTS];
unsigned char pend_ylo[PEND_SLOTS];
unsigned char pend_yhi[PEND_SLOTS];
unsigned char player_health_max;
unsigned char lives;
unsigned char item_retry;               /* 1: a Placed_Item or reward could not be kept pending (4 slots full); item_frame runs item_room_load(item_room) again (part F) */
unsigned char item_room;                /* the Room of the last item_room_load */
unsigned char item_defroom;             /* the Room of the last Boss defeat (ITEM_NONE none), with the defeat position: Reward_Position 0xFFFF (R43.4, R43.5) */
unsigned int item_defx;
unsigned int item_defy;
#ifdef BOSS_SPRITES
const unsigned int item_blink = DROP_BLINK;       /* read by item_a.s and by oam_build.s (code bank 4): in the fixed bank in the boss sprite ROM (task 13.3 part E2) */
#else
#pragma rodata-name(push, "BANK6")
const unsigned int item_blink = DROP_BLINK;       /* read by item_a.s */
#pragma rodata-name(pop)
#endif
unsigned char collected_flags[COLLECTED_BYTES];
unsigned char __fastcall__ cflag_get(unsigned char index)
{
    return (collected_flags[index >> 3] >> (index & 7)) & 1;
}
void __fastcall__ cflag_set(unsigned char index)
{
    collected_flags[index >> 3] |= (unsigned char)(1 << (index & 7));
}
void cflag_clear_all(void)
{
    unsigned char i;
    for (i = 0; i < COLLECTED_BYTES; ++i) {
        collected_flags[i] = 0;
    }
}
void item_new_game(void)
{
    unsigned char i;
    cflag_clear_all();
    for (i = 0; i < ITEM_SLOTS; ++i) {
        item_id[i] = ITEM_NONE;
    }
    item_seq = 0;
    item_pending_clear();
    item_retry = 0;
    item_defroom = ITEM_NONE;
    player_health_max = START_MAX_HEALTH;
    lives = START_LIVES;
#ifdef GATES
#ifdef WEAK
    for (i = 0; i < ABILITY_BYTES; ++i) {       /* task 29 part C3 (R63): the weak wall flags (the bits 16 and up) close again with the Abilities */
        ability_mask[i] = 0;
    }
#else
    ability_mask[0] = ability_mask[1] = 0;      /* Q7: a new game starts with no Ability (the Starting_State set is task 12's); the gates lock again at the next Room load. Under GATES so a ROM without gates keeps its bytes */
#endif
    tr_gates = 0;
#endif
}
/* Drop_Eviction (R42.11 to R42.15). One entry is one OAM entry (item_a.s draws the first Sprite), so `sprites` OAM entries are `sprites` free pool entries. Free entries plus Evictable_Drops (IF_EXPIRE)
 * fewer than `sprites`: refuse, nothing removed (R42.13, R42.15). Else remove the Evictable_Drop with the earliest spawn order until `sprites` entries are free (R42.11, R42.14). The age is
 * item_seq - item_ord (mod 256), the largest age is the earliest. Protected_Items (no IF_EXPIRE) are never removed (R42.14). Enemy_Placements are not touched (R42.17).
 * `protected` only tells the caller's consequence (a Drop is dropped, a Protected_Item stays pending); the removal rule is the same. Returns 1 when `sprites` entries are free. */
unsigned char item_make_room(unsigned char sprites, unsigned char protected)
{
    unsigned char s, best, age, bestage, free = 0, evict = 0;
    (void)protected;
    for (s = 0; s < ITEM_SLOTS; ++s) {
        if (item_id[s] == ITEM_NONE) {
            ++free;
        } else if (item_fl[s] & IF_EXPIRE) {
            ++evict;
        }
    }
    if (free >= sprites) {
        return 1;
    }
    if ((unsigned char)(free + evict) < sprites) {
        return 0;
    }
    while (free < sprites) {
        best = ITEM_NONE;
        bestage = 0;
        for (s = 0; s < ITEM_SLOTS; ++s) {
            if (item_id[s] != ITEM_NONE && (item_fl[s] & IF_EXPIRE)) {
                age = (unsigned char)(item_seq - item_ord[s]);
                if (best == ITEM_NONE || age > bestage) {
                    best = s;
                    bestage = age;
                }
            }
        }
        item_id[best] = ITEM_NONE;
        ++free;
    }
    return 1;
}
/* Fill the entry `s` (free, from item_make_room). */
static unsigned char place(unsigned char s, unsigned char item, unsigned int x, unsigned int y, unsigned char flags, unsigned char cf, unsigned int t)
{
    item_id[s] = item;
    item_fl[s] = flags;
    item_cf[s] = cf;
    item_xlo[s] = (unsigned char)x;
    item_xhi[s] = (unsigned char)(x >> 8);
    item_ylo[s] = (unsigned char)y;
    item_yhi[s] = (unsigned char)(y >> 8);
    item_ord[s] = item_seq++;
    item_tlo[s] = (unsigned char)t;
    item_thi[s] = (unsigned char)(t >> 8);
    return s;
}
static unsigned char first_free(void)
{
    unsigned char s;
    for (s = 0; s < ITEM_SLOTS; ++s) {
        if (item_id[s] == ITEM_NONE) {
            break;
        }
    }
    return s;
}
void item_pending_clear(void)
{
    unsigned char i;
    for (i = 0; i < PEND_SLOTS; ++i) {
        pend_id[i] = ITEM_NONE;
    }
}
/* Called by item_frame after the expiry of the frame and before the OAM build (R42.15, R42.16): each pending Protected_Item is created when room can be made. */
void item_pending_retry(void)
{
    unsigned char i, s;
    if (item_retry) {                   /* part F: a flagged Item found the pending slots full; the Room load is idempotent (R43.15) */
        item_retry = 0;
        item_room_load(item_room);
    }
    for (i = 0; i < PEND_SLOTS; ++i) {
        if (pend_id[i] != ITEM_NONE && item_make_room(1, 1)) {
            s = first_free();
            place(s, pend_id[i], pend_xlo[i] | (unsigned int)pend_xhi[i] << 8, pend_ylo[i] | (unsigned int)pend_yhi[i] << 8, pend_fl[i], pend_cf[i], 0);
            pend_id[i] = ITEM_NONE;
        }
    }
}
unsigned char item_create_cf(unsigned char item, unsigned int x, unsigned int y, unsigned char flags, unsigned char cf)
{
    unsigned char s, prot;
    unsigned int t = 0;
    if (item >= item_table[0]) {
        return ITEM_NONE;
    }
    prot = !(flags & IF_DROP) || (flags & IF_PROTECTED) || (item_table[1 + item * IR_ROW + 5] & 1);
    flags &= (unsigned char)~IF_EXPIRE;
    if ((flags & IF_DROP) && !prot) {
        flags |= IF_EXPIRE;             /* R41.3, R41.4: only an Evictable_Drop expires */
        t = DROP_LIFETIME;
    }
    if (!item_make_room(1, prot)) {
        if (prot) {                     /* R42.15: stays pending, retried each frame */
            for (s = 0; s < PEND_SLOTS; ++s) {
                if (pend_id[s] == ITEM_NONE) {
                    pend_id[s] = item;
                    pend_fl[s] = flags;
                    pend_cf[s] = cf;
                    pend_xlo[s] = (unsigned char)x;
                    pend_xhi[s] = (unsigned char)(x >> 8);
                    pend_ylo[s] = (unsigned char)y;
                    pend_yhi[s] = (unsigned char)(y >> 8);
                    break;
                }
            }
            if (s == PEND_SLOTS && (flags & IF_FLAGGED)) {
                item_retry = 1;         /* all slots full: not lost, item_room_load runs again from item_frame */
            }
        }
        return ITEM_NONE;               /* a refused Drop takes no entry (R42.13) */
    }
    return place(first_free(), item, x, y, flags, cf, t);
}
unsigned char item_create(unsigned char item, unsigned int x, unsigned int y, unsigned char flags)
{
    return item_create_cf(item, x, y, flags, ITEM_NONE);
}
/* R40.4: add `amount` to the Item_Ammo of the Special_Item in weapon_table row `row`, capped at its maximum. The Special_Item rows follow the Main_Weapon rows (the first row with an Ability). */
static void ammo_add(unsigned char row, unsigned char amount)
{
    const unsigned char *p = weapon_table + 1;
    unsigned char n = weapon_table[0];
    unsigned char first = 0;
    unsigned int v;
    unsigned char max;
    while (first < n && p[W_ABILITY] == 0xFF) {
        ++first;
        p += W_ROW;
    }
    if (row < first || row >= n || (unsigned char)(row - first) >= SPECIAL_MAX) {
        return;
    }
    max = weapon_table[1 + row * W_ROW + W_AMMO_MAX];
    v = (unsigned int)wpn_ammo[row - first] + amount;
    wpn_ammo[row - first] = v > max ? max : (unsigned char)v;
}
#ifdef GATES
/* Task 11.4 part C (R39.5, R39.6, R11.11, R11.25): gate g is entry g of ov_list. tr_gates bit g is set while the Ability of gate g is missing (world.s reads it for a guarded Doorway and Door: a locked
 * Doorway starts no Room_Transition, a locked Door answers TR_LOCKED). Entry byte 6 is the state the picture shows (0 locked, 1 open); a change calls gate_redraw. Called by item_room_load and on the
 * frame an Ability is granted. The lookup of collide.s reads ability_mask itself, so collision follows the mask at once. */
#ifdef GAME
/* Task 14.2: the game ROM's copy of the loop with its index and state in static bytes (no pointer on the C stack): a Room load runs gate_update twice. Same behaviour; the other ROMs keep the loop below. */
#ifdef WEAK
/* task 29 part C4 (RAM): gate_update's index, offset and state share the bytes of ov_clear and gate_fill (below): gate_fill calls gate_update only after its loop, and gate_redraw runs no Room load, so the
 * two are never live together (3 bytes; gate_fill also drops gf_x and gf_y, 4 more). The other ROMs keep their statics and bytes. */
static unsigned char ov_i, gf_n;
static const unsigned char *gf_b;
#define gu_g gf_n
#define gu_o ov_i
#define gu_open (((unsigned char *)&gf_b)[0])
#else
static unsigned char gu_g, gu_o, gu_open;
#endif
static const unsigned char gu_bit[4] = { 1, 2, 4, 8 };
void gate_update(void)
{
    for (gu_g = 0, gu_o = 0; gu_g != OV_ENTRIES; ++gu_g, gu_o += OV_SIZE) {
        if (ov_list[gu_o + 5] == 0xFF) {
            tr_gates &= (unsigned char)~gu_bit[gu_g];
            continue;
        }
        gu_open = ability_has(ov_list[gu_o + 5]);
        if (gu_open) {
            tr_gates &= (unsigned char)~gu_bit[gu_g];
        } else {
            tr_gates |= gu_bit[gu_g];
        }
        if (gu_open != ov_list[gu_o + 6]) {
            ov_list[gu_o + 6] = gu_open;
            gate_redraw(gu_g);
        }
    }
}
#else
void gate_update(void)
{
    unsigned char *e = ov_list;
    unsigned char g, open;
    for (g = 0; g < OV_ENTRIES; ++g, e += OV_SIZE) {
        if (e[5] == 0xFF) {
            tr_gates &= (unsigned char)~(1 << g);
            continue;
        }
        open = ability_has(e[5]);
        if (open) {
            tr_gates &= (unsigned char)~(1 << g);
        } else {
            tr_gates |= (unsigned char)(1 << g);
        }
        if (open != e[6]) {
            e[6] = open;
            gate_redraw(g);
        }
    }
}
#endif
#endif
void __fastcall__ item_apply(unsigned char item)
{
    const unsigned char *r = item_table + 1 + item * IR_ROW;
    unsigned int v;
    if (item >= item_table[0]) {
        return;
    }
    switch (r[0]) {
    case IE_RESTORE:                    /* R40.3 */
        v = (unsigned int)ph_health + r[1];
        if (v > player_health_max) {
            v = player_health_max;
        }
        if (v > ph_health) {
            ph_health = (unsigned char)v;
        }
        break;
    case IE_TEMP:                       /* R40.4, R23.28 */
        wpn_pickup_temp(r[2], r[1]);
        break;
    case IE_AMMO:
        ammo_add(r[2], r[1]);
        break;
#ifdef MANA
    case IE_MANA:
        v = (unsigned int)wpn_mana + r[1];
        wpn_mana = v > wpn_mana_max ? wpn_mana_max : (unsigned char)v;
        break;
    case IE_RAISE_MANA:
        v = (unsigned int)wpn_mana_max + r[1];
        wpn_mana_max = v > 255 ? 255 : (unsigned char)v;
        break;
#endif
    case IE_RAISE:                      /* R40.5, R40.9: the Build_Tool keeps max + raises within 255; the cap is the byte's own */
        v = (unsigned int)player_health_max + r[1];
        player_health_max = v > 255 ? 255 : (unsigned char)v;
        break;
    case IE_ABILITY:                    /* R39.4, R43.8: the mask bit, the HUD icon (ability_grant under -D HUD) and the gate state change in the frame of collection */
        ability_grant(r[1]);
#ifdef GATES
        gate_update();
#endif
#if defined(GATES) || defined(GAME)
        ability_message(r[1]);
        ability_jingle(item);
#elif defined(SOUND_EVENTS)
        item_sound(item, AEV_ABILITY_ACQUIRED);     /* a ROM with Abilities but no gates (the boss sprite ROM) */
#endif
        break;
    case IE_LIFE:
        v = (unsigned int)lives + r[1];
#ifdef FLOW
        lives = v > FLOW_LIVES_CAP ? FLOW_LIVES_CAP : (unsigned char)v;      /* task 12.4 (R51.7, R51.9): lives are capped at 9 */
#else
        lives = v > 255 ? 255 : (unsigned char)v;
#endif
        break;
    case IE_UPGRADE:                    /* task 13A.3: the Main_Weapon is replaced for good; wpn_death, a Checkpoint respawn and CONTINUE leave wpn_main alone, only wpn_new_game sets it */
        wpn_main = r[2];
        break;
    }
#ifdef SOUND_EVENTS
    if (r[0] == IE_LIFE) {                      /* task 13.4 part D2 (R46.1): the extra life event, the Ability event is in its case, every other Item is an Item collection */
        item_sound(item, AEV_EXTRA_LIFE);
    } else if (r[0] != IE_ABILITY) {
        item_sound(item, AEV_ITEM_COLLECT);
    }
#endif
#ifdef HOOKS
    HOOK_FIRE(HK_ITEM_COLLECTED, item, r[0], 0);    /* task 13.6: once per collected Item, after its effect; an Ability Item then fires ability_acquired (hooks.h order rules) */
    if (r[0] == IE_ABILITY) {
        HOOK_FIRE(HK_ABILITY_ACQUIRED, r[1], 0, 0);
    }
#endif
#if defined(SAVE_ITEM) && defined(FLOW)
    if (r[5] & 2) {
        sv_req = SV_STAND;              /* task 15F.4 (R52.12): the Item's `save_on_collect`: flow_frame writes a Save_Record on the next pass, after the effect */
    }
#endif
}
void __fastcall__ item_collect(unsigned char slot)
{
    unsigned char id = item_id[slot];
    item_id[slot] = ITEM_NONE;
    if (item_fl[slot] & IF_FLAGGED) {
        cflag_set(item_cf[slot]);       /* R43.8: the flag and the effect on the frame of collection */
    }
    item_apply(id);
}
#ifdef GATES
#ifdef GAME
/* Task 14.2: the game ROM clears the list with an index in a static byte (absolute,y stores, about 600 cycles) instead of the pointer on the C stack below (about 2,000 cycles a call; a Room load
 * calls it three times, which put the New Game Room load during the fade over one NMI interval). The other ROMs keep the loop below, so their bytes stay. */
#ifndef WEAK
static unsigned char ov_i;
#endif
static void ov_clear(void)
{
    for (ov_i = 0; ov_i != OV_ENTRIES * OV_SIZE; ++ov_i) {
        ov_list[ov_i] = 0;
    }
#ifdef WEAK
    for (ov_i = 5; ov_i < OV_ENTRIES * OV_SIZE; ov_i += OV_SIZE) {
        ov_list[ov_i] = 0xFF;           /* unused entries */
    }
#else
    ov_list[5] = ov_list[5 + OV_SIZE] = ov_list[5 + 2 * OV_SIZE] = ov_list[5 + 3 * OV_SIZE] = 0xFF;     /* unused entries */
#endif
}
#else
static void ov_clear(void)
{
    unsigned char *e;
    for (e = ov_list; e != ov_list + OV_ENTRIES * OV_SIZE; e += OV_SIZE) {
        e[0] = e[1] = e[2] = e[3] = e[4] = e[6] = 0;
        e[5] = 0xFF;                    /* unused entry */
    }
}
#endif
#endif
#ifdef GATES
/* The override list of the Room whose blob is `blob` (in the data window): gates section (header word at 30, count at byte 17): ability u8, x, y, w, h u16 (pixels), guard count u8, 2 bytes per
 * guard. Entry byte 6 starts as the state that the picture of a freshly drawn Room shows (task 11.4 part D: the builders of stream.s draw an open gate open), so gate_update then only sets tr_gates
 * and no redraw is queued at a Room load. */
#ifdef GAME
/* Task 14.2: the game ROM's copy with its pointer, coordinates and counters in static variables (a Room load fills the list twice: gate_room_open and item_room_load). Same entries. */
#ifndef WEAK
static const unsigned char *gf_b;
static unsigned int gf_x, gf_y;
static unsigned char gf_n;
#endif
static void gate_fill(const unsigned char *blob)
{
    gf_b = blob + ((unsigned int)blob[30] | ((unsigned int)blob[31] << 8));
    gf_n = blob[17];
    if (gf_n > OV_ENTRIES) {
        gf_n = OV_ENTRIES;
    }
    ov_clear();
    for (ov_i = 0; gf_n != 0; --gf_n, ov_i += OV_SIZE) {
#ifdef WEAK
        /* task 29 part C4 (RAM): the same entry without the 16-bit gf_x and gf_y: x >> 4 is (low >> 4) | (high << 4) in a byte, and ((x + w - 1) >> 4) - (x >> 4) is ((x & 15) + w - 1) >> 4 */
        ov_list[ov_i] = (unsigned char)((gf_b[1] >> 4) | (gf_b[2] << 4));
        ov_list[ov_i + 1] = (unsigned char)((gf_b[3] >> 4) | (gf_b[4] << 4));
        ov_list[ov_i + 2] = (unsigned char)((((unsigned int)(gf_b[1] & 15) + ((unsigned int)gf_b[5] | ((unsigned int)gf_b[6] << 8)) - 1) >> 4) + 1);
        ov_list[ov_i + 3] = (unsigned char)((((unsigned int)(gf_b[3] & 15) + ((unsigned int)gf_b[7] | ((unsigned int)gf_b[8] << 8)) - 1) >> 4) + 1);
#else
        gf_x = (unsigned int)gf_b[1] | ((unsigned int)gf_b[2] << 8);
        gf_y = (unsigned int)gf_b[3] | ((unsigned int)gf_b[4] << 8);
        ov_list[ov_i] = (unsigned char)(gf_x >> 4);
        ov_list[ov_i + 1] = (unsigned char)(gf_y >> 4);
        ov_list[ov_i + 2] = (unsigned char)(((gf_x + ((unsigned int)gf_b[5] | ((unsigned int)gf_b[6] << 8)) - 1) >> 4) - (gf_x >> 4) + 1);
        ov_list[ov_i + 3] = (unsigned char)(((gf_y + ((unsigned int)gf_b[7] | ((unsigned int)gf_b[8] << 8)) - 1) >> 4) - (gf_y >> 4) + 1);
#endif
#ifdef WEAK
        ov_list[ov_i + 4] = gf_b[0] >= WEAK_ID_BASE ? weak_to[gf_b[0] - WEAK_ID_BASE] : 0;      /* task 29 part C3 (R63): a weak region shows its `broken_to` Metatile once broken */
#else
        ov_list[ov_i + 4] = 0;          /* the replacement is Metatile 0, empty (the Build_Tool checks it) */
#endif
        ov_list[ov_i + 5] = gf_b[0];
        ov_list[ov_i + 6] = ability_has(gf_b[0]);
        gf_b += 10 + 2 * gf_b[9];
    }
    gate_update();                      /* tr_gates of every gate of the new Room (R39.5, R39.6) */
}
#else
static void gate_fill(const unsigned char *blob)
{
    const unsigned char *b = blob + ((unsigned int)blob[30] | ((unsigned int)blob[31] << 8));
    unsigned char *e = ov_list;
    unsigned char i;
    ov_clear();
    for (i = 0; i < blob[17] && i < OV_ENTRIES; ++i, e += OV_SIZE) {
        unsigned int x = (unsigned int)b[1] | ((unsigned int)b[2] << 8);
        unsigned int y = (unsigned int)b[3] | ((unsigned int)b[4] << 8);
        unsigned int w = (unsigned int)b[5] | ((unsigned int)b[6] << 8);
        unsigned int h = (unsigned int)b[7] | ((unsigned int)b[8] << 8);
        e[0] = (unsigned char)(x >> 4);
        e[1] = (unsigned char)(y >> 4);
        e[2] = (unsigned char)(((x + w - 1) >> 4) - (x >> 4) + 1);
        e[3] = (unsigned char)(((y + h - 1) >> 4) - (y >> 4) + 1);
        e[4] = 0;                       /* the replacement is Metatile 0, empty (the Build_Tool checks it) */
        e[5] = b[0];
        e[6] = ability_has(b[0]);
        b += 10 + 2 * b[9];
    }
    gate_update();                      /* tr_gates of every gate of the new Room (R39.5, R39.6) */
}
#endif
#ifdef WORLD
/* Task 11.4 part D: the override list of the Room that was just opened (rl_index, its blob in the data window), before it is drawn (room_load) or streamed in (room_open_for_transition, which the
 * Transition_Scroll and the fade call), so that the builders draw its open gates open. item_room_load fills it again after item_room_unload has cleared it. */
void gate_room_open(void)
{
    gate_fill((const unsigned char *)((unsigned int)room_dir[(unsigned int)rl_index * 3 + 1] | ((unsigned int)room_dir[(unsigned int)rl_index * 3 + 2] << 8)));
    gate_room = rl_index;
}
#endif
#endif
/* Task 11.3 part F (R43.2, R43.5, R43.15). Called by room_load, the Transition_Scroll arrival and the fade's open_destination after boss_room_load. Items section of the blob: header byte 16 = count, header word at 28 = offset;
 * 6 bytes each: Item, x, y (16 bit), Collected_Flag index. Idempotent: every flagged entry and pending Item is removed first, so N loads leave one instance. A Placed_Item whose flag is clear is created as a
 * Protected_Item. Boss section of 12 bytes (6 + reward Item, reward flag, Reward_Position x, y): with the Defeated_Flag set and the reward flag clear the reward is created at the Reward_Position, 0xFFFF being the
 * defeat position (item_defx/y when the Boss was defeated in this Room this session) else the Boss position of the blob. */
void __fastcall__ item_room_load(unsigned char index)
{
    const unsigned char *blob;
    const unsigned char *b;
    unsigned int at, end;
    unsigned char i, n;
    item_room = index;
    for (i = 0; i < ITEM_SLOTS; ++i) {
        if (item_id[i] != ITEM_NONE && (item_fl[i] & IF_FLAGGED)) {
            item_id[i] = ITEM_NONE;
        }
    }
    for (i = 0; i < PEND_SLOTS; ++i) {
        if (pend_id[i] != ITEM_NONE && (pend_fl[i] & IF_FLAGGED)) {
            pend_id[i] = ITEM_NONE;
        }
    }
    blob = (const unsigned char *)((unsigned int)room_dir[(unsigned int)index * 3 + 1] | ((unsigned int)room_dir[(unsigned int)index * 3 + 2] << 8));
#ifdef GATES
#if defined(GAME) && defined(WORLD)
    if (gate_room != index) {           /* task 14.2: in the game ROM the Room was opened (gate_room_open) just before this call and item_room_unload kept its list; gate_update keeps it current */
        gate_fill(blob);
        gate_room = index;
    }
#else
    gate_fill(blob);
#ifdef WORLD
    gate_room = index;
#endif
#endif
#endif
    n = blob[16];
    b = blob + ((unsigned int)blob[28] | ((unsigned int)blob[29] << 8));
    for (i = 0; i < n; ++i, b += 6) {
        if (!cflag_get(b[5])) {
            item_create_cf(b[0], (unsigned int)b[1] | ((unsigned int)b[2] << 8), (unsigned int)b[3] | ((unsigned int)b[4] << 8), IF_PROTECTED | IF_FLAGGED, b[5]);
        }
    }
#ifdef BOSS
    at = (unsigned int)blob[34] | ((unsigned int)blob[35] << 8);
    end = (unsigned int)blob[36] | ((unsigned int)blob[37] << 8);
    if (end - at >= BOSS_SECTION_SIZE + 6) {
        b = blob + at;
        if (flag_get(b[5]) && !cflag_get(b[7])) {
            unsigned int x = (unsigned int)b[8] | ((unsigned int)b[9] << 8);
            unsigned int y = (unsigned int)b[10] | ((unsigned int)b[11] << 8);
            if (x == 0xFFFF && y == 0xFFFF) {
                if (item_defroom == index) {
                    x = item_defx;
                    y = item_defy;
                } else {
                    x = (unsigned int)b[1] | ((unsigned int)b[2] << 8);
                    y = (unsigned int)b[3] | ((unsigned int)b[4] << 8);
                }
            }
            item_create_cf(b[6], x, y, IF_PROTECTED | IF_FLAGGED, b[7]);
        }
    }
#else
    (void)at;
    (void)end;
#endif
}
#ifdef BOSS
extern unsigned char rl_index;
void item_boss_defeat(void)
{
    item_defx = boss_x;
    item_defy = boss_y;
    item_defroom = rl_index;
    item_room_load(rl_index);
}
#endif
#ifdef COMBAT            /* the Enemy pool, Enemy_Random and the probe exist in the combat ROMs only (the --hud ROM has Items but no Enemies) */
/* The Items probe operations 48 to 53 (combat_probe.c lists them), run in bank 6 so that the fixed bank needs one banked-call stub for them, not six. The operation is cp_op; the arguments and the
 * result are the probe's cp_a, cp_b, cp_x, cp_y and cp_r (TESTBSS). Test code only. */
#ifndef WORLD            /* the combined ROM (boss_world) has no combat_probe.c: its tests read the pool and the flags from the symbols (task 11.3 part F) */
extern unsigned char cp_op, cp_a, cp_b, cp_r;
extern unsigned int cp_x, cp_y;
void item_probe_op(void)
{
    switch (cp_op) {
    case 48:
        cp_r = cflag_get(cp_a);
        break;
    case 49:
        cflag_set(cp_a);
        break;
    case 50:
        cflag_clear_all();
        break;
    case 51:
        cp_r = item_create(cp_a, cp_x, cp_y, cp_b);
        break;
    case 52:
        item_apply(cp_a);
        break;
    case 53:
        item_frame();
        break;
#ifdef GATES
    case 54:
        cp_r = props_at(cp_x, cp_y);                    /* task 11.4 part B */
        break;
    case 55:
        for (; cp_a != 0; --cp_a) {
            physics_step(cp_b);
        }
        break;
#endif
    }
}
#endif /* !WORLD */
/* Task 11.3 part E: the Enemy Drop (R42.1, R42.9, R42.10, R42.21). Called by combat.s @kill with the pool entry of the Enemy that was just defeated. enemy_drop_table: 2 bytes an Enemy in enemy_table
 * order, Item id (0xFF none) and the probability in percent; the Boss block rows (definitions from enemy_table[0] up) have none. A probability above 0 always draws one number from Enemy_Random,
 * whatever follows (requires Ability missing, pool refusal): the roll succeeds when (draw * 100) >> 8 < probability, which maps the byte onto 0 to 99 (so 100 always drops, 0 never). The Drop is
 * created at the Enemy's origin with no Collected_Flag; item_create makes room by Drop_Eviction and a refusal (R42.13) takes no entry. A protected effect Drop is kept until collected or the Room
 * unloads (item_room_unload). */
extern const unsigned char enemy_drop_table[];
extern const unsigned char enemy_table[];
void __fastcall__ drop_roll(unsigned char e)
{
    unsigned char def = enemy_def[e], prob, item;
    unsigned int draw;
    if (def >= enemy_table[0]) {
        return;
    }
    item = enemy_drop_table[def * 2];
    prob = enemy_drop_table[def * 2 + 1];
    if (item == ITEM_NONE || prob == 0) {
        return;
    }
    draw = (unsigned int)enemy_random_next() * 100;     /* R42.1, R42.21: drawn even when nothing is created */
    if ((unsigned char)(draw >> 8) >= prob) {
        return;
    }
    if (item >= item_table[0]) {
        return;
    }
    if (item_table[1 + item * IR_ROW + 3] != 0xFF && !ability_has(item_table[1 + item * IR_ROW + 3])) {
        return;                                         /* R42.21: no Drop, the roll was drawn */
    }
    item_create(item, (unsigned int)enemy_xl[e] | ((unsigned int)(enemy_xyhi[e] & 15) << 8), (unsigned int)enemy_yl[e] | ((unsigned int)(enemy_xyhi[e] >> 4) << 8), IF_DROP);
}
/* R42.9, R42.18: a Room unloads (room_enter_enemies, enemy.c): every pool entry (the Drops, the Placed_Items and the reward of the Room) is removed and the pending Protected_Items are dropped,
 * with every Collected_Flag unchanged. */
void item_room_unload(void)
{
    unsigned char i;
#ifdef GATES
#if defined(GAME) && defined(WORLD)
    if (gate_room != rl_index) {        /* task 14.2: every unload of the game ROM follows the open of the new Room (room_load, room_open_for_transition, the fade), whose list is kept, so a Room load fills it once */
        ov_clear();                     /* R35.7: the override list of the old Room (design 5.3) */
        tr_gates = 0;
        gate_room = 0xFF;
    }
#else
    ov_clear();                         /* R35.7: the override list of the old Room (design 5.3) */
    tr_gates = 0;
#ifdef WORLD
    gate_room = 0xFF;                   /* ov_list belongs to no Room until the next gate_room_open or item_room_load */
#endif
#endif
#endif
    for (i = 0; i < ITEM_SLOTS; ++i) {
        item_id[i] = ITEM_NONE;
    }
    item_pending_clear();
    item_retry = 0;
}
#endif /* COMBAT */
#pragma code-name(pop)
#endif
