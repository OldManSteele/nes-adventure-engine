; The OAM builder (task 13.3 part C2; R30, design 5.11). Linked only into the --sprites ROM (sprite_demo, -D SPRITES), the arena (-D ARENA) and the --boss-sprites ROM (boss_sprites, -D SPRITES -D BOSS_SPRITES, part E2: no test source,
; the Bosses and the drops and Items categories come from the Boss_Slot and the Items pool; see the end of this file); no other ROM has it.
;   void oam_build(void)           once per frame, after all game logic (tour.c, just before wait_frame; code bank 4 with tour_run, so a plain jsr).
;   void oam_flicker_reset(void)   the flicker counter to 0 and every Animation state to "none" (R30.13); room_load calls it (rload.c, -D SPRITES). In the fixed bank.
; One call: R7 is mapped to the sprite_table bank for the whole build (and mapped back), the Player is written first at OAM index 0 (R30.7, R30.14), then the six other categories in the
; order of R30.6, each clamped to its _sprite_budget_table value (R30.8), then every OAM entry that is left gets Y = $FF (R30.9). Each category after the Player starts at the entity
; `flicker counter mod n_active` and wraps (R30.11, R30.12); the Bosses category (index 2) is exempt when byte 7 of the table is 1 (R30.15, R30.16). The counter is a byte: it wraps at 256
; and the start index then jumps (a decision for the user: a word would need a 16-bit mod). It increments at the end of every call.
; While tf_mode == TF_M_SCROLL only the Player is written (at tx_px, tx_py) and nothing is cleared: the outgoing Room's entries stay where transition_step moves them (decision 5 of
; sprites-13-3.md). While tf_mode == TF_M_FADE the Player is not written (the black frames of a Fade_Transition, 9.4).
; Entities come from a per-category fetch routine (no per-frame record list; no copy of the pools): `fetch` fills e_def, e_xl/e_xh, e_yl/e_yh (Playfield pixels, the Sprite_Definition origin,
; Camera already subtracted), e_flip ($40 = faces left), e_anim (the wanted Animation id) and ptr4 (the 3 bytes of Animation state of the entity: id, step, frames left). Part C2 has the
; Player from ph_x, ph_y, ph_flags, ph_state and, for the other categories, only the test source below; the pools come with part E (one fetch routine each, same record).
; Drawing (draw_ent), from the sprite_table entry (sprites.py): palette bits = byte 4 & 3 (R30.25); a left-facing entity is drawn mirrored about its origin: every Sprite gets the flip bit and
; x' = -x - 8 (decision 2, R30.26); the Player (ob_cat 0) is the exception (decision 11: it flips in place): x' = x + K - dx with K = d0x + d1x = 2 * d0x + (Tiles across - 1) * 8, the frame's own columns
; reversed, so the drawn span is the same facing either way and the safe zone is the unmirrored one (K is read from the frame being drawn: the x offset of its first Sprite plus that of its last; a frame is a regular grid of Tiles, as the Build_Tool writes it); Animation by id, scanned in the entry (3 + 2n bytes each); an undefined id plays `idle` (id 0); the state restarts at step 0 when the id differs (R3.11), a
; looping Animation wraps and a non-looping one holds its last step (R3.12). The state is 3 bytes, not the pair of decision 4: step durations reach 255 for up to 32 steps, so the step needs a byte.
; Playfield Y: a Sprite row with Y (origin + offset) below 0 or at 192 or more is not written (R30.22: nothing above the Playfield top, nothing past the bottom); the OAM Y is Y + 48 - 1 (the
; PPU draws a Sprite one scanline below its OAM Y, as pt_draw_box_at does with PLAYFIELD_TOP - 1). A Sprite with x outside 0 to 255 is not written. A category stops at its budget.
; Part C3 (speed): the Sprite_Definition data of an entity is cached in a 4-slot zero-page table (slot = definition index and 3, tag = the index; kept across frames: the table is constant). A slot holds the
; Sprite count, frames, palette bits, bytes per frame, the address of frame 0, a "safe zone" (see below), the last Animation looked up and its record. An entity whose origin is inside the safe zone of its
; definition has every Sprite inside the Playfield for sure and is written by a loop with no range test (one Sprite: no loop); any other entity goes through the checked loops (the same as part C2).
; The flicker start index is kept per category as (counter, n, start): the next build adds the counter's step to the old start and subtracts n, and a full `mod` is done only when that does not apply.
; Task 13.3 parts F1 and F2 (-D ARENA): the arena ROM links this file too (code bank 6 with its loop). It has no test source: the entities come from the pools through per-category routines (ob_count lists the
; live ones, ob_fetch fills one): Player projectiles and weapons (category 1: proj slots 0 to 3, then the Swing as one more entity), Enemies (3, the Enemy_Pool by enemy_sprite_table, Animation by Lifecycle_State and
; Behavior_State, flip from EF_LEFT, the Sprite origin at the Enemy position), Enemy projectiles (4, proj slots 4 to 7), drops and Items (5: the pickups of the Room, the letter Tile of the record) and effects (6:
; the Grapple_Point rings, then the explosion's 8 Sprites). Their Animation state is in tour.c (ob_eanim, ob_panim). The Player's region is always the first `Player budget` entries (the unused ones hidden), so the
; outgoing Room's entries of a Transition_Scroll start at tx_oam_first = that budget and run to the end of the OAM; the builder writes and clears all 64 entries (ob_hw is the end of what the last build wrote, $FF
; for 256). Bosses (2) have no entities in the arena. The Swing, the Grapple_Point rings and the explosion have no sprite_table entry (decision 8 of sprites-13-3.md): they are drawn from fixed Tiles (chr.s):
; the Swing from the Melee_Hitbox that swing_draw (arena_draw_a.s) leaves in ob_swing, the rings from the Room blob, the explosion from the blast_t that tour.c passes. A hidden or off-screen Tile takes no entry.
; Categories 5 and 6 are drawn with R7 on the Room's data bank (the blob), so the sprite_table is not mapped there; every element is one Tile (put) and the elements rotate with the flicker start like the entities.
; Task 14.1: in the game ROM (-D GAME) the builder's banked code is all in code bank 9 (rom.py GAME_CODE_BANKS); game.c calls oam_build through the bank trampoline. Every other ROM keeps its segments.
.ifdef GAME
.define OB_B0 "BANK9"
.define OB_B4 "BANK9"
.define OB_B6 "BANK9"
.else
.define OB_B0 "BANK0"
.define OB_B4 "BANK4"
.define OB_B6 "BANK6"
.endif
.export _oam_build, _oam_build_done, _oam_flicker_reset, _oam_flicker
.ifdef GAME
ARENA = 1                       ; task 14.1 part B: the game ROM draws every category from the real pools with the arena's code (the Bosses and the drops and Items with the BOSS_SPRITES code); the arena's bytes are unchanged
.endif
.ifdef ARENA
NOTEST = 1                      ; no test source of entities (the arena draws from its pools)
.endif
.ifdef BOSS_SPRITES
.ifndef NOTEST
NOTEST = 1                      ; task 13.3 part E2: the boss sprite ROM draws the Bosses and the drops and Items from their pools; the other categories are empty there
.endif
.endif
.ifndef NOTEST
.export _os_n, _os_x, _os_yl, _os_yh, _os_spr, _os_fl, _os_anim, _os_panim
.endif
.export _pan
.ifdef ARENA
.export _ob_swing
.ifndef GAME
.export _ob_pickups
.endif
.exportzp _ob_slots = sl                ; the harness (test_arena_fast_draw.py) clears the definition slots and the projectile constants when it writes a Sprite_Definition into the ROM for one build
.export _ob_pkind = pk_kind, _ob_pfast = pk_fast
.endif
.import _oam_buf, _sprite_table, _sprite_budget_table, _ob_player_sprite
.ifdef GAME
.import _game_blast
.endif
.ifdef ARENA
.import _proj_kind, _proj_xlo, _proj_xhi, _proj_ylo, _proj_yhi, _projectile_box_table
.import _enemy_state, _enemy_def, _enemy_xl, _enemy_xyhi, _enemy_yl, _enemy_flags, _enemy_pool_size, _enemy_sprite_table
.ifdef FREEZE
.import _enemy_freeze_table
.endif
.import _ob_eanim, _ob_panim
.endif
.ifdef ARENA
.import _rl_blob
.ifndef GAME
.import _pk_mask, pk_bits
.endif
.ifdef STUN
.import _ex_r2, _strike_fx              ; spell 4: explode.c (fixed bank), game.c
.endif
.import _ex_r                          ; explode.c (fixed bank; the game ROM links it since task 15 part B2)
.import _ph_gp_index, _ph_hbx, _ph_hby, _ph_hbw, _ph_hbh
.endif
.import _ph_x, _ph_y, _ph_flags, _ph_state, _rl_cam, _rl_type, _tx_px, _tx_py, _tf_mode
.ifdef LADDER
.import _tx_flags, _tx_s, _tr_from
.endif
.import _ph_vx, _ph_vy, _ph_land, _ph_inv, _playtest_frames
.ifdef BOSS_SPRITES
.import _boss_state, _boss_def, _boss_x, _boss_y, _boss_reserve, _boss_sprite_table
.import _item_id, _item_fl, _item_xlo, _item_xhi, _item_ylo, _item_yhi, _item_tlo, _item_thi, _item_blink, _item_table
.export _bob_an = bob_an
.endif
.ifdef BEHIND
.import col_find, _mt_props             ; the mage game (2026-12): behind_attr reads the props of the cells at the Player's hitbox
.ifndef ARENA
.import _ph_hbx, _ph_hby, _ph_hbw, _ph_hbh
.endif
.endif
.import mmc3_set_r7
.importzp _bank_r7, _sprite_table_bank
.importzp ptr1, ptr2, ptr3, ptr4
.ifdef ARENA
.import _call_bank
.importzp tmp4
.endif

TF_M_SCROLL     = 1
TF_M_FADE       = 2
RL_VERTICAL     = 2
PH_FACING_LEFT  = $02
PH_ATTACKING    = $04
PH_ST_AIRBORNE  = 1
PH_ST_DEAD      = 6
FLICKER_MASK    = 2             ; playtest.c: invincible, the Player is hidden in frames 2 and 3 of every four (R19.2)
ANIM_IDLE = 0
ANIM_WALK = 1
ANIM_JUMP = 2
ANIM_FALL = 3
ANIM_LAND = 4
ANIM_ATTACK = 9
.ifdef CAST_POSE
CAST_FRAMES = 8                 ; the cast pose: the attack Animation for this many frames after a ranged Weapon fires (the fire timer, weapon.s wpn_since_shot, restarts at 0 on a shot)
.import _wpn_since_shot
.endif
PLAYFIELD_TOP   = 48            ; task 30: the HUD_Band is 48 lines
PLAYFIELD_ROWS  = 192           ; 240 - 48: a Sprite row at Y >= 192 is below the picture
OAM_ENTRIES     = 64
.ifdef BOSS_SPRITES
BRS_DIR         = 2             ; boss.h: boss_reserve[BRS_DIR] the walking direction, 0 right, 1 left (the Boss's facing)
BRS_SPEED       = 4             ; the phase's speed (0 stands still)
BRS_PARTN       = 17            ; task 13.3 part E2: the number of Boss_Parts after the first of a Segmented Boss (0 to 5); boss.h
BRS_PARTS       = 18            ; the origin of Boss_Part 1 to 5 in Room pixels, 4 bytes each: x u16, y u16 (Part 0 is boss_x, boss_y)
BOSS_PARTS_MAX  = 5
ANIM_HURT       = 6
ANIM_DEATH      = 7
ITEM_SLOTS      = 6             ; item.h
IF_EXPIRE       = $08
ANIM_FRAME0     = $FF           ; e_anim: draw frame 0 and keep no Animation state (the Items, as item_frame did)
.endif
OS_MAX          = 22            ; entities of the test source, all categories together
.ifdef ARENA
PLAYER_SLOTS    = 4             ; proj.s: slots 0 to 3 are the Player projectiles, 4 to 7 the Enemy projectiles
ALL_SLOTS       = 8
R_SPRITE        = 10            ; projectile_box_table row byte: the Sprite_Definition index
EF_LEFT         = $01
AD_TILE         = $5B           ; chr.s, ARENA: the solid colour 2 Tile above 63 (the Swing, the explosion)
AD_BAR_TILE     = $5C           ; the top 4 rows filled: the Swing of a Melee_Hitbox of height 4 or less
AD_SWING_ATTR   = 3
.ifdef GAME
AD_KNIFE_H      = $5F           ; chr.s, GAME: the knife of the Swing, facing right: the grip and crossguard, the blade, the point
AD_KNIFE_B      = $60
AD_KNIFE_T      = $61
AD_FACING_LEFT  = $02           ; physics.h PH_FACING_LEFT
AD_FLIP_H       = $40           ; the horizontal flip bit of a Sprite's attribute byte
.endif
GD_TILE         = $5D           ; the Grapple_Point ring
RP_TILE         = $5E           ; task 13A.3 part C: the grapple rope (chr.s, ARENA)
RP_TOTAL        = 16            ; the most rope positions on the line (a pull starts within 128 pixels, 8 pixels apart); more than the rope cap of them flicker
ST_GRAPPLING    = 9             ; physics.h ST_GRAPPLING (grapple.s)
GD_ATTR         = 1
EX_ATTR         = 1
PK_ATTR         = 2             ; the pickup's letter Tile
GD_COUNT        = 19            ; Room_Header byte offsets (rooms.py, as grapple.s): the point count, the width, the height, the Metatile_Map offset; 9 bytes a point (x u16, y u16 first)
GD_WIDTH        = 2
GD_HEIGHT       = 4
GD_MAP          = 36
GD_SIZE         = 9
GD_MAX          = 8
BL_T            = 4             ; blast_t (explode.h): x, y 2 bytes each at 0 and 2, t at 4
EX_BYADD        = PLAYFIELD_TOP - 1 - 4             ; the OAM Y of Playfield row 0 less the Tile's half height
.ifndef ANIM_HURT               ; the game ROM has the BOSS_SPRITES block's too
ANIM_HURT       = 6
ANIM_DEATH      = 7
.endif
.endif

; the fields of a definition slot (20 bytes each, 4 slots; the offsets are in slot_off)
F_TAG = 0
F_CNT = 1                       ; Sprites per frame
F_FRM = 2                       ; frames
F_PAL = 3                       ; palette bits
F_C3  = 4                       ; bytes per frame
F_F0L = 5                       ; address of frame 0
F_F0H = 6
F_XA  = 7                       ; safe zone: x from F_XA to F_XB, y from F_YA to F_YB (F_XA $FF, F_XB 0: never safe)
F_XB  = 8
F_YA  = 9
F_YB  = 10
F_AID = 11                      ; the last wanted Animation id looked up ($FF none)
F_APL = 12                      ; its record (high byte 0: the definition has no Animation)
F_APH = 13
F_NAN = 14                      ; Animation count
F_MXA = 15                      ; the safe zone in x of a mirrored entity
F_MXB = 16
F_HCX = 17                      ; ARENA: the hitbox center's distance from the origin, s8 (hitbox x offset + width / 2; projectiles are drawn with the hitbox center on their center)
F_HCY = 18
F_UND = 19                      ; ARENA: the last wanted Animation id found undefined ($FF none)

.segment "BSS"
.ifdef FREEZE
e_frz:          .res 1          ; task 29.2 part B (R60.3): 0, or the frozen palette + 1 of the Enemy being drawn (cat_enemies sets and clears it; frz_attr applies it)
.endif
_oam_flicker:   .res 1          ; the flicker counter (R30.11)
_pan:           .res 3          ; the Player's Animation state
ob_r7:          .res 1
ob_off:         .res 1          ; byte offset in OAM of the next entry
ob_full:        .res 1          ; 1 when all 64 entries are written
.ifdef ARENA
CS_SIZE = 6                     ; the arena keeps the flicker start of all six categories (index 1 to 6: the arrays start one byte below their first entry)
cs_c_:          .res CS_SIZE    ; per category: the counter, n and start of the last build
cs_n_:          .res CS_SIZE
cs_s_:          .res CS_SIZE
cs_c = cs_c_ - 1
cs_n = cs_n_ - 1
cs_s = cs_s_ - 1
.else
CS_SIZE = 7
cs_c:           .res CS_SIZE    ; per category: the counter, n and start of the last build (index 1 to 6)
cs_n:           .res CS_SIZE
cs_s:           .res CS_SIZE
.endif
.ifdef ARENA
_ob_swing:      .res 6          ; the Swing's Melee_Hitbox of this frame (swing_draw): x, y minus the Camera (16 bit each, Playfield pixels), width, height; width 0: no Swing
.ifndef GAME
_ob_pickups:    .res 3          ; the pickups of the Room (pickup_frame): the address of the first record (the Room's records follow each other), their number (at most 8)
.endif
ob_hw:          .res 1          ; the OAM byte offset after the last entry that the last build wrote (see @clear)
pk_kind:        .res 1          ; the projectile kind whose constants are below (0: none; dropped by a new Camera and by room_load)
pk_fast:        .res 1          ; pk_kind when that kind takes the fast path (one Sprite, one frame); 0 otherwise
pk_kxl:         .res 1          ; (Camera + hitbox center - Sprite offset) * 16 on each axis, 16 bit
pk_kxh:         .res 1
pk_kyl:         .res 1
pk_kyh:         .res 1
pk_tile:        .res 1
pk_attr:        .res 1
.endif
.ifdef ARENA
.ifndef GAME
.segment "ZEROPAGE"                     ; the arena is short of RAM: the scratch of the draw is in zero page
.endif
.endif
w_rem0:         .res 1
w_step:         .res 1
w_want:         .res 1
w_nan:          .res 1
w_tile:         .res 1
w_dx:           .res 1
w_dy:           .res 1
.ifdef GAME
.segment "ZEROPAGE"                     ; the game ROM: RAM is 5 bytes short, zero page has them: the last five scratch bytes (the rest of the arena's zero page scratch does not fit)
.endif
w_yl:           .res 1
w_xl:           .res 1
w_s:            .res 1
w_abl:          .res 1
w_abh:          .res 1
.ifdef ARENA
.ifndef GAME
.segment "BSS"
.endif
.endif

.segment "ZEROPAGE"                     ; the hot variables of the sprite loops (3 cycles instead of 4 per access)
ob_rem:         .res 1          ; entries left in the category
e_xl:           .res 1
e_yl:           .res 1
e_xh:           .res 1
e_yh:           .res 1
e_def:          .res 1
e_flip:         .res 1
e_anim:         .res 1
w_attr:         .res 1
w_c3:           .res 1          ; bytes per frame (3 per Sprite)
w_sx:           .res 1          ; byte offset of the entity's definition slot
w_fr:           .res 1
w_cnt:          .res 1
w_lim:          .res 1
w_nrem:         .res 1
w_y31:          .res 1
w_xm:           .res 1
w_t:            .res 1
w_d0:           .res 1
w_d1:           .res 1
ob_cat:         .res 1
ob_n:           .res 1
ob_base:        .res 1          ; index of the first entity of the category in the test source
ob_cur:         .res 1          ; index in the category of the next entity
ob_left:        .res 1
e_idx:          .res 1          ; index of the entity in the test source ($FF: the Player, ptr4 is set)
w_u:            .res 1
w_e:            .res 1
sl:             .res 80         ; the definition slots
.ifdef ARENA
ob_act:         .res 10         ; the slots of the live entities of the category being drawn, in pool order (twice, see cat_shots); $FF: the Swing
w_cxl:          .res 1          ; the Camera x and y (rl_cam along the Scroll_Axis, 0 on the other)
w_cxh:          .res 1
w_cyl:          .res 1
w_cyh:          .res 1
w_end:          .res 1
w_slot:         .res 1
.ifndef GAME
ob_bl:          .res 2          ; the blast_t of tour.c (oam_build's argument; zero page: the arena is short of RAM bytes, not of zero page)
.endif
; The scratch of the Swing, the pickups, the rings and the explosion (none is live while a definition is drawn): the names of the zero page bytes above that are free there.
sw_r            = w_rem0        ; the Swing: the row offset, the column offset, the clamp limit and the clamped offset
sw_c            = w_step
el_l            = w_want
el_o            = w_nan
V               = w_rem0        ; the explosion (category 6): the offsets 0, d, r, -d, -r of the ring (V to V + 4) and the center less the Camera (x - 4, y + 27, 16 bit)
BXL             = w_dy
BXH             = w_yl
BYL             = w_xl
BYH             = w_fr
gp_n            = w_cnt         ; the rings: their number and the address of the first point
gp_l            = w_lim
gp_h            = w_nrem
el_x            = w_abl         ; the element being made (put): x, the OAM Y, the attribute, a counter
el_y            = w_abh
el_a            = w_dx
el_k            = w_d1
rp_n            = w_u           ; the rope: the Tiles on the line this frame (0 when the state is not GRAPPLING)
rp_ql           = w_e           ; the minor axis step per pixel of the major axis, 7 fractional bits (0 to 128); rope_setup uses it as |dy| first
rp_rem          = w_slot        ; the rope (category 6): the Tiles that may still be written this frame; the zero page bytes that no category 6 code uses
rp_f            = w_end         ; bit 0: x is the major axis; bit 1: the point is left of the Player; bit 2: above it
rp_t0           = w_xm          ; scratch of rope_setup and gen_rope
rp_t1           = w_y31
rp_t2           = w_s
rp_sxl          = w_attr        ; the Player's hitbox center less the Camera less 4 (x), and less the Camera plus 27 (y), 16 bit, as BXL..BYH of the explosion (the center in Room pixels first)
rp_sxh          = w_c3
rp_syl          = w_sx
rp_syh          = w_d0
rp_cxl          = rp_sxl
rp_cxh          = rp_sxh
rp_cyl          = rp_syl
rp_cyh          = rp_syh
.endif

.ifndef NOTEST
.segment "TESTBSS"              ; the test source of entities (not Engine RAM): the harness fills it; categories 1 to 6 in order, os_n[c] entities each
_os_n:          .res 7          ; entities per category (index 0, the Player, is unused)
_os_x:          .res OS_MAX     ; screen x, 0 to 255
_os_yl:         .res OS_MAX     ; Playfield Y, signed word
_os_yh:         .res OS_MAX
_os_spr:        .res OS_MAX     ; Sprite_Definition index
_os_fl:         .res OS_MAX     ; bit 0 faces left, bits 1 to 7 the wanted Animation id
_os_anim:       .res 3 * OS_MAX ; Animation state per entity
_os_panim:      .res 1          ; 0 = the Player's Animation follows ph_state; n + 1 forces Animation id n
.endif

.segment "RODATA"
pstate_anim:    .byte 0, 2, 0, 5, 0, 6, 7, 0, 0, 0      ; ph_state (grounded, airborne, -, climbing, -, knocked back, dead, ...) -> Animation id (idle 0, jump 2, climb 5, hurt 6, death 7)
.ifdef SLIDE
                .byte 11                                ; SLIDING (task 13A.9) -> the slide Animation (id 11, sprites.py BUILT_IN_ANIMATIONS)
.endif
PSTATE_N = * - pstate_anim

.segment "CODE"
_oam_flicker_reset:
    lda #0
    sta _oam_flicker
    lda #$FF
    sta _pan
    sta sl + 0                          ; no definition cached
    sta sl + 20
    sta sl + 40
    sta sl + 60
.ifdef ARENA
    lda #$FF
.ifdef GAME
    sta bob_an                          ; the Boss's Animation: "none"
.endif
    sta ob_hw                           ; the next build clears every entry up to 63
    lda #0
    sta _ob_swing + 4                   ; no Swing, no pickups, no explosion (the Room's pickups come with its first pickup_frame)
.ifndef GAME
    sta _ob_pickups + 2
.endif
    lda #0
    sta pk_kind                         ; no projectile constants (the definition slots are cleared above)
    sta pk_fast
    lda #$FF
    ldx #3 * 8 - 1                      ; the Animation state of the projectile slots and of the Enemy_Pool entries: "none"
:   sta _ob_panim,x
    dex
    bpl :-
    lda _enemy_pool_size
    asl a
    clc
    adc _enemy_pool_size
    tax
    beq @noe
    dex
:   lda #$FF
    sta _ob_eanim,x
    dex
    bpl :-
@noe:
.elseif .defined(BOSS_SPRITES)
    sta bob_an                          ; the Boss's Animation: "none" (A is $FF)
.else
    ldx #0
:   sta _os_anim,x
    inx
    inx
    inx
    cpx #3 * OS_MAX
    bcc :-
.endif
    lda #0
    ldx #6
:   sta cs_n,x                          ; no flicker start cached
    dex
    bne :-
    rts

.ifdef ARENA
.segment OB_B6
.else
.segment OB_B4
.endif
slot_off:
    .byte 0, 20, 40, 60
.ifndef NOTEST
anim_lo:
    .repeat OS_MAX, i
    .byte <(_os_anim + 3 * i)
    .endrepeat
anim_hi:
    .repeat OS_MAX, i
    .byte >(_os_anim + 3 * i)
    .endrepeat
.endif

_oam_build:
.ifndef GAME                           ; the game: void oam_build(void) (cat_effects reads game_blast, the blast_t of game.c)
.ifdef ARENA                 ; __fastcall__ oam_build(blast_t *): the explosion record of tour.c
    sta ob_bl
    stx ob_bl + 1
.endif
.endif
    lda _bank_r7
    sta ob_r7
    lda #_sprite_table_bank
    jsr mmc3_set_r7
    lda #0
    sta ob_off
    sta ob_full
    lda _sprite_budget_table
    sta ob_rem
    beq :+                              ; a Player budget of 0: no Player
    jsr player
:
.ifdef ARENA
    ldx ob_off                          ; the Player's region is its whole budget: the entries it does not use are hidden, so the entries behind it (tx_oam_first) never move
    lda _sprite_budget_table
    asl a
    asl a
    sta w_t
    lda #$FF
@pad:
    cpx w_t
    bcs @padded
    sta _oam_buf,x
    inx
    inx
    inx
    inx
    bne @pad
@padded:
    stx ob_off
.endif
    lda _tf_mode
    cmp #TF_M_SCROLL
    bne :+
.ifdef ARENA
    lda #$FF                            ; transition_step moves the entries behind the Player's: the next gameplay build clears them all
    sta ob_hw
.endif
.ifdef ARENA
    jmp ob_scroll_done
.else
    jmp _oam_build_done
.endif
:   lda #0
    sta e_xh                            ; the entities of the test source are 0 to 255 wide
    sta ob_base
.ifdef ARENA
    jsr ob_camera
.endif
.ifdef ARENA
    ldx #1                              ; the arena: the Player projectiles (slots 0 to 3) and the Swing, the Enemies, the Enemy projectiles (slots 4 to 7), the pickups and the effects (no Bosses)
    ldy #0
    lda #PLAYER_SLOTS
    jsr cat_shots
.ifdef GAME
    jsr cat_bosses                      ; the game ROM: the Boss (category 2), as the boss sprite ROM
.endif
    jsr cat_enemies
    ldx #4
    ldy #PLAYER_SLOTS
    lda #ALL_SLOTS
    jsr cat_shots
.ifdef GAME
    jsr cat_items                       ; the drops and Items of the Items pool (category 5); the game ROM has no arena pickups
    lda ob_r7                           ; the rings and the rope need no sprite_table: R7 goes back to the Room's data bank (the blob) for them and stays
    jsr mmc3_set_r7
.else
    lda ob_r7                           ; the pickups, the rings and the explosion need no sprite_table: R7 goes back to the Room's data bank (the blob) for them and stays
    jsr mmc3_set_r7
    lda _ob_pickups + 2
    beq :+
    ldx #5
    stx ob_cat
    jsr cat_elems
:
.endif
    jsr cat_effects
    jmp @clear
.elseif .defined(BOSS_SPRITES)
    jsr cat_bosses                      ; the other categories are empty in this ROM
    lda ob_full
    bne @finish
    jsr cat_items
    lda ob_full
    bne @finish
    jmp @clear
.else
    lda #1
    sta ob_cat
@cat:
    ldx ob_cat
    lda _os_n,x
    beq @skip                           ; an empty category: nothing to add to the base
    sta ob_n
    lda _sprite_budget_table,x
    sta ob_rem
    beq @next
    cpx #2
    bne @rot
    lda _sprite_budget_table + 7
    beq @rot
    lda #0                              ; the Bosses category is exempt
    beq @go
@rot:
    jsr start_of
@go:
    sta ob_cur
    lda ob_n
    sta ob_left
@ent:
    lda ob_base
    clc
    adc ob_cur
    tax
    lda _os_x,x                         ; the entity of the test source
    sta e_xl
    lda _os_yl,x
    sta e_yl
    lda _os_yh,x
    sta e_yh
    lda _os_spr,x
    sta e_def
    lda _os_fl,x
    lsr a
    sta e_anim
    lda #0
    ror a
    lsr a
    sta e_flip                          ; $40 when the entity faces left
    stx e_idx
    jsr draw_ent
    lda ob_full
    bne @finish
    lda ob_rem
    beq @next
    inc ob_cur
    lda ob_cur
    cmp ob_n
    bcc :+
    lda #0
    sta ob_cur
:   dec ob_left
    bne @ent
@next:
    ldx ob_cat
    lda ob_base
    clc
    adc _os_n,x
    sta ob_base
    inc ob_cat
    lda ob_cat
    cmp #7
    bcs @clear
@cat2:
    jmp @cat
@skip:
    inc ob_cat
    lda ob_cat
    cmp #7
    bcc @cat2
.endif
@clear:
    ldx ob_off                          ; the entries that are left: Y = $FF (R30.9)
.ifdef ARENA
    ; Only the entries that the last build wrote need the clear: ob_hw is the end of the entries the last build wrote ($FF: all 64; after a room_load or a Transition_Scroll, whose transition_step moves the
    ; entries behind the Player's), and every entry from ob_hw to the end is hidden already. An offset of 0 here is a build that wrote all 64 entries (the Player's region is never empty).
    txa
    bne :+
    lda #$FF
    sta ob_hw
    beq @arena_done                     ; always
:   lda ob_hw
    stx ob_hw
    sta w_t
    lda #$FF
@one:
    cpx w_t
    bcs @arena_done
    sta _oam_buf,x
    inx
    inx
    inx
    inx
    bne @one
@arena_done:
    jmp _oam_build_done                 ; R7 is the Room's bank already (the pickups' and effects' part)
.else
@one:
    txa
    and #31
    beq @blk
    lda #$FF
    sta _oam_buf,x
    inx
    inx
    inx
    inx
    bne @one
    beq _oam_build_done
@blk:                                   ; eight entries per round, X a multiple of 32
    lda #$FF
    sta _oam_buf,x
    sta _oam_buf + 4,x
    sta _oam_buf + 8,x
    sta _oam_buf + 12,x
    sta _oam_buf + 16,x
    sta _oam_buf + 20,x
    sta _oam_buf + 24,x
    sta _oam_buf + 28,x
    txa
    clc
    adc #32
    tax
    bne @blk
.endif
@finish:
.ifdef ARENA
ob_scroll_done:                         ; a Transition_Scroll: only the Player was written, R7 is still the sprite_table's
    lda ob_r7
    jsr mmc3_set_r7
_oam_build_done:                        ; the OAM is complete and the counter is the one the frame used; R7 is the Room's bank
    inc _oam_flicker
    rts
.else
_oam_build_done:                        ; the OAM is complete and the counter is the one the frame used
    inc _oam_flicker
    lda ob_r7
    jmp mmc3_set_r7
.endif

; A = the counter, ob_n = n (1 to 255): A = counter mod n. Y is used, X is kept.
mod:
.ifdef ARENA                            ; n below 16 (every category of the arena): subtract n * 16, n * 8, n * 4, n * 2 and n (at most 15 times for the first); about 90 cycles, the loop below 180
    ldy ob_n
    cpy #16
    bcs @slow
    sta w_s
    tya
    asl a
    asl a
    asl a
    asl a
    sta w_t
    lda w_s
    sec
@a: sbc w_t
    bcs @a
    adc w_t                             ; one subtraction too many
    .repeat 4
    lsr w_t
    cmp w_t
    bcc :+
    sbc w_t
:
    .endrepeat
    rts
@slow:
    lda w_s
.endif
    sta w_s
    lda #0
    ldy #8
@l: asl w_s
    rol a
    bcs @sub
    cmp ob_n
    bcc @n
@sub:
    sbc ob_n
@n: dey
    bne @l
    rts

; X = the category (1 to 6), ob_n = n: A = the start index of the category (counter mod n), kept as (counter, n, start) so that the next build adds the step of the counter.
start_of:
    lda ob_n
    cmp #1
    bne :+
    lda #0
    rts
:
.ifdef ARENA                            ; part F1 (speed): n of 2 or 4 (the arena's categories have at most 4 entities): counter mod n is a mask
    cmp #2
    beq @m1
    cmp #4
    bne :+
    lda _oam_flicker
    and #3
    rts
@m1:
    lda _oam_flicker
    and #1
    rts
:   lda ob_n
.endif
    cmp cs_n,x
    bne @full
    lda _oam_flicker
    sec
    sbc cs_c,x
    bcc @full
    cmp #64
    bcs @full
    clc
    adc cs_s,x
    bcs @full
@sub:
    cmp ob_n
    bcc @store
    sbc ob_n
    bcs @sub
@full:
    lda _oam_flicker
    cmp ob_n
    bcc @store
    jsr mod
@store:
    sta cs_s,x
    lda _oam_flicker
    sta cs_c,x
    lda ob_n
    sta cs_n,x
    lda cs_s,x
    rts

.ifdef BEHIND
; ---- behind_attr (the mage game, 2026-12): the Player's Sprites get the behind-background bit ($20 of w_attr) while the hitbox overlaps a Metatile with `behind: true` (props bit 6): the cell at
; its left edge or at its right edge, at the middle row of the hitbox (the hitbox is narrower than a Metatile, and a column is taller than the Player). Not in a Room_Transition (the Player is drawn
; at the transition's own position then). Called by draw_ent for the Player only (ob_cat 0). Out: X = w_sx (draw_ent's slot). Clobbers A, Y, ptr1, ptr2, ptr3, tmp1.
behind_attr:
    lda _tf_mode
    bne @done
    jsr bh_y
    lda _ph_x + 1                       ; the left edge
    clc
    adc _ph_hbx
    sta ptr2
    lda _ph_x + 2
    adc #0
    sta ptr2 + 1
    jsr bh_test
    bcs @done
    jsr bh_y                            ; col_find clobbers ptr1 and keeps ptr2
    lda ptr2                            ; the right edge: left + w - 1
    clc
    adc _ph_hbw
    sta ptr2
    bcc :+
    inc ptr2 + 1
:   lda ptr2
    bne :+
    dec ptr2 + 1
:   dec ptr2
    jsr bh_test
@done:
    ldx w_sx
    rts
bh_y:                                   ; ptr1 = ph_y + hby + hbh / 2
    lda _ph_hbh
    lsr a
    clc
    adc _ph_hby
    clc
    adc _ph_y + 1
    sta ptr1
    lda _ph_y + 2
    adc #0
    sta ptr1 + 1
    rts
bh_test:                                ; C set (and the bit in w_attr) when the cell at ptr1, ptr2 is a `behind` Metatile
    jsr col_find
    bcs @no                             ; outside the Room
    tax
    lda _mt_props,x
    and #$40
    beq @no
    lda w_attr
    ora #$20
    sta w_attr
    sec
    rts
@no:
    clc
    rts
.endif
; The Player from the real state (R30.14); nothing in a Fade_Transition.
player:
    lda _tf_mode
    cmp #TF_M_FADE
    bne :+
    rts
:   lda _tf_mode
    bne @show                           ; a Transition_Scroll: no flicker (the stand-in had none)
    lda _ph_inv                         ; the invincibility flicker (R19.2): hidden in frames 2 and 3 of every four, as pt_draw_box_at did; not in the death
    beq @show
    lda _ph_state
    cmp #PH_ST_DEAD
    beq @show
    lda _playtest_frames
    and #FLICKER_MASK
    beq @show
    rts
@show:
    lda _ob_player_sprite
    sta e_def
    lda #0
    ldx _ph_flags
    txa
    and #PH_FACING_LEFT
    beq :+
    lda #$40
:   sta e_flip
    lda _tf_mode
    cmp #TF_M_SCROLL
    bne @norm
    lda _tx_px
    sta e_xl
    lda _tx_px + 1
    sta e_xh
    lda _tx_py
    sta e_yl
    lda _tx_py + 1
    sta e_yh
    jmp @pos
@norm:
    lda _ph_x + 1
    sta e_xl
    lda _ph_x + 2
    sta e_xh
    lda _ph_y + 1
    sta e_yl
    lda _ph_y + 2
    sta e_yh
    lda _rl_type
    cmp #RL_VERTICAL
    beq @vert
    sec
    lda e_xl
    sbc _rl_cam
    sta e_xl
    lda e_xh
    sbc _rl_cam + 1
    sta e_xh
    jmp @pos
@vert:
    sec
    lda e_yl
    sbc _rl_cam
    sta e_yl
    lda e_yh
    sbc _rl_cam + 1
    sta e_yh
@pos:
.ifdef LADDER
PH_ST_CLIMBING  = 3
ANIM_CLIMB      = 5
    lda _tf_mode                        ; a Transition_Scroll that a climbing Player left: the climb Animation goes on (as in Mega Man), mirrored every 8 pixels the Player moves in the world
    cmp #TF_M_SCROLL
    bne @noclimb
    lda _tr_from
    cmp #PH_ST_CLIMBING
    bne @noclimb
    lda _tx_flags
    and #$04                            ; bit 2 of the Transition_Direction: up or down (2, 3); left and right keep the facing the climb had
    beq @climbanim
    lda _tx_flags
    and #$02                            ; down: the window and the screen position move the same way, up: the window moves against it
    beq @climbup
    clc
    lda _tx_py
    adc _tx_s
    jmp @climbbit
@climbup:
    sec
    lda _tx_py
    sbc _tx_s
@climbbit:
    ldx #0
    and #8
    beq :+
    ldx #$40
:   stx e_flip
@climbanim:
    lda #ANIM_CLIMB
    jmp @forced
@noclimb:
.endif
    ldx _ph_state
    cpx #PSTATE_N
    bcc :+
    ldx #0
:   lda pstate_anim,x
    cpx #PH_ST_AIRBORNE + 1             ; grounded or airborne: the attack, the fall, the landing and the walk refine the Animation
    bcs @forced
    lda _ph_flags
    and #PH_ATTACKING
    beq :+
    lda #ANIM_ATTACK
    bne @forced
:
.ifdef CAST_POSE
    lda _wpn_since_shot                 ; a ranged Weapon fired in the last CAST_FRAMES frames (255 = none): the cast pose, grounded or airborne
    cmp #CAST_FRAMES
    bcs :+
    lda #ANIM_ATTACK
    bne @forced
:
.endif
    cpx #PH_ST_AIRBORNE
    beq @air
    lda _ph_land                        ; grounded: the landing frames (R16.9), else walking when the velocity is not 0
    beq :+
    lda #ANIM_LAND
    bne @forced
:   lda #ANIM_IDLE
    ldx _ph_vx
    bne @walk
    ldx _ph_vx + 1
    beq @forced
@walk:
    lda #ANIM_WALK
    bne @forced
@air:
    lda #ANIM_JUMP                      ; rising (ph_vy negative or 0), else falling
    ldx _ph_vy + 1
    bmi @forced
    bne @fall
    ldx _ph_vy
    beq @forced
@fall:
    lda #ANIM_FALL
@forced:
.ifndef NOTEST
    ldx _os_panim
    beq :+
    dex
    txa
:
.endif
    sta e_anim
    lda #0
    sta ob_cat                          ; ob_cat 0 means the Player (every other category sets it to 1 to 6 before it draws): it flips in place (decision 11)
    lda #<_pan
    sta ptr4
    lda #>_pan
    sta ptr4 + 1
    lda #$FF
    sta e_idx
    ; falls into draw_ent

; Draws one entity (e_*, ptr4) into the entries left in the category (ob_rem) and the OAM. R7 maps the sprite_table.
; The definition comes from its slot (loaded when the tag differs). An entity inside the safe zone of its definition is written without range tests; any other goes through the checked loops below.
draw_ent:
    lda e_def
    and #3
    tax
    lda slot_off,x
    tax
    stx w_sx
    lda e_def
    cmp sl + F_TAG,x
    beq @hit
.ifdef ARENA
    jsr far_load_def
.else
    jsr load_def
.endif
    ldx w_sx
@hit:
    lda sl + F_PAL,x
    ora e_flip
    sta w_attr
.ifdef FREEZE
    jsr frz_attr
.endif
.ifdef BEHIND
    lda ob_cat
    bne :+
    jsr behind_attr                     ; the Player over a `behind` Metatile: behind the background (keeps X = w_sx)
:
.endif
.ifdef BOSS_SPRITES
    lda e_anim
    cmp #ANIM_FRAME0                    ; an Item: frame 0, no Animation (item_frame drew frame 0 only)
    bne :+
    jmp @f0
:
.endif
    lda sl + F_FRM,x
    cmp #1
    beq @f0
    jmp @anim
@g: jmp @gen
@f0:                                    ; X = the slot: ptr3 = frame 0
    lda sl + F_F0L,x
    sta ptr3
    lda sl + F_F0H,x
    sta ptr3 + 1
@draw:                                  ; X = the slot
    lda e_xh
    ora e_yh
    bne @g
    lda e_yl
    cmp sl + F_YA,x
    bcc @g
    lda sl + F_YB,x
    cmp e_yl
    bcc @g
    lda e_flip
    bne @tmx
    lda e_xl
    cmp sl + F_XA,x
    bcc @g
    lda sl + F_XB,x
    cmp e_xl
    bcs @safe
@g2:jmp @gen
@tpl:                                   ; the Player: x' = (x + K) - dx covers the same pixels as unmirrored, so the safe zone is the unmirrored one
    lda e_xl
    cmp sl + F_XA,x
    bcc @g2
    lda sl + F_XB,x
    cmp e_xl
    bcc @g2
    ldy #1                              ; K = the x offset of the first Sprite + that of the last (2 * d0x + (columns - 1) * 8 of the regular grid of Tiles)
    lda (ptr3),y
    sta w_xm
    lda sl + F_C3,x
    tay
    dey
    dey
    lda w_xm
    clc
    adc (ptr3),y
    clc
    adc e_xl
    sta w_xm
    jmp @safe
@tmx:
    lda ob_cat
    beq @tpl
    lda e_xl
    cmp sl + F_MXA,x
    bcc @g2
    lda sl + F_MXB,x
    cmp e_xl
    bcc @g2
    lda e_xl                            ; mirrored about the origin: x' = (x - 8) - dx
    sec
    sbc #8
    sta w_xm
@safe:                                  ; every Sprite is written
    lda e_yl
    clc
    adc #PLAYFIELD_TOP - 1              ; the OAM Y is the scanline minus 1; the sums below wrap modulo 256 and the true values are in range
    sta w_y31
    lda sl + F_CNT,x
    cmp #1
    bne @multi
    ldx ob_off
    ldy #0
@one:                                   ; one Sprite, no loop
    lda e_flip
    bne @onem
    lda (ptr3),y
    sta _oam_buf + 1,x
    iny
    lda e_xl
    clc
    adc (ptr3),y
    jmp @onex
@onem:
    lda (ptr3),y
    sta _oam_buf + 1,x
    iny
    lda w_xm
    sec
    sbc (ptr3),y
@onex:
    sta _oam_buf + 3,x
    iny
    lda w_y31
    clc
    adc (ptr3),y
    sta _oam_buf,x
    lda w_attr
    sta _oam_buf + 2,x
    inx
    inx
    inx
    inx
    dec ob_rem
    stx ob_off
    txa
    bne @ret
    lda #1
    sta ob_full
@ret:
    rts

@multi:
    sta w_cnt
    lda sl + F_C3,x
    sta w_c3
    ldx ob_off
    ldy #0
    lda ob_rem
    cmp w_cnt
    bcs @lall
    sta w_lim                           ; the budget ends inside the frame: rem Sprites
    asl a
    clc
    adc w_lim
    sta w_lim
    lda #0
    sta w_nrem
    beq @lgo
@lall:
    lda w_c3
    sta w_lim
    lda ob_rem
    sec
    sbc w_cnt
    sta w_nrem
@lgo:
    lda e_flip
    bne @lmir
@r: lda (ptr3),y                        ; Tile
    sta _oam_buf + 1,x
    iny
    lda e_xl
    clc
    adc (ptr3),y
    sta _oam_buf + 3,x
    iny
    lda w_y31
    clc
    adc (ptr3),y
    sta _oam_buf,x
    iny
    lda w_attr
    sta _oam_buf + 2,x
    inx
    inx
    inx
    inx
    cpy w_lim
    bne @r
    jmp @sdone
@lmir:                                  ; x' = w_xm - dx (w_xm = x - 8, or x + K for the Player)
@m: lda (ptr3),y
    sta _oam_buf + 1,x
    iny
    lda w_xm
    sec
    sbc (ptr3),y
    sta _oam_buf + 3,x
    iny
    lda w_y31
    clc
    adc (ptr3),y
    sta _oam_buf,x
    iny
    lda w_attr
    sta _oam_buf + 2,x
    inx
    inx
    inx
    inx
    cpy w_lim
    bne @m
@sdone:
    lda w_nrem
    sta ob_rem
    stx ob_off
    txa
    bne @sret
    lda #1
    sta ob_full
@sret:
    rts
@anim:                                  ; more than one frame: the state of the entity at ptr4 picks the frame
.ifndef NOTEST
    ldy e_idx
    bmi :+
    lda anim_lo,y
    sta ptr4
    lda anim_hi,y
    sta ptr4 + 1
:
.endif
    lda e_anim
    cmp sl + F_AID,x
    beq @have
.ifdef ARENA                            ; part F1 (speed): no lookup when the cached record is the wanted id's, or is idle and the wanted id is the one the last lookup found undefined (the Player's attack)
    ldy sl + F_APH,x
    beq @look
    sty ptr2 + 1
    ldy sl + F_APL,x
    sty ptr2
    ldy #0
    cmp (ptr2),y
    beq @have
    cmp sl + F_UND,x
    bne @look
    lda (ptr2),y
    beq @have                           ; the idle record (id 0)
@look:
.endif
    jsr anim_lookup
    ldx w_sx
@have:
    lda sl + F_APH,x
    bne :+
    jmp @f0                             ; no Animation at all (the Schema forbids it): frame 0
:   sta ptr2 + 1
    lda sl + F_APL,x
    sta ptr2
    ldy #0
    lda (ptr2),y
    cmp (ptr4),y
    beq @same
    sta (ptr4),y                        ; a new id: step 0, its duration
    iny
    lda #0
    sta (ptr4),y
    ldy #4
    lda (ptr2),y
    ldy #2
    sta (ptr4),y
@same:
    ldy #1
    lda (ptr4),y
    sta w_step
    asl a
    clc
    adc #3
    tay
    lda (ptr2),y
    sta w_fr                            ; the frame of this step
.ifdef FREEZE
    lda ob_cat                          ; a frozen Enemy (category 3, EF_FROZEN is bit 7) holds the frame it was frozen on: its Animation does not advance (the mage game, 2026-12)
    cmp #3
    bne :+
    ldy w_slot
    lda _enemy_flags,y
    bmi @frame
:
.endif
    ldy #2
    lda (ptr4),y
    beq @frame                          ; holding the last step of a non-looping Animation
    sec
    sbc #1
    sta (ptr4),y
    bne @frame
    ldx w_step
    inx
    ldy #2
    txa
    cmp (ptr2),y                        ; step count
    bcc @nxt
    ldy #1
    lda (ptr2),y                        ; loop flag
    beq @frame                          ; hold: the counter stays 0
    ldx #0
@nxt:
    txa
    ldy #1
    sta (ptr4),y
    asl a
    adc #4
    tay
    lda (ptr2),y
    ldy #2
    sta (ptr4),y
@frame:                                 ; ptr3 = frame 0 + w_fr * bytes per frame
    ldx w_sx
    lda sl + F_F0L,x
    sta ptr3
    lda sl + F_F0H,x
    sta ptr3 + 1
    ldy w_fr
    beq @fdone
    lda sl + F_C3,x
    sta w_c3
:   lda ptr3
    clc
    adc w_c3
    sta ptr3
    bcc :+
    inc ptr3 + 1
:   dey
    bne :--
@fdone:
    jmp @draw

.ifdef ARENA
@gen:
    jmp far_gen                         ; the checked loops are in code bank 0 (below)
; The arena (task 13.3 part F1): code bank 6 has no room for the whole builder (8,192 bytes), so the cold part, a definition slot miss (load_def and its helpers), the projectile constants (shot_kind) and the checked loops of an entity
; partly outside the Playfield or the screen (draw_gen), is in
; code bank 0 and reached through the bank trampoline (call_bank, about 150 cycles; a miss happens once per definition after a Room load, the constants once per projectile kind and Camera position, the checked loops for an entity at an edge). The
; trampoline uses ptr4 (the entity's Animation state) and tmp1 to tmp4: ptr4 is kept here.
far_load_def:
.ifdef GAME
    jmp load_def                        ; the game ROM: the cold part is in the same code bank (OB_B0 is BANK9), a plain jump
far_shot_kind:
    jmp shot_kind
far_gen:
    jmp draw_gen
.else
    lda #<load_def
    ldy #>load_def
    bne far                             ; always (code bank 0 is at $8000)
far_shot_kind:
    lda #<shot_kind
    ldy #>shot_kind
    bne far
far_gen:
    lda #<draw_gen
    ldy #>draw_gen
far:
    sta tmp4                            ; the target, until ptr4 is saved
    lda ptr4
    pha
    lda ptr4 + 1
    pha
    lda tmp4
    sta ptr4
    sty ptr4 + 1
    lda #0                              ; code bank 0
    sta tmp4
    jsr _call_bank
    pla
    sta ptr4 + 1
    pla
    sta ptr4
    rts
.endif
.segment OB_B0
draw_gen:                               ; the checked loops of draw_ent (its @gen), reached through far_gen
.endif
@gen:                                   ; the checked loops of part C2, for an entity partly outside the Playfield or the screen
    ldx w_sx
    lda sl + F_C3,x
    sta w_c3
    lda ob_rem
    sta w_rem0
    ldx ob_off
    ldy #0
    lda e_xh
    ora e_yh
    bne @slow
    lda e_flip
    bne @slow
@fast:                                  ; Y = the offset of the Sprite in the frame, X = the next OAM entry; a Sprite that fails a test leaves X alone and is overwritten by the next
    lda (ptr3),y                        ; Tile
    sta _oam_buf + 1,x
    iny
    lda (ptr3),y                        ; x offset
    bmi @fxn
    iny
    clc
    adc e_xl
    bcc @fxok
@fsk2:
    iny
    jmp @fnext
@fxn:
    iny
    clc
    adc e_xl
    bcc @fsk2
@fxok:
    sta _oam_buf + 3,x
    lda (ptr3),y                        ; y offset
    bmi @fyn
    iny
    clc
    adc e_yl
    bcs @fnext
    cmp #PLAYFIELD_ROWS
    bcs @fnext
    bcc @fyok
@fyn:
    iny
    clc
    adc e_yl
    bcc @fnext
    cmp #PLAYFIELD_ROWS
    bcs @fnext
@fyok:
    adc #PLAYFIELD_TOP - 1              ; C is clear; the OAM Y is the scanline minus 1
    sta _oam_buf,x
    lda w_attr
    sta _oam_buf + 2,x
    inx
    inx
    inx
    inx
    dec ob_rem
    bne @fnext
    jmp @end
@fnext:
    cpy w_c3
    bne @fast
    jmp @end
@slow:
    lda (ptr3),y
    sta w_tile
    iny
    lda (ptr3),y
    sta w_dx
    iny
    lda (ptr3),y
    sta w_dy
    iny
    sty w_s
    bne @sk0                            ; always (a trampoline: @skip is out of branch range of the Y tests)
@sk:jmp @skip
@sk0:
    ldy #0                              ; Y = e_y + dy, must be 0 to 191
    lda w_dy
    bpl :+
    dey
:   clc
    adc e_yl
    sta w_yl
    tya
    adc e_yh
    bne @sk
    lda w_yl
    cmp #PLAYFIELD_ROWS
    bcs @sk
    ldy #0                              ; X = e_x + dx, or e_x - dx - 8 when mirrored; must be 0 to 255
    lda w_dx
    bpl :+
    dey
:   sty w_dy                            ; the sign of dx: $00 or $FF
    lda e_flip
    bne @mir
    lda w_dx
    clc
    adc e_xl
    sta w_xl
    lda w_dy
    jmp @xh
@mir:
    lda #$F8                            ; -8 - dx as a word (the Player: K - dx)
    ldy ob_cat
    bne :+
    ldy #1                              ; the Player: K = the x offset of the first Sprite + that of the last
    lda (ptr3),y
    ldy w_c3
    dey
    dey
    clc
    adc (ptr3),y
:   sta w_xl
    ldy #0                              ; Y = the sign of that constant: $00 or $FF
    lda w_xl
    bpl :+
    dey
:   lda w_xl
    sec
    sbc w_dx
    sta w_xl
    tya
    sbc w_dy
    sta w_dy
    clc
    lda w_xl
    adc e_xl
    sta w_xl
    lda w_dy
@xh:
    adc e_xh
    bne @skip
    lda w_yl
    clc
    adc #PLAYFIELD_TOP - 1
    sta _oam_buf,x
    lda w_tile
    sta _oam_buf + 1,x
    lda w_attr
    sta _oam_buf + 2,x
    lda w_xl
    sta _oam_buf + 3,x
    inx
    inx
    inx
    inx
    dec ob_rem
    beq @end
@skip:
    ldy w_s
    cpy w_c3
    beq @end
    jmp @slow
@end:
    stx ob_off
    txa
    bne @ret2
    lda ob_rem                          ; X wrapped to 0: 64 entries are written (or none was)
    cmp w_rem0
    beq @ret2
    lda #1
    sta ob_full
@ret2:
    rts

; A slot miss: X = w_sx = the slot, e_def = the definition. Reads the entry of the sprite_table and fills the slot.
load_def:
    lda e_def
    asl a
    tay
    lda _sprite_table + 1,y             ; ptr1 = the sprite_table entry
    clc
    adc #<_sprite_table
    sta ptr1
    lda _sprite_table + 2,y
    adc #>_sprite_table
    sta ptr1 + 1
    ldx w_sx
    lda e_def
    sta sl + F_TAG,x
    lda #$FF
    sta sl + F_AID,x
.ifdef ARENA
    sta sl + F_UND,x
.endif
    ldy #0
    lda (ptr1),y
    sta sl + F_CNT,x
    asl a
    clc
    adc sl + F_CNT,x
    sta sl + F_C3,x
    ldy #3
    lda (ptr1),y
    sta sl + F_FRM,x
    ldy #4
    lda (ptr1),y
    and #3
    sta sl + F_PAL,x
    ldy #5
    lda (ptr1),y
    sta sl + F_NAN,x
.ifdef ARENA
    ldy #6                              ; the hitbox center: x offset + width / 2, y offset + height / 2 (as proj.s did)
    lda (ptr1),y
    lsr a
    ldy #8
    clc
    adc (ptr1),y
    sta sl + F_HCX,x
    ldy #7
    lda (ptr1),y
    lsr a
    ldy #9
    clc
    adc (ptr1),y
    sta sl + F_HCY,x
.endif
    lda ptr1
    clc
    adc #10
    sta sl + F_F0L,x
    lda ptr1 + 1
    adc #0
    sta sl + F_F0H,x
    ; the safe zone: the Tile offsets are origin-relative, the first Tile at (d0x, d0y), the offsets grow by 8 per Tile, so x is in d0x to d1x = d0x + (Tiles across - 1) * 8 and y in d0y to d1y.
    ; A Sprite of an entity at (x, y) is inside when x + dx is 0 to 255 (mirrored: x - dx - 8) and y + dy is 0 to 191: for the whole frame when both ends are.
.ifdef ARENA
    jsr span                            ; the arena (part F1): d0 and d1 are the smallest and largest x offset of every Sprite of every frame, so the zone holds for any frame layout (and the same for y, see @y)
.else
    ldy #11
    lda (ptr1),y
    sta w_d0
    ldy #1
    lda (ptr1),y                        ; Tiles across
    jsr extent
    bcs @xbad
.endif
    lda w_d0                            ; x: from -d0 (0 when d0 is not negative) to 255 - d1
    jsr a_of
    sta sl + F_XA,x
    lda w_d1
    jsr b_of
    sta sl + F_XB,x
    lda w_d1                            ; mirrored x - dx - 8: from d0m = -d1 - 8 to d1m = -d0 - 8
    jsr mir
    jsr a_of2
    sta sl + F_MXA,x
    lda w_d0
    jsr mir
    jsr b_of2
    sta sl + F_MXB,x
    jmp @y
@xbad:
    lda #$FF
    sta sl + F_XA,x
    sta sl + F_MXA,x
    lda #0
    sta sl + F_XB,x
    sta sl + F_MXB,x
@y:
.ifdef ARENA
    lda sl + F_YA,x                     ; the same for y: span left the extremes here, biased
    eor #$80
    sta w_d0
    lda sl + F_YB,x
    eor #$80
    sta w_d1
.else
    ldy #12
    lda (ptr1),y
    sta w_d0
    ldy #2
    lda (ptr1),y                        ; Tiles down
    jsr extent
    bcs @ybad
.endif
    lda w_d0
    jsr a_of
    sta sl + F_YA,x
    lda w_d1                            ; 191 - d1 (191 when d1 is negative)
    bpl :+
    lda #0
:   sta w_t
    lda #PLAYFIELD_ROWS - 1
    sec
    sbc w_t
    sta sl + F_YB,x
    rts
@ybad:
    lda #$FF
    sta sl + F_YA,x
    lda #0
    sta sl + F_YB,x
    rts

.ifdef ARENA
; X = the slot (kept): w_d0 and w_d1 = the smallest and largest signed x offset, and sl + F_YA,x and sl + F_YB,x = the smallest and largest signed y offset xor $80, over every Sprite of every frame
; of the definition (from F_F0L/H), in one walk of the Sprite list. The running extremes are kept xor $80 (biased: the signed order is then the unsigned order, so one cmp is the signed compare); the x pair is
; unbiased at the end, the y pair by load_def at @y (F_YA and F_YB are its outputs, written after). Uses ptr2, Y, w_u, w_e.
span:
    lda sl + F_F0L,x
    sta ptr2
    lda sl + F_F0H,x
    sta ptr2 + 1
    lda #$FF                            ; $7F and $80 biased: the old start values
    sta w_d0
    sta sl + F_YA,x
    lda #0
    sta w_d1
    sta sl + F_YB,x
    lda sl + F_FRM,x
    sta w_e
@f: lda sl + F_CNT,x
    sta w_u
    beq @nf
@s: ldy #1
    lda (ptr2),y                        ; x
    eor #$80
    cmp w_d0
    bcs :+                              ; not below the smallest
    sta w_d0
:   cmp w_d1
    bcc :+                              ; not above the largest
    sta w_d1
:   iny
    lda (ptr2),y                        ; y
    eor #$80
    cmp sl + F_YA,x
    bcs :+
    sta sl + F_YA,x
:   cmp sl + F_YB,x
    bcc :+
    sta sl + F_YB,x
:   lda ptr2
    clc
    adc #3
    sta ptr2
    bcc :+
    inc ptr2 + 1
:   dec w_u
    bne @s
@nf:
    dec w_e
    bne @f
    lda w_d0
    eor #$80
    sta w_d0
    lda w_d1
    eor #$80
    sta w_d1
    rts
.endif
; A = a signed byte: A = 0 when it is not negative, else its negation.
a_of:
    bpl @z
    eor #$FF
    clc
    adc #1
    rts
@z: lda #0
    rts

; A = a signed byte d: A = 255 - d (255 when d is negative).
b_of:
    bmi @n
    eor #$FF                            ; 255 - d
    rts
@n: lda #$FF
    rts

; A = a signed byte d: w_u = (-d - 8) as a word, low byte, and A = its high byte ($00 or $FF); X, Y kept.
mir:
    sta w_t
    lda #0
    bit w_t
    bpl :+
    lda #$FF
:   sta w_e                             ; the sign of d
    lda #$F8
    sec
    sbc w_t
    sta w_u
    lda #$FF
    sbc w_e
    rts

; the word w_u (A = high byte, -136 to 127 as signed): A = 0 when not negative, else the negation of the low byte.
a_of2:
    bpl @z
    lda #0
    sec
    sbc w_u
    rts
@z: lda #0
    rts

; the word w_u (A = high byte): A = 255 - low byte (255 when negative); a value above 127 cannot occur.
b_of2:
    bmi @n
    lda w_u
    eor #$FF
    rts
@n: lda #$FF
    rts

; w_d0 = the offset of the first Tile (signed byte), A = Tiles in the row or column: w_d1 = d0 + (n - 1) * 8 and C clear, or C set when that is above 127 (the stored byte would have wrapped).
extent:
    sec
    sbc #1
    asl a
    asl a
    asl a
    sta w_t
    lda w_d0
    bmi @neg
    clc
    adc w_t
    bcs @bad
    bmi @bad
    sta w_d1
    clc
    rts
@neg:
    clc
    adc w_t
    sta w_d1
    bcc @ok
    bmi @bad
@ok:
    clc
    rts
@bad:
    sec
    rts

.ifdef ARENA
.segment OB_B6                        ; the Animation lookup stays in code bank 6 (a wanted Animation changes often: the Player's attack)
.endif
; X = w_sx = the slot, e_anim = the wanted Animation id: finds its record (idle when undefined, none when there is no Animation) and keeps it in the slot.
anim_lookup:
    lda sl + F_F0L,x                    ; the Animations start behind the last frame
    sta w_abl
    lda sl + F_F0H,x
    sta w_abh
    lda sl + F_NAN,x
    sta w_nan
    ldy sl + F_FRM,x
:   lda w_abl
    clc
    adc sl + F_C3,x
    sta w_abl
    bcc :+
    inc w_abh
:   dey
    bne :--
    lda e_anim
    jsr find_anim
    bcc @got
.ifdef ARENA
    ldx w_sx
    lda e_anim
    sta sl + F_UND,x                    ; this id is not defined: it plays idle (draw_ent's check above)
.endif
    lda #0                              ; undefined: idle
    jsr find_anim
    bcc @got
    lda #0
    sta ptr2 + 1                        ; none
@got:
    ldx w_sx
    lda ptr2
    sta sl + F_APL,x
    lda ptr2 + 1
    sta sl + F_APH,x
    lda e_anim
    sta sl + F_AID,x
    rts

; A = an Animation id: ptr2 = its record in the entry (Animations from w_abl/w_abh, w_nan of them) and C clear, or C set when the entry has none.
find_anim:
    sta w_want
    lda w_abl
    sta ptr2
    lda w_abh
    sta ptr2 + 1
    ldx w_nan
    beq @no
@l: ldy #0
    lda (ptr2),y
    cmp w_want
    beq @yes
    ldy #2
    lda (ptr2),y
    asl a
    clc
    adc #3
    clc
    adc ptr2
    sta ptr2
    bcc :+
    inc ptr2 + 1
:   dex
    bne @l
@no:
    sec
    rts
@yes:
    clc
    rts
.ifdef ARENA
.segment OB_B0
; pk_kind = a projectile kind (1 and up): pk_fast = pk_kind and the fast path's constants when the definition has one Sprite and one frame (else pk_fast 0: shot_generic draws every slot of the kind).
; In code bank 0 (cold: once per kind until the Camera changes; far_shot_kind). Clobbers X, Y, ptr1, ptr3 and the scratch bytes.
shot_kind:
    lda pk_kind                         ; ptr1 = the row of the kind: _projectile_box_table + 1 + 16 * (kind - 1) = (table - 15) + 16 * kind
    lsr a
    lsr a
    lsr a
    lsr a
    sta w_t                             ; the high part of 16 * kind
    lda pk_kind
    asl a
    asl a
    asl a
    asl a
    clc
    adc #<(_projectile_box_table - 15)
    sta ptr1
    lda w_t
    adc #>(_projectile_box_table - 15)  ; the carry of the low byte
    sta ptr1 + 1
    ldy #R_SPRITE
    lda (ptr1),y
    sta e_def
    and #3                              ; the definition's slot (as draw_ent): 20 * (index and 3)
    asl a
    asl a
    sta w_t
    asl a
    asl a
    adc w_t
    tax
    stx w_sx
    lda e_def
    cmp sl + F_TAG,x
    beq :+
    jsr load_def
    ldx w_sx
:
    lda #0
    sta pk_fast
    lda sl + F_CNT,x
    cmp #1
    beq :+
    rts
:   lda sl + F_FRM,x
    cmp #1
    beq :+
    rts
:   lda sl + F_F0L,x
    sta ptr3
    lda sl + F_F0H,x
    sta ptr3 + 1
    ldy #0
    lda (ptr3),y
    sta pk_tile
    lda sl + F_PAL,x
    sta pk_attr
    ; K = the hitbox center - the Sprite's offset + Camera, 16 bit, then * 16. The two signed bytes are biased by $80 (an exclusive or) so that one unsigned subtraction gives the 16 bit difference:
    ; the low byte is the same and the high byte is $00, or $FF with a borrow.
    ldy #1
    lda (ptr3),y                        ; the Sprite's x offset
    eor #$80
    sta w_d0
    lda sl + F_HCX,x
    eor #$80
    sec
    sbc w_d0
    sta w_u
    lda #0
    sbc #0
    sta w_t
    lda w_u
    clc
    adc w_cxl
    sta w_u
    lda w_t
    adc w_cxh
    sta w_t
    cmp #16                             ; K outside 0 to 4095 (a Camera near the 16 bit wrap): the general way, which keeps every sum in 16 bits
    bcs @gen
    asl a                               ; * 16: the high byte is (w_t << 4) or (w_u >> 4), the low byte (w_u << 4)
    asl a
    asl a
    asl a
    sta w_t
    lda w_u
    asl a
    asl a
    asl a
    asl a
    sta pk_kxl
    lda w_u
    lsr a
    lsr a
    lsr a
    lsr a
    ora w_t
    sta pk_kxh
    ldy #2
    lda (ptr3),y                        ; the Sprite's y offset
    eor #$80
    sta w_d0
    lda sl + F_HCY,x
    eor #$80
    sec
    sbc w_d0
    sta w_u
    lda #0
    sbc #0
    sta w_t
    lda w_u
    clc
    adc w_cyl
    sta w_u
    lda w_t
    adc w_cyh
    sta w_t
    cmp #16
    bcs @gen
    asl a
    asl a
    asl a
    asl a
    sta w_t
    lda w_u
    asl a
    asl a
    asl a
    asl a
    sta pk_kyl
    lda w_u
    lsr a
    lsr a
    lsr a
    lsr a
    ora w_t
    sta pk_kyh
    lda pk_kind
    sta pk_fast
@gen:
    rts
; A = a signed byte: A = $00 (not negative) or $FF (negative).
sgn:
    asl a
    lda #0
    bcc :+
    lda #$FF
:   rts

; The coordinates of a projectile slot w_slot for draw_ent (shot_generic; code bank 0, cold in the arena): e_def = its Sprite (projectile_box_table byte 10), e_x and e_y = the 12 bit pixel
; (hi << 4 | lo >> 4) minus the hitbox center minus the Camera. Loads the definition slot if needed.
shot_coords:
    ldx w_slot
    lda _proj_kind,x                    ; ptr1 = the row of the kind in projectile_box_table: + 1 + (kind - 1) * 16
    sec
    sbc #1
    sta w_t
    lsr a
    lsr a
    lsr a
    lsr a
    clc
    adc #>(_projectile_box_table + 1)
    sta ptr1 + 1
    lda w_t
    asl a
    asl a
    asl a
    asl a
    clc
    adc #<(_projectile_box_table + 1)
    sta ptr1
    bcc :+
    inc ptr1 + 1
:   ldy #R_SPRITE
    lda (ptr1),y
    sta e_def
    and #3                              ; the definition's slot: 20 * (index and 3)
    asl a
    asl a
    sta w_t
    asl a
    asl a
    adc w_t
    tax
    stx w_sx
    lda e_def
    cmp sl + F_TAG,x
    beq :+
    jsr load_def
    ldx w_sx
:   ldy w_slot
    lda _proj_xhi,y                     ; x
    lsr a
    lsr a
    lsr a
    lsr a
    sta w_t
    lda _proj_xlo,y
    lsr a
    lsr a
    lsr a
    lsr a
    sta w_u
    lda _proj_xhi,y
    asl a
    asl a
    asl a
    asl a
    ora w_u
    sta w_u
    lda sl + F_HCX,x
    jsr sgn
    sta w_e
    lda w_u
    sec
    sbc sl + F_HCX,x
    sta e_xl
    lda w_t
    sbc w_e
    sta e_xh
    lda e_xl
    sec
    sbc w_cxl
    sta e_xl
    lda e_xh
    sbc w_cxh
    sta e_xh
    lda _proj_yhi,y                     ; y, the same
    lsr a
    lsr a
    lsr a
    lsr a
    sta w_t
    lda _proj_ylo,y
    lsr a
    lsr a
    lsr a
    lsr a
    sta w_u
    lda _proj_yhi,y
    asl a
    asl a
    asl a
    asl a
    ora w_u
    sta w_u
    lda sl + F_HCY,x
    jsr sgn
    sta w_e
    lda w_u
    sec
    sbc sl + F_HCY,x
    sta e_yl
    lda w_t
    sbc w_e
    sta e_yh
    lda e_yl
    sec
    sbc w_cyl
    sta e_yl
    lda e_yh
    sbc w_cyh
    sta e_yh
    rts
.segment OB_B6                        ; back from the cold part in code bank 0
.endif

.ifdef ARENA
; ---- The arena's entities (task 13.3 part F1). Every routine runs with R7 mapped to the sprite_table bank (oam_build maps it for the whole build).

; The Camera x and y in Playfield pixels: rl_cam along the Scroll_Axis (rl_type 2 = Vertical_Scrolling), 0 on the other axis.
ob_camera:                              ; the projectile constants (pk_*) hold while the Camera is the one they were made with: a new Camera drops them
    lda _rl_type
    cmp #RL_VERTICAL
    beq @v
    lda _rl_cam
    ldx _rl_cam + 1
    cmp w_cxl
    bne @hn
    cpx w_cxh
    bne @hn
    lda w_cyl
    ora w_cyh
    beq @same
    lda _rl_cam
@hn:
    sta w_cxl
    stx w_cxh
    lda #0
    sta w_cyl
    sta w_cyh
    sta pk_kind
    sta pk_fast
@same:
    rts
@v: lda _rl_cam
    ldx _rl_cam + 1
    cmp w_cyl
    bne @vn
    cpx w_cyh
    bne @vn
    lda w_cxl
    ora w_cxh
    beq @same
    lda _rl_cam
@vn:
    sta w_cyl
    stx w_cyh
    lda #0
    sta w_cxl
    sta w_cxh
    sta pk_kind
    sta pk_fast
    rts

; ---- A projectile category: X = the category (1 or 4), Y = its first slot, A = the slot after its last. The live slots (proj_kind not 0) and, in category 1, the Swing (slot $FF, when swing_draw left a box with a width: swing_emit) are listed in ob_act and drawn from the flicker start (start_of)
; on, wrapping, until the category's budget is used (R30.8, R30.11, R30.12). A projectile's Sprite is its projectile_box_table byte 10, drawn with the center of its hitbox on the center of the projectile (12.4
; fixed point in proj_xlo/xhi, proj_ylo/yhi), facing right, Animation idle. The fast path (every arena projectile: one Sprite, one frame, so no Animation state): per kind, K = Camera + hitbox center - the
; Sprite's offset is kept in 12.4 fixed point (pk_k*, made by shot_kind, kept until the Camera moves), so a slot costs one 16 bit subtraction per axis: the pixel is (v - K) >> 4, inside the picture when the
; subtraction leaves 0 to 4095 (x) or 0 to 3327 (y: Playfield rows 0 to 191). Another definition takes the general way (shot_generic, then draw_ent).
cat_shots:
    stx ob_cat
    sta w_end
    ldx #0
:   lda _proj_kind,y
    beq :+
    sty ob_act,x
    inx
:   iny
    cpy w_end
    bcc :--
    lda ob_cat
    cmp #1
    bne :+
    lda _ob_swing + 4                   ; the Swing is one more entity of the Player projectiles and weapons: slot $FF
    beq :+
    lda #$FF
    sta ob_act,x
    inx
:   txa
    beq @r0
    sta ob_n
    ldx ob_cat
    lda _sprite_budget_table,x
    bne :+
@r0:
    rts
:   sta ob_rem
    jsr start_of
    sta ob_cur
    clc
    adc ob_n
    sta w_end                           ; the cursor runs from the start to start + n: the list is written twice (n is at most 4 slots and the Swing, ob_act has 10 bytes), so there is no wrap
    ldx #0
    ldy ob_n
:   lda ob_act,x
    sta ob_act,y
    inx
    iny
    cpx ob_n
    bcc :-
@e: ldy ob_cur
    ldx ob_act,y
    cpx #$FF
    beq @sw
    lda _proj_kind,x
    cmp pk_fast
    bne @slow
@fast:
    ldy ob_off                          ; the x byte is written before the y test: an entry that is not used keeps its hidden Y (it is the next free entry, and the clear does not reach behind ob_off)
    sec
    lda _proj_xlo,x
    sbc pk_kxl
    sta w_u
    lda _proj_xhi,x
    sbc pk_kxh
    bcc @nx                             ; v below K * 16: left of the screen (K is 0 to 4095, see shot_kind)
    cmp #16
    bcs @nx
    asl a
    asl a
    asl a
    asl a
    sta w_t
    lda w_u
    lsr a
    lsr a
    lsr a
    lsr a
    ora w_t
    sta _oam_buf + 3,y                  ; the x pixel
    sec
    lda _proj_ylo,x
    sbc pk_kyl
    sta w_u
    lda _proj_yhi,x
    sbc pk_kyh
    bcc @nx
    cmp #13
    bcs @nx
    asl a
    asl a
    asl a
    asl a
    sta w_t
    lda w_u
    lsr a
    lsr a
    lsr a
    lsr a
    ora w_t
    clc
    adc #PLAYFIELD_TOP - 1              ; the OAM Y (at most 191 + 47: no carry)
    sta _oam_buf,y
    lda pk_tile
    sta _oam_buf + 1,y
    lda pk_attr
    sta _oam_buf + 2,y
    tya
    adc #4                              ; C is clear; the arena's builder ends at entry 40, so the offset never wraps (ob_full stays 0)
    sta ob_off
    dec ob_rem
    beq @ret
@nx:
    inc ob_cur
    lda ob_cur
    cmp w_end
    bcc @e
@ret:
    rts
@sw:
    jmp @swing
@slow:
    cmp pk_kind
    beq @gen                            ; this kind's constants are made: it takes the general way
    stx w_slot                          ; a new kind: its constants (and its definition slot), once per kind until the Camera moves; pk_fast = the kind when it takes the fast path
    sta pk_kind
    jsr far_shot_kind
    ldx w_slot
    lda pk_fast
    beq @gen
    jmp @fast
@gen:
    jsr shot_generic
    bcc :+                              ; a definition of no Sprite (not a valid Sprite_Definition): nothing
    jsr draw_ent
:   lda ob_rem
    beq @ret
    bne @nx
@swing:
    jsr swing_emit
    lda ob_rem
    beq @ret
    bne @nx
; The general way of a projectile slot X (a definition of more than one Sprite or frame): e_* and ptr4 (ob_panim + 3 * slot) for draw_ent. The coordinates are made in code bank 0 (shot_coords).
shot_generic:
    stx w_slot
    txa
    asl a
    adc w_slot                          ; C is clear (at most 3 x 7)
    adc #<_ob_panim
    sta w_abl
    lda #>_ob_panim
    adc #0
    sta w_abh
.ifdef GAME
    jsr shot_coords
.else
    lda #<shot_coords
    ldy #>shot_coords
    jsr far
.endif
    lda w_abl
    sta ptr4
    lda w_abh
    sta ptr4 + 1
    lda #$FF
    sta e_idx
    lda #0
    sta e_flip
    sta e_anim
    ldx w_sx                            ; C clear when the definition has no Sprite
    lda sl + F_CNT,x
    cmp #1
    rts

; ---- The Enemies (category 3): the entries of the Enemy_Pool whose state byte is not 0, listed in ob_act, drawn from the flicker start on (as cat_shots). An Enemy's Sprite is the one of its definition
; (enemy_sprite_table), the origin at the Enemy position (12 bit pixel x and y) minus the Camera, mirrored when it faces left (EF_LEFT, about the origin like its hitbox, R3.15). The direct way (part F1,
; speed): a one-frame definition (every arena Enemy; no Animation state, so no Animation is chosen) whose Sprites are all inside the Playfield (the safe zone of its slot, see load_def) is written here
; with the safe loops of draw_ent; anything else goes to draw_ent with the Animation chosen by enemy_anim. The OAM bytes are the same. The definition slot (w_sx) and its frame (ptr3) are looked up
; only when the definition differs from the last Enemy's.
cat_enemies:
    ldy #0
    ldx #0
:   lda _enemy_state,y
    beq :+
.ifdef FIREBALL
    lda _enemy_flags,y                  ; task 29.2: a waiting Fireball (EF_HIDDEN) is not drawn
    and #$40
    bne :+
.endif
    sty ob_act,x
    inx
:   iny
    cpy _enemy_pool_size
    bcc :--
    txa
    bne :+
@r0:
    rts
:   sta ob_n
    lda _sprite_budget_table + 3
    beq @r0
    sta ob_rem
    ldx #3
    stx ob_cat
    jsr start_of
    sta ob_cur
    lda ob_n
    sta ob_left
    lda #$FF
    sta e_def                           ; no definition looked up yet
@e: ldy ob_cur
    ldx ob_act,y
    stx w_slot
.ifdef FREEZE
    lda _enemy_flags,x                  ; task 29.2 part B (R60.3): a frozen Enemy with a frozen_palette (freeze table byte 1 bit 6, palette in bits 5 and 4) is drawn with it
    bpl @nofz
    lda _enemy_def,x
    asl a
    tay
    lda _enemy_freeze_table + 1,y
    asl a                               ; N = the override bit (bit 6), the palette is now in bits 6 and 5
    bpl @nofz
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a                               ; the palette in bits 1 and 0
    and #3
    clc
    adc #1
    sta e_frz
@nofz:
    lda _enemy_state,x                  ; 2026-12: the hit flash: a knocked_back Enemy (a damaging hit, for its Knockback frames) is drawn in sprite palette 0 (the frozen palette's way)
    and #$E0
    cmp #(4 << 5)
    bne @noflash
    lda #1
    sta e_frz
@noflash:
.endif
    lda _enemy_def,x
    tay
    lda _enemy_sprite_table,y
    cmp e_def
    beq @same
    sta e_def                           ; another definition: its slot and its frame 0
    and #3
    tay
    lda slot_off,y
    tay
    sty w_sx
    lda e_def
    cmp sl + F_TAG,y
    beq :+
    jsr far_load_def
    ldy w_sx
:   lda sl + F_F0L,y
    sta ptr3
    lda sl + F_F0H,y
    sta ptr3 + 1
    ldx w_slot
@same:
    lda _enemy_xl,x
    sec
    sbc w_cxl
    sta e_xl
    lda _enemy_xyhi,x
    and #$0F                            ; (and keeps the borrow)
    sbc w_cxh
    sta e_xh
    lda _enemy_xyhi,x
    lsr a
    lsr a
    lsr a
    lsr a
    sta e_yh
    lda _enemy_yl,x
    sec
    sbc w_cyl
    sta e_yl
    lda e_yh
    sbc w_cyh
    sta e_yh
    ldy #0
    lda _enemy_flags,x
    and #EF_LEFT
    beq :+
    ldy #$40
:   sty e_flip
    ldx w_sx
    lda sl + F_FRM,x
    cmp #1
    bne @gen
    lda e_xh
    ora e_yh
    bne @gen
    lda e_yl
    cmp sl + F_YA,x
    bcc @gen
    lda sl + F_YB,x
    cmp e_yl
    bcc @gen
    tya
    bne @tmx
    lda e_xl
    cmp sl + F_XA,x
    bcc @gen
    lda sl + F_XB,x
    cmp e_xl
    bcs @safe
@gen:
    jsr enemy_anim                      ; the general way: draw_ent with the Animation (it may set ptr3; the next Enemy looks its definition up again)
    jsr draw_ent
    lda #$FF
    sta e_def
    jmp @next
@tmx:
    lda e_xl
    cmp sl + F_MXA,x
    bcc @gen
    lda sl + F_MXB,x
    cmp e_xl
    bcc @gen
    lda e_xl                            ; mirrored: x' = (x - 8) - dx
    sbc #8                              ; C is set (the cmp above)
    sta w_xm
@safe:
    tya
    ora sl + F_PAL,x
    sta w_attr
.ifdef FREEZE
    jsr frz_attr
.endif
    lda e_yl
    clc
    adc #PLAYFIELD_TOP - 1
    sta w_y31
    lda ob_rem                          ; w_lim = 3 x min(Sprites, entries left); ob_rem minus that
    sec
    sbc sl + F_CNT,x
    bcc @part
    sta ob_rem
    lda sl + F_C3,x
    bne @lim                            ; always (at least one Sprite)
@part:
    lda ob_rem
    sta w_cnt
    asl a
    adc w_cnt                           ; C is clear
    ldy #0
    sty ob_rem
@lim:
    sta w_lim
    ldx ob_off
    ldy #0
    lda e_flip
    bne @m
@r: lda (ptr3),y                        ; Tile
    sta _oam_buf + 1,x
    iny
    lda e_xl
    clc
    adc (ptr3),y
    sta _oam_buf + 3,x
    iny
    lda w_y31
    clc
    adc (ptr3),y
    sta _oam_buf,x
    iny
    lda w_attr
    sta _oam_buf + 2,x
    inx
    inx
    inx
    inx
    cpy w_lim
    bne @r
    stx ob_off                          ; the arena's builder ends at entry 40: the offset never wraps (ob_full stays 0)
    jmp @next
@m: lda (ptr3),y
    sta _oam_buf + 1,x
    iny
    lda w_xm
    sec
    sbc (ptr3),y
    sta _oam_buf + 3,x
    iny
    lda w_y31
    clc
    adc (ptr3),y
    sta _oam_buf,x
    iny
    lda w_attr
    sta _oam_buf + 2,x
    inx
    inx
    inx
    inx
    cpy w_lim
    bne @m
    stx ob_off
@next:
.ifdef FREEZE
    lda #0
    sta e_frz
.endif
    lda ob_rem
    beq @ret
    inc ob_cur
    lda ob_cur
    cmp ob_n
    bcc :+
    lda #0
    sta ob_cur
:   dec ob_left
    beq @ret
    jmp @e
@ret:
    rts

.ifdef FREEZE
; frz_attr: the palette of the frozen Enemy being drawn replaces the Sprite's (bits 1 and 0 of w_attr). Keeps X and Y. Clobbers A.
frz_attr:
    lda e_frz
    beq @r
    sec
    sbc #1
    pha
    lda w_attr
    and #$FC
    sta w_attr
    pla
    ora w_attr
    sta w_attr
@r: rts
.endif
; The general way of an Enemy (w_slot = its pool entry): ptr4 = its Animation state (ob_eanim + 3 * entry), e_idx = $FF and e_anim by Lifecycle_State (state byte >> 5: a hit plays hurt, the defeat
; death) and, while ACTIVE, by Behavior_State (idle, walk, attack; an undefined one plays idle); C clear (draw_ent draws it).
enemy_anim:
    lda w_slot
    asl a
    adc w_slot                          ; C is clear (at most 3 x 7)
    adc #<_ob_eanim
    sta ptr4
    lda #>_ob_eanim
    adc #0
    sta ptr4 + 1
    lda #$FF
    sta e_idx
    ldx w_slot
    lda _enemy_state,x
    sta w_t
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    cmp #2                              ; LC_ACTIVE
    bne @lc
    lda w_t
    and #$1F
    cmp #3
    bcc :+
    lda #0
:   tay
    lda behavior_anim,y
    sta e_anim
    clc
    rts
@lc:
    tay
    lda lifecycle_anim,y
    sta e_anim
    clc
    rts

; ---- Task 13.3 part F2: the Swing, the pickups, the Grapple_Point rings and the explosion. Each is a list of single Tiles (the elements) that `put` writes as one OAM entry each; a Tile that is off the screen
; or in the part of the Playfield that the rules hide takes no entry (the old draws kept a hidden entry for it).
; put: A = the OAM Y, X = the Tile, el_x = the x, el_a = the attribute. One entry of the category (ob_rem is at least 1), and its offset steps on.
put:
    ldy ob_off
    sta _oam_buf,y
    txa
    sta _oam_buf + 1,y
    lda el_a
    sta _oam_buf + 2,y
    lda el_x
    sta _oam_buf + 3,y
    tya
    clc
    adc #4
    sta ob_off
    dec ob_rem
    rts
; clampoff: A = a row or column offset (a multiple of 8), el_l = the box's height or width. The offset itself when its 8 by 8 Tile ends inside the box, else the last Tile's offset (h - 8, or 0 for a box of 8 or less).
clampoff:
    sta el_o
    clc
    adc #8
    bcs @c
    cmp el_l
    beq @p
    bcs @c
@p: lda el_o
    rts
@c: lda el_l
    cmp #9
    bcc @z
    sbc #8                              ; C is set
    rts
@z: lda #0
    rts
; The Swing (an entity of category 1, drawn when it comes in the flicker order): the Melee_Hitbox in _ob_swing (x, y minus the Camera, 16 bit; width, height) covered with 8 by 8 Tiles, row by row from the top, the Tile
; $5B (the bar Tile $5C for a box of height 4 or less) in palette 3. The last Tile of a row or column ends at the edge of the box. A Tile whose x or y is above 248 or 200 (16 bit unsigned) is not drawn. Stops when
; the category's entries are used.
swing_emit:
    lda _ob_swing + 5
    cmp #5
    lda #AD_TILE
    bcs :+
    lda #AD_BAR_TILE
:   sta el_k
    lda #AD_SWING_ATTR
    sta el_a
    lda #0
    sta sw_r
@rows:
    lda sw_r
    cmp _ob_swing + 5
    bcs @done
    ldx _ob_swing + 5
    stx el_l
    jsr clampoff
    clc
    adc _ob_swing + 2                   ; the row's y: y + offset (16 bit)
    tay
    lda _ob_swing + 3
    adc #0
    bne @rowoff
    cpy #201
    bcs @rowoff
    tya
    adc #PLAYFIELD_TOP - 1              ; C is clear
    sta el_y
    jmp @cols
@rowoff:
    lda #$FF
    sta el_y
@cols:
    lda #0
    sta sw_c
@col:
    lda sw_c
    cmp _ob_swing + 4
    bcs @nextrow
    ldx _ob_swing + 4
    stx el_l
    jsr clampoff
    ldx el_y
    cpx #$FF
    beq @nc                             ; the row is off the screen
    clc
    adc _ob_swing                       ; x + offset (16 bit)
    sta el_x
    lda _ob_swing + 1
    adc #0
    bne @nc
    lda el_x
    cmp #249
    bcs @nc
    lda ob_rem
    beq @done
.ifdef GAME
    jsr swing_knife                     ; el_k and el_a of this column
.endif
    lda el_y
    ldx el_k
    jsr put
@nc:
    lda sw_c
    clc
    adc #8
    sta sw_c
    bcc @col
@nextrow:
.ifdef GAME
    rts                                 ; the knife is one row, at the top of the box (the box is taller: it reaches the low Enemies)
.endif
    lda sw_r
    clc
    adc #8
    sta sw_r
.ifdef GAME                             ; the scratch bytes are not in zero page here: @rows is out of the short branch's range
    bcs @done
    jmp @rows
.else
    bcc @rows
.endif
@done:
    rts
.ifdef GAME
; swing_knife: the game ROM draws the Swing as a knife in one row at the top of the Melee_Hitbox (a box a multiple of 8 wide): the grip at the Player's side, the blade, the point at the far end. sw_c is the column's offset
; (the last column is the one whose Tile reaches the box's width). Facing left the same Tiles are drawn flipped and in reverse order. Sets el_k and el_a. Clobbers A, X.
swing_knife:
    ldx #1                              ; a middle column
    lda sw_c
    bne @nf
    ldx #0                              ; the first column
    beq @role
@nf:
    clc
    adc #8
    cmp _ob_swing + 4
    bcc @role
    ldx #2                              ; the last column
@role:
    lda _ph_flags
    and #AD_FACING_LEFT
    bne @left
    lda @right,x
    sta el_k
    lda #AD_SWING_ATTR
    sta el_a
    rts
@left:
    lda @leftt,x
    sta el_k
    lda #AD_SWING_ATTR | AD_FLIP_H
    sta el_a
    rts
@right: .byte AD_KNIFE_H, AD_KNIFE_B, AD_KNIFE_T
@leftt: .byte AD_KNIFE_T, AD_KNIFE_B, AD_KNIFE_H
.endif
; ---- Categories 5 and 6: A = the number of elements (ob_cat = the category). The elements from the flicker start on, wrapping, until the category's entries are used (R30.8, R30.11, R30.12).
cat_elems:
    sta ob_n
    ldx ob_cat
    lda _sprite_budget_table,x
    beq @ret
    sta ob_rem
    jsr start_of
    sta ob_cur
    lda ob_n
    sta ob_left
@e: lda ob_cur
.ifndef GAME
    ldx ob_cat
    cpx #6
    bcs @fx
    jsr gen_pickup
    jmp @n
@fx:
.endif
    jsr gen_effect
@n: lda ob_rem
    beq @ret
    inc ob_cur
    lda ob_cur
    cmp ob_n
    bcc :+
    lda #0
    sta ob_cur
:   dec ob_left
    bne @e
@ret:
    rts
; The pickup A of the Room (the record of the pickup table, 8 bytes: Room, x u16, y u16, kind, value, the letter Tile): its letter Tile in palette 2 at its place, when it is not collected (pk_mask) and on the screen
; (x less the Camera 0 to 248, y 0 to 200).
.ifndef GAME                            ; the game ROM has no arena pickups (its category 5 is the Items pool, cat_items)
gen_pickup:
    tax
    lda pk_bits,x
    and _pk_mask
    bne @ret
    txa
    asl a
    asl a
    asl a
    clc
    adc _ob_pickups
    sta ptr1
    lda _ob_pickups + 1
    adc #0
    sta ptr1 + 1
    ldy #1
    lda (ptr1),y
    sec
    sbc w_cxl
    sta el_x
    iny
    lda (ptr1),y
    sbc w_cxh
    bne @ret
    lda el_x
    cmp #249
    bcs @ret
    ldy #3
    lda (ptr1),y
    sec
    sbc w_cyl
    sta el_y
    iny
    lda (ptr1),y
    sbc w_cyh
    bne @ret
    lda el_y
    cmp #201
    bcs @ret
    adc #PLAYFIELD_TOP - 1              ; C is clear
    sta el_y
    ldy #7
    lda (ptr1),y
    tax
    lda #PK_ATTR
    sta el_a
    lda el_y
    jmp put
@ret:
    rts
.endif
; ---- The effects (category 6): the Grapple_Points of the Room (at most 8: the ring Tile $5D, palette 1, centered on the point; the n-th is element n) and then the 8 Sprites of the explosion (Tile $5B, palette 1, on a ring
; of radius ex_r[t] and 3/4 of it on the diagonals, around the center of the detonated projectile; the blast_t of tour.c is in ob_bl). The Room blob is read through R7, which is on the Room's data bank here.
cat_effects:
    lda _rl_blob
    sta ptr1
    lda _rl_blob + 1
    sta ptr1 + 1
    ldy #GD_COUNT
    lda (ptr1),y
    beq @none
    cmp #GD_MAX + 1
    bcc :+
    lda #GD_MAX
:   sta gp_n
    ldy #GD_MAP                         ; gp = blob + map offset + width * height: the first point
    lda (ptr1),y
    clc
    adc ptr1
    sta gp_l
    iny
    lda (ptr1),y
    adc ptr1 + 1
    sta gp_h
    ldy #GD_WIDTH
    lda (ptr1),y
    sta el_k
    ldy #GD_HEIGHT
    lda (ptr1),y
    tax
    beq @ex
:   lda gp_l
    clc
    adc el_k
    sta gp_l
    bcc :+
    inc gp_h
:   dex
    bne :--
    beq @ex
@none:
    sta gp_n                            ; 0
@ex:
    jsr rope_setup                      ; rp_n: the rope Tiles of a pull (0 otherwise)
.ifdef GAME
    lda #<_game_blast
    sta ptr1
    lda #>_game_blast
    sta ptr1 + 1
.else
    lda ob_bl
    sta ptr1
    lda ob_bl + 1
    sta ptr1 + 1
.endif
    ldy #BL_T
    lda (ptr1),y
    bne @blast
    lda gp_n
    clc
    adc rp_n
    beq @ret
    bne @run                            ; rings and rope only
@blast:
    tax                                 ; t
.ifdef STUN
    lda _strike_fx                      ; spell 4 (R64): the strike's ring (ex_r2, around the mage) or the explosion's
    beq :+
    lda _ex_r2,x
    bne @ring                           ; ex_r2[t] is above 0 for t = 1 to 11
:
.endif
    lda _ex_r,x
.ifdef STUN
@ring:
.endif
    sta V + 2                           ; r
    lsr a
    sta el_k
    lsr a
    clc
    adc el_k
    sta V + 1                           ; d = (r >> 1) + (r >> 2)
    eor #$FF
    clc
    adc #1
    sta V + 3
    lda V + 2
    eor #$FF
    clc
    adc #1
    sta V + 4
    lda #0
    sta V
    ldy #0                              ; bx = x - Camera x - 4
    lda (ptr1),y
    sec
    sbc w_cxl
    sta BXL
    iny
    lda (ptr1),y
    sbc w_cxh
    sta BXH
    lda BXL
    sec
    sbc #4
    sta BXL
    bcs :+
    dec BXH
:   iny                                 ; by = y - Camera y + 27
    lda (ptr1),y
    sec
    sbc w_cyl
    sta BYL
    iny
    lda (ptr1),y
    sbc w_cyh
    sta BYH
    lda BYL
    clc
    adc #EX_BYADD
    sta BYL
    bcc :+
    inc BYH
:   lda gp_n
    clc
    adc rp_n
    adc #8
@run:
    ldx #6
    stx ob_cat
    jmp cat_elems
@ret:
    rts
; The effect element A: a ring (A below the number of rings) or the explosion's Sprite A - gp_n.
gen_effect:
    cmp gp_n
    bcs @notring
    sta el_k
    asl a
    asl a
    asl a
    clc
    adc el_k                            ; 9 * A (at most 63)
    clc
    adc gp_l
    sta ptr1
    lda gp_h
    adc #0
    sta ptr1 + 1
    ldy #0                              ; x - 4 - Camera x: 0 to 248
    lda (ptr1),y
    sec
    sbc #4
    sta el_x
    iny
    lda (ptr1),y
    sbc #0
    tax
    lda el_x
    sec
    sbc w_cxl
    sta el_x
    txa
    sbc w_cxh
    bne @rret
    lda el_x
    cmp #249
    bcs @rret
    iny                                 ; y - 4 - Camera y: 0 to 200
    lda (ptr1),y
    sec
    sbc #4
    sta el_y
    iny
    lda (ptr1),y
    sbc #0
    tax
    lda el_y
    sec
    sbc w_cyl
    sta el_y
    txa
    sbc w_cyh
    bne @rret
    lda el_y
    cmp #201
    bcs @rret
    adc #PLAYFIELD_TOP - 1              ; C is clear
    ldx #GD_TILE
    ldy #GD_ATTR
    sty el_a
    jmp put
@rret:
    rts
@notring:
    sec
    sbc gp_n
    cmp rp_n
    bcs @expl
    jmp gen_rope
@expl:
    sbc rp_n                            ; (carry set) the explosion's Sprite
    sta el_k
    tax
    ldy sel_x,x                         ; the x offset of Sprite k: V[sel_x[k]]
    ldx #0
    lda V,y
    bpl :+
    dex
:   clc
    adc BXL
    sta el_x
    txa
    adc BXH
    bne @ret
    lda el_x
    cmp #249
    bcs @ret
    ldx el_k
    ldy sel_y,x                         ; the y offset: V[sel_y[k]] (the table holds the negated offsets of k + 2)
    ldx #0
    lda V,y
    bpl :+
    dex
:   clc
    adc BYL
    sta el_y
    txa
    adc BYH
    bne @ret
    lda el_y
    cmp #PLAYFIELD_TOP - 1
    bcc @ret
    cmp #232
    bcs @ret
    ldy #EX_ATTR
    sty el_a
    ldx #AD_TILE
    jmp put
@ret:
    rts
; ---- Task 13A.3 part C, the grapple rope. rope_setup (once a build, from cat_effects): while ph_state is GRAPPLING the rope is rp_n Tiles, one every 8 pixels (the larger of |dx| and |dy|) on the line from the center of
; the Player_Hitbox to the Grapple_Point ph_gp_index (up to RP_TOTAL); otherwise rp_n = 0 (no rope on a miss: the state is never GRAPPLING then; none after the pull). gen_rope writes Tile k (1 to rp_n) of the line at
; 8 * k pixels along the major axis and (slope * 8 * k) along the minor axis; at most sprite_budget.rope (table byte 8, at most 8) are written in a frame, and the rope elements rotate with the flicker start like every other element, so the ones
; over the budget (the category's, or the rope cap) flicker.
.ifdef GAME
.segment OB_B6                        ; the game ROM: code bank 9 (the fixed bank has no room)
.else
.segment "CODE"                         ; bank 6 is full: the rope code is in the fixed bank (like pt_touching_hazard)
.endif
rope_setup:
    lda #0
    sta rp_n
    lda _ph_state
    cmp #ST_GRAPPLING
    bne @ret
    lda gp_n
    beq @ret
    lda _sprite_budget_table + 8        ; the rope Tile cap (sprite_budget.rope, at most 8): 0 draws no rope
    bne @go
@ret:
    rts
@go:
    lda _ph_gp_index                    ; ptr1 = the point: gp + 9 * index
    asl a
    asl a
    asl a
    clc
    adc _ph_gp_index
    clc
    adc gp_l
    sta ptr1
    lda gp_h
    adc #0
    sta ptr1 + 1
    lda _ph_hbw                         ; the center of the Player_Hitbox in Room pixels (as grapple.s)
    lsr a
    clc
    adc _ph_hbx
    clc
    adc _ph_x + 1
    sta rp_cxl
    lda _ph_x + 2
    adc #0
    sta rp_cxh
    lda _ph_hbh
    lsr a
    clc
    adc _ph_hby
    clc
    adc _ph_y + 1
    sta rp_cyl
    lda _ph_y + 2
    adc #0
    sta rp_cyh
    lda #0
    sta rp_f
    ldy #0                              ; |x of the point - center x|
    lda rp_cxl
    sta rp_t0
    lda rp_cxh
    sta rp_t1
    lda #2
    sta rp_t2
    jsr rope_axis
    pha                                 ; |dx|
    ldy #2
    lda rp_cyl
    sta rp_t0
    lda rp_cyh
    sta rp_t1
    lda #4
    sta rp_t2
    jsr rope_axis
    sta rp_ql                           ; |dy|
    pla
    cmp rp_ql                           ; the major axis is the larger (x on a tie)
    bcc @ymajor
    sta rp_t0                           ; x major: D = |dx|, minor = |dy|
    lda rp_ql
    sta rp_t1
    lda rp_f
    ora #1
    sta rp_f
    jmp @div
@ymajor:
    sta rp_t1                           ; y major: minor = |dx|, D = |dy|
    lda rp_ql
    sta rp_t0
@div:
    lda rp_t0                           ; the number of Tiles: D / 8, at most RP_TOTAL; none below 8 pixels
    lsr a
    lsr a
    lsr a
    beq @end
    cmp #RP_TOTAL + 1
    bcc :+
    lda #RP_TOTAL
:   sta rp_n
    lda #0                              ; slope = minor * 128 / D (7 fractional bits, 0 to 128): the integer bit, then 7 bits of long division by D
    sta rp_ql
    lda rp_t1                           ; the remainder
    cmp rp_t0
    bcc :+
    sbc rp_t0                           ; (carry set) minor = D
    inc rp_ql
:   sta rp_t2
    ldx #7
@d: asl rp_ql
    asl rp_t2                           ; C: the ninth bit of 2 * remainder
    bcs @sub
    lda rp_t2
    cmp rp_t0
    bcc @nosub
@sub:
    lda rp_t2
    sec
    sbc rp_t0
    sta rp_t2
    inc rp_ql
@nosub:
    dex
    bne @d
    lda _sprite_budget_table + 8
    sta rp_rem
    lda rp_cxl                          ; the Tile's x (top left) less the Camera: center - Camera - 4; y: center - Camera + 27 (the OAM Y of Playfield row 0 less 4)
    sec
    sbc w_cxl
    sta rp_sxl
    lda rp_cxh
    sbc w_cxh
    sta rp_sxh
    lda rp_sxl
    sec
    sbc #4
    sta rp_sxl
    bcs :+
    dec rp_sxh
:   lda rp_cyl
    sec
    sbc w_cyl
    sta rp_syl
    lda rp_cyh
    sbc w_cyh
    sta rp_syh
    lda rp_syl
    clc
    adc #EX_BYADD
    sta rp_syl
    bcc @end
    inc rp_syh
@end:
    rts
; The absolute difference of the point's coordinate (Y = 0 for x, 2 for y; ptr1 the point) and the center (rp_t1:rp_t0), at most 255, in A; rp_f gets the sign mask rp_t2 when the point is below the center.
rope_axis:
    lda (ptr1),y
    sec
    sbc rp_t0
    sta rp_t0
    iny
    lda (ptr1),y
    sbc rp_t1
    sta rp_t1
    bpl @pos
    lda #0
    sec
    sbc rp_t0
    sta rp_t0
    lda #0
    sbc rp_t1
    sta rp_t1
    lda rp_f
    ora rp_t2
    sta rp_f
@pos:
    lda rp_t1
    beq :+
    lda #$FF
    rts
:   lda rp_t0
    rts
; The rope Tile A + 1 (A = the element's index less the rings): written when the rope still has allowance and the Tile is inside the Playfield.
gen_rope:
    ldx rp_rem
    bne @go
    rts
@go:
    clc
    adc #1
    sta el_k                            ; k
    asl a
    asl a
    asl a
    sta rp_t0                           ; the offset on the major axis: 8 * k (at most 128)
    lda #0                              ; the offset on the minor axis: (slope * k) >> 4 (slope has 7 fractional bits and the step is 8 pixels)
    sta rp_t1
    sta rp_t2
    ldx el_k
:   clc
    lda rp_t1
    adc rp_ql
    sta rp_t1
    bcc :+
    inc rp_t2
:   dex
    bne :--
    lda rp_t1
    lsr a
    lsr a
    lsr a
    lsr a
    sta rp_t1
    lda rp_t2
    asl a
    asl a
    asl a
    asl a
    ora rp_t1
    sta rp_t1                           ; the minor offset
    lda rp_f
    and #1
    bne :+
    lda rp_t0                           ; y is the major axis: swap
    ldx rp_t1
    stx rp_t0
    sta rp_t1
:   lda rp_f                            ; rp_t0 = the x offset, rp_t1 = the y offset
    and #2
    bne @xneg
    lda rp_sxl
    clc
    adc rp_t0
    sta el_x
    lda rp_sxh
    adc #0
    jmp @xc
@xneg:
    lda rp_sxl
    sec
    sbc rp_t0
    sta el_x
    lda rp_sxh
    sbc #0
@xc:
    bne @end
    lda el_x
    cmp #249
    bcs @end
    lda rp_f
    and #4
    bne @yneg
    lda rp_syl
    clc
    adc rp_t1
    sta el_y
    lda rp_syh
    adc #0
    jmp @yc
@yneg:
    lda rp_syl
    sec
    sbc rp_t1
    sta el_y
    lda rp_syh
    sbc #0
@yc:
    bne @end
    lda el_y
    cmp #PLAYFIELD_TOP - 1
    bcc @end
    cmp #232
    bcs @end
    ldy #GD_ATTR
    sty el_a
    dec rp_rem
    ldx #RP_TILE
    jmp put
@end:
    rts
.segment OB_B6
sel_x: .byte 0, 1, 2, 1, 0, 3, 4, 3                 ; the index in V of off[k]: 0, d, r, d, 0, -d, -r, -d
sel_y: .byte 4, 3, 0, 1, 2, 1, 0, 3                 ; the index in V of -off[(k + 2) & 7]
.segment "RODATA"
behavior_anim:  .byte ANIM_IDLE, ANIM_WALK, ANIM_ATTACK                  ; Behavior_State 0, 1, 2 of an ACTIVE Enemy
lifecycle_anim: .byte ANIM_IDLE, ANIM_IDLE, ANIM_IDLE, ANIM_HURT, ANIM_HURT, ANIM_DEATH   ; DESPAWNED, SPAWNING, ACTIVE (the table above), STUNNED, KNOCKED_BACK, DYING
.endif

.ifdef BOSS_SPRITES
; ---- Task 13.3 part E2: the Bosses (category 2) and the drops and Items (category 5) of the boss sprite ROM (boss_sprites, `build --boss-sprites`: the --hud --boss-probe code base plus this builder).
; Bosses: the Boss_Slot (boss.h) holds one Boss: boss_state (Lifecycle in the top 3 bits, 0 = no Boss), boss_def, the origin boss_x, boss_y (Room pixels), boss_reserve[BRS_DIR] (its facing, 1 = left). Its Sprite_Definition
; is boss_sprite_table[boss_def] (one byte a Boss in boss_table order, bosses.py emit_boss_sprite_table; the boss_table row has none). The Animation follows the Lifecycle_State: spawning idle, active walk while the phase
; speed (BRS_SPEED) is not 0 else idle, stunned and knocked_back hurt, dying death; an undefined Animation plays idle (the builder's rule). The Boss code has no hit flash (boss.c, combat.s), so none is drawn.
; Boss_Parts of a Segmented Boss: the Segmented Boss_Archetype has no runtime yet (no Engine code moves a part), so part positions have no home. This builder reads them from boss_reserve (bytes 17 and up, free for
; the Archetypes): BRS_PARTN = the number of parts after the first (0 to 5) and BRS_PARTS the origin of each (x u16, y u16), the first part being the Boss's own origin. Every part is one entity of the Bosses category
; with the Boss's definition, facing and Animation state (the state is saved before the first part and put back before every other part, so it advances once a frame). The category budget stops the parts.
; Rotation: the category is exempt (starts at its first entity) when byte 7 of the budget table is 1 (R30.15), else it starts at counter mod entities like the others (R30.16).
; Items: item_id[6] (0xFF = free) with item_xlo/xhi, item_ylo/yhi (Room pixels, the origin); the Sprite_Definition is byte 4 of the Item's item_table row. Every Sprite of frame 0 is drawn (item_a.s drew the first Sprite
; only), from the Item's origin, with the palette of the definition. An expiring Item at or below item_blink frames left is not drawn on odd frames, as item_a.s did (R42.4); a hidden Item is not an entity that frame.
; The live and visible entries are listed in it_lst (pool order) and rotate with the counter like the Enemies.
.segment "BSS"
bob_an:         .res 3          ; the Boss's Animation state (id, step, frames left)
bob_snap:       .res 3          ; the same before this frame's first part is drawn
bob_want:       .res 1          ; the Boss's wanted Animation id this frame
it_lst:         .res ITEM_SLOTS ; the pool entries that are drawn this frame
it_slot:        .res 1
.segment "RODATA"
bo_lc_anim:     .byte ANIM_IDLE, ANIM_IDLE, ANIM_IDLE, ANIM_HURT, ANIM_HURT, ANIM_DEATH   ; Lifecycle_State DESPAWNED, SPAWNING, ACTIVE (below), STUNNED, KNOCKED_BACK, DYING
.segment OB_B4

; Playfield position of e_x*, e_y*: the Room position less the Camera (rl_cam along the Scroll_Axis).
bo_cam:
    lda _rl_type
    cmp #RL_VERTICAL
    beq @v
    sec
    lda e_xl
    sbc _rl_cam
    sta e_xl
    lda e_xh
    sbc _rl_cam + 1
    sta e_xh
    rts
@v: sec
    lda e_yl
    sbc _rl_cam
    sta e_yl
    lda e_yh
    sbc _rl_cam + 1
    sta e_yh
    rts

cat_bosses:
    lda _sprite_budget_table + 2
    beq @r0
    sta ob_rem
    lda _boss_state
    bne :+                              ; no Boss: nothing
@r0:
    rts
:
    ldx _boss_reserve + BRS_PARTN
    cpx #BOSS_PARTS_MAX + 1
    bcc :+
    ldx #BOSS_PARTS_MAX
:   inx
    stx ob_n
    lda _boss_state                     ; the Animation: by Lifecycle_State
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    cmp #6
    bcc :+
    lda #1
:   tax
    lda bo_lc_anim,x
    cpx #2
    bne :+
    ldy _boss_reserve + BRS_SPEED       ; active: walking while the phase has a speed
    beq :+
    lda #ANIM_WALK
:   sta bob_want
    ldx #2
    stx ob_cat
    lda bob_an                          ; the state before this frame's parts
    sta bob_snap
    lda bob_an + 1
    sta bob_snap + 1
    lda bob_an + 2
    sta bob_snap + 2
    lda _sprite_budget_table + 7
    beq @rot
    lda #0                              ; exempt from rotation (R30.15)
    beq @go
@rot:
    jsr start_of
@go:
    sta ob_cur
    lda ob_n
    sta ob_left
@ent:
    lda bob_snap                        ; every part starts from the same state, so the state advances once
    sta bob_an
    lda bob_snap + 1
    sta bob_an + 1
    lda bob_snap + 2
    sta bob_an + 2
    jsr boss_fetch
    jsr draw_ent
    lda ob_full
    bne @ret
    lda ob_rem
    beq @ret
    inc ob_cur
    lda ob_cur
    cmp ob_n
    bcc :+
    lda #0
    sta ob_cur
:   dec ob_left
    bne @ent
@ret:
    rts

; The entity ob_cur of the Bosses category: 0 is the Boss, 1 and up the parts at boss_reserve[BRS_PARTS + 4 * (k - 1)].
boss_fetch:
    lda #$FF
    sta e_idx
    lda #<bob_an
    sta ptr4
    lda #>bob_an
    sta ptr4 + 1
    lda bob_want
    sta e_anim
.ifdef GAME
    lda _boss_def                       ; the game ROM: 3 bytes a Boss (bosses.py emit_boss_sprite_table): the Sprite_Definition, then the draw offset x, y; Y = the row (kept below)
    asl a
    adc _boss_def                       ; C is clear: boss_def is below 16
    tay
    lda _boss_sprite_table,y
.else
    ldx _boss_def
    lda _boss_sprite_table,x
.endif
    sta e_def
    lda _boss_reserve + BRS_DIR
    and #1
    beq :+
    lda #$40
:   sta e_flip
    ldx ob_cur
    bne @part
.ifdef GAME
    lda _boss_x + 1                     ; the Sprite origin: the hitbox corner boss_x, boss_y plus the s8 draw offset (minus the hitbox offset)
    sta e_xh
    lda _boss_sprite_table + 1,y
    bpl :+
    dec e_xh
:   clc
    adc _boss_x
    sta e_xl
    bcc :+
    inc e_xh
:   lda _boss_y + 1
    sta e_yh
    lda _boss_sprite_table + 2,y
    bpl :+
    dec e_yh
:   clc
    adc _boss_y
    sta e_yl
    bcc :+
    inc e_yh
:
.else
    lda _boss_x
    sta e_xl
    lda _boss_x + 1
    sta e_xh
    lda _boss_y
    sta e_yl
    lda _boss_y + 1
    sta e_yh
.endif
    jmp bo_cam
@part:
    dex
    txa
    asl a
    asl a
    tax
    lda _boss_reserve + BRS_PARTS,x
    sta e_xl
    lda _boss_reserve + BRS_PARTS + 1,x
    sta e_xh
    lda _boss_reserve + BRS_PARTS + 2,x
    sta e_yl
    lda _boss_reserve + BRS_PARTS + 3,x
    sta e_yh
    jmp bo_cam

cat_items:
    lda _sprite_budget_table + 5
    beq @ret
    sta ob_rem
    ldy #0
    ldx #0
@s: lda _item_id,x
    cmp #$FF
    beq @nx
    lda _item_fl,x
    and #IF_EXPIRE
    beq @live
    lda _item_blink                     ; the blink of item_a.s: an expiring Item at or below item_blink frames left, odd frames hidden
    cmp _item_tlo,x
    lda _item_blink + 1
    sbc _item_thi,x
    bcc @live                           ; blink < timer: not yet
    lda _item_tlo,x
    and #1
    bne @nx
@live:
    txa
    sta it_lst,y
    iny
@nx:inx
    cpx #ITEM_SLOTS
    bcc @s
    tya
    beq @ret
    sta ob_n
    ldx #5
    stx ob_cat
    jsr start_of
    sta ob_cur
    lda ob_n
    sta ob_left
@ent:
    jsr item_fetch
    jsr draw_ent
    lda ob_full
    bne @ret
    lda ob_rem
    beq @ret
    inc ob_cur
    lda ob_cur
    cmp ob_n
    bcc :+
    lda #0
    sta ob_cur
:   dec ob_left
    bne @ent
@ret:
    rts

; The entity ob_cur of the drops and Items category: the pool entry it_lst[ob_cur]; the Sprite_Definition is byte 4 of its item_table row (6 bytes a row, after the count).
item_fetch:
    ldy ob_cur
    lda it_lst,y
    sta it_slot
    tax
    lda _item_id,x
    sta ptr1
    lda #0
    sta ptr1 + 1
    asl ptr1                            ; 2 id
    rol ptr1 + 1
    lda ptr1
    sta ptr2
    lda ptr1 + 1
    sta ptr2 + 1
    asl ptr2                            ; 4 id
    rol ptr2 + 1
    clc
    lda ptr1
    adc ptr2
    sta ptr1
    lda ptr1 + 1
    adc ptr2 + 1
    sta ptr1 + 1                        ; 6 id
    clc
    lda ptr1
    adc #<(_item_table + 5)
    sta ptr1
    lda ptr1 + 1
    adc #>(_item_table + 5)
    sta ptr1 + 1
    ldy #0
    lda (ptr1),y
    sta e_def
    lda #ANIM_FRAME0
    sta e_anim
    sta e_idx
    lda #0
    sta e_flip
    lda _item_xlo,x
    sta e_xl
    lda _item_xhi,x
    sta e_xh
    lda _item_ylo,x
    sta e_yl
    lda _item_yhi,x
    sta e_yh
    jmp bo_cam
.endif
