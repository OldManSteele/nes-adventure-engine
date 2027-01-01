/* The Save_Slot of task 13A.4 part B (R52.1 to R52.5, R52.9; design 5.9; layout and checksum: build_tool/nesbuild/save.py, generated save_record.h). Built and linked only with -D FLOW; code bank 7 (a $8000 code bank of the --flow ROM only: banks 0, 2, 4 and 6 are full). Header: engine/include/save.h.
 * The PRG-RAM is write protected at power on (crt0.s writes $C0 to $A001); a write call enables writing ($80) and protects it again before it returns. No NMI touches it and this code never runs in the NMI. */
#ifdef FLOW
#define IN_BANK7
#include "config_generated.h"
#include "save_record.h"
#include "save.h"
#include "fade.h"
#include "item.h"
#include "physics.h"
#include "weapon.h"
#include "boss.h"
#if defined(SAVE_AREA_OFF) || defined(SAVE_CHECKPOINT_OFF)
#undef ROOM_COUNT                  /* rload.h reads the Room count from room_dir, as in rload.c */
#include "rload.h"
#include "save_points_generated.h"      /* task 15F.4: save_rooms */
#ifdef SAVE_AREA_OFF
#define SAVE_AREA_ENTRY_OFF(a)  ((unsigned char)(((SAVE_AREA_OFF) >> (a)) & 1))
#else
#define SAVE_AREA_ENTRY_OFF(a)  0
#endif
#endif
#if SAVE_SIZE_ABILITIES > ABILITY_BYTES
#error "the Save_Record holds more Ability_Mask bytes than the RAM of the Ability_Mask (the Build_Tool refuses more than 16 Abilities; the weak wall flags add the bytes of -D WEAK)"
#endif
#if SAVE_SIZE_FLAGS - SAVE_COLLECTED_BYTES > DEFEATED_BYTES || SAVE_COLLECTED_BYTES > COLLECTED_BYTES
#error "the Flag_Bitfield of the Save_Record is larger than the RAM flag arrays"
#endif
#if SAVE_SPECIAL_COUNT < SPECIAL_MAX
#define COPY_SPECIAL    SAVE_SPECIAL_COUNT
#else
#define COPY_SPECIAL    SPECIAL_MAX
#endif
#define W_ROW           20      /* weapon_table row (weapons.py), as item.c */
#define W_ABILITY       3
#define W_AMMO_MAX      18
#pragma code-name(push, "BANK7")
#pragma rodata-name(push, "BANK7")
#pragma bss-name(push, "SAVE")
static unsigned char slot[SAVE_SLOT_SIZE];          /* the two Save_Records, at $6000: the only thing in the PRG-RAM */
#pragma bss-name(pop)
#define MMC3_RAM_PROTECT (*(volatile unsigned char *)0xA001)
static unsigned char sv_cur;                        /* the record read as the newer one (0 or 1), 0xFF: none */
unsigned int __fastcall__ save_sum(const unsigned char *r);   /* save_a.s (bank 7): the checksum of save.py over the bytes before the checksum field */
#define sum save_sum
static unsigned char valid(const unsigned char *r)
{
    return sum(r) == ((unsigned int)r[SAVE_OFF_CHECKSUM] | ((unsigned int)r[SAVE_OFF_CHECKSUM + 1] << 8));
}
static unsigned int seq_of(const unsigned char *r)
{
    return (unsigned int)r[SAVE_OFF_SEQ] | ((unsigned int)r[SAVE_OFF_SEQ + 1] << 8);
}
unsigned char save_read_slot(void)
{
    unsigned char a = valid(slot + SAVE_SLOT_A), b = valid(slot + SAVE_SLOT_B);
    unsigned int d;
    sv_cur = 0xFF;
    if (a) {
        sv_cur = 0;
    }
    if (b) {
        if (!a) {
            sv_cur = 1;
        } else {
            d = seq_of(slot + SAVE_SLOT_B) - seq_of(slot + SAVE_SLOT_A);       /* B is newer when it is 1 to 32767 ahead (modulo 65536) */
            if (d != 0 && d < 0x8000) {
                sv_cur = 1;
            }
        }
    }
    return sv_cur != 0xFF;
}
#define put(v) (*p++ = (unsigned char)(v))
void save_write(void)
{
    unsigned char *r, *p, i;
    unsigned int s, c;
    unsigned char first;
    const unsigned char *w;
    unsigned char n;
    save_read_slot();
    r = slot + ((sv_cur == 0) ? SAVE_SLOT_B : SAVE_SLOT_A);         /* the older record, or record 0 when none is valid (sv_cur 0xFF) */
    s = (sv_cur == 0xFF) ? 1 : seq_of(slot + sv_cur * SAVE_RECORD_SIZE) + 1;
    MMC3_RAM_PROTECT = 0x80;                                        /* PRG-RAM enabled and writable */
    p = r;
    put((unsigned char)s);
    put((unsigned char)(s >> 8));
#if SAVE_COLLECTED_BYTES > 0                       /* task 14.1: a game with none (the template) has no loop: cc65 -W error rejects the constant compare */
    for (i = 0; i < SAVE_COLLECTED_BYTES; ++i) {
        put(collected_flags[i]);
    }
#endif
#if SAVE_SIZE_FLAGS - SAVE_COLLECTED_BYTES > 0                       /* task 14.1: a game with none (the template) has no loop: cc65 -W error rejects the constant compare */
    for (i = 0; i < SAVE_SIZE_FLAGS - SAVE_COLLECTED_BYTES; ++i) {
        put(defeated_flags[i]);
    }
#endif
    for (i = 0; i < SAVE_SIZE_ABILITIES; ++i) {
        put(ability_mask[i]);
    }
#if COPY_SPECIAL > 0                       /* task 14.1: a game with none (the template) has no loop: cc65 -W error rejects the constant compare */
    for (i = 0; i < COPY_SPECIAL; ++i) {
        put(wpn_ammo[i]);
    }
#endif
#if SAVE_SPECIAL_COUNT > SPECIAL_MAX                                 /* more Special_Items than the Engine holds (the Build_Tool limits them to 6): their bytes stay 0 */
    for (; i < SAVE_SPECIAL_COUNT; ++i) {
        put(0);
    }
#endif
    put(player_health_max);
    w = weapon_table + 1;                                           /* the maximum Item_Ammo of the k-th Special_Item: the table row after the Main_Weapon rows (as item.c ammo_add) */
    n = weapon_table[0];
    first = 0;
    while (first < n && w[W_ABILITY] == 0xFF) {
        ++first;
        w += W_ROW;
    }
#if SAVE_SPECIAL_COUNT > 0                       /* task 14.1: a game with none (the template) has no loop: cc65 -W error rejects the constant compare */
    for (i = 0; i < SAVE_SPECIAL_COUNT; ++i) {
        put(first < n ? w[W_AMMO_MAX] : 0);
        ++first;
        w += W_ROW;
    }
#endif
#ifdef MANA
    put(wpn_mana);                                                  /* task 28.6 (D1): the Mana pool is one more Item_Ammo entry, its value and its maximum (the maximum can be raised by an Item) */
    put(wpn_mana_max);
#endif
    put(wpn_main);
    put(rs_room);
    put((unsigned char)rs_x);
    put((unsigned char)(rs_x >> 8));
    put((unsigned char)rs_y);
    put((unsigned char)(rs_y >> 8));
    c = sum(r);
    put((unsigned char)c);                                          /* the checksum last: the record is valid only when complete (R52.8) */
    put((unsigned char)(c >> 8));
    MMC3_RAM_PROTECT = 0xC0;
}
unsigned char save_load(void)
{
    const unsigned char *r;
    unsigned char i;
    if (!save_read_slot()) {
        return 0;
    }
    r = slot + sv_cur * SAVE_RECORD_SIZE;
#if SAVE_SIZE_FLAGS == 0 && COPY_SPECIAL == 0
    (void)i;                                                        /* task 14.1: no flags and no Special_Items (the template): no loop below */
#endif
    boss_new_game();                                                /* Defeated_Flags, Collected_Flags, the Items pool, boss state, max Health and lives at their start values */
#if SAVE_COLLECTED_BYTES > 0                       /* task 14.1: a game with none (the template) has no loop: cc65 -W error rejects the constant compare */
    for (i = 0; i < SAVE_COLLECTED_BYTES; ++i) {
        collected_flags[i] = r[SAVE_OFF_FLAGS + i];
    }
#endif
#if SAVE_SIZE_FLAGS - SAVE_COLLECTED_BYTES > 0                       /* task 14.1: a game with none (the template) has no loop: cc65 -W error rejects the constant compare */
    for (i = 0; i < SAVE_SIZE_FLAGS - SAVE_COLLECTED_BYTES; ++i) {
        defeated_flags[i] = r[SAVE_OFF_FLAGS + SAVE_COLLECTED_BYTES + i];
    }
#endif
    ability_mask[0] = r[SAVE_OFF_ABILITIES];
#if SAVE_SIZE_ABILITIES > 1
    ability_mask[1] = r[SAVE_OFF_ABILITIES + 1];
#else
    ability_mask[1] = 0;
#endif
#if SAVE_SIZE_ABILITIES > 2
    for (i = 2; i < SAVE_SIZE_ABILITIES; ++i) {         /* task 29 part C3 (R63): the weak wall flags */
        ability_mask[i] = r[SAVE_OFF_ABILITIES + i];
    }
#endif
    wpn_new_game(r[SAVE_OFF_WPN_MAIN]);                             /* the SAVED Main_Weapon (not the Starting_State's), no Temporary_Weapon; the Item_Ammo is set next */
#if COPY_SPECIAL > 0                       /* task 14.1: a game with none (the template) has no loop: cc65 -W error rejects the constant compare */
    for (i = 0; i < COPY_SPECIAL; ++i) {
        wpn_ammo[i] = r[SAVE_OFF_AMMO + i];
    }
#endif
#ifdef MANA
    wpn_mana_max = r[SAVE_OFF_MANA_MAX];                            /* task 28.6: the saved pair (wpn_new_game set the start values; the value is clamped as the record cannot hold more than its maximum, R56.2) */
    wpn_mana = r[SAVE_OFF_MANA] > wpn_mana_max ? wpn_mana_max : r[SAVE_OFF_MANA];
#endif
    player_health_max = r[SAVE_OFF_MAX_HEALTH];
    ph_health = player_health_max;
#ifdef LEVITATE
    ph_lev_full();                      /* task 31.3 (R57.9): a full Levitate_Charge */
#endif
    lives = START_LIVES;
    rs_room = r[SAVE_OFF_RS_ROOM];
    rs_x = (unsigned int)r[SAVE_OFF_RS_X] | ((unsigned int)r[SAVE_OFF_RS_X + 1] << 8);
    rs_y = (unsigned int)r[SAVE_OFF_RS_Y] | ((unsigned int)r[SAVE_OFF_RS_Y + 1] << 8);
    return 1;
}
void save_erase(void)
{
    unsigned int i;
    MMC3_RAM_PROTECT = 0x80;
    for (i = 0; i < SAVE_SLOT_SIZE; ++i) {
        slot[i] = 0;
    }
    MMC3_RAM_PROTECT = 0xC0;
}
#ifdef SAVE_FILTER
/* Task 15F.4 (R52.12): flow_frame passes the request that it took from sv_req (save_points.h). A 1 is the record of a Checkpoint or of an Area entry: save_rooms (the Room of the Respawn_Location) says
 * whether that Room's Checkpoint is a Save_Point (1), is not (2) or the Room has none (0, an Area entry: the Area's `save_on_enter` decides); a SV_BOSS is a Boss defeat: the Boss's `save_on_defeat` decides.
 * A game whose Save_Points are all on calls save_write directly (flow.c). */
void save_request(unsigned char k)
{
#if defined(SAVE_AREA_OFF) || defined(SAVE_CHECKPOINT_OFF)
    if (k == 1) {
        k = save_rooms[rs_room];
        k = (unsigned char)(k == 2 ? 0 : (k == 0 && SAVE_AREA_ENTRY_OFF(rl_area)) ? 0 : 1);
    }
#endif
#ifdef SAVE_BOSS_OFF
    if (k == SV_BOSS && ((SAVE_BOSS_OFF >> boss_def) & 1)) {
        k = 0;
    }
#endif
    if (k) {
        save_write();
    }
}
#endif
unsigned char save_probe(unsigned char op)
{
    switch (op) {
    case 0:
        return save_read_slot();
    case 1:
        save_write();
        return 0;
    case 2:
        return save_load();
    case 0xF0:                          /* task 13A.14: flow_probe item 0xE0 (item - 0xF0 wraps to 0xF0): one boss_frame, because the --flow ROM's loop has no Boss update; the real dying, defeat and save request path of a Boss Room's Boss */
        boss_frame();
        return 0;
    default:
        save_erase();
        return 0;
    }
}
#pragma rodata-name(pop)
#pragma code-name(pop)
#endif
