/* The game flow of task 12.4 (R51.1 to R51.11, R51.14, R51.16, R51.19 to R51.22; design 5.21, 3.4): part A the lives, the death sequence, the Ready_Screen, Game Over and Continue; part B the title and the Story_Scroll (below). Built and linked only with -D FLOW (`build --flow`); code in bank 6. Header: engine/include/flow.h.
 * The drawing of the Ready_Screen and the Game Over screen is flow_screen.c in bank 2, next to fade.c, which calls flow_ready_step (below) with a banked call. Guide: docs/engineering-notes/task-12/12.4-flow.md.
 *
 * Lives are item.c's `lives` byte: START_LIVES at New Game (starting_state.yaml, 1 to 9), one less per death (never below 0), one more per extra life Item up to FLOW_LIVES_CAP (item.c). Game Over happens when a death
 * leaves 0 lives, and only then (R51.14). A death changes nothing else: Item_Ammo, the Collected_Flags, the Defeated_Flags, the Ability_Mask and the maxima stay (R51.11, R44.17); the respawn sets Health to
 * player_health_max and removes the Temporary_Weapon (wpn_death). CONTINUE (choice below) gives START_LIVES, the same Health and weapon rule, and keeps everything else (R51.20, R51.22). Nothing is written to SRAM. */
#ifdef FLOW
#define IN_BANK6
#include "config_generated.h"
#include "flow.h"
#include "save.h"
#include "fade.h"
#include "item.h"
#include "physics.h"
#include "weapon.h"
#include "boss.h"
#include "frame.h"
#include "hooks.h"
#ifdef ENV
#include "env.h"                    /* task 13A.10: env_frame (env.c, code bank 7) */
#endif
#undef ROOM_COUNT                  /* rload.h reads the Room count from room_dir, as in rload.c */
#include "rload.h"
#ifdef GAME
#include "sound.h"                  /* task 15 part B5: sound_frame (sound.inc, code bank 6 in the game ROM), the low-health loop */
#include "audio_events.h"           /* generated: AUDIO_LOW_HEALTH_EFFECT only when audio.yaml has low_health */
#endif
#ifndef START_LIVES
#error "flow.c needs START_LIVES in config_generated.h (starting_state.yaml lives)"
#endif
#pragma code-name(push, "BANK6")
#pragma rodata-name(push, "BANK6")
unsigned char fl_phase;
unsigned char fl_titles;
unsigned char fl_mode;
unsigned int  fl_t;
unsigned char fl_sel;
unsigned char fl_rec;
unsigned char fl_tsel;
unsigned char fl_yes;
unsigned char fl_load;      /* task 13A.5 part A: 1 from START on the title CONTINUE to the next flow_frame, which loads the Save_Record */
unsigned char fl_press;
unsigned char fl_dirty;
unsigned char fl_m;                 /* the Story_Scroll: the pixels scrolled so far are 8 * fl_m + fl_sub (448 at the end) */
unsigned char fl_sub;
unsigned char fl_n;                 /* the Story_Scroll: frames since the last pixel */
static unsigned char fl_prev;       /* the buttons of the last frame */
#ifdef WIN_FLAG
static unsigned char fl_won;        /* 1 while the win Boss's Defeated_Flag is set: taken when a fade ends (a CONTINUE of a won game does not end it again), so only a defeat in play ends the game */
#define WIN_SET() (defeated_flags[WIN_FLAG >> 3] & (1 << (WIN_FLAG & 7)))
#endif
static void request(unsigned char what)
{
    mu_req = what;
    ++mu_seq;
}
#ifdef WIN_FLAG
/* The ending screen (fl_mode FM_WIN), on the black screen of the fade like the Game Over screen: the win jingle on the first call, calls 0 to 4 draw the band (flow_draw) with the win text in row 17 and its
 * second line in row 19 (flow_win_draw, bank 7); after WIN_MIN_FRAMES calls START shows the title, as END does on the Game Over screen. */
static unsigned char win_step(void)
{
    if (fl_t == 0) {
        request(MU_WIN);
    }
    if (fl_t < 6 && !flow_win_draw((unsigned char)fl_t)) {
        flow_draw((unsigned char)fl_t);
    }
    if (fl_t < WIN_MIN_FRAMES) {
        ++fl_t;
    } else if (fl_press & PH_PAD_START) {
        fl_mode = FM_TITLE;
        fl_t = 0;
        fl_sel = 0;
        ++fl_titles;
    }
    return 1;
}
#endif
/* The title of part B (R51.1, R51.2, R51.5; the Story_Scroll is flow_title.c, bank 0): calls 0 to 4 draw the title text (row 17) and "PRESS START" (row 19) in the band of the Ready_Screen; fl_t counts the calls
 * since the last button (the idle time). START begins a New Game with the Respawn_Location of the Starting_State; the Ready_Screen follows on the next call. Any other button restarts the idle time. MU_TITLE is
 * requested on the first call after the boot or END (fl_sel 0) only, so the music plays on through the Story_Scroll. */
static unsigned char title_step(void)
{
    if (fl_mode == FM_STORY) {
        return flow_story_step();                   /* flow_title.c, code bank 0 */
    }
    if (fl_t == 0 && fl_sel == 0) {
        request(MU_TITLE);
        fl_sel = 1;
        flow_menu_read();                           /* task 13A.5 part A (flow_menu.c, bank 7): each time the title is shown (power on, END); CONTINUE first and selected when a valid record exists */
    }
    if (fl_t < 6) {
        if (!(fl_rec && flow_menu_draw((unsigned char)fl_t))) {      /* the menu rows (flow_menu.c), or the title's */
            flow_draw((unsigned char)fl_t);
        }
    }
    if (fl_press & PH_PAD_START) {                  /* New Game (R51.5), CONTINUE or the erase confirmation: flow_menu_start (flow_menu.c, bank 7) */
        if (flow_menu_start()) {
            flow_new_game();                        /* the Starting_State */
            HOOK_FIRE(HK_GAME_START, 0, 0, 0);      /* task 13.6, moved here in task 14.1: START on the title (a New Game or CONTINUE), before the first room_enter; flow_title also calls flow_new_game, when the title comes up, and fires nothing */
            flow_menu_begin();
        }
    } else if (fl_press) {
        flow_menu_move();                           /* Up or Down: the menu is redrawn by the calls 0 to 4 that fl_t = 0 starts */
        fl_t = 0;
    } else if (!flow_menu_idle() && ++fl_t >= CFG_TITLE_IDLE_FRAMES) {
#if FLOW_STORY_LINES != 0                           /* no story text: the Story_Scroll never begins (R51.4) */
        fl_mode = FM_STORY;
#endif
        fl_t = 0;
    }
    return 1;
}
/* The choice of R51.19: Up or Down moves it, START confirms (R51.20, R51.21). */
static unsigned char choice(void)
{
    unsigned char r = (fl_dirty & 1) ? 0 : 1;
    if (fl_dirty != 0) {
        fl_dirty &= (unsigned char)~(1 << r);
        flow_row((unsigned char)(18 + r), (unsigned char)(FR_CONTINUE + 2 * r + (fl_sel == r)), 0);
    }
    if (fl_press & (PH_PAD_UP | PH_PAD_DOWN)) {
        fl_sel ^= 1;
        fl_dirty = 3;
    } else if (fl_press & PH_PAD_START) {
        if (fl_sel == 0) {                              /* CONTINUE: the starting lives, full Health, no Temporary_Weapon; the Ready_Screen follows */
            lives = START_LIVES;
            ph_health = player_health_max;
#ifdef LEVITATE
            ph_lev_full();                      /* task 31.3 (R57.9): a full Levitate_Charge */
#endif
            wpn_death();
            fl_mode = FM_READY;
            fl_t = 0;
        } else {                                        /* END (R51.21): the title, shown on the black screen that is already up; its music starts on the first call */
            fl_mode = FM_TITLE;
            fl_t = 0;
            fl_sel = 0;
            ++fl_titles;
        }
    }
    return 1;
}
/* Called by fade.c once a frame while the playfield is black: the Ready_Screen (CFG_READY_FRAMES calls that return 1, the ready jingle on the first) or the Game Over screen (CFG_GAME_OVER_FRAMES calls, the game over jingle
 * on the first, then the choice until START confirms it). The first call that returns 0 ends the screen. */
unsigned char flow_ready_step(void)
{
#ifdef WIN_FLAG
    if (fl_mode == FM_WIN) {
        return win_step();
    }
#endif
    if (fl_mode >= FM_TITLE) {
        return title_step();
    }
    if (fl_mode == FM_CHOICE) {
        return choice();
    }
    if (fl_t == 0) {
        request((fl_mode == FM_READY) ? MU_READY : MU_OVER);
    }
    if (fl_t < 6) {
        flow_draw((unsigned char)fl_t);
    }
    if (fl_t >= ((fl_mode == FM_READY) ? CFG_READY_FRAMES : CFG_GAME_OVER_FRAMES)) {
        if (fl_mode == FM_READY) {
            return 0;
        }
        fl_mode = FM_CHOICE;
        fl_sel = 0;
        fl_dirty = 3;
        return choice();
    }
    ++fl_t;
    return 1;
}
void flow_new_game(void)
{
    boss_new_game();                    /* the Defeated_Flags, the Collected_Flags, the Items pool, max Health and lives (item_new_game) */
#ifdef START_MAIN_WEAPON
    wpn_new_game(START_MAIN_WEAPON);    /* task 13A.3: the Main_Weapon of the Starting_State (an upgrade_main_weapon Item replaced it); no Temporary_Weapon, Item_Ammo at its start */
#else
    wpn_new_game(0);                    /* no Temporary_Weapon, Item_Ammo at its start */
#endif
    ability_mask[0] = (unsigned char)START_ABILITIES;                   /* the Abilities of the Starting_State (R51.21) */
    ability_mask[1] = (unsigned char)(START_ABILITIES >> 8);
    ph_health = player_health_max;
#ifdef LEVITATE
    ph_lev_full();                      /* task 31.3 (R57.9): a full Levitate_Charge */
#endif
    fl_phase = FL_PLAY;
    fl_mode = FM_READY;
    fl_t = 0;
    fl_dirty = 0;
}
unsigned char flow_start_game(void)
{
    flow_new_game();
    HOOK_FIRE(HK_GAME_START, 0, 0, 0);  /* task 13.6: a New Game, before the first room_enter (the respawn fade below) */
    if (fade_begin_respawn() != FD_STARTED) {
        return FD_REFUSED;
    }
    fl_phase = FL_FADE;
    return FD_STARTED;
}
/* The title, as the first screen after power on (R51.1): the fade out of what is shown, the title on the black screen, START begins the game. */
unsigned char flow_title(void)
{
    flow_new_game();
    fl_mode = FM_TITLE;
    fl_sel = 0;
    ++fl_titles;
    if (fade_begin_respawn() != FD_STARTED) {
        return FD_REFUSED;
    }
    fl_phase = FL_FADE;
    return FD_STARTED;
}
unsigned char flow_probe(unsigned char item)
{
    if (item == 0xFF) {
        return flow_start_game();
    }
    if (item == 0xFE) {
        return flow_title();
    }
    if (item >= 0xE0) {                 /* task 13A.4 part B: the harness calls the Save_Slot code (save.h): 0xF0 read, 0xF1 write, 0xF2 load, 0xF3 erase; task 13A.14: 0xE0 is one boss_frame (save_probe, the code that has room) */
        return save_probe((unsigned char)(item - 0xF0));
    }
    item_apply(item);
    return 0;
}
unsigned char flow_frame(unsigned char pad)
{
    fl_press = (unsigned char)(pad & ~fl_prev);
    fl_prev = pad;
    if (fl_phase == FL_PLAY) {
#if defined(GAME) && defined(AUDIO_LOW_HEALTH_EFFECT)
        sound_frame();                  /* task 15 part B5 (R46.6): the low-health loop, once in every pass of play (Room transitions and fades included); not in the death sequence, the flow's screens or the ending.
                                         * A death has Health 0 here on the pass that finds PH_ST_DEAD below, so the loop stops before the death sound; the respawn's full Health ends it too. A game without low_health has no call (no cycles) */
#endif
        if (sv_req) {                   /* task 13A.5 part B (R52.5, R52.7): a Checkpoint was recorded or a Boss defeated; one write, here (not in the NMI nor inside the fade's banked calls) */
#ifdef SAVE_FILTER      /* task 15F.4 (R52.12): a Checkpoint, an Area or a Boss that is not a Save_Point asks for no write (save.c save_request) */
            unsigned char k = sv_req;
            sv_req = 0;
            save_request(k);
#else
            sv_req = 0;
            save_write();
#endif
        }
#if defined(ENV) && !defined(GAME)       /* task 14.1: the game loop (game.c) calls env_frame once in every gameplay frame, so the New Game's first frame and the Transition_Scroll frames are not counted here */
        env_frame();                    /* task 13A.10 (R10.26): the drain and the dark palette set of the Room's Environment; a fatal drain makes the state DEAD for the test below */
#endif
#ifdef WIN_FLAG
        if (!fl_won && WIN_SET()) {     /* the win condition: the win Boss was defeated in play (boss_defeat set its flag); the game ends */
            fl_won = 1;
            fl_t = 0;
            fl_phase = FL_WIN;
            return fl_phase;
        }
#endif
        if (ph_state == PH_ST_DEAD) {
            if (lives != 0) {
                --lives;
            }
            request(MU_DEATH);
            fl_t = 0;
            fl_phase = FL_DEATH;
        }
    } else if (fl_phase == FL_DEATH) {
        if (++fl_t >= FLOW_DEATH_FRAMES) {
            fl_mode = (lives != 0) ? FM_READY : FM_OVER;
            fl_t = 0;
            if (fade_begin_respawn() == FD_STARTED) {
                fl_phase = FL_FADE;
            }
        }
#ifdef WIN_FLAG
    } else if (fl_phase == FL_WIN) {
        if (++fl_t >= WIN_DELAY_FRAMES) {
            fl_mode = FM_WIN;
            fl_t = 0;
            if (fade_begin_respawn() == FD_STARTED) {
                fl_phase = FL_FADE;
            }
        }
#endif
    } else if (fl_phase == FL_FADE) {
        if (fl_load) {                  /* CONTINUE on the title (task 13A.5 part A): the saved state and the saved Respawn_Location replace the New Game's while the Ready_Screen is up */
            fl_load = 0;
            flow_menu_continue();
            sv_req = 0;                 /* a CONTINUE writes nothing (R51.22) */
        }
        if (!fade_step()) {
            ph_health = player_health_max;
#ifdef LEVITATE
            ph_lev_full();                      /* task 31.3 (R57.9): a full Levitate_Charge */
#endif
            wpn_death();
            fl_phase = FL_PLAY;
#ifdef WIN_FLAG
            fl_won = WIN_SET() ? 1 : 0;
#endif
            HOOK_FIRE(HK_ROOM_ENTER, rl_index, 0, 0);   /* task 14.1 (R14.20): the New Game, a respawn and CONTINUE end their fade here, not in transition_frame (rules.c), so the enter hook of the Room they load fires here; no exit hook */
        }
    }
    return fl_phase;
}
#pragma rodata-name(pop)
#pragma code-name(pop)
#endif /* FLOW */
