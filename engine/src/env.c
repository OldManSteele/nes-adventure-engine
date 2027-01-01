/* The Environments of task 13A.10 (R10.26, R39.15; design 5.21; decisions: docs/spec-proposals/key-items-13a10.md). Built and linked only with -D ENV (`build --flow` of a project whose areas.yaml
 * defines an Environment); code bank 7 with save.c. The tables are the generated env_generated.h (environment.py): the Environment of each Room (the Room's map property, else its Area's), its kind,
 * its key item, the drain amount and interval and the dark palette sets.
 *   env_frame()   called by flow_frame once a frame while the phase is PLAY. Nothing happens, and the drain counter stands still, in the states DEAD, FROZEN (a Message_Screen) and IN_TRANSITION,
 *                 and while the game is paused. The title, the Ready_Screen, the death sequence and the fades are not the PLAY phase.
 *   drain         while the Player lacks the key item of a `drain` Environment, Health goes down by `amount` every `interval` frames. A loss that leaves Health above 0 plays the damage sound and
 *                 starts the invincibility flicker (the flash of R19.2); a loss that reaches 0 is damage_player's normal death (R51.10). The counter restarts when the Player is not drained
 *                 (a key item, no Environment, a load).
 *   dark          while the Player lacks the key item of a `dark` Environment, the dimmed palette set of the Environment is on the PPU; the Area's palettes come back when the key item is held or the
 *                 Room has no dark Environment. The Fade_Transition, the Area_Intro and a Direct_Load write the Area's palettes as they always did (R10.26), so a load resets what env_frame believes
 *                 (rl_loads) and the first PLAY frame writes the dimmed set again. The palettes go to the PPU through the queue in three entries (12 + 12 + 3 bytes: the HUD's palette 3 is never written), all or none. */
#ifdef ENV
#define IN_BANK7
#include "config_generated.h"
#include "env.h"
#include "physics.h"
#include "weapon.h"
#include "frame.h"
#include "sound.h"
#ifdef SOUND_EVENTS
#include "audio_events.h"
#endif
#undef ROOM_COUNT                  /* rload.h reads the Room count from room_dir, as in rload.c */
#include "rload.h"
#define ENV_DRAIN       0
#define ENV_DARK        1
#define ENV_NONE        0xFF
#define AREA_RECORD     28          /* bytes of one area_table or dark palette record (palettes.py) */
extern const unsigned char area_table[];
#ifndef CFG_INVINCIBILITY_FRAMES
#define CFG_INVINCIBILITY_FRAMES 0  /* as phys_cfg.c: physics.yaml gives none (phys_cfg_inv itself is in code bank 0, which is not mapped while this bank 7 code runs) */
#endif
#pragma code-name(push, "BANK7")
#pragma rodata-name(push, "BANK7")
#include "env_generated.h"
#ifndef GAME
/* The state is in zero page (10 bytes): the ordinary RAM of the --flow ROM is full (its BSS and TESTBSS end one byte below the stack). */
#pragma bss-name(push, "ZEROPAGE")
#else
/* The game ROM (task 14.1) has no zero page to give (252 of 254 used): the 11 bytes are ordinary RAM, with the same names. */
#pragma bss-name(push, "BSS")
#endif
unsigned char env_t;                /* frames since the last loss (not static: the harness reads env_t, env_loads and env_pal) */
unsigned char env_loads;            /* rl_loads when env_frame last ran */
unsigned char env_pal;              /* 1 while the dimmed set is the one on the PPU, else 0 */
static unsigned char wt, wi, wn, wp, wc;    /* write_set: the buffer tail, the byte, the length and the entry of the part being written, the colour */
static const unsigned char *wsrc;
#pragma bss-name(pop)
#ifndef GAME
#pragma zpsym("env_t")
#pragma zpsym("env_loads")
#pragma zpsym("env_pal")
#pragma zpsym("wt")
#pragma zpsym("wi")
#pragma zpsym("wn")
#pragma zpsym("wp")
#pragma zpsym("wc")
#pragma zpsym("wsrc")
#endif
static void drain(unsigned char amount)
{
    if (ph_health <= amount) {
        ph_inv = 0;
        (void)damage_player(amount, PH_DMG_HAZARD, 0);      /* the death of R51.10: the state DEAD, the death sound and the hooks */
        return;
    }
    ph_health -= amount;
#if CFG_INVINCIBILITY_FRAMES != 0
    ph_inv = CFG_INVINCIBILITY_FRAMES;  /* the flash: the invincibility flicker of R19.2 */
    ph_flags |= PH_INVINCIBLE;
#endif
    SOUND_EVENT(AEV_DAMAGE);
}
/* Queue the palette set `row` (28 bytes in the layout of an area_table record) in three entries ($3F00 12 bytes, $3F10 12 bytes, $3F1D 3 bytes) when the PPU buffer has room for all of them (36 bytes
 * with the entry heads); else nothing is queued and the next frame tries again. Returns 1 when queued. The entries are written straight into ppu_buf (as fade.c does), with zero-page variables: three
 * ppu_queue calls took about 8,300 cycles. The tail moves once, after the last byte, so the NMI never sees a part of the set. */
static const unsigned char env_part[9] = { 12, 0x00, 0, 12, 0x10, 12, 3, 0x1D, 25 };     /* per entry: length, PPU address low byte ($3Fxx), offset in the row */
static unsigned char write_set(const unsigned char *row)
{
    if ((unsigned char)((ppu_head - ppu_tail - 1) & PPU_BUF_MASK) < 36) {
        return 0;
    }
    wt = ppu_tail;
    for (wp = 0; wp < 9; wp += 3) {
        wn = env_part[wp];
        ppu_buf[wt] = wn;
        wt = (unsigned char)((wt + 1) & PPU_BUF_MASK);
        ppu_buf[wt] = 0x3F;
        wt = (unsigned char)((wt + 1) & PPU_BUF_MASK);
        ppu_buf[wt] = env_part[wp + 1];
        wt = (unsigned char)((wt + 1) & PPU_BUF_MASK);
        wsrc = row + env_part[wp + 2];
        for (wi = 0; wi < wn; ++wi) {
            wc = wsrc[wi];              /* two statements: `ppu_buf[wt] = wsrc[wi]` compiles to a push and staspidx, about 200 cycles a byte */
            ppu_buf[wt] = wc;
            wt = (unsigned char)((wt + 1) & PPU_BUF_MASK);
        }
    }
    ppu_tail = wt;
    return 1;
}
void env_frame(void)
{
    unsigned char e, on, dark;
    if (ph_state == PH_ST_DEAD || ph_state == PH_ST_FROZEN || ph_state == PH_ST_IN_TRANSITION || ph_paused) {
        return;
    }
    if (env_loads != rl_loads) {
        env_loads = rl_loads;
        env_t = 0;
        env_pal = 0;                                        /* a load wrote the Area's palettes */
    }
    e = env_room[rl_index];
    on = (unsigned char)(e != ENV_NONE && !((ability_mask[env_key[e] >> 3] >> (env_key[e] & 7)) & 1));     /* the Environment acts: the Player lacks its key item */
    if (on && env_kind[e] == ENV_DRAIN) {
        if (++env_t >= env_interval[e]) {
            env_t = 0;
            drain(env_amount[e]);
        }
    } else {
        env_t = 0;
    }
    dark = (unsigned char)(on && env_kind[e] == ENV_DARK);
    if (env_pal != dark && write_set(dark ? env_dark_pal + (unsigned int)env_dark[e] * AREA_RECORD : area_table + (unsigned int)RL_PAL_SET * AREA_RECORD)) {
        env_pal = dark;
    }
}
#pragma rodata-name(pop)
#pragma code-name(pop)
#endif /* ENV */
