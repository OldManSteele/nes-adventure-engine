/* The game ROM (task 14.1, `nesbuild build <project> --game`, -D GAME): the entry point and the main loop of a real game. Linked only into the game ROM; every other ROM keeps its bytes.
 * It is the --flow-sound ROM (the combined world and combat code, the Boss and Items code, flow.c with the title, lives, the death sequence, Game Over, Continue and the Save_Slot, and the Sound_Engine with the
 * converted tracks) plus the HUD (hud.c, hud_a.s) and the OAM builder (oam_build.s), with no probe and no viewer: this file replaces viewer.c, world_probe.c and lookup_probe.c.
 * main is in the fixed bank; the loop (game_run) is in code bank 8 with the HUD code (rom.py GAME_CODE_BANKS), so hud_update is a plain call. The OAM builder is in code bank 9.
 * The frame (one pass of the loop): the controller; flow_frame (the flow, the Save_Record write); while the flow plays (FL_PLAY): transition_frame, and on a gameplay frame the Physics_Step, the
 * Camera, the Doorway and Door test (gate_blocked on TR_LOCKED), then unless paused the Enemies, the spawn scan, the weapon select and the combat frame, then the Boss and the Items, and env_frame; after the flow: the HUD,
 * the frame_update hook, the OAM builder, the music requests, the Tile_Animation, wait_frame. Guide: docs/engineering-notes/task-14/14.1-game-rom.md. */
#ifdef GAME
#include "config_generated.h"
#undef ROOM_COUNT                      /* rload.h reads the Room count from room_dir, as in rload.c */
#include "frame.h"
#include "world.h"
#include "rload.h"
#include "split.h"          /* hud_y (task 30) */
#include "fade.h"
#include "rules.h"
#include "physics.h"
#include "mmc3.h"
#include "oam.h"
#include "flow.h"
#include "enemy.h"
#include "combat.h"
#include "weapon.h"
#include "boss.h"
#if defined(BOSS) && BOSS_DEF_COUNT > 0
unsigned int boss_touch(void);      /* boss_a.s, code bank 7 in the game ROM: 0, or the center x of the Boss when its box touches the Player (the damage is in boss_reserve[BRS_TOUCH]) */
#endif
#include "item.h"
#include "hooks.h"
#include "hud.h"
#ifdef ENV
#include "env.h"           /* env_frame (code bank 7) */
#endif
#include "explode.h"       /* blast_t */
#include "arena_blast.h"   /* generated: BLAST_KIND (0 when no projectile detonates); STRIKE_WEAPON and STRIKE_HALF for a stun Weapon of a burst projectile */
#define STRIKE_FLASH 4             /* spell 4: the passes of the screen flash at the start of the strike's ring */
#include "proj.h"          /* proj_kind */
#include "message.h"       /* message_card (bank 4; the Ability message is called by item.c) */
#include "audio.h"
#include "sound.h"             /* task 15 part B5: sound_music (the song that follows an Item jingle) and sound_stop; the second stream is linked (-D SOUND_JINGLES) */
#include "audio_events.h"      /* generated: AUDIO_SONG_TITLE, AUDIO_SONG_READY, AUDIO_SONG_OVER */
#include "tour_music.h"        /* generated: TOUR_SONG_INTRO, TOUR_SFX_DEATH, tour_area_song() */

/* The names that the probes defined in the other combat ROMs (world_probe.c; task 10.5 part C2a): the Camera_View of the combat code, the Main_Weapon row (item.c changes it on an upgrade, save.c saves it),
 * the Boss_Vulnerable_Flag of the targets, and proj_active for weapon.s. */
unsigned char wpn_main;
unsigned int cam_x;
unsigned int vcam_y;
unsigned char tgt_boss_vuln;
unsigned char wp_margin = CFG_SPAWN_MARGIN;     /* enemy.c ENTRY_MARGIN: the Spawn_Margin of the entry wave of a Room (R29.24) */
unsigned char playtest_frames;          /* main-loop passes: the invincibility flicker of the OAM builder and the HUD's frame phase */
const unsigned char ob_player_sprite = PLAYER_SPRITE;   /* the builder reads the Player's Sprite_Definition index here (as tour.c) */
/* The OAM builder's state that tour.c defines for the arena (oam_build.s): the Animation state (id, step, frames left) of each Enemy_Pool entry and of each of the 8 projectile slots. The builder's ob_act list holds at most 10 entries. */
unsigned char ob_eanim[3 * ENEMY_COUNT];
unsigned char ob_panim[3 * 8];
typedef char game_enemy_pool_fits_ob_act[11 - ENEMY_COUNT];     /* a pool of more than 10 does not compile */
#ifdef STUN                             /* -D STUN without a burst projectile: the byte exists (explode_a.s, oam_build.s read it) and stays 0 */
unsigned char strike_fx;                /* spell 4 (R64): 1 while game_blast is the strike's ring (around the mage, radius STRIKE_HALF; oam_build reads ex_r2) and the screen flash runs; a thrown detonating projectile ends it (game_play) */
#endif
blast_t game_blast;                     /* task 15 part B2: the arena's blast_t (explode.h): explode_frame follows a detonating projectile in it and oam_build draws the explosion from it (8 bytes of RAM; game_run sets slot EX_NONE) */
extern unsigned char ob_swing[6];       /* oam_build.s: the Swing's box of this frame (swing_draw); byte 4 is its width, 0 = nothing to draw */
extern const unsigned char sprite_budget_table[];
unsigned char __fastcall__ proj_count_direct(unsigned char id);
unsigned char __fastcall__ proj_active(unsigned char id)
{
    return proj_count_direct(id);
}
#ifndef HOOKS
void hook_fire(unsigned char event, unsigned char room)
{
    (void)event;                        /* a game without config/hooks.yaml: the Engine's hook sites call nothing */
    (void)room;
}
#endif

void game_run(void);                    /* code bank 8; main maps the bank and calls it plainly (the trampoline's stack bytes would stay under every frame of the game) */

void main(void)
{
    ppu_mask = 0;                       /* rendering stays off until the first Room is drawn */
    wait_frame();
    room_load(0);
    ppu_mask = 0;                       /* the Room is not shown: the game starts on the title (game_run blackens the palettes, then turns rendering on) */
    wait_frame();                       /* 2026-12: room_load turns the NMI on at its end; the boot work that followed it ran into the next vblank (a lag frame since task 30). One handover first */
    mmc3_set_r6(8);                     /* code bank 8 stays mapped at $8000 for the whole game: every banked call from the loop maps it back (call_bank), and the NMI keeps _bank_r6 */
    game_run();                         /* never returns */
}

#define IN_BANK8
#pragma code-name(push, "BANK8")
#pragma rodata-name(push, "BANK8")
#pragma wrapped-call(push, call_bank, 9)
void oam_build(void);                   /* oam_build.s, code bank 9 */
unsigned char __fastcall__ swing_draw(unsigned char after);    /* arena_draw_a.s (code bank 9 in the game ROM): the Swing's Melee_Hitbox of this frame, left for the builder, after the combat frame */
#pragma wrapped-call(pop)

#define GAME_SPAWN_MASK  3              /* the spawn scan runs every 4th gameplay frame (the arena's rate, task 10.7 part D3) */
#define GAME_SPAWN_PHASE 2
#define GAME_DESPAWN_PHASE 0            /* and the despawn test of design 5.6 step 6 on another of the four */

extern const unsigned char sprite_table[];
extern const unsigned char sprite_table_bank;
#pragma zpsym("sprite_table_bank")

static unsigned char gm_done;           /* mu_seq as of the last music request handled */
static unsigned char gm_hidden;         /* 1 while the OAM holds no Sprite because the flow's title or fade is up (see game_run) */
static unsigned char gm_after;          /* swing_draw: frames the Swing is still drawn after its active phase */
static unsigned char gm_frames;         /* gameplay frames, for the spawn and despawn phases */

/* The music requests of fade.c and flow.c (fade.h) and the Boss music requests of boss.c (boss.h, as tour_boss_music of tour.c) as Sound_Engine requests, after flow_frame on a pass where one of the two
 * counters moved. Code bank 7 (bank 8 is nearly full); game_run calls it through the bank trampoline only then. tour_area_song (tour_music.h) is in the fixed bank. */
static unsigned char gm_bdone;          /* boss_mu_seq as of the last Boss request handled */
static unsigned char gm_bon;            /* the Boss is in the loaded Room and its song is the one that plays (or waits for the fade-in) */
static unsigned char gm_bsong;          /* its song (BR_MUSIC) */
static unsigned char gm_bseen;          /* boss_mu_seq as of the last pass (game_run) */
#pragma code-name(push, "BANK7")
#pragma rodata-name(push, "BANK7")
void game_music(void)
{
    if (boss_mu_seq != gm_bdone) {      /* the Boss music (R46.3): BM_BOSS from boss_room_load, BM_AREA from boss_defeat */
        gm_bdone = boss_mu_seq;
        if (boss_mu_req == BM_BOSS && boss_mu_song != 0xFF) {
            gm_bon = 1;
            gm_bsong = boss_mu_song;
            if (fd_phase == FP_IDLE && fl_phase == FL_PLAY) {
                sound_music(gm_bsong);          /* task 15 part B5: sound_music remembers the song, so an Item jingle in the fight returns to it. A Transition_Scroll arrival: on the next pass; a Fade_Transition or a respawn load: its fade-in (MU_AREA below) starts it; the boot load (under the title): never */
            }
        } else if (boss_mu_req == BM_AREA && gm_bon) {
            gm_bon = 0;
            sound_music(tour_area_song(rl_area));           /* the Boss is gone: the Area music again */
        }
    }
    if (mu_seq == gm_done) {
        return;
    }
    gm_done = mu_seq;
    switch (mu_req) {
    case MU_STOP:
        gm_bon = 0;                     /* a load follows: a Boss that is there asks again */
        AUDIO_STOP_MUSIC();
        break;
    case MU_JINGLE:
        AUDIO_PLAY_MUSIC(TOUR_SONG_INTRO);
        break;
    case MU_AREA:
        sound_music(gm_bon ? gm_bsong : tour_area_song(mu_area));         /* the first fade-in frame: the Boss song in a Boss Room with its Boss (the song an Item jingle returns to) */
        break;
    case MU_TITLE:
        AUDIO_PLAY_MUSIC(AUDIO_SONG_TITLE);
        break;
#ifdef WIN_FLAG
    case MU_WIN:                        /* the ending screen: its jingle, or silence */
#ifdef AUDIO_SONG_WIN
        AUDIO_PLAY_MUSIC(AUDIO_SONG_WIN);
#else
        AUDIO_STOP_MUSIC();
#endif
        break;
#endif
    case MU_READY:
        AUDIO_PLAY_MUSIC(AUDIO_SONG_READY);
        break;
    case MU_OVER:
        AUDIO_PLAY_MUSIC(AUDIO_SONG_OVER);
        break;
    case MU_DEATH:
        AUDIO_PLAY_SFX(TOUR_SFX_DEATH, AUDIO_SFX_STREAM0);
        break;
    default:
        break;
    }
}
#pragma rodata-name(pop)
#pragma code-name(pop)
#pragma wrapped-call(push, call_bank, 7)
void game_music(void);
#pragma wrapped-call(pop)
#pragma wrapped-call(push, call_bank, 7)
void hazard_frame(void);                /* hazard_a.s (task 18.2, code bank 7): hazard contact and the Bottomless_Pit, once in a gameplay frame */
void env_hazard_frame(void);            /* hazard_a.s with -D ENV: env_frame and then hazard_frame in one banked call */
#pragma wrapped-call(pop)
#pragma wrapped-call(push, call_bank, 8)
void game_blast_frame(void);     /* explode.c (task 15 part B2; code bank 8 since 2026-12, bank 7 was 98 percent full): explode_frame on a shot, while a projectile is followed and during an explosion; oam_build draws it */
#pragma wrapped-call(pop)
#if defined(BOSS) && BOSS_DEF_COUNT > 0
/* Task 29.4 (R33.1): the Boss's contact damage, as enemy_contact does for an Enemy; boss_frame (boss.c) calls it at the end of each gameplay frame: when boss_touch (boss_a.s, this bank) finds the Boss's box over the Player_Hitbox and the Player can be hurt,
 * damage_player with the Boss's contact damage, the source at the center x of the Boss's box. Only a game ROM with a Boss has it, so the other ROMs keep their bytes. */
#pragma code-name(push, "BANK7")
void game_boss_contact(void);
void game_boss_contact(void)
{
    unsigned int bx = boss_touch();
    if (bx) {
        (void)damage_player(boss_reserve[BRS_TOUCH], PH_DMG_HIT, (int)bx);
    }
}
#pragma code-name(pop)
#endif
/* The once-only start of game_run, in code bank 7 (code bank 8 is full): the Player_Hitbox, the OAM carry of a Transition_Scroll and the explosion record. */
#pragma code-name(push, "BANK7")
#pragma rodata-name(push, "BANK7")
void game_boot(void)
{
    const unsigned char *e;
    mmc3_set_r7((unsigned char)(unsigned)&sprite_table_bank);          /* the Player_Hitbox from the Player's sprite_table entry (bytes 6 to 9), as playtest.c load_hitbox */
    e = sprite_table + *(const unsigned int *)(sprite_table + 1 + 2 * PLAYER_SPRITE);
    ph_hbw = e[6];
    ph_hbh = e[7];
    ph_hbx = e[8];
    ph_hby = e[9];
    tx_oam_first = sprite_budget_table[0];      /* the outgoing Room's Sprites of a Transition_Scroll: the entries behind the Player's region (the builder keeps it at the Player budget) to the end of the OAM */
    tx_oam_count = (unsigned char)(64 - sprite_budget_table[0]);
    game_blast.slot = EX_NONE;          /* task 15 part B2: no projectile followed, no explosion (BSS starts at 0, which would be slot 0) */
}
#pragma rodata-name(pop)
#pragma code-name(pop)
#pragma wrapped-call(push, call_bank, 7)
void game_boot(void);
#pragma wrapped-call(pop)
#ifdef POPUP_PROBE
#pragma wrapped-call(push, call_bank, 7)
void popup_frame(unsigned char pressed);        /* popup.c (task 15A.1, the --popup probe ROM only, code bank 7) */
#pragma wrapped-call(pop)
extern unsigned char popup_busy;
#endif
#ifdef STUDIES
/* Task 28.9 (R59.1 to R59.6, D12 to D16): the Desk and the Teleport_Menu of a game with Studies (-D STUDIES, the --game ROM of a project with `studies`; build_tool/nesbuild/studies.py writes studies_generated.h and the menu
 * texts, which are pop_text entries of the Message_Popup). game_play calls desk_use on an Up press while the Player stands (a frame without an Up press pays one bit test). The menu logic is here, in code bank 8; popup.c (code
 * bank 7) draws the band: desk_open (the Message_Popup opened once), desk_text (a change of text: the two text rows drawn again in place, about 10 frames) and desk_close (the Room restored).
 * The Desk: the Room is study_room[i] and the Player_Position is within DESK_DX pixels of study_x[i] and DESK_DY of study_y[i] (a Desk is half a Metatile wide; the Player's hitbox stands on it). The check runs before the
 * Physics_Step and the Doorway and Door test of the frame, so a Door on the same spot would lose the Up press to the Desk: a Desk is placed away from Doors (the fixture's are). The menu state is in locals (the soft
 * stack): no RAM of its own. Nothing lags: one wait_frame a pass in the loops; the Player, the Enemies and the Camera wait (PH_ST_FROZEN), the Sprites and the music go on. */
#define DESK_DX       8              /* the Player_Position may be this far from the Desk's, either way, in pixels */
#define DESK_DY       8
#define PAD_MENU      (PH_PAD_UP | PH_PAD_DOWN | PH_PAD_A | PH_PAD_B)
#pragma wrapped-call(push, call_bank, 7)
unsigned char desk_open(void);          /* popup.c */
unsigned char desk_text(unsigned char id, unsigned char last);
void desk_close(void);
#pragma wrapped-call(pop)
#include "save.h"
#include "studies_generated.h"
static unsigned char study_saved(unsigned char k)
{
    unsigned char b = study_flag[k];
    return (unsigned char)((defeated_flags[b >> 3] >> (b & 7)) & 1);
}
/* The next Study whose Saved flag is set after `from` (step 1) or before it (step STUDY_COUNT - 1), wrapping; `from` itself when it is the only one. */
static unsigned char study_next(unsigned char from, unsigned char step)
{
    unsigned char k = from, n;
    for (n = 0; n < STUDY_COUNT; ++n) {
        k = (unsigned char)(k + step);
        if (k >= STUDY_COUNT) {
            k = (unsigned char)(k - STUDY_COUNT);
        }
        if (study_saved(k)) {
            return k;
        }
    }
    return from;
}
/* R59.3: the Saved flag of Study i, Health and Mana full, the Respawn_Location the Desk, and the Save_Record written directly (not through save_request: the Save_Point keys do not apply to a Desk). */
static void desk_save(unsigned char i)
{
    unsigned char b = study_flag[i];
    defeated_flags[b >> 3] |= (unsigned char)(1 << (b & 7));
    ph_health = player_health_max;
#ifdef MANA
    wpn_mana = wpn_mana_max;
#endif
    rs_room = study_room[i];
    rs_x = study_x[i];
    rs_y = study_y[i];
    save_write();
    SOUND_EVENT(AEV_ITEM_COLLECT);
}
/* Returns 0 when the Player is not at a Desk (or the menu could not open): nothing happened, game_play goes on. Returns 1 when the menu was used: game_play ends its pass. Returns 2 when a teleport has begun (ph_state is PH_ST_IN_TRANSITION). */
unsigned char desk_use(void)           /* not static: the harness measures it (test_harness/lua/study_world.lua) */
{
    unsigned char i, show, pad, last, pressed, pending = 0, mode = 0, cur = 0, sel = 0, go = 0;
    unsigned int px, py;
    for (i = 0; i < STUDY_COUNT; ++i) {
        if (study_room[i] == rl_index) {                /* a byte compare for each Study; the 16-bit test only in the Room of a Desk */
            px = (unsigned int)ph_x[1] | ((unsigned int)ph_x[2] << 8);
            py = (unsigned int)ph_y[1] | ((unsigned int)ph_y[2] << 8);
            if ((unsigned int)(px - study_x[i] + DESK_DX) <= 2 * DESK_DX && (unsigned int)(py - study_y[i] + DESK_DY) <= 2 * DESK_DY) {
                break;
            }
        }
    }
    if (i == STUDY_COUNT || !request_state(PH_ST_FROZEN)) {
        return 0;
    }
    if (desk_open()) {
        last = pad_read_stable();
        for (;;) {
            wait_frame();
            pad = pad_read_stable();
            pressed = (unsigned char)((pad & ~last) | pending);
            last = pad;
            pending = 0;
            show = 0xFF;                                /* the text to draw after this pass, 0xFF none */
            if (!mode) {
                if (pressed & (PH_PAD_UP | PH_PAD_DOWN)) {
                    cur ^= 1;
                    show = cur ? STUDY_TEXT_TELEPORT : STUDY_TEXT_SAVE;
                } else if (pressed & PH_PAD_B) {
                    break;
                } else if (pressed & PH_PAD_A) {
                    if (!cur) {
                        desk_save(i);
                        break;
                    }
                    sel = study_next(STUDY_COUNT - 1, 1);   /* the first Study with its flag set (from the last one, one step wraps to 0) */
                    if (study_saved(sel)) {
                        mode = 1;
                        show = STUDY_TEXT_FIRST + sel;
                    }
                }
            } else if (pressed & (PH_PAD_UP | PH_PAD_DOWN | PH_PAD_LEFT | PH_PAD_RIGHT)) {
                sel = study_next(sel, (pressed & (PH_PAD_DOWN | PH_PAD_RIGHT)) ? 1 : STUDY_COUNT - 1);
                show = STUDY_TEXT_FIRST + sel;
            } else if (pressed & PH_PAD_B) {
                mode = 0;
                show = STUDY_TEXT_TELEPORT;
            } else if (pressed & PH_PAD_A) {
                go = 1;
                break;
            }
            if (show != 0xFF) {
                pending = desk_text(show, last);
                last = pad_read_stable();
            }
        }
        desk_close();
    }
    (void)request_state(ph_resume);                     /* R22.10 */
    while (pad_read_stable() & PAD_MENU) {
        wait_frame();                                   /* the press that closed the menu is not a jump or a shot of the next pass */
    }
    ph_prev = pad_read_stable();
    if (go) {
        /* R59.4, D15: the Direct_Load fade of a Door (fade.c; transition_frame runs it, rules.c arrive ends it standing), no Area_Intro and no Respawn_Location change (no FD_CHECK); the music only when the Area changes.
         * Health, Mana, Item_Ammo and the Temporary_Weapon are not touched. */
        fd_dest = study_room[sel];
        fd_ex = study_x[sel];
        fd_ey = study_y[sel];
        fd_area = room_peek_area(fd_dest);
        fd_flags = (unsigned char)(fd_area != rl_area ? (FD_MUSIC | FD_INTRO) : 0);     /* R59.4 (amended in task 29.3): the destination Area's Area_Intro when the Area changes */
        if (request_state(PH_ST_IN_TRANSITION)) {
            tf_flags = 0;
            tf_mode = TF_M_FADE;
            fd_phase = FP_OUT;
            fd_t = 0;
        } else {
            go = 0;
        }
    }
    return (unsigned char)(1 + go);
}
#endif
/* One gameplay frame (no transition running, the flow in FL_PLAY). */
static void game_play(unsigned char pad, unsigned char pressed)
{
#ifdef POPUP_PROBE
    if (popup_busy || (pressed & PH_PAD_SELECT)) {      /* the Message_Popup probe: SELECT opens it and closes it; the Player, the Enemies and the Camera wait while it shows */
        popup_frame(pressed);
        return;
    }
#endif
#ifdef STUDIES
    if ((pressed & PH_PAD_UP) && ph_state == PH_ST_GROUNDED && !ph_paused) {      /* task 28.9 (R59.2): Up at a Desk opens the Teleport_Menu; a frame without an Up press pays this one test */
        unsigned char d = desk_use();
        if (d) {
            if (d == 2) {
                hook_fire(HK_ROOM_EXIT, rl_index);      /* the exit hook of the Room that the teleport leaves (rules.c begin does the same for a Door) */
            }
            return;
        }
    }
#endif
    if (boss_seen & BS_CARD) {
#ifdef POPUP
        if (ph_state != PH_ST_DEAD) {
            oam_build();                /* task 15A.3 part B2: the card runs its whole display in this pass, before the builder below has run (the first pass after a fade): the Player and the Boss are in the OAM that the NMI copies during the card */
        }
        popup_card();                   /* task 15A.3: the card as a popup (popup.c, code bank 7) */
#else
        message_card();                 /* R32.5, R22.8: the Boss's title card, the Player frozen, until boss_timer has run out (message.c, code bank 4) */
#endif
    }
#ifdef LEVITATE
    ph_lev_ok = ability_has(LEVITATE_ABILITY);  /* task 28.8: the Ability_Mask decides each frame whether the hover is available */
#endif
#ifdef SLIDE
    ph_slide_ok = ability_has(SLIDE_ABILITY);   /* the slide in the --game ROM (the mage): the Ability_Mask decides each frame whether a slide may start, as the hover above */
#endif
    physics_step(pad);
    camera_update();
    if (ph_state != PH_ST_DEAD) {       /* the Player is dead: only the Swing's box is cleared (below); flow_frame begins the death sequence on the next pass */
#ifdef GATES
    gate_update();                      /* tr_gates of every gate from the Ability_Mask, each frame (task 13.5 part E: item_apply calls it on a grant too) */
    if (triggers_test(pad) == TR_LOCKED) {
        gate_blocked();                 /* R11.25: the blocked sound (task 13A.11: no message) */
    }
#else
    (void)triggers_test(pad);           /* a hit leaves IN_TRANSITION; the next transition_frame begins the transition */
#endif
    if (rl_type == RL_VERTICAL) {       /* the Camera_View of the combat code (design 5.6) */
        vcam_y = rl_cam;
        cam_x = 0;
    } else {
        cam_x = rl_cam;
        vcam_y = 0;
    }
    if (!ph_paused) {                   /* the pause holds the Enemies, the spawns, the weapon timers and the shots (R22.13) */
        enemy_frame();
        ++gm_frames;
        if ((gm_frames & GAME_SPAWN_MASK) == GAME_SPAWN_PHASE) {
            (void)spawn_frame(CFG_SPAWN_MARGIN, CFG_MAX_SPAWNS_PER_FRAME, rl_blob);
        } else if ((gm_frames & GAME_SPAWN_MASK) == GAME_DESPAWN_PHASE) {
            (void)spawn_frame(CFG_DESPAWN_MARGIN, 0, rl_blob);      /* maxsp 0: the despawn test (enemy.h) */
        }
        if (pressed & PH_PAD_SELECT) {
            (void)wpn_select();         /* the SELECT cycle (R23.9, R23.16) */
        }
#ifdef STRIKE_WEAPON
        if (combat_frame(pad, pressed & PH_PAD_B) != WF_SHOT) {
        } else if (wpn_fire_id == STRIKE_WEAPON) {
            game_blast.x = (int)(ph_x[1] | (ph_x[2] << 8)) + ph_hbx + (ph_hbw >> 1);     /* spell 4 (R64): the ring is centered on the mage, where the strike is */
            game_blast.y = (int)(ph_y[1] | (ph_y[2] << 8)) + ph_hby + (ph_hbh >> 1);
            game_blast.t = BLAST_FRAMES;
            game_blast.slot = EX_NONE;      /* an explosion that was running gives way to the strike */
            strike_fx = 1;
        } else if (BLAST_KIND
            && (proj_kind[0] == BLAST_KIND || proj_kind[1] == BLAST_KIND || proj_kind[2] == BLAST_KIND || proj_kind[3] == BLAST_KIND)) {
            game_blast.shot = 1;
        }
#else
        if (combat_frame(pad, pressed & PH_PAD_B) == WF_SHOT && BLAST_KIND
            && (proj_kind[0] == BLAST_KIND || proj_kind[1] == BLAST_KIND || proj_kind[2] == BLAST_KIND || proj_kind[3] == BLAST_KIND)) {
            game_blast.shot = 1;        /* task 15 part B2: a detonating projectile was just thrown (a shot of another weapon costs nothing here: explode_frame is not called; BLAST_KIND 0 would match a free slot) */
        }
#endif
    }
#ifdef STRIKE_WEAPON
    if (game_blast.shot || game_blast.t || game_blast.slot != EX_NONE) {
        game_blast_frame();             /* explode_frame (code bank 7): the explosion as below, and the strike's ring counts down in it */
    }
    if (strike_fx) {                    /* spell 4 (R64): the screen flash: the greyscale bit of PPUMASK in the first STRIKE_FLASH passes of the ring */
        if (game_blast.slot != EX_NONE) {
            game_blast.t = 0;           /* a detonating projectile was thrown: the record follows it now (its explosion, radius ex_r); the strike's ring ends */
        }
        if (game_blast.t > BLAST_FRAMES - STRIKE_FLASH) {
            ppu_mask |= 0x01;
        } else {
            ppu_mask &= 0xFE;
            if (game_blast.t == 0) {
                strike_fx = 0;
            }
        }
    }
#else
    if (BLAST_KIND && (game_blast.shot || game_blast.t || game_blast.slot != EX_NONE)) {
        game_blast_frame();             /* explode_frame (code bank 7) only on a shot of the kind, while it is followed or during an explosion; it clears game_blast.shot */
    }
#endif
    boss_frame();
    item_frame();
#ifdef ENV
    env_hazard_frame();                 /* task 18.2: env_frame then hazard_frame (below) in one banked call. Task 13A.10, R10.26: the drain and the dark palette set, once in every gameplay frame (not in the death sequence, a fade or a transition frame); a fatal drain makes the state DEAD, which flow_frame sees on the next pass, as a death in the combat frame */
#else
    hazard_frame();                     /* task 18.2: after the Transition triggers (a down Doorway has begun its Transition, R19.9) and the combat code; a fatal hit is the DEAD state that flow_frame sees on the next pass */
#endif
    }
    gm_after = swing_draw(gm_after);    /* after the combat frame (or alone when the Player is dead): the Swing's box for the builder (the Grapple_Point rings and the rope are drawn from the Room blob) */
}

void oam_flicker_reset(void);           /* oam_build.s (fixed bank): the flicker counter and every Animation state back to "none" */
/* The Sprites of the flow's own screens. The title and the fades of the flow (the New Game, a respawn, a Continue: flow.c FL_TITLE and FL_FADE) do not set tf_mode, so the builder's Fade_Transition rule (no Player while tf_mode is
 * TF_M_FADE) does not see them: no Sprite is shown over them. The OAM is hidden once on entering and the builder starts again (with a reset of its state) when the flow is back in FL_PLAY or FL_DEATH. */
static void game_sprites(unsigned char ph)
{
    static unsigned char i;
    if (ph == FL_FADE || ph == FL_TITLE) {
        if (!gm_hidden) {
            gm_hidden = 1;
            for (i = 0; i < 64; ++i) {
                oam_buf[(unsigned char)(i << 2)] = OAM_HIDDEN_Y;
            }
        }
        return;
    }
    if (gm_hidden) {
        gm_hidden = 0;
        oam_flicker_reset();
    }
    oam_build();                        /* once a frame, after all game logic (R30) */
}
/* The HUD_Band shows only in gameplay. On the flow's screens (the title, the Story_Scroll, the Ready_Screen, Game Over, Continue), the Area_Intro and the black load of a New Game or a respawn, the band is
 * hidden. Task 30: the band is 6 tile rows, so its attribute row 1 is shared with the Playfield and the band can no longer be hidden by writing a palette 0 attribute row. The NMI gives the band's 48
 * lines the Y scroll hud_y (split.s): 48 hides the band (the lines show the Playfield's first rows, which are black while the band is hidden), 0 shows it. It goes back to 0 with the first step of the
 * fade-in or gameplay runs (FP_IDLE). In the fade-out it is left as it was, so a fade from gameplay keeps it to the black and the boot keeps it hidden. */
unsigned char hit_stop;                 /* 2026-12: gameplay passes left to skip after a damaging hit on an Enemy (combat.s sets HIT_STOP_FRAMES) */
#pragma wrapped-call(push, call_bank, 7)
void __fastcall__ game_hud_band(unsigned char y);    /* code bank 7 (code bank 8 is nearly full), through the bank trampoline: called only on a change, so a frame pays nothing for it */
#pragma wrapped-call(pop)
#pragma code-name(push, "BANK7")
void __fastcall__ game_hud_band(unsigned char y)    /* y: 48 hides the band, 0 shows it (hud_y also stands for the old flag gm_hud_off: 0 while the band shows) */
{
    hud_y = y;
}
#pragma code-name(pop)
void game_run(void)
{
    static unsigned char pad, last, pressed, ph, n, hb;
    game_boot();                        /* the Player_Hitbox, the OAM carry of a Transition_Scroll and the explosion record (code bank 7, once) */
    audio_init();                       /* the converted tracks of audio.yaml (bank 5) */
    AUDIO_STOP_MUSIC();                 /* audio_init starts song 0 (the first Area's music); the next NMI stops it before its first note: the game starts on the title and its music */
    hud_new_game();
    hud_y = 48;                         /* the band is hidden at the boot load */
    n = 0;
    for (;;) {
        if (tf_enter) {                 /* R14.13, R14.20: the Room enter hook of the transition that completed on the last pass, before any game logic of the destination Room */
            tf_enter = 0;
            hook_fire(HK_ROOM_ENTER, rl_index);
        }
        /* Task 15 part B1: the Enemies, then the Boss and the Items of a fade's destination, on the two passes after fade.c open_destination opened the Room and its gates (a Door arrival with an open
         * gate ran 31,296 cycles in one pass; the Enemies and the Items together on one pass still ran 32,581 into mine_entrance). fd_t is 1, then 2, at the start of exactly one pass each of every FP_LOAD
         * (a load has at least 13 frames: every Room is at least one Playfield wide and high); the playfield is black. room_enter_enemies comes first: it unloads the old Room's Items (item_room_unload). */
        if (fd_phase == FP_LOAD) {
            if (fd_t == 1) {
                room_enter_enemies(fd_dest);            /* R14.12, R29.24, R27.9, R29.13, R29.31: reseed, clear the pool and the Enemy shots, spawn the entry wave */
            } else if (fd_t == 2) {
                boss_room_load(fd_dest);                /* R32.1, R32.4 to R32.7: the Boss and the seal of a Boss Room */
                item_room_load(fd_dest);                /* R43.2, R43.5, R43.15: the Placed_Items and the Boss reward */
            }
        }
        pad = pad_read_stable();
        pressed = pad & (unsigned char)~last;
        last = pad;
        if (n == 0) {                   /* the pass after the boot Room load does nothing else (that load runs over the NMI) */
            n = 1;
        } else if (n == 1) {            /* the title comes first (R51.1): the Room was loaded with rendering off and is never on the screen */
            n = 2;
            (void)flow_title();
            ph = fd_fade ? fd_fade : FADE_FRAMES;       /* fade.c fade_len: the fade-out starts at its black step (3 steps of a quarter in), so the palettes go black at once and no Room fades */
            if (ph < 4) {
                ph = 4;
            }
            fd_t = (unsigned char)(3 * (ph >> 2));
            ph = 0;
        } else {
            if (n == 2) {
                n = 3;
            } else if (n == 3) {        /* the palettes are black since the NMI of the last pass: the screen comes on */
                n = 4;
                ppu_mask = 0x1E;
            }
            ph = flow_frame(pad);
            if (ph == FL_PLAY && hit_stop) {
                --hit_stop;             /* 2026-12: the hit-stop of a damaging hit on an Enemy (combat.s sets it): no gameplay pass, the picture, the HUD and the music go on */
            } else if (ph == FL_PLAY && transition_frame(pad) == TF_GAMEPLAY) {
                game_play(pad, pressed);
            } else {
                ob_swing[4] = 0;        /* no gameplay frame (a transition, the death sequence, a screen of the flow): no Swing */
                gm_after = 0;
            }
        }
        /* gameplay with the band shown (FP_IDLE, FL_PLAY: all three 0): nothing to do, the common case, in assembler (12 cycles; the Boss Room arrival pass has few cycles to spare) */
        __asm__("lda %v", hud_y);
        __asm__("ora %v", fd_phase);
        __asm__("ora %v", ph);
        __asm__("beq %g", hud_shown);
        hb = hud_y;                     /* the HUD_Band rule above */
        if (n < 4 || ph == FL_TITLE || fd_phase == FP_INTRO || fd_phase == FP_READY || (fd_phase == FP_LOAD && ph == FL_FADE)) {
            hb = 48;
        } else if (fd_phase == FP_IDLE || (fd_phase == FP_IN && fd_t != 0)) {     /* fd_t 0: the load ended this pass, the first fade-in step (its palettes) is the next */
            hb = 0;
        }
        if (hb != hud_y) {
            game_hud_band(hb);
        }
hud_shown:
        hud_update();
        HOOK_FIRE(HK_FRAME_UPDATE, 0, 0, 0);    /* after all game logic, before the OAM is built (task 13.6 decision 8) */
        game_sprites(ph);
        /* game_music (code bank 7) only when a request came; a Boss request one pass late, so that the arrival pass of a Transition_Scroll (the tightest frame) pays nothing. In assembler for speed. */
        __asm__("lda %v", mu_seq);
        __asm__("cmp %v", gm_done);
        __asm__("bne %g", music_call);
        __asm__("lda %v", boss_mu_seq);
        __asm__("cmp %v", gm_bdone);
        __asm__("beq %g", music_done);
        __asm__("cmp %v", gm_bseen);
        __asm__("bne %g", music_done);
music_call:
        game_music();
music_done:
        gm_bseen = boss_mu_seq;
        anim_tick();                    /* the Tile_Animation, once a pass (held by a pause) */
        wait_frame();
        ++playtest_frames;
    }
}
#pragma rodata-name(pop)
#pragma code-name(pop)
#endif /* GAME */
