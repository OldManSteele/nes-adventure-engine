/* The tour (task 9.6, part 2 of 4). Built only with -D TOUR (on top of -D VIEWER and -D WORLD), see build_tool/nesbuild/rom.py and `nesbuild build <project> --tour`.
 * Guide: docs/engineering-notes/task-09/9.6-tour.md. Proposal: docs/spec-proposals/task9-demo.md.
 *
 * What it is: the entry point and the main loop of the tour. The loop (`tour_run`, code bank 4, DR5) reads the controller and runs one frame of the game as rules.h
 * describes it: transition_frame first; on TF_GAMEPLAY the hazard damage, physics_step, camera_update and triggers_test, in that order; on any other result no gameplay at all.
 * It CALLS the routines of playtest.c (the set-up, the hazard test, the box, the status line of 8.7), it does not copy them: the Build_Tool compiles playtest.c a second time
 * with -D TOUR, which puts its code in the same bank 4 (see playtest.c, `tour_init`, `pt_hazard_damage`, `pt_draw_box_at`).
 *
 * The frame (the 9.4 order; rules.h):
 *   pad = pad_read_stable(); r = transition_frame(pad);
 *   TF_GAMEPLAY   dead: SELECT starts the respawn (transition_respawn, R51.10, R51.16); alive: pt_hazard_damage (before the Physics_Step), physics_step(pad), camera_update(),
 *                 triggers_test(pad) (not when dead); the box is drawn at the Player_Position minus the Camera.
 *   TF_RUNNING    a Transition_Scroll: the box at (tx_px, tx_py); a fade or a respawn: the box hidden. No Physics_Step, no damage, no triggers.
 *   TF_COMPLETED  the Player has arrived (the destination Room is loaded): after a respawn Health is full (R51.11); the box is drawn at the Player_Position minus the Camera.
 *   Then the status rows (row 2: the 8.7 line; row 3: the diagnostic row) and wait_frame().
 * A refusal by transition_begin falls back to a Fade_Transition inside transition_frame (rules.c), one frame after the trigger frame, so nothing here handles it.
 *
 * The OAM entries of the outgoing Room (R12.7): tx_oam_first = 16 and tx_oam_count = 0. The box (OAM entries 0 to 15 at most) is the Player, which a Transition_Scroll carries
 * as tx_px, tx_py and the loop redraws every frame; the tour has no Enemy or projectile Sprites (tasks 13 and 23), so the range of the outgoing Room's Sprites is empty.
 *
 * The Respawn_Location (R13.8, R44.6, R51.8): rs_room, rs_x, rs_y (fade.h). The Starting_State (Room 0 at its Entry_Position) at the start; fade_step replaces it when a
 * Fade_Transition completes into another Area (FD_CHECK); a Door or a Transition_Scroll records none. It is the Checkpoint rule of R13.8, not a reset to the start of the current Room.
 * The music requests (mu_seq, mu_req, mu_area) are turned into Sound_Engine requests by tour_music(), once a frame right after transition_frame: MU_STOP stops the music (the
 * playfield is black), MU_JINGLE plays the Area_Intro jingle, MU_AREA plays the music of the Area. A Door within an Area and a Transition_Scroll make no request, so the music plays on.
 *
 * Row 3 of the HUD_Band (tile row 3, columns 2 to 28, inside the HUD_Safe_Area R45.24) is a diagnostic row: ROOM n  CX nnn  CY nnn  AREA NAME. Fields are queued only when they changed, at most one a frame.
 *
 * Also here: the stand-ins that the task 9 code needs from the game (fade.h, rules.h): `hook_fire` (the template has no hooks; Game_Hooks are task 13.6) and
 * `ready_screen_step` (the Ready_Screen is task 12.4). `area_name` comes from the generated area_names.c (the Area names of config/text.yaml).
 * Everything here is test code: variables in TESTBSS, code in TESTCODE (the loop in BANK4), as in playtest.c, so the Engine figures of ram-budget.md leave it out. */
#ifdef TOUR
#pragma bss-name(push, "TESTBSS")
#pragma code-name(push, "TESTCODE")
#pragma rodata-name(push, "TESTRODATA")
#include "config_generated.h"
#undef ROOM_COUNT                   /* rload.h defines its own ROOM_COUNT (the absolute symbol of game_data.s); the generated value is not used here */
#include "frame.h"
#include "ppu.h"
#include "oam.h"
#include "mmc3.h"
#include "physics.h"
#include "rload.h"
#include "world.h"
#include "rules.h"
#include "fade.h"
#include "audio.h"
#include "tour_music.h"        /* generated: TOUR_SONG_INTRO and tour_area_song() (audio.yaml and areas.yaml) */
#ifdef SOUND_JINGLES
#include "sound.h"             /* task 13.4 part C: sound_event, sound_jingle, sound_music, sound_frame (the --sound ROM) */
#include "audio_events.h"      /* generated: AEV_*, AUDIO_SONG_*, AUDIO_FRAMES_* */
#endif
#ifdef ARENA
#include "enemy.h"
#include "combat.h"
#include "proj.h"              /* proj_draw, proj_draw_enemy (arena, fix pass H1) */
#include "weapon.h"
#endif
#ifdef ARENA
void hud_update(void);        /* hud_a.s: the Weapon_Meter of the arena (task 13.1 part H) */
#endif
#ifdef BOSS_SPRITES
#include "boss.h"              /* boss_frame, item_frame (task 13.3 part E2) */
#include "item.h"
#elif defined(MESSAGES)
#include "boss.h"              /* boss_seen, BS_CARD (task 13.5 part F) */
#include "item.h"              /* gate_blocked (task 13.5 part E), item_apply (part F) */
#include "message.h"           /* message_ability, message_card (part F) */
#endif
#ifdef HUD
#include "hud.h"              /* hud_update, ph_max_health (task 13.1 part C2) */
#include "weapon.h"           /* the weapon state of the Weapon_Meter test controls (part D; weapon.s is linked into the --hud ROM) */
#endif

#ifndef CFG_TRANSITION_SPEED
#error "the tour needs CFG_TRANSITION_SPEED in config_generated.h (physics.yaml transition_speed)"
#endif
#ifndef START_MAX_HEALTH
#error "the tour needs START_MAX_HEALTH in config_generated.h (starting_state.yaml max_health)"
#endif

#if defined(SPRITES) || defined(ARENA)         /* task 13.3 part C2: the --sprites ROM draws every Sprite with the OAM builder (oam_build.s, code bank 4 like the loop); part F1: the arena does too (code bank 6 like its loop) */
#ifndef ARENA
void oam_build(void);
#endif
const unsigned char ob_player_sprite = PLAYER_SPRITE;   /* the builder reads the Player's Sprite_Definition index from here (config_generated.inc has no PLAYER_SPRITE) */
#endif
#ifdef ARENA
extern const unsigned char sprite_budget_table[8];      /* generated/sprite_budget.s: the Sprite_Budget rows in the order of R30.6, then the Boss rotation exemption */
unsigned char ob_eanim[3 * ENEMY_COUNT];                /* the builder's Animation state (id, step, frames left) of each Enemy_Pool entry and of each of the 8 projectile slots (oam_build.s); the Player's is in oam_build.s */
unsigned char ob_panim[3 * 8];
#endif
/* area_name is in code bank 2 (generated area_names.c, with fade.c); the loop is in bank 4, so it goes through the banked call. */
#pragma wrapped-call(push, call_bank, 2)
const unsigned char *area_name(unsigned char area);
#pragma wrapped-call(pop)
#ifdef ARENA
#include "explode.h"
void __fastcall__ oam_build(blast_t *b);        /* part F2: the builder draws the explosion from the caller's blast_t (explode_frame follows it) */
#pragma wrapped-call(push, call_bank, 2)
unsigned char pool_has_free(void);              /* explode.c (bank 2, to keep bank 6 under its part F size): 1 when an Enemy_Pool entry is free */
void __fastcall__ explode_frame(blast_t *b);   /* explode.c: follow a detonating projectile and keep its explosion (the builder draws it; engine fix list item 13) */
#pragma wrapped-call(pop)
#endif

/* playtest.c, compiled with -D TOUR (code bank 4, plain jsr from here). */
void tour_init(void);
void pt_hazard_damage(void);
void pt_draw_box_at(int px, int py, unsigned char hidden);
#ifdef SPRITES
#define pt_draw_box_at(px, py, hidden) ((void)0)        /* the builder replaces the stand-in box (it would leave entries behind in a Transition_Scroll) */
#endif
#ifdef ARENA
#define pt_draw_box_at(px, py, hidden) ((void)0)        /* part F1: the arena has no stand-in box either; oam_build draws the Player in a Transition_Scroll and hides it in a fade */
#endif
void pt_draw_hud(void);
extern unsigned char playtest_state;
extern unsigned int  playtest_frames;
extern unsigned int  playtest_entry_x;
extern unsigned int  playtest_entry_y;
extern unsigned char playtest_pad;

#ifdef HUD
#define HUD_TEST_STEP   5           /* the test controls of the --hud ROM: Health taken or given by one press */
/* The test controls of the --hud ROM (task 13.1 parts C2 and D; no new hardware): START steps hud_act through the test actions below (it is not the pause here: the pad that the loop reads has no START),
 * B does the selected action once, SELECT is wpn_select, A is jump. The action is not shown anywhere but in hud_act (the harness reads it). Rows of the demo's weapons.yaml:
 * temporary_weapons (rows by name) 0 = a use-limited one (10 uses), 1 = a time-limited one (seconds); special_items rows 1 = a Special_Item with Item_Ammo (Ability id 3),
 * 2 = a Special_Item without Item_Ammo (Ability id 4). The three Abilities that have an icon have the ids 3, 4 and 9. */
#define HUD_ACT_DAMAGE  0           /* 5 damage */
#define HUD_ACT_HEAL    1           /* heal 5 */
#define HUD_ACT_TIMED   2           /* pick up the timed Temporary_Weapon: 20 seconds */
#define HUD_ACT_USES    3           /* pick up the use-limited Temporary_Weapon: 10 uses */
#define HUD_ACT_AMMO    4           /* pick up the Special_Item with Item_Ammo (its Ability, Item_Ammo at its start) */
#define HUD_ACT_NOAMMO  5           /* pick up the Special_Item without Item_Ammo */
#define HUD_ACT_FIRE    6           /* the attack gate, wpn_try_fire: spends a use or an Item_Ammo (no projectile is made in this ROM) */
#define HUD_ACT_GRANT   7           /* part E: grant the three Abilities that have an icon (ids 3, 4 and 9, the last a Passive_Item's) without a Special_Item; the icons appear (R45.22) */
#define HUD_ACT_REVOKE  8           /* part E: take those three Abilities out of the Ability_Mask (the stand-in has no revoke: this clears the bits and marks the icons dirty); the icons go */
#ifdef MESSAGES
#define HUD_ACT_ABILITY 9           /* task 13.5 part F: the acquisition of the Ability whose id is in hud_msgn (3, 4 or 9): the one with id 3 through the Item (item_apply, the real path), the others through message_ability */
#define HUD_ACT_COUNT   10
#else
#define HUD_ACT_COUNT   9
#endif
#ifdef MESSAGES
unsigned char hud_msgn;             /* the Ability id of the acquisition action (a global so that the harness can set it) */
#endif
unsigned char hud_act;              /* the selected test action (a global so that the harness can read it) */
/* hud_test_action is in code bank 4 (below, part F: the fixed code area of the --hud ROM was full); the loop calls it with a plain jsr. */
static void hud_test_action(unsigned char pad);
#endif
#define BOX_OAM_FIRST   16          /* after the 16 Sprites that the box can use (playtest.c BOX_MAX_SPRITES) */
#define ROW3_ADDR       0x2062      /* tile row 3, column 2 */
#define ROW3_LEN        27
#define ROW3_ROOM       5           /* offsets in the row: "ROOM n  CX nnn  CY nnn  " then the Area name (6 characters) */
#define ROW3_CX         10
#define ROW3_CY         17
#define ROW3_AREA       21
#define ROW3_AREA_LEN   6
#define FONT_SPACE      0
#define FONT_0          16
#define T(c) ((unsigned char)((c) - 32))            /* hud.png: Tile n is the character with ASCII code n + 32 */

/* Stand-in for the Game_Hooks of task 13.6: the tour's project has none. */
#ifndef HOOKS                                       /* a --hooks ROM: rules.h maps hook_fire to the real dispatcher (hooks.h) */
void hook_fire(unsigned char event, unsigned char room)
{
    (void)event;
    (void)room;
}
#endif

/* Stand-in for the Ready_Screen of task 12.4: none, so the respawn goes straight on. */
unsigned char ready_screen_step(void)
{
    return 0;
}

#ifdef ARENA
/* The arena build (task 10.7 part B1, decision 6): the loop and playtest.c are in code bank 6 next to spawn.s, because bank 4 is full of the combat code. */
#pragma wrapped-call(push, call_bank, 6)
void tour_run(void);                /* the loop below, code bank 6 */
#pragma wrapped-call(pop)
/* Stand-ins that weapon.s, combat.s and proj.s import and that the probes define in the other combat ROMs (world_probe.c): the Camera_View, the Main_Weapon row, the
 * Boss_Vulnerable_Flag. wpn_main is a constant of the Starting_State in weapon.s and proj_active is proj_count in proj.s (task 10.7 part B2). */
unsigned int cam_x;
unsigned int vcam_y;
unsigned char tgt_boss_vuln;
#define ARENA_SPAWN_MARGIN  2       /* Spawn_Margin in Metatiles (the physics.yaml default) */
#define ARENA_MAX_SPAWNS    2       /* Max_Spawns_Per_Frame, at most this many Enemies appear in a scan */
#define ARENA_SPAWN_MASK    3       /* the scan runs when playtest_frames & ARENA_SPAWN_MASK == ARENA_SPAWN_PHASE: every 4th frame */
#define ARENA_SPAWN_PHASE   2
unsigned char __fastcall__ swing_draw(unsigned char after);            /* arena_draw_a.s (assembler since task 10.8 part 4): the Swing's Melee_Hitbox of this frame, left for the builder (part F2), after pickup_frame */
void pickup_frame(void);            /* pickup_a.s (code bank 6, plain jsr; pickup.c until part D3): collect the pickups of the Room and leave their records for the builder (task 10.7 part C, task 13.3 part F2) */
#else
#pragma wrapped-call(push, call_bank, 4)
void tour_run(void);                /* the loop below, code bank 4 */
#pragma wrapped-call(pop)
#endif

void main(void)
{
    tf_speed = CFG_TRANSITION_SPEED;    /* the Transition_Speed of physics.yaml (default 4 pixels a frame, R12.1) */
    audio_init();                       /* maps the music bank, loads the songs and starts song 0, the music of Area 0 (the Meadow); the NMI runs the Sound_Engine from here on */
    tour_run();                         /* loads Room 0 and runs the loop; never returns */
}

#ifdef ARENA
#pragma code-name(push, "BANK6")
#else
#pragma code-name(push, "BANK4")
#endif
#ifdef HUD
static void hud_test_action(unsigned char pad)
{
    switch (hud_act) {
    case HUD_ACT_DAMAGE:
        (void)damage_player(HUD_TEST_STEP, PH_DMG_HIT, (int)(ph_x[1] | ((unsigned int)ph_x[2] << 8)));
        break;
    case HUD_ACT_HEAL:
        if ((unsigned int)ph_health + HUD_TEST_STEP > ph_max_health) {
            ph_health = ph_max_health;
        } else {
            ph_health += HUD_TEST_STEP;
        }
        break;
    case HUD_ACT_TIMED:
        wpn_pickup_temp(1, 20);
        break;
    case HUD_ACT_USES:
        wpn_pickup_temp(0, 10);
        break;
    case HUD_ACT_AMMO:
        ability_grant(3);
        wpn_pickup_special(1);
        break;
    case HUD_ACT_NOAMMO:
        ability_grant(4);
        wpn_pickup_special(2);
        break;
    case HUD_ACT_GRANT:
        ability_grant(3);
        ability_grant(4);
        ability_grant(9);
#ifdef MESSAGES
        gate_update();                          /* task 13.5 part E: the call item_apply makes on the frame of a grant, so a gate that the Abilities open is drawn open (gate_redraw, bank 0) */
#endif
        break;
    case HUD_ACT_REVOKE:
        ability_mask[0] &= (unsigned char)~((1 << 3) | (1 << 4));
        ability_mask[1] &= (unsigned char)~(1 << (9 - 8));
        hud_dirty |= HUD_D_ICONS;
        break;
#ifdef MESSAGES
    case HUD_ACT_ABILITY:
        if (hud_msgn == 3) {
            item_apply(0);                          /* the Item with id 0 (a grant_ability Item): ability_grant, gate_update, ability_message (item.c) */
        } else {
            message_ability(hud_msgn);
        }
        break;
#endif
    default:
        (void)wpn_try_fire(pad);
        break;
    }
}
#endif
#if !defined(ARENA) && !defined(HUD)   /* the diagnostic row 3 (also not in the --hud ROM: rows 2 and 3 are the HUD's, task 13.1 part C1) is not in the arena: its 42 bytes of RAM are needed (task 10.7 part B1, RAM over by 38 bytes without this) */
static unsigned char row3[ROW3_LEN];
static unsigned char row3_all;              /* pieces of the first full row still to queue (3 at the start, 0 when done) */
static unsigned char row3_next;             /* the field that the next frame looks at first (round robin) */
static unsigned char sent_room, sent_area;
static unsigned int  sent_cx, sent_cy;

/* v (0 to 999) as three HUD font Tiles at p. */
static void put3w(unsigned char *p, unsigned int v)
{
    unsigned char d = 0;
    while (v >= 100) {
        v -= 100;
        ++d;
    }
    p[0] = FONT_0 + d;
    d = 0;
    while (v >= 10) {
        v -= 10;
        ++d;
    }
    p[1] = FONT_0 + d;
    p[2] = FONT_0 + (unsigned char)v;
}

static unsigned int tour_cam_x(void)
{
    return (rl_type == RL_VERTICAL) ? 0 : rl_cam;
}

static unsigned int tour_cam_y(void)
{
    return (rl_type == RL_VERTICAL) ? rl_cam : 0;
}

/* The Area name of the loaded Room, cut to ROW3_AREA_LEN characters, as font Tiles (a space is Tile 0). */
static void area_text(unsigned char area)
{
    const unsigned char *p = area_name(area);
    unsigned char i, c;
    for (i = 0; i < ROW3_AREA_LEN; ++i) {
        c = p[i];
        if (c == 0) {
            break;
        }
        row3[ROW3_AREA + i] = (unsigned char)(c - 32);
    }
    for (; i < ROW3_AREA_LEN; ++i) {
        row3[ROW3_AREA + i] = FONT_SPACE;
    }
}

static void row3_init(void)
{
    unsigned char i;
    for (i = 0; i < ROW3_LEN; ++i) {
        row3[i] = FONT_SPACE;
    }
    row3[0] = T('R');
    row3[1] = T('O');
    row3[2] = T('O');
    row3[3] = T('M');
    row3[7] = T('C');
    row3[8] = T('X');
    row3[14] = T('C');
    row3[15] = T('Y');
    row3_all = 3;
}

/* Field k of row 3 (0 Room, 1 Camera x, 2 Camera y, 3 Area): when its value differs from the one that was sent, rebuild its Tiles and queue them. Returns 1 when queued. */
static unsigned char row3_field(unsigned char k)
{
    unsigned int v;
    switch (k) {
    case 0:
        if (rl_index != sent_room) {
            row3[ROW3_ROOM] = FONT_0 + rl_index;
            if (ppu_queue(ROW3_ADDR + ROW3_ROOM, row3 + ROW3_ROOM, 1)) {
                sent_room = rl_index;
                return 1;
            }
        }
        break;
    case 1:
        v = tour_cam_x();
        if (v != sent_cx) {
            put3w(row3 + ROW3_CX, v);
            if (ppu_queue(ROW3_ADDR + ROW3_CX, row3 + ROW3_CX, 3)) {
                sent_cx = v;
                return 1;
            }
        }
        break;
    case 2:
        v = tour_cam_y();
        if (v != sent_cy) {
            put3w(row3 + ROW3_CY, v);
            if (ppu_queue(ROW3_ADDR + ROW3_CY, row3 + ROW3_CY, 3)) {
                sent_cy = v;
                return 1;
            }
        }
        break;
    default:
        if (rl_area != sent_area) {
            area_text(rl_area);
            if (ppu_queue(ROW3_ADDR + ROW3_AREA, row3 + ROW3_AREA, ROW3_AREA_LEN)) {
                sent_area = rl_area;
                return 1;
            }
        }
        break;
    }
    return 0;
}

/* Update row 3 and queue what changed: the whole row in three pieces of 9 Tiles at the start, then one field at most a frame. Not static: the harness times it by its label. */
void tour_draw_row3(void)
{
    unsigned char n;
    if (row3_all) {
        if (row3_all == 3) {
            row3[ROW3_ROOM] = FONT_0 + rl_index;
            put3w(row3 + ROW3_CX, tour_cam_x());
            put3w(row3 + ROW3_CY, tour_cam_y());
            area_text(rl_area);
            sent_room = rl_index;
            sent_cx = tour_cam_x();
            sent_cy = tour_cam_y();
            sent_area = rl_area;
        }
        if (ppu_queue(ROW3_ADDR + (unsigned char)((3 - row3_all) * 9), row3 + (unsigned char)((3 - row3_all) * 9), 9)) {
            --row3_all;
        }
        return;
    }
    for (n = 0; n < 4; ++n) {
        if (row3_field(row3_next)) {
            row3_next = (row3_next == 3) ? 0 : (unsigned char)(row3_next + 1);
            return;
        }
        row3_next = (row3_next == 3) ? 0 : (unsigned char)(row3_next + 1);
    }
}

#endif /* !ARENA && !HUD */
#ifndef ARENA                                   /* part F1: the arena has no stand-in box */
/* The box at the Player_Position minus the Camera (the Camera is along the Scroll_Axis of the loaded Room). */
static void draw_player(void)
{
    int px = (int)(ph_x[1] | ((unsigned int)ph_x[2] << 8));
    int py = (int)(ph_y[1] | ((unsigned int)ph_y[2] << 8));
    if (rl_type == RL_VERTICAL) {
        py -= (int)rl_cam;
    } else {
        px -= (int)rl_cam;
    }
    pt_draw_box_at(px, py, 0);
}

#endif
/* After a respawn (R51.11): full Health and no leftovers of the death. The state, the position and the timers are the Direct_Load's. */
static void revive(void)
{
#ifdef HUD
    ph_health = ph_max_health;
    wpn_death();                                /* task 13.1 part G2 (decision 31, R23.31), as the arena does: at the respawn the Temporary_Weapon goes (the Weapon_Meter returns to the infinity symbol);
                                                   the Special_Items and their Item_Ammo stay. While the Player is dead the meter still shows the Temporary_Weapon */
#else
    ph_health = START_MAX_HEALTH;
#endif
    ph_inv = 0;
    ph_kb = 0;
    ph_ev = 0;
    ph_flags = PH_STANDING;
    ph_paused = 0;
    ph_xleft = 0;
    ph_xmax = 0;
    ph_xvel = 0;
#ifdef LEVITATE
    ph_lev_ok = PH_LEVITATE_FROM_START;     /* task 28.8: the levitate Ability of the Starting_State; no hover is running after a respawn */
    ph_lev_full();                          /* task 31.3 (R57.9): a full Levitate_Charge */
#endif
#ifdef SLIDE
    ph_slide_ok = PH_SLIDE_FROM_START;  /* task 13A.9: the slide Ability of the Starting_State; the death and DEAD gave back the standing hitbox (physics.s) */
#endif
}

/* The music requests of fade.c (fade.h) as Sound_Engine requests (audio.h). The NMI carries a request out at the end of this frame, so a song change is in effect on the next one. */
static unsigned char mu_done;               /* mu_seq as of the last request handled */
#ifdef SOUND_JINGLES
/* The test controls of the --sound ROM (test_sound_events.py): the harness writes an event + 1 or a jingle song + 1 here and the loop makes the call once a frame, so the real functions run in
 * the main loop. Part D wires the events to the game. */
#ifndef ARENA                           /* the arena has no test controls (3 RAM bytes): its events come from the game itself (task 13.4 part D1) */
unsigned char snd_test_ev;
unsigned char snd_test_ev2;             /* a second event in the same frame: the pending request keeps the higher priority */
unsigned char snd_test_jingle;
#endif
static void tour_sound(void)
{
#ifdef HUD
    sound_max_health = ph_max_health;
#else
    sound_max_health = START_MAX_HEALTH;
#endif
    sound_frame();
#ifndef ARENA
    if (snd_test_ev != 0) {
        sound_event((unsigned char)(snd_test_ev - 1));
        snd_test_ev = 0;
    }
    if (snd_test_ev2 != 0) {
        sound_event((unsigned char)(snd_test_ev2 - 1));
        snd_test_ev2 = 0;
    }
    if (snd_test_jingle != 0) {
        sound_jingle((unsigned char)(snd_test_jingle - 1));
        snd_test_jingle = 0;
    }
#endif
}
#endif
#if defined(SOUND_JINGLES) && defined(BOSS_SPRITES)
/* Task 13.4 part E (R46.3): the Boss music. boss_mu_seq counts the requests of boss.c (BM_BOSS from boss_room_load, BM_AREA from boss_defeat; under -D SOUND_EVENTS boss_defeat makes one request, so the
 * once-a-frame read sees it). The song is started with sound_music, so an Item jingle during the fight restarts the Boss song. A Boss Room entered by a Fade_Transition with music loads while the
 * playfield is black: the song waits (bm_wait, set by MU_STOP) for the first fade-in frame, where fade.c's MU_AREA starts it instead of the Area song (R13.7). */
static unsigned char bm_done;                       /* boss_mu_seq as of the last request handled */
static unsigned char bm_on;                         /* the Boss is alive and its music is the one that plays (or is waiting for the fade-in) */
static unsigned char bm_wait;                       /* the music was stopped for a fade: nothing starts before MU_AREA */
static unsigned char bm_song;                       /* BR_MUSIC of the Boss */
static unsigned char bm_area;                       /* the song of the Area of the loaded Room: the one that plays when the Boss is gone */
static void tour_boss_music(void)
{
    if (boss_mu_seq == bm_done) {
        return;
    }
    bm_done = boss_mu_seq;
    if (boss_mu_req == BM_BOSS) {
        if (boss_mu_song != 0xFF) {
            bm_on = 1;
            bm_song = boss_mu_song;
            if (!bm_wait) {
                sound_music(bm_song);
            }
        }
    } else if (boss_mu_req == BM_AREA) {
        if (bm_on) {
            bm_on = 0;
            sound_music(bm_area);                   /* the Area music from its start; the song start replaces the Boss song, no stop is needed */
        }
    }
}
#endif
static void tour_music(void)
{
    if (mu_seq == mu_done) {
        return;
    }
    mu_done = mu_seq;
    switch (mu_req) {
    case MU_STOP:
#ifdef SOUND_JINGLES
#ifdef BOSS_SPRITES
        bm_on = 0;                          /* a new Room load follows: a Boss that is there asks again (BM_BOSS) */
        bm_wait = 1;
#endif
        sound_stop();
#else
        AUDIO_STOP_MUSIC();
#endif
        break;
    case MU_JINGLE:
#ifdef SOUND_JINGLES
        sound_intro(TOUR_SONG_INTRO);       /* task 13.4 part E: the real jingle once; fade.c's MU_AREA owns the start of the Area music */
#else
        AUDIO_PLAY_MUSIC(TOUR_SONG_INTRO);
#endif
        break;
    case MU_AREA:
#ifdef SOUND_JINGLES
#ifdef BOSS_SPRITES
        bm_wait = 0;
        bm_area = tour_area_song(mu_area);
        if (bm_on) {
            sound_music(bm_song);           /* the Boss Room of a Fade_Transition: the Boss music starts with the fade-in */
            break;
        }
#endif
        sound_music(tour_area_song(mu_area));   /* remembered as the song that follows a jingle */
#else
        AUDIO_PLAY_MUSIC(tour_area_song(mu_area));
#endif
        break;
    default:
        break;
    }
}

void tour_run(void)
{
    unsigned char pad;
    unsigned char last = 0;
    unsigned char pressed;
    unsigned char r;
#ifdef ARENA
    unsigned char ar_after = 0;         /* swing_draw: frames the Swing is still drawn after its active phase */
    blast_t ar_blast;                   /* explode_frame: the followed projectile and the explosion */
#endif
    tour_init();
    rs_room = PLAYTEST_ROOM;            /* the Starting_State is the Respawn_Location until an Area change (R13.8) */
    rs_x = playtest_entry_x;
    rs_y = playtest_entry_y;
#ifdef ARENA
    tx_oam_first = sprite_budget_table[0];  /* the outgoing Room's Sprites (decision 5 of sprites-13-3.md): the entries behind the Player's, which oam_build keeps at the Player budget (6): the Player projectiles and the Swing, the Enemies,
                                           the Enemy projectiles, the pickups, the Grapple_Point rings and the explosion (compact, in that order, to the end of the OAM; part F2); the Player is not carried (fix pass H1: the shots move with the outgoing Room) */
    tx_oam_count = (unsigned char)(64 - sprite_budget_table[0]);
#else
    tx_oam_first = BOX_OAM_FIRST;       /* the outgoing Room's Sprites: none (see the top of this file) */
    tx_oam_count = 0;
#endif
#ifdef ARENA
    ar_blast.t = 0;
    ar_blast.slot = EX_NONE;
    wpn_new_game(0);                    /* a New Game: no Temporary_Weapon, the Item_Ammo at its start (R23.31); the Main_Weapon is a constant of weapon.s, so the argument is ignored */
#elif !defined(HUD)
    row3_init();
#endif
#ifndef FLOW                           /* task 14.1: a ROM with flow.c fires game_start in flow_new_game, once */
    HOOK_FIRE(HK_GAME_START, 0, 0, 0);  /* task 13.6: the loop of the tours has no New Game screen (flow_new_game fires it in the flow ROMs); the start of the loop is the start of the game, before any room_enter */
#endif
    for (;;) {
        pad = pad_read_stable();
        playtest_pad = pad;
        pressed = pad & (unsigned char)~last;           /* buttons that went down this frame */
        last = pad;
#ifdef HUD
        if (pressed & PH_PAD_START) {                   /* the test controls of the --hud ROM (parts C2 and D, see hud_test_action): START steps the action, B does it, SELECT is wpn_select; START is not the pause here */
            if (++hud_act >= HUD_ACT_COUNT) {
                hud_act = 0;
            }
        }
        pad &= (unsigned char)~PH_PAD_START;
        if ((pressed & PH_PAD_B) && ph_state != PH_ST_DEAD && ph_state != PH_ST_IN_TRANSITION) {
            hud_test_action(pad);
        }
#endif
        r = transition_frame(pad);
#ifdef MESSAGES
        if (r == TF_GAMEPLAY && (boss_seen & BS_CARD)) {
#ifdef POPUP
            popup_card();
#else
            message_card();                             /* task 13.5 part F (R32.5, R22.8): the Boss's title card, the Player frozen, until boss_timer has run out; the frames run inside */
#endif
        }
#endif
        tour_music();
#ifdef SOUND_JINGLES
        tour_sound();
#endif
        if (r == TF_GAMEPLAY) {
            if (ph_state == PH_ST_DEAD) {
                if (pressed & PH_PAD_SELECT) {
                    (void)transition_respawn();         /* the fade runs from the next frame */
                }
            } else {
                pt_hazard_damage();                     /* before the Physics_Step: R19.2 counts the frames from this one */
            }
            physics_step(pad);
            camera_update();
#ifdef HUD
            if (ph_state != PH_ST_DEAD) {               /* the weapon timers and the SELECT cycle (R23.9, R23.30; no combat code in this ROM, so the loop calls them); in the DEAD state SELECT is the respawn button */
                wpn_frame();
                if (pressed & PH_PAD_SELECT) {
                    (void)wpn_select();
                }
            }
#endif
            if (ph_state != PH_ST_DEAD) {
#ifdef MESSAGES
                if (triggers_test(pad) == TR_LOCKED) {
                    gate_blocked();                     /* R11.25: the blocked sound under -D SOUND_EVENTS; no message and no HUD change (task 13A.11) */
                }
#else
                (void)triggers_test(pad);               /* a hit leaves IN_TRANSITION; the next frame's transition_frame begins the transition */
#endif
            }
#ifdef ARENA
            if (rl_type == RL_VERTICAL) {               /* design 5.6, as the probe of world_probe.c: the Camera_View, then the Enemies, the spawn scan and the combat frame */
                vcam_y = rl_cam;
                cam_x = 0;
            } else {
                cam_x = rl_cam;
                vcam_y = 0;                             /* fix pass H1: proj_draw reads both; the value of the last Vertical_Scrolling Room stayed here and moved the shots of the other Rooms */
            }
            if (ph_state == PH_ST_DEAD && (wpn_tmp_type != WPN_NONE || wpn_swing_phase != SW_IDLE)) {
                wpn_death();                            /* the frame the Player dies (task 10.7 part G1b, decision 25; no flag byte, RAM has 8 free): the Temporary_Weapon goes, the Special_Items and their Item_Ammo stay, a Swing ends (R23.31);
                                                           the test is false after the call, so it runs once per death */
            }
            if (!ph_paused) {                           /* the pause holds the Enemies, the spawns, the weapon timers and the shots too (R22.13); the draws below repeat the frozen picture */
                enemy_frame();
                if ((playtest_frames & ARENA_SPAWN_MASK) == ARENA_SPAWN_PHASE && pool_has_free()) {     /* the spawn scan every 4th frame and only while an Enemy_Pool entry is free (task 10.7 part D3,
                                                                                                           decision 15: it costs 2,800 cycles and cannot spawn into a full pool); not the frame of the weapon field look (frames & 3 = 0) */
                    (void)spawn_frame(ARENA_SPAWN_MARGIN, ARENA_MAX_SPAWNS, rl_blob);
                }
                if ((pressed & PH_PAD_SELECT) && ph_state != PH_ST_DEAD) {
                    (void)wpn_select();                     /* the SELECT cycle (R23.9, R23.16); in the DEAD state SELECT is the respawn button (task 10.7 part D2) */
                }
                r = (unsigned char)combat_frame(pad, pressed & PH_PAD_B);     /* the sounds (weapon fire, melee swing, grapple, grapple miss, insufficient Ammo, damage, death) are the SOUND_EVENT hooks of weapon.s, grapple.s and physics.s (task 13.4 part D1) */
            } else {
                r = 0;
            }
            ar_blast.shot = (r == WF_SHOT);
            if (ar_blast.shot || ar_blast.t || ar_blast.slot != EX_NONE) {
                explode_frame(&ar_blast);              /* only on a shot, while a detonating projectile is followed, or during an explosion */
            }
            pickup_frame();                             /* after the combat frame: collect the pickups (task 10.7 part C) */
            ar_after = swing_draw(ar_after);                    /* the Swing's box for the builder (part D1; the Grapple_Point rings are drawn by the builder from the Room blob, engine fix list item 6) */
#else
            draw_player();
#endif
        } else if (r == TF_RUNNING) {
            if (tf_mode == TF_M_SCROLL) {
                pt_draw_box_at(tx_px, tx_py, 0);
            } else {
                pt_draw_box_at(0, 0, 1);                /* a fade or a respawn: the Player is not drawn (R14, 9.4) */
            }
        } else {
            if (tf_flags & TF_RESPAWN) {
                revive();
            }
#ifndef ARENA
            draw_player();
#endif
        }
#ifndef HUD                                     /* the diagnostic status line (row 2) is not in the --hud ROM: row 2 is the HUD's */
        pt_draw_hud();
#ifdef ARENA
        hud_update();                                   /* the Weapon_Meter at the right of the status line (task 13.1 part H) */
#endif
#else
        hud_update();                                   /* the dirty-flag redraw of the HUD (task 13.1 part C2) */
#endif
#if !defined(ARENA) && !defined(HUD)
        tour_draw_row3();
#endif
#ifdef ARENA
        HOOK_FIRE(HK_FRAME_UPDATE, 0, 0, 0);            /* task 13.6: after all game logic, before the OAM is built (decision 8) */
        oam_build(&ar_blast);                           /* after all game logic of the frame (R30); the arena draws every Sprite here (parts F1 and F2): the Player, the Player projectiles and the Swing, the Enemies, the Enemy projectiles, the pickups, the rings and the explosion */
#elif defined(SPRITES)
#ifdef BOSS_SPRITES
        boss_frame();                                   /* task 13.3 part E2: the Boss and the Items pool run in the boss sprite ROM; item_frame draws nothing there (item_a.s), oam_build does */
        item_frame();
#ifdef SOUND_JINGLES
        tour_boss_music();                              /* task 13.4 part E: after boss_frame, so a defeat of this frame and a Room load of this frame are requests of this frame (R46.3); the NMI at the end of the frame starts the song */
#endif
#endif
        HOOK_FIRE(HK_FRAME_UPDATE, 0, 0, 0);            /* task 13.6: after boss_frame and item_frame, before the OAM is built (decision 8) */
        oam_build();                                    /* after all game logic of the frame (R30) */
#else
        HOOK_FIRE(HK_FRAME_UPDATE, 0, 0, 0);            /* task 13.6: the ROMs without the OAM builder (the --hud ROMs): after the HUD update, the last of the frame's logic */
#endif
        anim_tick();                                    /* task 13A.13: the Tile_Animation, once a pass (held by a pause; a Message_Screen runs inside a pass) */
        wait_frame();
        ++playtest_frames;
    }
}
#pragma code-name(pop)
#endif /* TOUR */
