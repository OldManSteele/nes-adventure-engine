; The HUD (task 13.1 part C2; R45.2, R45.3, R45.13, R45.21; design 5.10): the PPU ring writer, the dirty-flag redraw, the Health bar. Built only with -D HUD (the --hud ROM),
; code in the fixed bank (TESTCODE, like rload.c, so Room load can call it with no bank switch), RAM in TESTBSS. Nothing of the other ROMs changes.
;
; Writer (decision 8 of docs/spec-proposals/hud-13-1.md: ppu_queue stays as it is): the technique of hud_sendt in arena_draw_a.s. The free bytes of the ring are tested once, then the entry
; [len][addr hi][addr lo][data] is stored straight into ppu_buf and published with one store of ppu_tail. About 25 cycles a byte from a pointer, 18 when the byte is made on the way (the bar).
; A Health bar that is made from state is never copied through a buffer.
;
; Interface (hud.h): hud_new_game, hud_update (once a frame, before wait_frame), hud_draw_all (Room load, rendering off: writes PPU_DATA directly), hud_queue (the general writer).
;
; One element that queues data per frame (design 3.4 gives the whole HUD 800 cycles a frame; the dearest element, the whole Health bar, measures about 770): when two are dirty the later one
; is drawn on the next frame. An element whose change shows no Tile (Health inside a segment) queues nothing and does not count.
; Dirty flags (hud_dirty, bit values HUD_D_*): the order of design 5.10 is Weapon_Meter flash, Health, Weapon_Meter, weapon icon (13A.12, was the name bit), item icons, Boss bar. Parts C2 and D build Health,
; the Weapon_Meter; the others are labelled hooks in hud_update, no code. Health is marked dirty by hud_update itself when ph_health or ph_max_health differs from what is drawn. An element is drawn only when
; it fits what is left of the frame's budget (HUD_FRAME_UNITS, the 40 units that the NMI flush leaves after a Streaming column, R45.13: an entry costs its data bytes + 6) and the ring has room;
; otherwise its bit stays set and the next frame tries again.
;
; The Health bar (decision 16, one Tile a segment): segment i (0 based) exists when max_health > i * segment_size and is full when ph_health > i * segment_size. A segment that holds any Health
; is full (a partial segment counts as full): the full segments are ceil(ph_health / segment_size). Full = the element's `tile`, empty = tile + 1, no segment = the space Tile. No multiply, no
; divide: the counts are made by subtraction (hud_ceil), the segment count of max_health is kept until max_health changes.
;
; The Weapon_Meter (part D, R45.4, R45.15, decision 7; two digits since task 13A.12): hud_meter_key reads the weapon state (wpn_sel, the Temporary_Weapon, Item_Ammo; weapon.s) once a frame and makes a kind
; (KIND_*: 0 blank, 1 uses, 2 seconds, 3 Item_Ammo) and a value (0 to 99); HUD_D_METER is set when either differs from what is shown (hud_mk, hud_mv). The meter is blank (two space Tiles) for the Main_Weapon
; and for a Special_Item without Item_Ammo. The value is one or two digits, left aligned, the rest of the element's width (2) the space Tile; the digits are the meter's own 10 Tiles (hud table `tile`: digits
; 0 to 9), made by subtraction (no divide, no multiply). Seconds are ceil(frames / 60) of wpn_tmp_val: the second that is shown has cached bounds (60 (S - 1) < frames <= 60 S), and a frame count outside them is
; searched in a table (hud_ceil60) in a frame of its own. Whether the selected Special_Item has Item_Ammo, and its weapon_table row, is a table look-up that is done again only when wpn_sel changes (hud_msel,
; hud_mam, hud_mrow). weapon.s needs wpn_main, proj_active and proj_full: they are stand-ins at the end of this file (this ROM has no projectiles; the Main_Weapon is row 0, set by hud_new_game).
;
; The weapon icon (task 13A.12; HUD_D_WICON; --hud ROM only): the 2 x 2 Tiles `first, first + 1, first + 16, first + 17` at the hud table's weapon_icon x, y, where `first` is the byte of `hud_wicons` for the equipped
; item: the selected Special_Item's weapon_table row (hud_mrow), else the Temporary_Weapon (weapon_table row count + wpn_tmp_type), else the Main_Weapon (wpn_main). hud_update sets the bit when wpn_sel or wpn_tmp_type
; differs from the pair that was drawn (hud_wsel, hud_wtmp); both Tile rows go into the ring as two entries in one frame (16 units), after the Weapon_Meter in the order of the elements. The PLAYER label (flags bit 0) is static:
; hud_draw_all writes its Tiles (first Tile, then the consecutive ones) with the room load; it is never queued.
;
; The flash (part E, R45.15, R45.23, decision 7): the Weapon_Meter's digit Tiles use colour 1 of background palette 3 only (the stripes and everything else use colours 2 and 3), and the flash
; alternates that one entry between normal_color and highlight_color with a 1 byte entry at $3F0D in the ring (7 units). The flash runs while hud_fl (the frames left of an Ammo_Warning flash, set by
; hud_warn_hook, which weapon.s calls when it gives the Ammo_Warning; a further one restarts it) is not 0 or while the Temporary_Weapon's remaining uses or seconds are at most flash_threshold (hud_thr).
; Each running frame: the phase (hud_fph, 1 = highlight) is written when it differs from the palette's (hud_fcur), then the interval counts down (hud_fiv) and the phase flips at 0, so a phase lasts
; flash_interval_frames frames and an Ammo_Warning flash lasts flash_frames frames, the highlight first. When it stops, hud_fph is 0 and the normal colour is written. hud_dirty bit HUD_D_FLASH is set
; while any of hud_fl, hud_fiv, hud_fph, hud_fcur is not 0, so that the steady frame test does not skip the flash. The Fade_Transition never writes $3F0C to $3F0F (fade.c); the Room load that it makes
; writes palette 3 from hud.yaml (colour 1 = normal_color, the Build_Tool's rule for this ROM) and hud_draw_all sets hud_fcur to 0, so a flash that goes on across the fade starts again from the normal colour.
;
; The item icons (part E, R45.22; redesigned in 13A.12): for each icon record of the hud table (7 bytes from offset 24: Ability id, x, y, width, height, tile, 0xFF) the Tiles are drawn only while the
; Ability_Mask (weapon.s ability_mask, bit id & 7 of byte id >> 3) holds the Ability (a key item's icon); Tile `tile + 16 * row + column` (decision 13); the band's own background when the Ability is not held. There is
; no highlight. hud_im is the held bits as drawn. HUD_D_ICONS is set by hud_new_game, by ability_grant (weapon.s, -D HUD) and by the revoke test action; one icon Tile row is drawn each frame until none differs.
; hud_draw_all draws all icons straight to the PPU.
;
; hud table (hud.py): 0 flags (bit 0 player_label, 1 health_bar, 2 weapon_meter, 3 weapon_icon), 1 to 3 player_label x, y, length, 4 to 8 the bar, 9 to 16 the meter, 17 label tile, 18 and 19 weapon_icon x, y, 22 icon count, 23 meter tile.
; Task 14.1: the game ROM (-D GAME) has no room in the fixed bank or in code bank 6 for this file: all its code is in code bank 8 (the $8000 window, rom.py GAME_CODE_BANKS), except
; _hud_warn_hook, which weapon.s (code bank 0) calls and so stays in the fixed bank. hud_draw_all and hud_update are reached through the bank trampoline there (hud.h). Every other ROM keeps its segments.
.ifdef GAME
.define HUD_FIX "BANK8"
.define HUD_B6 "BANK8"
.else
.define HUD_FIX "TESTCODE"
.define HUD_B6 "BANK6"
.endif
.ifdef ARENA
; The arena (task 13.1 part H): the Weapon_Meter and its flash only, in place of the weapon field of the status line (playtest.c, arena_draw_a.s). The same code as the --hud ROM; the Health bar, the icons and the message line are not linked.
.export _hud_update, _hud_update_done, _hud_update_end, _hud_arena_init, _hud_dirty, _hud_units, _hud_warn_hook, _hud_thf, _hud_fl, _hud_fiv, _hud_fph, _hud_fcur
.export _hud_shi, _hud_ss, _hud_slow, _hud_mk, _hud_mv, _hud_nk, _hud_nv, _hud_msel, _hud_mam, _hud_mrow, _hud_mt
.import _hud_all, _playtest_frames                        ; playtest.c: the pieces of the first full status line still to queue (the meter waits for them); tour.c: the frame counter
.else
.export _hud_update, _hud_update_done, _hud_update_end, _hud_draw_all, _hud_queue, _hud_ceil
.export _ph_max_health, _hud_dirty, _hud_units, _hud_hp, _hud_mx
.export _hud_warn_hook, _hud_ir, _hud_thf, _hud_fl, _hud_fiv, _hud_fph, _hud_fcur, _hud_im, _hud_wsel, _hud_wtmp
.export _hud_shi, _hud_ss, _hud_slow, _hud_mk, _hud_mv, _hud_nk, _hud_nv, _hud_msel, _hud_mam, _hud_mrow, _hud_mt
.ifndef COMBAT                                          ; task 14.1: the game ROM (-D HUD with -D COMBAT, not the arena) has the real wpn_main (world_probe.c), proj_active and proj_full (proj.s)
.export _wpn_main, _proj_active, _proj_full
.else
.import _wpn_main
.endif
.endif
.import _hud_table, _ph_health, _ppu_buf
.ifdef HUD_FILL
.export _hud_budget                                     ; task 31.4: hud_fill_a.s (code bank 11) spends the frame's HUD budget
.export _hud_nseg, _hud_nfull                             ; task 31.4: a partial Health bar keeps its pixel counts (wanted, drawn) in the bytes of the segmented bar, which it does not use
.ifdef MANA
.export _hud_mns, _hud_mnf                              ; the same for a partial Mana bar
.endif
.ifdef LEVITATE_BAR
.export _hud_lev_px
.endif
.endif
.ifndef ARENA
.import _hud_wicons                                     ; task 13A.12: the first Tile of the 2 x 2 weapon icon of each weapon_table row, then of each temp_weapon_table row
.endif
.ifdef HUD_SPELLS
.import _hud_wslot                                      ; the spell bar (2026-12): the column of each weapon's icon, in the order of hud_wicons (NONE: not on the bar)
.endif
.ifdef BOSS
.import _hud_boss_table, _boss_state, _boss_def, _boss_bar_value, _boss_bar, _boss_table      ; task 11.1 part F: the Boss bar (boss.c; hud_boss_table from hud.py boss_bar_table)
.endif
.ifdef MANA
.export _hud_mn, _hud_mm
.import _wpn_mana, _wpn_mana_max, _hud_mana_table       ; task 28.6 (R56.7): the Mana bar (the --game ROM of a project with a `mana` entry); hud_mana_table from mana.py hud_table
.endif
.import _ability_mask
.import mmc3_set_r6
.importzp _bank_r6
.import _wpn_sel, _wpn_tmp_type, _wpn_tmp_val, _wpn_ammo, _weapon_table
.importzp _ppu_head, _ppu_tail, tmp1, tmp2, tmp3, tmp4, ptr1, ptr2
.import popax
PPU_ADDR = $2006
PPU_DATA = $2007
.assert 128 = $80, error                                ; the ring is 128 bytes (frame.h PPU_BUF_SIZE): `inx; bpl` wraps the index
HUD_FRAME_UNITS = 40                                    ; PPU_FLUSH_BUDGET 80 - PPU_STREAM_COST 40 (frame.h)
HUD_ENTRY_OVERHEAD = 6                                  ; PPU_ENTRY_OVERHEAD (frame.h)
HUD_STRIPE_TILE = $7E                                   ; the red stripe Tile (chr.s; rload.c HUD_STRIPE_TILE), the white one is the next
HUD_NT_HI = $20                                         ; the HUD_Band is in the first nametable
HUD_D_HEALTH = $01
HUD_D_MDUE   = $01                                      ; ARENA only (no Health bar there): the flash event took the last frame, the meter looks on this one whatever the phase of playtest_frames
HUD_D_WICON  = $02                                      ; the weapon icon (task 13A.12; the bit was the reserved player name)
HUD_D_FLASH  = $04                                      ; the labelled hooks of the elements of later parts (no code yet)
HUD_D_METER  = $08
HUD_D_ICONS  = $10
HUD_D_BOSS   = $20
HUD_D_MANA   = $40                                      ; task 28.6: the Mana bar (MANA only)
HUD_D_LEV    = $80                                      ; task 31.4: the Levitate bar waits for the budget or the ring (set and cleared by hud_fill_a.s; LEVITATE_BAR only)
T_FLAGS    = 0
T_LBL_X    = 1                                          ; the PLAYER label: x, y, length (letters), first Tile at T_LBL_TILE
T_LBL_Y    = 2
T_LBL_LEN  = 3
T_BAR_X    = 4
T_BAR_Y    = 5
T_BAR_W    = 6
T_BAR_SEG  = 7
T_BAR_TILE = 8
T_MTR_X    = 9
T_MTR_Y    = 10
T_MTR_W    = 11
T_NORMAL   = 12                                         ; the Weapon_Meter's normal_color, then highlight_color (indexed by the phase), flash_interval_frames, flash_frames, flash_threshold
T_HILITE   = 13
T_FINT     = 14
T_FFRM     = 15
T_FTHR     = 16
T_MTR_TILE = 23
T_LBL_TILE = 17
T_WI_X     = 18                                         ; the weapon icon's x and y (2 x 2 Tiles)
T_WI_Y     = 19
T_PULSE    = 20                                         ; the spell bar's pulse_frames (2026-12; 0 = the classic weapon icon)
T_ICONS    = 22                                         ; the icon count, then the records from T_ICON0
T_ICON0    = 24
ICON_BYTES = 7
I_ID       = 0                                          ; the fields of an icon record
I_X        = 1
I_Y        = 2
I_W        = 3
I_H        = 4
I_TILE     = 5                                          ; (byte 6 is 0xFF: the removed highlight Tile)
PAL_HI     = $3F                                        ; the palette 3 entry of the flash: $3F0D (colour 1 of background palette 3)
PAL_LO     = $0D
FL_LABEL   = $01
FL_BAR     = $02
FL_METER   = $04
FL_WICON   = $08
KIND_BLANK = 0                                          ; the Weapon_Meter kinds (blank: the Main_Weapon, a Special_Item without Item_Ammo)
KIND_USES  = 1
KIND_SEC   = 2
KIND_AMMO  = 3
W_ROW      = 20                                         ; weapon_table row size, the Ability index byte and the Item_Ammo maximum byte (weapons.py, weapon.s)
W_ABILITY  = 3
W_AMMO_MAX = 18
NONE       = $FF
.ifdef ARENA
.segment "TESTBSS"
hud_bss_start:                                           ; _hud_arena_init clears hud_bss_start to hud_bss_end
_hud_dirty:     .res 1
_hud_nk:        .res 1                                  ; the Weapon_Meter kind and value now (hud_meter_key)
_hud_nv:        .res 1
_hud_mk:        .res 1                                  ; the kind and value that the meter shows
_hud_mv:        .res 1
_hud_msel:      .res 1                                  ; the wpn_sel that hud_mam is for (0 = none looked up)
_hud_mam:       .res 1                                  ; of that Special_Item: 1 it has Item_Ammo, 0 it has none, 2 there is no such Special_Item
_hud_mrow:      .res 1                                  ; the weapon_table row of that Special_Item
_hud_ss:        .res 1                                  ; the seconds that the cached bounds are for (hud_shi = 60 hud_ss)
_hud_shi:       .res 2
_hud_slow:      .res 1                                  ; set by hud_meter_key when it had to search the seconds (hud_ceil60)
_hud_mt:        .res 2                                  ; the digit Tiles of the meter
_hud_fl:        .res 1                                  ; frames left of the Ammo_Warning flash
_hud_fiv:       .res 1                                  ; frames left in the flash phase; 0 = the flash is not running
_hud_fph:       .res 1                                  ; the phase that is showing (0 normal_color, 1 highlight_color)
_hud_fcur:      .res 1                                  ; the phase that palette 3 colour 1 holds
_hud_thf:       .res 1                                  ; 1 while the Temporary_Weapon is at the flash threshold
hud_bss_end:
_hud_budget:    .res 1                                  ; units left in this frame's HUD part (set at the start of every hud_update)
_hud_cost:      .res 1                                  ; the data bytes to reserve, then the flush units of the entry that was queued
_hud_units:     .res 1                                  ; units that the latest hud_update queued
.else
.segment "TESTBSS"
.ifdef GAME                                             ; task 14.1 part B: the game's Health bar scale is the flow's maximum Health (item.c player_health_max: Health upgrades, the Save_Slot), one byte, not a second copy
.import _player_health_max
_ph_max_health = _player_health_max
.else
_ph_max_health: .res 1                                  ; the Player's maximum Health (decision 9): START_MAX_HEALTH from New Game (hud_new_game), the Health bar's scale
.endif
_hud_dirty:     .res 1
_hud_hp:        .res 1                                  ; the Health that the bar shows
.ifdef BOSS
_hud_bon:       .res 1                                  ; task 11.1 part F: 1 while the Boss bar is drawn (its value is boss_bar), 0 when the band holds the background there
.endif
_hud_mx:        .res 1                                  ; the maximum Health that the bar shows
.ifdef MANA
_hud_mn:        .res 1                                  ; task 28.6: the Mana and its maximum that the Mana bar shows
_hud_mm:        .res 1
_hud_mnf:       .res 1                                  ; the full segments and the segments (full + empty) that the Mana bar shows
_hud_mns:       .res 1
.endif
.ifdef LEVITATE_BAR
_hud_lev_px:    .res 1                                  ; task 31.4: the lit pixels of the Levitate bar as drawn (the byte that ph_lev_used freed)
.endif
_hud_nseg:      .res 1                                  ; segments that the bar shows (ceil(max / segment_size), at most the bar width), for hud_mx
_hud_nsegt:     .res 1                                  ; the same for the maximum Health being drawn (it becomes hud_nseg when the entry is queued)
_hud_nfull:     .res 1                                  ; full segments that the bar shows
_hud_bar_lo:    .res 1                                  ; low byte of the PPU address of the bar's first Tile (hud_pos_cache)
_hud_budget:    .res 1                                  ; units left in this frame's HUD part
_hud_cost:      .res 1                                  ; the data bytes to reserve, then the flush units of the entry that was queued
_hud_units:     .res 1                                  ; units that the latest hud_update queued (the harness reads it)
_hud_nk:        .res 1                                  ; the Weapon_Meter kind and value now (hud_meter_key)
_hud_nv:        .res 1
_hud_mk:        .res 1                                  ; the kind and value that the meter shows
_hud_mv:        .res 1
_hud_msel:      .res 1                                  ; the wpn_sel that hud_mam is for (0 = none looked up; hud_new_game clears it)
_hud_mam:       .res 1                                  ; of that Special_Item: 1 it has Item_Ammo, 0 it has none, 2 there is no such Special_Item
_hud_mrow:      .res 1                                  ; the weapon_table row of that Special_Item (valid when hud_mam is 0 or 1)
_hud_ss:        .res 1                                  ; the seconds that the cached bounds are for (hud_shi = 60 hud_ss; hud_new_game sets hud_shi to 0: nothing cached)
_hud_shi:       .res 2
_hud_slow:      .res 1                                  ; set by hud_meter_key when it had to search the seconds (hud_ceil60)
_hud_mt:        .res 2                                  ; the digit Tiles of the meter
_hud_meter_lo:  .res 1                                  ; low byte of the PPU address of the meter's first Tile
_hud_fl:        .res 1                                  ; frames left of the Ammo_Warning flash (hud_warn_hook sets it to flash_frames)
_hud_fiv:       .res 1                                  ; frames left in the flash phase; 0 = the flash is not running
_hud_fph:       .res 1                                  ; the phase that is showing (0 normal_color, 1 highlight_color); the flash event flips it
_hud_fcur:      .res 1                                  ; the phase that palette 3 colour 1 holds (they differ only while a write waits for the ring)
_hud_thf:       .res 1                                  ; 1 while the Temporary_Weapon's remaining uses or seconds are at most flash_threshold (hud_thr_set)
_hud_wsel:      .res 1                                  ; the wpn_sel and the wpn_tmp_type that the weapon icon was drawn for (the equipped item is a function of these two and wpn_main)
_hud_wtmp:      .res 1
_hud_im:        .res 2                                  ; the icons as drawn: the Abilities that show an icon (bit id & 7 of byte id >> 3)
_hud_idf:       .res 2                                  ; the Abilities whose icon differs from what is drawn (hud_icon_find)
_hud_iy:        .res 1                                  ; the offset of the icon record being worked on
_hud_ii:        .res 1                                  ; icons left to look at
_hud_ist:       .res 1                                  ; the state of that icon: 0 blank, 1 drawn
_hud_it:        .res 1                                  ; the first Tile of the row being drawn
_hud_iw:        .res 1
_hud_ir:        .res 1                                  ; Tile rows left
_hud_ilo:       .res 1                                  ; the low byte of the address of the row being drawn
.ifdef HUD_SPELLS                                       ; the spell bar (2026-12): what the selected slot shows. A project with the spell bar has no `icons` (hud.py refuses both), so the icon
_hud_wx = _hud_ii                                       ; element's working bytes are never touched (hud_icons_frame is not called, hud_icons_all returns before them) and hold these: no RAM of its own
_hud_wt = _hud_ist                                      ; _hud_wx: the column of the slot drawn with its aura (NONE: none); _hud_wt: that weapon's normal first Tile (put back when the selection moves)
_hud_wph = _hud_it                                      ; _hud_wph: the aura frame drawn there, 2 (A) or 4 (B), the offset from the normal Tile
_hud_wpd = _hud_iw                                      ; _hud_wpd: the aura frame wanted now
_hud_wpt = _hud_ilo                                     ; _hud_wpt: frames left until the frame flips
.endif
.ifndef COMBAT
_wpn_main:      .res 1                                  ; weapon.s: the Main_Weapon's weapon_table row (a stand-in of the Starting_State's main_weapon: hud_new_game passes row 0)
.endif
.endif
.ifdef ARENA
.segment HUD_B6
.else
.segment HUD_FIX
.endif
; Step the ring index: X = (X + 1) and $7F.
.macro RINC
    inx
    bpl :+
    ldx #0
:
.endmacro
; Store A for the bar: into the ring at X, or straight to the PPU.
.macro HUD_STORE ring
.if ring
    sta _ppu_buf,x
    RINC
.else
    sta PPU_DATA
.endif
.endmacro
; The three runs of the bar from tmp3 (full), tmp4 (empty) and ptr2 (no segment): Y is the counter, X the ring index (ring only).
.macro HUD_BAR_BODY ring
    ldy tmp3
    beq @e
    lda _hud_table + T_BAR_TILE
@f: HUD_STORE ring
    dey
    bne @f
@e: ldy tmp4
    beq @b
    lda _hud_table + T_BAR_TILE
    clc
    adc #1
@m: HUD_STORE ring
    dey
    bne @m
@b: ldy ptr2
    beq @d
    lda #0
@s: HUD_STORE ring
    dey
    bne @s
@d:
.endmacro
; hud_open: A = data bytes to reserve (at least tmp1), Y = address high, tmp2 = address low, tmp1 = length (1 to 32). C clear: the header is in the ring, X is the index of the first data
; byte (ppu_tail is not moved yet) and hud_cost = tmp1 + 6, the flush units of the entry; C set: the ring has fewer than the reserve + 3 free bytes (the test of ppu_queue: one byte stays
; empty), nothing written. Clobbers A, X.
hud_open:
    sta _hud_cost
    lda _ppu_head
    clc
    sbc _ppu_tail                                       ; head - tail - 1
    and #$7F
    sec
    sbc #3
    bcc @no
    cmp _hud_cost
    bcc @no                                             ; free - 3 < reserve
    ldx _ppu_tail
    lda tmp1
    sta _ppu_buf,x
    RINC
    tya
    sta _ppu_buf,x
    RINC
    lda tmp2
    sta _ppu_buf,x
    RINC
    lda tmp1
    clc
    adc #HUD_ENTRY_OVERHEAD
    sta _hud_cost
    clc
    rts
@no:
    sec
    rts
.ifndef ARENA
; hud_queue_core: Y = address high, tmp2 = address low, tmp1 = length, ptr1 = source (ROM or RAM). C set when the ring had no room.
hud_queue_core:
    lda tmp1
    jsr hud_open
    bcs hud_copy_end
hud_copy:                                               ; X = ring index, ptr1 = source, tmp1 = length: copy, wrap the index, publish
    ldy #0
@byte:
    lda (ptr1),y
    sta _ppu_buf,x
    RINC
    iny
    cpy tmp1
    bne @byte
    stx _ppu_tail                                       ; publish the whole entry with one byte store
    clc
hud_copy_end:
    rts
; unsigned char __fastcall__ hud_queue(unsigned int addr, const unsigned char *src, unsigned char len): 1 queued, 0 when the ring has no room. len 1 to 32 and the entry may not cross a
; 32 byte row of the nametable (the caller's rule, as for ppu_queue). It does not look at the frame's HUD budget (hud_update does).
_hud_queue:
    sta tmp1
    jsr popax
    sta ptr1
    stx ptr1 + 1
    jsr popax
    sta tmp2
    txa
    tay
    jsr hud_queue_core
    ldx #0
    lda #0
    rol                                                 ; the carry (1 = full) into bit 0
    eor #1
    rts
; hud_ceil: A = v -> A = ceil(v / segment_size), 0 for 0 (subtraction only; the carry stays set while the loop goes on). Clobbers Y.
_hud_ceil:
.ifdef HUD_FILL                                         ; task 31.4: the segment size is loaded first so that hud_mceil shares the loop (bank 8 has no room for a copy)
    ldx _hud_table + T_BAR_SEG
hud_ceil_x:
    stx tmp4
    ldy #0
    cmp #0
    beq @z
.else
    ldy #0
    cmp #0
    beq @z
    ldx _hud_table + T_BAR_SEG
    stx tmp4                                            ; (the segment size in the zero page: 3 cycles a pass instead of 4; X is not kept)
.endif
    sec
@l: iny
    sbc tmp4
    beq @z
    bcs @l
@z: tya
    rts
; hud_bar_prep: the whole bar for the Health and maximum Health now: hud_nsegt = segments (ceil(max / segment_size), at most the width), tmp3 = full, tmp4 = empty, ptr2 = Tiles without a segment.
hud_bar_prep:
    lda _ph_max_health
    jsr _hud_ceil
    cmp _hud_table + T_BAR_W
    bcc :+
    lda _hud_table + T_BAR_W                            ; at most the bar width (Build_Tool decision 10 makes this unreachable for the game's own maximum)
:   sta _hud_nsegt
    lda _ph_health
    jsr _hud_ceil
    cmp _hud_nsegt
    bcc :+
    lda _hud_nsegt                                      ; Health above the maximum: a full bar
:   sta tmp3
    lda _hud_nsegt
    sec
    sbc tmp3
    sta tmp4
    lda _hud_table + T_BAR_W
    sec
    sbc _hud_nsegt
    sta ptr2
    rts
; hud_pos_cache: the low byte of the address of the bar (y * 32 + x; rows 0 to 3 never carry), made at every Room load.
hud_pos_cache:
    lda _hud_table + T_BAR_Y
    asl
    asl
    asl
    asl
    asl
    clc
    adc _hud_table + T_BAR_X
    sta _hud_bar_lo
    lda _hud_table + T_MTR_Y
    asl
    asl
    asl
    asl
    asl
    clc
    adc _hud_table + T_MTR_X
    sta _hud_meter_lo
    rts
; The whole Health bar into the ring (the maximum Health changed, or the first draw). C set when the ring had no room.
hud_bar_whole:
    jsr hud_bar_prep
    lda _hud_table + T_BAR_W
    sta tmp1
    lda _hud_bar_lo
    sta tmp2
    ldy #HUD_NT_HI
    lda tmp1
    jsr hud_open
    bcs @out
    HUD_BAR_BODY 1
    stx _ppu_tail
    lda tmp3
    sta _hud_nfull
    lda _hud_nsegt
    sta _hud_nseg
    clc
@out:
    rts
; The Health bar into the ring. Only the Tiles that change are sent: when the maximum is as drawn, the segments between the full count that is drawn and the one for the Health now (the
; same Tile for all of them: full when it grows, empty when it shrinks); a Health that changes no segment queues nothing. C set when the ring had no room.
hud_bar_ring:
    lda _ph_max_health
    cmp _hud_mx
    bne hud_bar_whole
    lda _ph_health
    jsr _hud_ceil
    cmp _hud_nseg
    bcc :+
    lda _hud_nseg
:   sta tmp3                                            ; the full segments now
    cmp _hud_nfull
    beq @same
    bcs @grow
    lda _hud_nfull                                      ; fewer: the segments from tmp3 up to the old count become empty
    sec
    sbc tmp3
    sta tmp1
    lda _hud_table + T_BAR_TILE
    clc
    adc #1
    sta tmp4
    lda tmp3
    bcc @send                                           ; (always: the Tile + 1 does not carry)
@grow:                                                  ; more: the segments from the old count up to tmp3 become full
    sbc _hud_nfull                                      ; C is set
    sta tmp1
    lda _hud_table + T_BAR_TILE
    sta tmp4
    lda _hud_nfull
@send:
    clc
    adc _hud_bar_lo
    sta tmp2
    ldy #HUD_NT_HI
    lda tmp1
    jsr hud_open
    bcs @out
    ldy tmp1
    lda tmp4
@t: sta _ppu_buf,x
    RINC
    dey
    bne @t
    stx _ppu_tail
    lda tmp3
    sta _hud_nfull
    clc
@out:
    rts
@same:
    lda #0
    sta _hud_cost                                       ; the Health moved inside a segment: nothing to send
    clc
    rts
.endif
.ifdef MANA
; ---- The Mana bar (task 28.6, R56.7): the Health bar's picture for the Mana value and its maximum: one Tile a segment, segment i is full (the element's `tile`) when Mana > i * segment_size, empty
; (`tile + 1`) when only the maximum reaches it, and the space Tile beyond the maximum. The whole bar is one ring entry of the element's width (the Mana changes by whole spends and pickups, rarely a
; frame at a time); it is made when the value or the maximum differs from what is shown (hud_mn, hud_mm). hud_mana_table (mana.py): 0 x, 1 y, 2 width (0: no mana_bar), 3 segment_size, 4 tile.
; hud_mceil: A = v -> A = ceil(v / segment_size), 0 for 0 (subtraction only, as hud_ceil). Clobbers X, Y and tmp4.
hud_mceil:
.ifdef HUD_FILL
    ldx _hud_mana_table + 3
    jmp hud_ceil_x
.else
    ldy #0
    cmp #0
    beq @z
    ldx _hud_mana_table + 3
    stx tmp4
    sec
@l: iny
    sbc tmp4
    beq @z
    bcs @l
@z: tya
    rts
.endif
; hud_mana_prep: tmp3 = full segments, tmp4 = empty ones, ptr2 = Tiles without a segment, for the Mana and the maximum now.
hud_mana_prep:
    lda _wpn_mana_max
    jsr hud_mceil
    cmp _hud_mana_table + 2
    bcc :+
    lda _hud_mana_table + 2                             ; at most the width (the Build_Tool refuses a narrower bar for the highest Mana)
:   sta ptr2                                            ; the segments of the maximum
    lda _wpn_mana
    jsr hud_mceil
    cmp ptr2
    bcc :+
    lda ptr2
:   sta tmp3
    lda ptr2
    sec
    sbc tmp3
    sta tmp4
    lda _hud_mana_table + 2
    sec
    sbc ptr2
    sta ptr2
    rts
; hud_mana_lo: A = the low byte of the address of the bar (y * 32 + x; rows 0 to 3 never carry).
hud_mana_lo:
    lda _hud_mana_table + 1
    asl
    asl
    asl
    asl
    asl
    clc
    adc _hud_mana_table + 0
    rts
.macro HUD_MANA_BODY ring
    ldy tmp3
    beq @e
    lda _hud_mana_table + 4
@f: HUD_STORE ring
    dey
    bne @f
@e: ldy tmp4
    beq @b
    lda _hud_mana_table + 4
    clc
    adc #1
@m: HUD_STORE ring
    dey
    bne @m
@b: ldy ptr2
    beq @d
    lda #0
@s: HUD_STORE ring
    dey
    bne @s
@d:
.endmacro
; hud_mana_whole: the whole bar into the ring (the first draw, or the maximum changed). C set when the ring had no room (nothing queued). hud_cost = width + 6 when queued.
hud_mana_whole:
    jsr hud_mana_prep
    jsr hud_mana_lo
    sta tmp2
    lda _hud_mana_table + 2
    sta tmp1
    ldy #HUD_NT_HI
    lda tmp1
    jsr hud_open
    bcs @out
    HUD_MANA_BODY 1
    stx _ppu_tail
    lda tmp3
    sta _hud_mnf                                        ; the bar as drawn: full segments, and segments (full + empty)
    clc
    adc tmp4
    sta _hud_mns
    lda _wpn_mana
    sta _hud_mn
    lda _wpn_mana_max
    sta _hud_mm
    clc
@out:
    rts
; hud_mana_ring: the Mana bar into the ring. Only the Tiles that change are sent (as hud_bar_ring): with the maximum as drawn, the segments between the full count that is drawn and the one for the Mana now
; (the same Tile for all of them: full when it grows, empty when it shrinks); a Mana that moves inside a segment queues nothing. A new maximum draws the whole bar. C set when the ring had no room.
hud_mana_ring:
    lda _wpn_mana_max
    cmp _hud_mm
    bne hud_mana_whole
    lda _wpn_mana
    jsr hud_mceil
    cmp _hud_mns
    bcc :+
    lda _hud_mns
:   sta tmp3                                            ; the full segments now
    cmp _hud_mnf
    beq @same
    bcs @grow
    lda _hud_mnf                                        ; fewer: the segments from tmp3 up to the old count become empty
    sec
    sbc tmp3
    sta tmp1
    lda _hud_mana_table + 4
    clc
    adc #1
    sta tmp4
    lda tmp3
    bcc @send                                           ; (always: the Tile + 1 does not carry)
@grow:                                                  ; more: the segments from the old count up to tmp3 become full
    sbc _hud_mnf                                        ; C is set
    sta tmp1
    lda _hud_mana_table + 4
    sta tmp4
    lda _hud_mnf
@send:
    sta tmp2                                            ; the first segment
    jsr hud_mana_lo
    clc
    adc tmp2
    sta tmp2
    ldy #HUD_NT_HI
    lda tmp1
    jsr hud_open
    bcs @out
    ldy tmp1
    lda tmp4
@t: sta _ppu_buf,x
    RINC
    dey
    bne @t
    stx _ppu_tail
    lda tmp3
    sta _hud_mnf
    bcc @shown                                          ; (always: hud_open left the carry clear)
@same:
    lda #0
    sta _hud_cost                                       ; the Mana moved inside a segment: nothing to send
@shown:
    lda _wpn_mana
    sta _hud_mn
    clc
@out:
    rts
; hud_mana_all: the bar straight to the PPU (Room load, rendering off); marks it as drawn.
hud_mana_all:
    lda _hud_mana_table + 2
    beq hud_mana_sync
.ifdef HUD_FILL
    ldx _hud_mana_table + 3
    beq hud_mana_sync                                   ; task 31.4: a partial_fill bar (hud_fill_all draws it)
.endif
    jsr hud_mana_prep
    lda #HUD_NT_HI
    sta PPU_ADDR
    jsr hud_mana_lo
    sta PPU_ADDR
    HUD_MANA_BODY 0
    lda tmp3
    sta _hud_mnf
    clc
    adc tmp4
    sta _hud_mns
hud_mana_sync:
    lda _wpn_mana
    sta _hud_mn
    lda _wpn_mana_max
    sta _hud_mm
    rts
.endif
.ifdef ARENA
.segment HUD_FIX
.endif
; hud_next_row: ptr1 += one weapon_table row, X += 1.
hud_next_row:
    lda ptr1
    clc
    adc #W_ROW
    sta ptr1
    bcc :+
    inc ptr1 + 1
:   inx
    rts
; hud_sel_lookup: A = wpn_sel (1 to 6): find the k-th Special_Item (the rows after the Main_Weapons, weapon.s first_special) and set hud_msel = k, hud_mam and hud_mrow (see the variables).
hud_sel_lookup:
    sta _hud_msel
    sta tmp1                                            ; k
    lda #<(_weapon_table + 1)
    sta ptr1
    lda #>(_weapon_table + 1)
    sta ptr1 + 1
    ldx #0
.ifdef GAME                                             ; task 15 part B3: a pass that looks up the selected Special_Item ends with nothing queued (the budget is 0): the meter or the icon of a weapon change is
    stx _hud_budget                                     ; drawn on the next pass, so no pass of the change holds the look-up and a ring entry (835 and 851 cycles against the 800 row). Costs 3 bytes of code bank 8.
.endif
@m: cpx _weapon_table
    bcs @none                                           ; every row is a Main_Weapon
    ldy #W_ABILITY
    lda (ptr1),y
    cmp #NONE
    bne @k                                              ; the first Special_Item row
    jsr hud_next_row
    jmp @m
@k: dec tmp1
    beq @at
    jsr hud_next_row
    cpx _weapon_table
    bcc @k
@none:
    lda #2
    sta _hud_mam
    rts
@at:
    stx _hud_mrow                                       ; X = the row
    ldy #W_AMMO_MAX
    lda (ptr1),y
    beq @no
    lda #1
    .byte $2C                                           ; bit abs: skips the lda #0
@no:
    lda #0
    sta _hud_mam
    rts
.ifndef ARENA
; hud_wicon_tile: A = the first Tile of the 2 x 2 weapon icon of the equipped item: the selected Special_Item's weapon_table row, else the Temporary_Weapon (weapon_table count + its row), else the
; Main_Weapon's row; the Tile is that index's byte of hud_wicons. Clobbers X, Y, tmp1, ptr1.
hud_wicon_tile:
    lda _wpn_sel
    beq @t
    cmp _hud_msel
    beq @c
    jsr hud_sel_lookup
@c: lda _hud_mam
    cmp #2
    bcs @t                                              ; no such Special_Item
    ldx _hud_mrow
    jmp @g
@t: lda _wpn_tmp_type
    cmp #NONE
    beq @m
    clc
    adc _weapon_table                                   ; the Temporary_Weapons follow the weapon_table rows in hud_wicons
    tax
    jmp @g
@m: ldx _wpn_main
@g: lda _hud_wicons,x
    rts
.endif
; hud_meter_key: the kind and value of the Weapon_Meter now (R45.4, two digits or blank) into hud_nk and hud_nv. The equipped Weapon is the selected Special_Item, else the Temporary_Weapon, else the Main_Weapon
; (weapon.s equipped). Clobbers A, X, Y, tmp1 to tmp4, ptr1, ptr4.
hud_meter_key:
    lda _wpn_sel
    beq @tmp
    cmp _hud_msel
    beq @c
    jsr hud_sel_lookup
@c: lda _hud_mam
    cmp #2
    bcs @tmp                                            ; no such Special_Item: the Temporary_Weapon or the Main_Weapon
    cmp #1
    bne @blank                                          ; a Special_Item without Item_Ammo: blank
    ldx _wpn_sel
    lda _wpn_ammo - 1,x
    ldx #KIND_AMMO
    bne @set
@tmp:
    lda _wpn_tmp_type
    cmp #NONE
    beq @blank
    lda _wpn_tmp_val + 1
    bmi @time                                           ; bit 15: a time limit
    beq @u
    lda #99                                             ; (more than 255 uses: the Build_Tool keeps the maximum at most 99, two digits)
    bne @uset
@u: lda _wpn_tmp_val
@uset:
    ldx #KIND_USES
    bne @set
@blank:
    lda #0
    ldx #KIND_BLANK
@set:
    sta _hud_nv
    stx _hud_nk
    rts
@time:                                                  ; seconds = ceil(frames / 60): valid while 60 (S - 1) < frames <= 60 S (hud_ss = S, hud_shi = 60 S); only a frame count outside searches the table
    lda _wpn_tmp_val + 1
    and #$7F
    sta tmp1                                            ; frames
    lda _wpn_tmp_val
    sta tmp2
    lda _hud_shi
    cmp tmp2
    lda _hud_shi + 1
    sbc tmp1
    bcc @slow                                           ; 60 S < frames
    lda _hud_shi
    sec
    sbc #60
    sta tmp3
    lda _hud_shi + 1
    sbc #0
    sta tmp4
    lda tmp3
    cmp tmp2
    lda tmp4
    sbc tmp1
    bcs @slow                                           ; 60 (S - 1) >= frames
    lda _hud_ss
    jmp @sec
@slow:
    inc _hud_slow
    jsr hud_ceil60                                      ; A = ceil(frames / 60)
    sta _hud_ss
    asl
    tay
    lda hud_t60,y
    sta _hud_shi
    lda hud_t60 + 1,y
    sta _hud_shi + 1                                    ; 60 S
    lda _hud_ss
@sec:
    ldx #KIND_SEC
    jmp @set
; hud_ceil60: tmp1:tmp2 = frames (1 to 5,940) -> A = ceil(frames / 60), 1 to 99 (a binary search of hud_t60, 7 steps, no divide). Invariant: hud_t60[lo] < frames <= hud_t60[hi]. Clobbers X, Y, tmp3, tmp4.
hud_ceil60:
    lda #0
    sta tmp3                                            ; lo
    lda #99
    sta tmp4                                            ; hi
@l: lda tmp4
    sec
    sbc tmp3
    cmp #2
    bcc @done                                           ; hi = lo + 1: hi is the answer
    lda tmp3
    clc
    adc tmp4
    lsr                                                 ; mid
    tax
    asl
    tay
    lda hud_t60,y
    cmp tmp2
    lda hud_t60 + 1,y
    sbc tmp1                                            ; 60 mid - frames: C set when 60 mid >= frames
    bcs @hi
    stx tmp3
    bcc @l                                              ; (always)
@hi:
    stx tmp4
    bcs @l                                              ; (always)
@done:
    lda tmp4
    rts
; The multiples of 60 for ceil(frames / 60): 60 k for k = 0 to 99.
hud_t60:
    .repeat 100, k
    .word 60 * k
    .endrepeat
.ifdef ARENA
.segment HUD_B6
.endif
; hud_meter_prep: the Tiles of hud_nk and hud_nv into hud_mt: nothing for a blank meter, else the value (0 to 99) as digits without a leading zero (digit Tile = meter tile + digit; the tens by
; subtraction of 10, no divide). A = how many Tiles (0, 1 or 2). Clobbers X, Y, tmp1, tmp2.
hud_meter_prep:
    lda _hud_nk
    bne @num
    rts                                                 ; blank: no digit Tiles (the ring code writes the space Tile)
@num:
    lda _hud_table + T_MTR_TILE
    sta tmp1
    lda _hud_nv
    ldy #0
@tl: cmp #10
    bcc @td
    sbc #10                                             ; C set
    iny
    bcs @tl                                             ; (always)
@td:
    sta tmp2                                            ; the units
    ldx #0                                              ; Tiles so far
    cpy #0
    beq @u                                              ; no tens: only the units
    tya
    clc
    adc tmp1
    sta _hud_mt
    inx
@u: lda tmp2
    clc
    adc tmp1
    sta _hud_mt,x
    inx
    txa
    rts
; The Weapon_Meter into the ring: the Tiles of hud_mt left aligned, the rest of the element's width (2) the space Tile. C set when the ring had no room.
hud_meter_ring:
    jsr hud_meter_prep
    sta tmp3
    lda _hud_table + T_MTR_W
    sta tmp1
.ifdef ARENA
    lda _hud_table + T_MTR_Y                            ; the low byte of the address, y * 32 + x (rows 0 to 3 never carry): the arena has no hud_pos_cache
    asl
    asl
    asl
    asl
    asl
    clc
    adc _hud_table + T_MTR_X
.else
    lda _hud_meter_lo
.endif
    sta tmp2
    ldy #HUD_NT_HI
    lda tmp1
    jsr hud_open
    bcs @out
    ldy #0
@l: cpy tmp3
    bcs @sp
    lda _hud_mt,y
    bcc @s                                              ; (always: C is clear here)
@sp:
    lda #0
@s: sta _ppu_buf,x
    RINC
    iny
    cpy tmp1
    bne @l
    stx _ppu_tail
    clc
@out:
    rts
.ifdef ARENA
.segment HUD_FIX                                       ; weapon.s (code bank 0) calls the hook: the fixed bank
.endif
; ---- the flash (part E)
; _hud_warn_hook: weapon.s calls it when it gives the Ammo_Warning (-D HUD): the flash (re)starts with the highlight colour (hud_fiv = 0 means "a phase begins", hud_fph = 0 so that the next phase is the highlight).
; Clobbers A.
.ifdef GAME
.pushseg
.segment "TESTCODE"                                     ; task 14.1: weapon.s (code bank 0) calls the hook, so it stays in the fixed bank
.endif
_hud_warn_hook:
    lda _hud_table + T_FLAGS
    and #FL_METER
    beq @r                                              ; no Weapon_Meter in hud.yaml: nothing to flash
    lda _hud_table + T_FFRM
    sta _hud_fl
    lda #0
    sta _hud_fiv
    sta _hud_fph
    lda _hud_dirty
    ora #HUD_D_FLASH
    sta _hud_dirty
@r: rts
.ifdef GAME
.popseg
.endif
.ifdef ARENA
.segment HUD_B6
.endif
; hud_thr: A = 1 when a Temporary_Weapon is active and its remaining uses or seconds are at most flash_threshold (R45.23), else 0. Seconds = ceil(frames / 60) <= t is frames <= 60 t (hud_t60). Clobbers X, Y, tmp1.
hud_thr:
    lda _wpn_tmp_type
    cmp #NONE
    beq @no
    lda _wpn_tmp_val + 1
    bmi @time
    bne @no                                             ; more than 255 uses
    lda _hud_table + T_FTHR
    cmp _wpn_tmp_val                                    ; C set when threshold >= uses
    bcs @yes
@no:
    lda #0
    rts
@time:
    and #$7F
    sta tmp1                                            ; the frames, high byte
    lda _hud_table + T_FTHR
    asl
    tay
    lda hud_t60,y                                       ; 60 t
    cmp _wpn_tmp_val
    lda hud_t60 + 1,y
    sbc tmp1                                            ; C set when 60 t >= frames
    bcc @no
@yes:
    lda #1
    rts
; hud_thr_set: hud_thf = 1 when the Temporary_Weapon is at the flash threshold. Called when the Weapon_Meter's kind or value changed and, with the meter blank or showing Item_Ammo, every frame
; that has a Temporary_Weapon. A meter that shows the Temporary_Weapon's uses or seconds (hud_nk, hud_nv: seconds are rounded up) compares the number; the others use hud_thr. Clobbers X, Y, tmp1.
hud_thr_set:
    lda _hud_nk
    cmp #KIND_USES
    beq @n
    cmp #KIND_SEC
    beq @n
    lda _wpn_tmp_type
    cmp #NONE
    beq @off
    jsr hud_thr
    jmp @st
@n: lda _hud_table + T_FTHR
    cmp _hud_nv                                         ; C set when threshold >= the number shown
    lda #0
    rol
@st:
    sta _hud_thf
    beq @r
    lda _hud_dirty                                      ; a flash begins at the next frame's event
    ora #HUD_D_FLASH
    sta _hud_dirty
@r: rts
@off:
    lda #0
    beq @st
; hud_flash_put: A = the phase (0 normal, 1 highlight) that palette 3 colour 1 should hold. C clear: it holds it (hud_cost = 7 when an entry was queued for $3F0D, 0 when it already held it); C set: the ring had no
; room. Clobbers X, Y, tmp1, tmp2.
hud_flash_put:
    cmp _hud_fcur
    bne @w
    lda #0
    sta _hud_cost
    clc
    rts
@w: pha
    lda #1
    sta tmp1
    lda #PAL_LO
    sta tmp2
    ldy #PAL_HI
    lda #1
    jsr hud_open
    bcs @full
    pla
    sta _hud_fcur
    tay
    lda _hud_table + T_NORMAL,y                         ; normal_color, then highlight_color
    sta _ppu_buf,x
    RINC
    stx _ppu_tail
    clc
    rts
@full:
    pla
    sec
    rts
; hud_flash_event: a phase begins or the flash ends (hud_fiv is 0). The next phase is the other colour (the first is the highlight) and lasts the interval; the last phase of an Ammo_Warning flash is what is left of
; flash_frames. With nothing to flash (no Ammo_Warning flash, Temporary_Weapon above the threshold) the normal colour is written when palette 3 holds the highlight. The state is committed only when the
; colour is in place, so a full ring retries on the next frame. C clear: done (hud_cost = the units queued, 0 for none); C set: the ring had no room. Clobbers X, Y, tmp1 to tmp4.
hud_flash_event:
    lda _hud_thf
    ora _hud_fl
    beq @stop
    lda _hud_fph
    eor #1
    sta tmp3                                            ; the phase that begins
    lda _hud_table + T_FINT
    ldx _hud_thf
    bne @len                                            ; Temporary_Weapon at the threshold: the whole interval
    cmp _hud_fl
    bcc @len
    lda _hud_fl                                         ; the last phase of the Ammo_Warning flash
@len:
    sta tmp4
    lda tmp3
    jsr hud_flash_put
    bcs @r
    lda tmp3
    sta _hud_fph
    lda tmp4
    sta _hud_fiv
    lda _hud_fl
    sec
    sbc tmp4
    bcs @c
    lda #0
@c: sta _hud_fl
    lda _hud_dirty
    ora #HUD_D_FLASH                                    ; (the steady frame test must not skip a running flash)
    sta _hud_dirty
    clc
@r: rts
@stop:
    lda #0
    jsr hud_flash_put
    bcs @r
    lda #0
    sta _hud_fph
    lda _hud_dirty
    and #<~HUD_D_FLASH
    sta _hud_dirty
    clc
    rts
.ifndef ARENA
; ---- the item icons (part E): code bank 6 (the $8000 window; the --hud ROM only, rom.py `code_bank6`). They run only when an icon changes, so the bank switch (hud_bank6, about 100 cycles) is not paid in a
; steady frame. Everything in the fixed bank (hud_open, hud_sel_lookup, RAM) is reachable from here.
.segment HUD_B6
hud_bit:
    .byte $01, $02, $04, $08, $10, $20, $40, $80
; hud_icon_bit: Y = the icon's record offset (kept). tmp3 = the Ability's bit, tmp4 = its byte of the mask (an id of 16 or more has bit 0: it is never held, as ability_has says). Clobbers A, X.
hud_icon_bit:
    lda _hud_table + I_ID,y
    cmp #16
    bcc @ok
    lda #0
    sta tmp3
    sta tmp4
    rts
@ok:
    pha
    and #7
    tax
    lda hud_bit,x
    sta tmp3
    pla
    lsr
    lsr
    lsr
    sta tmp4
    rts
; hud_icon_state: Y = the icon's record offset (kept). Out: hud_ist and A = what the icon should show (0 blank, 1 drawn), tmp3, tmp4 as hud_icon_bit. Clobbers X.
hud_icon_state:
    jsr hud_icon_bit
    ldx tmp4
    lda _ability_mask,x
    and tmp3
    beq @r                                              ; not held: A = 0
    lda #1
@r: sta _hud_ist
    rts
; hud_icon_mark: hud_ist is drawn: set or clear the bit of the Ability (tmp3, tmp4) in hud_im. Clobbers A, X, tmp1.
hud_icon_mark:
    ldx tmp4
    lda tmp3
    eor #$FF
    sta tmp1
    lda _hud_im,x
    and tmp1
    sta _hud_im,x
    lda _hud_ist
    beq @r
    lda _hud_im,x
    ora tmp3
    sta _hud_im,x
@r: rts
; hud_icon_find: the first icon whose drawn state differs from the one it should show. First the Abilities that differ as two bytes (the held bits against the drawn bits), then the icons in file order.
; C set: hud_iy = its record offset, hud_ist = the state it should show. C clear: none.
hud_icon_find:
    ldx #1
@d: lda _ability_mask,x
    eor _hud_im,x
    sta _hud_idf,x
    dex
    bpl @d
    lda _hud_idf
    ora _hud_idf + 1
    beq @none
    lda _hud_table + T_ICONS
    beq @none
    sta _hud_ii
    ldy #T_ICON0
@l: sty _hud_iy
    jsr hud_icon_bit
    ldx tmp4
    lda _hud_idf,x
    and tmp3
    bne @found
    lda _hud_iy
    clc
    adc #ICON_BYTES
    tay
    dec _hud_ii
    bne @l
@none:
    clc
    rts
@found:
    ldy _hud_iy
    jsr hud_icon_state
    sec
    rts
; hud_icon_start: hud_ir = the Tile rows of the icon of hud_iy, hud_ilo = the low address of its first row, hud_it = the first Tile of its graphic. Clobbers A, X, Y.
hud_icon_start:
    ldy _hud_iy
    lda _hud_table + I_H,y
    sta _hud_ir
    lda _hud_table + I_W,y
    sta _hud_iw
    lda _hud_table + I_Y,y
    asl
    asl
    asl
    asl
    asl
    clc
    adc _hud_table + I_X,y
    sta _hud_ilo
    lda _hud_table + I_TILE,y
    sta _hud_it
    rts
; hud_icon_next_row: the next Tile row: address + 32, Tile + 16 (the PNG's 16 wide layout, decision 13), one row less. Z set when it was the last row.
hud_icon_next_row:
    lda _hud_ilo
    clc
    adc #32
    sta _hud_ilo
    lda _hud_it
    clc
    adc #16
    sta _hud_it
    dec _hud_ir
    rts
; The Tiles of one row of the icon, for the ring or the PPU.
.macro HUD_ICON_ROW ring
    ldy #0
@ic: lda _hud_ist
    beq @bl                                             ; not held: the band's own background, as draw_nametables made it
    tya
    clc
    adc _hud_it
    jmp @is
@bl:
    lda _hud_ilo
    cmp #3 * 32
    bcs @st
    lda #0                                              ; rows 0 to 2: the space Tile
    beq @is                                             ; (always)
@st:
    tya
    clc
    adc _hud_ilo
    and #1
    clc
    adc #HUD_STRIPE_TILE                                ; row 3: the stripe Tile of the column's parity
@is: HUD_STORE ring
    iny
    cpy _hud_iw
    bne @ic
.endmacro
; hud_icons_frame: the icons, in steps that each fit the HUD row of design 3.4 (no step queues more than one ring entry): (1) find the icon that differs (hud_ir = $FF), (2) start it and mark it as drawn,
; (3) one Tile row into the ring for each frame. The mark is made before the rows: an icon in progress is finished before the next one is looked for, and a change in the meantime shows as a difference at
; the next find. Out: A = 0 nothing differs (the icons are as they should be), 1 a row was queued (hud_cost = its units), 2 the ring had no room, 3 a step that queues nothing. hud_ir is the Tile rows left
; of the icon in progress (0 = none, $FF = found, not started).
hud_icons_frame:
    lda _hud_ir
    beq @find
    cmp #$FF
    bne @row
    jsr hud_icon_start                                  ; the icon that the last frame found: start it and mark it as drawn (its rows follow, a frame each; hud_ir counts them)
    ldy _hud_iy
    jsr hud_icon_bit
    jsr hud_icon_mark
    lda #3
    rts
@find:
    jsr hud_icon_find
    bcs @found
    lda #0
    rts
@found:
    lda #$FF
    sta _hud_ir
    lda #3
    rts
@row:
    lda _hud_iw
    sta tmp1
    lda _hud_ilo
    sta tmp2
    ldy #HUD_NT_HI
    lda tmp1
    jsr hud_open
    bcs @full
    HUD_ICON_ROW 1
    stx _ppu_tail
    jsr hud_icon_next_row
    lda #1
    rts
@full:
    lda #2
    rts
; hud_label_all: the PLAYER label straight to the PPU (Room load, rendering off): `length` consecutive Tiles from the first Tile. Nothing without the label element.
hud_label_all:
    lda _hud_table + T_FLAGS
    and #FL_LABEL
    beq @r
    ldy _hud_table + T_LBL_LEN
    beq @r
    lda _hud_table + T_LBL_Y
    asl
    asl
    asl
    asl
    asl
    clc
    adc _hud_table + T_LBL_X
    tax
    lda #HUD_NT_HI
    sta PPU_ADDR
    stx PPU_ADDR
    lda _hud_table + T_LBL_TILE
@l: sta PPU_DATA
    clc
    adc #1
    dey
    bne @l
@r: rts
; hud_wicon_ring: the two Tile rows of the weapon icon into the ring, two entries published with one store (the ring has room for both or nothing is written). A = 0 queued, 1 the ring had no room.
hud_wicon_ring:
    jsr hud_wicon_tile                                  ; A = the first Tile
    sta tmp3
    lda _hud_table + T_WI_Y
    asl
    asl
    asl
    asl
    asl
    clc
    adc _hud_table + T_WI_X
    sta tmp2
    lda #2
    sta tmp1
    ldy #HUD_NT_HI
    lda #2 + 3 + 2                                      ; the first row's data, the second row's header and data
    jsr hud_open
    bcc @ok
    lda #1
    rts
@ok:
    lda tmp3
    sta _ppu_buf,x
    RINC
    clc
    adc #1
    sta _ppu_buf,x
    RINC
    lda #2
    sta _ppu_buf,x
    RINC
    lda #HUD_NT_HI
    sta _ppu_buf,x
    RINC
    lda tmp2
    clc
    adc #32                                             ; the next Tile row (rows 0 to 3: no carry)
    sta _ppu_buf,x
    RINC
    lda tmp3
    clc
    adc #16
    sta _ppu_buf,x
    RINC
    clc
    adc #1
    sta _ppu_buf,x
    RINC
    stx _ppu_tail
    lda #0
    rts
.ifdef HUD_SPELLS
; ---- The spell bar (2026-12). hud_spell_ring: the 2 x 2 Tiles from tmp3 (tmp3, + 1, + 16, + 17) at the column in A, row weapon_icon y, as two ring entries published with one store.
; C clear = queued (16 units), C set = the ring had no room. Clobbers A, X, Y, tmp1, tmp2.
hud_spell_ring:
    sta tmp2
    lda _hud_table + T_WI_Y
    asl
    asl
    asl
    asl
    asl
    clc
    adc tmp2
    sta tmp2
    lda #2
    sta tmp1
    ldy #HUD_NT_HI
    lda #2 + 3 + 2
    jsr hud_open
    bcc :+
    rts
:   lda tmp3
    sta _ppu_buf,x
    RINC
    clc
    adc #1
    sta _ppu_buf,x
    RINC
    lda #2
    sta _ppu_buf,x
    RINC
    lda #HUD_NT_HI
    sta _ppu_buf,x
    RINC
    lda tmp2
    clc
    adc #32
    sta _ppu_buf,x
    RINC
    lda tmp3
    clc
    adc #16
    sta _ppu_buf,x
    RINC
    clc
    adc #1
    sta _ppu_buf,x
    RINC
    stx _ppu_tail
    clc
    rts
; hud_spell_step: once a frame (hud_hook_wicon). The pulse: every pulse_frames frames the wanted aura frame flips between A (2) and B (4). Then at most one icon is queued: when the equipped
; weapon's column differs from the one drawn with its aura, the old one gets its normal Tiles back first (this frame) and the new one its aura on the next; when only the frame differs, the selected
; icon is drawn again in the new frame. Out: A = 0 nothing queued, 1 one icon queued (16 units), 2 the ring had no room (the state is kept: the next frame tries again).
hud_spell_step:
    dec _hud_wpt
    bne :+
    lda _hud_table + T_PULSE
    sta _hud_wpt
    lda _hud_wpd
    eor #2 ^ 4
    sta _hud_wpd
:   jsr hud_wicon_tile                                  ; A = the equipped weapon's normal first Tile, X = its row
    sta tmp3
    lda _hud_wslot,x
    sta tmp4                                            ; its column (NONE: not on the bar)
    cmp _hud_wx
    beq @same
    lda _hud_wx
    cmp #NONE
    beq @new
    lda tmp3                                            ; the selection moved: the old icon gets its normal Tiles back
    pha
    lda _hud_wt
    sta tmp3
    lda _hud_wx
    jsr hud_spell_ring
    pla
    bcs @full
    lda #NONE
    sta _hud_wx
    lda #1
    rts
@same:
    cmp #NONE
    beq @none
    lda _hud_wpd
    cmp _hud_wph
    beq @none
@new:
    lda tmp4
    cmp #NONE
    beq @none
    lda tmp3
    sta _hud_wt
    clc
    adc _hud_wpd
    sta tmp3
    lda tmp4
    jsr hud_spell_ring
    bcs @full
    lda tmp4
    sta _hud_wx
    lda _hud_wpd
    sta _hud_wph
    lda #1
    rts
@none:
    lda #0
    rts
@full:
    lda #2
    rts
.endif
; hud_wicon_all: the weapon icon straight to the PPU (Room load, rendering off); the equipped pair is recorded as drawn. Nothing is drawn without the weapon_icon element.
hud_wicon_all:
    lda _wpn_sel
    sta _hud_wsel
    lda _wpn_tmp_type
    sta _hud_wtmp
.ifdef HUD_SPELLS
    lda #NONE                                           ; the spell bar: the band's picture (hud_bg, drawn by the Room load) holds every icon without aura; the aura is drawn by the next frames
    sta _hud_wx
    lda #2
    sta _hud_wpd
    lda _hud_table + T_PULSE
    sta _hud_wpt
    rts
.endif
    lda _hud_table + T_FLAGS
    and #FL_WICON
    beq @r
    jsr hud_wicon_tile
    sta tmp3
    lda _hud_table + T_WI_Y
    asl
    asl
    asl
    asl
    asl
    clc
    adc _hud_table + T_WI_X
    sta tmp2
    lda #HUD_NT_HI
    sta PPU_ADDR
    lda tmp2
    sta PPU_ADDR
    lda tmp3
    sta PPU_DATA
    clc
    adc #1
    sta PPU_DATA
    lda #HUD_NT_HI
    sta PPU_ADDR
    lda tmp2
    clc
    adc #32
    sta PPU_ADDR
    lda tmp3
    clc
    adc #16
    sta PPU_DATA
    clc
    adc #1
    sta PPU_DATA
@r: rts
; hud_icons_all: every icon straight to the PPU (Room load, rendering off).
hud_icons_all:
    lda #0
    sta _hud_ir
    sta _hud_im
    sta _hud_im + 1
    lda _hud_table + T_ICONS
    beq @r
    sta _hud_ii
    ldy #T_ICON0
@il:
    sty _hud_iy
    jsr hud_icon_state
    jsr hud_icon_mark
    jsr hud_icon_start
@row:
    lda #HUD_NT_HI
    sta PPU_ADDR
    lda _hud_ilo
    sta PPU_ADDR
    HUD_ICON_ROW 0
    jsr hud_icon_next_row
    bne @row
    lda _hud_iy
    clc
    adc #ICON_BYTES
    tay
    dec _hud_ii
    bne @il
@r: rts
.endif
.ifdef ARENA
.segment HUD_B6
.else
.segment HUD_FIX
.endif
; hud_bank6: call the bank 6 routine in A (low byte) and X (high byte)... no: the target is hud_bank6_target; returns its A in A (flags set). Switches the $8000 window to bank 6 and back (the NMI restores the window from _bank_r6).
.macro HUD_BANK6 target
.ifdef GAME                                             ; task 14.1: the "bank 6" code is in code bank 8 with the caller: a plain call; ora sets N and Z from A as the tya below does
    jsr target
    ora #0
.else
    lda _bank_r6
    pha
    lda #6
    jsr mmc3_set_r6
    jsr target
    tay                                                 ; (mmc3_set_r6 keeps X and Y)
    pla
    jsr mmc3_set_r6
    tya
.endif
.endmacro
; void hud_update(void): once a frame. See the top of the file.
.ifdef ARENA
_hud_update:
    lda _hud_all                                        ; the status line is still being queued: the meter comes after it (its Tiles are inside the line's pieces)
    beq @go
    rts
@go:
    lda #HUD_FRAME_UNITS
    sta _hud_budget
    lda _hud_dirty                                      ; as the --hud ROM: an element or the flash is dirty, or the weapon is not the Main_Weapon showing a blank meter: the meter code looks
    bne hud_hook_flash
    lda _wpn_sel
    bne hud_hook_flash
    lda _wpn_tmp_type
    cmp #NONE
    bne hud_hook_flash
    lda _hud_mk
    ora _hud_mv
    bne hud_hook_flash
    rts                                                 ; the steady frame
; _hud_arena_init: once, before the loop: nothing drawn yet (the kind $FF differs from every key), the meter dirty, the rest of the state clear.
_hud_arena_init:
    ldx #hud_bss_end - hud_bss_start - 1
    lda #0
:   sta hud_bss_start,x
    dex
    bpl :-
    lda #HUD_D_METER
    sta _hud_dirty
    lda #$FF
    sta _hud_mk
    rts
.else
_hud_update:
    lda #HUD_FRAME_UNITS
    sta _hud_budget
    lda _ph_health
    cmp _hud_hp
    bne @mark
    lda _ph_max_health
    cmp _hud_mx
    beq @marked
@mark:
    lda _hud_dirty
    ora #HUD_D_HEALTH
    sta _hud_dirty
@marked:
.ifdef MANA
    lda _wpn_mana                                       ; task 28.6: HUD_D_MANA when the Mana or its maximum differs from what the bar shows
    cmp _hud_mn
    bne @mana_mark
    lda _wpn_mana_max
    cmp _hud_mm
    beq @mana_marked
@mana_mark:
    lda _hud_dirty
    ora #HUD_D_MANA
    sta _hud_dirty
@mana_marked:
.endif
.ifdef BOSS
    jsr hud_boss_mark                                   ; task 11.1 part F: HUD_D_BOSS when the Boss bar differs from the Boss_Slot
.endif
    lda _hud_dirty
    bne hud_hook_flash                                  ; an element is dirty: it goes first
.ifdef HUD_SPELLS
    jmp hud_hook_flash                                  ; the spell bar pulses: no steady frame
.endif
@steady:
    lda _wpn_sel                                        ; nothing is dirty: the steady frame is over when the Main_Weapon is equipped (and was when the icon was drawn) and the meter is blank (the Weapon_Meter's own test, below, is for the rest)
    ora _hud_wsel
    bne hud_hook_flash
    lda _wpn_tmp_type
    and _hud_wtmp
    cmp #NONE
    bne hud_hook_flash
    lda _hud_mk
    ora _hud_mv
    bne hud_hook_flash
.ifdef HUD_FILL
    jmp hud_fill_tail                                   ; task 31.4: the Levitate bar looks at the charge in a steady frame too
.else
    jmp _hud_update_done
.endif
.endif
; the Weapon_Meter flash (part E; HUD_D_FLASH) comes first. See the top of the file. A running flash costs the countdown of its phase on every frame and the event (a colour written, or the end) at the end of
; each phase; an event that queues the palette entry ends the frame (one element that queues data a frame).
hud_hook_flash:
    lda _hud_fiv
    beq @event
    dec _hud_fiv
    bne hud_hook_health                                 ; in the middle of a phase
@event:
    lda _hud_dirty
    and #HUD_D_FLASH
    beq hud_hook_health                                 ; nothing flashes and palette 3 holds the normal colour (HUD_D_FLASH is set by hud_warn_hook, hud_thr_set and the event itself)
.ifdef ARENA
    lda _hud_dirty
    and #HUD_D_MDUE
    bne hud_hook_health                                 ; the frame after an event is the meter's (a flash interval of 1 frame would otherwise never leave it a frame): the event waits one frame
.endif
    jsr hud_flash_event
    bcs hud_hook_health                                 ; the ring was full: the event comes again next frame
    lda _hud_cost
    beq hud_hook_health
    lda _hud_budget
    sec
    sbc _hud_cost                                       ; the 7 units of the entry
    sta _hud_budget
.ifdef ARENA
    lda _hud_dirty
    ora #HUD_D_MDUE                                     ; the event took the frame: the meter looks on the next one, in any phase
    sta _hud_dirty
.endif
    jmp _hud_update_done
.ifdef ARENA
hud_hook_health:                                        ; (no Health bar in the arena) the meter looks and draws only in the frames with playtest_frames & 3 = 0, the frame of the old weapon field's look (the
    lda _hud_dirty                                      ; spawn frame has another phase, decision 15 of combat-10-7.md: no new lag, decisions 17 and 38); the flash above counts every frame.
    and #HUD_D_MDUE                                     ; The frame after a flash event that took the frame looks in any phase (task 13A.12)
    beq @phase
    lda _hud_dirty
    and #<~HUD_D_MDUE
    sta _hud_dirty
    jmp hud_hook_meter
@phase:
    lda _playtest_frames
    and #3
    beq hud_hook_meter
    jmp _hud_update_done
.else
hud_hook_health:
    lda _hud_dirty
    and #HUD_D_HEALTH
    beq @health_done
    lda _hud_table + T_FLAGS
    and #FL_BAR
    beq @health_off                                     ; no Health bar in hud.yaml: nothing to draw
.ifdef HUD_FILL
    lda _hud_table + T_BAR_SEG
    beq @health_off                                     ; task 31.4: segment_size 0 = a partial_fill bar: hud_fill_a.s draws it
.endif
    lda _hud_table + T_BAR_W
    clc
    adc #HUD_ENTRY_OVERHEAD                             ; the dearest case, the whole bar
    sta _hud_cost
    lda _hud_budget
    cmp _hud_cost                                       ; C set when the frame's budget holds the entry (nothing is spent yet: an entry that the ring then refuses costs nothing)
    bcc @health_done                                    ; (C set = it fits)
    jsr hud_bar_ring
    bcs @health_done                                    ; the ring was full: dirty for the next frame
    lda _hud_budget
    sec
    sbc _hud_cost                                       ; the units of the entry that hud_open queued (hud_cost; 0 when nothing was queued)
    sta _hud_budget
    lda _ph_health
    sta _hud_hp
    lda _ph_max_health
    sta _hud_mx
    lda _hud_dirty
    and #<~HUD_D_HEALTH
    sta _hud_dirty
    lda _hud_cost
    beq @health_done                                    ; (the Health moved inside a segment: nothing was queued, the next element may go)
    jmp _hud_update_done                                ; one element that queued data a frame (the CPU budget of the design 3.4 HUD row): the rest stay dirty
@health_off:
    lda _hud_dirty
    and #<~HUD_D_HEALTH
    sta _hud_dirty
@health_done:
.endif
; the Weapon_Meter (HUD_D_METER; part D). It looks at the weapon state only when the Health bar queued nothing (that frame is the dearest one, 768 cycles, and stays as in part C2). Steady frame:
; the Main_Weapon is equipped, the meter is blank and nothing waits: a few loads and compares. Otherwise hud_meter_key makes the kind and value, and the bit is set when they differ from what is shown.
; A key that had to search the seconds (hud_ceil60, hud_slow) ends the frame: the meter is drawn on the next one, when the cached bounds of the second hold.
hud_hook_meter:
    lda _hud_table + T_FLAGS
    and #FL_METER
    bne @on
    jmp @meter_done
@on:
    lda _hud_dirty
    and #HUD_D_METER
    bne @gen
    lda _wpn_sel
    bne @gen
    lda _wpn_tmp_type
    cmp #NONE
    bne @gen
    lda _hud_mk
    ora _hud_mv
    bne @gen
    jmp @meter_done                                     ; the steady frame
@gen:
    lda #0
    sta _hud_slow
    jsr hud_meter_key
    lda _hud_nk
    cmp _hud_mk
    bne @mm
    lda _hud_nv
    cmp _hud_mv
    bne @mm
    lda _hud_dirty                                      ; what is shown is what is equipped: nothing to draw
    and #<~HUD_D_METER
    sta _hud_dirty
    lda _hud_nk                                         ; (part E) the meter is blank or shows Item_Ammo with a Temporary_Weapon in the bag: its threshold is tested every frame
    cmp #KIND_USES
    beq @meter_done_far
    cmp #KIND_SEC
    beq @meter_done_far
    lda _wpn_tmp_type
    cmp #NONE
    bne @call
    lda _hud_thf
    beq @meter_done_far                                 ; (a Temporary_Weapon that was removed while a Special_Item is shown clears the flag)
@call:
    jsr hud_thr_set
@meter_done_far:
    jmp @meter_done
@mm:
    lda _hud_nk                                         ; (part E) the number changed: the flash threshold is tested again (inline for uses and seconds: this frame is the dearest one)
    cmp #KIND_USES
    beq @tn
    cmp #KIND_SEC
    bne @to
@tn:
    lda _hud_table + T_FTHR
    cmp _hud_nv                                         ; C set when threshold >= the number shown
    lda #0
    rol
    sta _hud_thf
    beq @mm2
    lda _hud_dirty
    ora #HUD_D_FLASH
    sta _hud_dirty
    bne @mm2                                            ; (always)
@to:
    lda _wpn_tmp_type
    cmp #NONE
    bne @tc
    lda _hud_thf
    beq @mm2
@tc:
    jsr hud_thr_set
@mm2:
    lda _hud_dirty
    ora #HUD_D_METER
    sta _hud_dirty
    lda _hud_slow
    beq @send
    jmp _hud_update_done                                ; the seconds were searched: draw on the next frame
@send:
    lda _hud_table + T_MTR_W
    clc
    adc #HUD_ENTRY_OVERHEAD
    sta _hud_cost
    lda _hud_budget
    cmp _hud_cost                                       ; C set when the frame's budget holds the entry
    bcc @meter_done
    jsr hud_meter_ring
    bcs @meter_done                                     ; the ring was full: dirty for the next frame
    lda _hud_budget
    sec
    sbc _hud_cost
    sta _hud_budget
    lda _hud_nk
    sta _hud_mk
    lda _hud_nv
    sta _hud_mv
    lda _hud_dirty
    and #<~HUD_D_METER
    sta _hud_dirty
    jmp _hud_update_done                                ; one element that queues data a frame (as the Health bar): the next element waits
@meter_done:
.ifndef ARENA
; the weapon icon (HUD_D_WICON, task 13A.12): both Tile rows of the 2 x 2 icon, two ring entries, in the frame that has no other element queued
hud_hook_wicon:
.ifdef HUD_SPELLS
    lda _hud_budget                                     ; the spell bar (2026-12): one icon a frame when the budget holds it (both Tile rows)
    cmp #2 * (2 + HUD_ENTRY_OVERHEAD)
    bcc @wi_done
    HUD_BANK6 hud_spell_step
    cmp #1
    bne @wi_done
    lda _hud_budget
    sec
    sbc #2 * (2 + HUD_ENTRY_OVERHEAD)
    sta _hud_budget
    jmp _hud_update_done                                ; one element that queues data a frame
.endif
    lda _hud_dirty
    and #HUD_D_WICON
    bne @wi_dirty
    lda _wpn_sel                                        ; the equipped item changed: the weapon icon is redrawn (checked here, after the elements that end the frame, not in every frame's start)
    cmp _hud_wsel
    bne @wi_set
    lda _wpn_tmp_type
    cmp _hud_wtmp
    beq @wi_done
@wi_set:
    lda _hud_dirty
    ora #HUD_D_WICON
    sta _hud_dirty
@wi_dirty:
    lda _hud_table + T_FLAGS
    and #FL_WICON
    beq @wi_off                                         ; no weapon_icon in hud.yaml: nothing to draw
    lda _hud_budget
    cmp #2 * (2 + HUD_ENTRY_OVERHEAD)
    bcc @wi_done                                        ; the frame's budget does not hold both rows
    HUD_BANK6 hud_wicon_ring
    bne @wi_done                                        ; 1: the ring was full: dirty for the next frame
    lda _wpn_sel
    sta _hud_wsel
    lda _wpn_tmp_type
    sta _hud_wtmp
    lda _hud_dirty
    and #<~HUD_D_WICON
    sta _hud_dirty
    lda _hud_budget
    sec
    sbc #2 * (2 + HUD_ENTRY_OVERHEAD)
    sta _hud_budget
    jmp _hud_update_done                                ; one element that queues data a frame
@wi_off:
    lda _hud_dirty
    and #<~HUD_D_WICON
    sta _hud_dirty
@wi_done:
; hooks, in this order (later parts): Boss bar (HUD_D_BOSS, task 11.1)
; the item icons (part E; HUD_D_ICONS): one Tile row of one icon a frame (hud_icons_frame, bank 6)
hud_hook_icons:
    lda _hud_table + T_ICONS
    beq @icons_done
    lda _hud_dirty
    and #HUD_D_ICONS
    beq @icons_done                                     ; nothing changed
    HUD_BANK6 hud_icons_frame
    cmp #1
    beq @queued
    cmp #2
    beq @icons_done                                     ; the ring was full: dirty for the next frame
    cmp #3
    bne @clean
    jmp _hud_update_done                                ; an icon was found: its rows follow, one a frame
@clean:
    lda _hud_dirty                                      ; 0: every icon is as it should be
    and #<~HUD_D_ICONS
    sta _hud_dirty
    jmp @icons_done
@queued:
    lda _hud_budget
    sec
    sbc _hud_cost                                       ; the units of the row
    sta _hud_budget
    jmp _hud_update_done                                ; one element that queues data a frame; the bit stays set, the next row or icon is found next frame
@icons_done:
.endif
hud_hook_boss:
.ifdef BOSS
; the Boss bar (task 11.1 part F, R45.8, design 5.10; HUD_D_BOSS), last in the order: one entry of the element's width, the whole bar (hud_boss_ring). No element in hud.yaml (width 0): nothing is drawn.
    lda _hud_dirty
    and #HUD_D_BOSS
    beq @boss_done
    lda _hud_boss_table + 2
    beq @boss_clear                                     ; no boss_health_bar: nothing to draw
    clc
    adc #HUD_ENTRY_OVERHEAD
    ldx _hud_boss_table + 6
    beq @nolbl
    adc _hud_boss_table + 6                             ; (C is clear) the BOSS label's entry too
    adc #HUD_ENTRY_OVERHEAD
@nolbl:
    sta _hud_cost
    lda _hud_budget
    cmp _hud_cost                                       ; C set when the frame's budget holds the entry
    bcc @boss_done
    HUD_BANK6 hud_boss_ring
    bne @boss_done                                      ; 1: the ring was full: dirty for the next frame
    lda _hud_budget
    sec
    sbc _hud_cost
    sta _hud_budget
    lda #0
    sta _hud_bon
    sta _boss_bar
    lda _boss_state
    beq @boss_clear                                     ; the Boss is gone: the background is drawn
    lda #1
    sta _hud_bon
    lda _boss_bar_value
    sta _boss_bar
@boss_clear:
    lda _hud_dirty
    and #<~HUD_D_BOSS
    sta _hud_dirty
@boss_done:
.endif
.ifdef MANA
; the Mana bar (task 28.6; HUD_D_MANA), after the Boss bar: one entry of the element's width, the whole bar. No mana_bar in hud.yaml (width 0): nothing is drawn.
hud_hook_mana:
    lda _hud_dirty
    and #HUD_D_MANA
    beq @mana_done
    lda _hud_mana_table + 2
    beq @mana_off
.ifdef HUD_FILL
    ldx _hud_mana_table + 3
    beq @mana_clean                                     ; task 31.4: segment_size 0 = a partial_fill bar: hud_fill_a.s draws it (and keeps the values that it shows)
.endif
    clc
    adc #HUD_ENTRY_OVERHEAD
    sta _hud_cost
    lda _hud_budget
    cmp _hud_cost                                       ; C set when the frame's budget holds the entry
    bcc @mana_done
    jsr hud_mana_ring
    bcs @mana_done                                      ; the ring was full: dirty for the next frame
    lda _hud_budget
    sec
    sbc _hud_cost
    sta _hud_budget
    jmp @mana_clean
@mana_off:
.ifdef HUD_FILL
    jsr hud_mana_sync                                   ; (the same four instructions as the end of hud_mana_all: bank 8 has no bytes to spare)
.else
    lda _wpn_mana                                       ; nothing to draw: the values count as shown, so the frame stays a steady one
    sta _hud_mn
    lda _wpn_mana_max
    sta _hud_mm
.endif
@mana_clean:
    lda _hud_dirty
    and #<~HUD_D_MANA
    sta _hud_dirty
@mana_done:
.endif
.ifdef HUD_FILL
hud_fill_tail:
    jsr _hud_fill_frame                                 ; task 31.4: the partial-fill bars (code bank 11), when no other element queued data in this frame
.endif
_hud_update_done:
    lda #HUD_FRAME_UNITS
    sec
    sbc _hud_budget
    sta _hud_units
_hud_update_end:
    rts
.ifndef ARENA
; void hud_draw_all(void): every element of this part drawn straight to the PPU (Room load and Direct_Load, rendering off, R45.2). Marks them as drawn.
.ifdef BOSS
; hud_boss_mark: HUD_D_BOSS is set when the bar that shows differs from the Boss_Slot: a Boss and no bar, a bar and no Boss, or boss_bar_value is not the value that was drawn (boss_bar). Spawn, every Health
; change and the defeat all show up as one of these. Keeps X and Y.
hud_boss_mark:
    lda _hud_boss_table + 2
    beq @r                                              ; no boss_health_bar in hud.yaml: never dirty
    lda _boss_state
    beq @gone
    lda _hud_bon
    beq @mark
    lda _boss_bar_value
    cmp _boss_bar
    bne @mark
    rts
@gone:
    lda _hud_bon
    beq @r
@mark:
    lda _hud_dirty
    ora #HUD_D_BOSS
    sta _hud_dirty
@r: rts
; hud_boss_ring: queue the whole bar. With a Boss: Tile i is full (the element's `tile`) when i * Health_max < boss_bar_value * width, else empty (tile + 1): ceil(value * width / max) full Tiles, by addition
; (no multiply, no divide); Health_max is the Health of the Boss's row of boss_table (BR_HEALTH, 16 bytes a row after the count). Without a Boss: the band's background (row 2 the space Tile, the other rows
; the stripe Tiles by column). Code bank 6 (HUD_BANK6). A = 0 when queued, 1 when the ring had no room (nothing queued).
.segment HUD_B6
hud_boss_ring:
    lda _ppu_head                                       ; room for the bar and the BOSS label together (two headers), or nothing is queued: the two change in one frame
    clc
    sbc _ppu_tail
    and #$7F
    sec
    sbc #6
    bcc @nofit
    sec
    sbc _hud_boss_table + 2
    bcc @nofit
    sec
    sbc _hud_boss_table + 6
    bcs @fit
@nofit:
    lda #1
    rts
@fit:
    lda _hud_boss_table + 1
    asl
    asl
    asl
    asl
    asl
    clc
    adc _hud_boss_table + 0
    sta tmp2
    lda _hud_boss_table + 2
    sta tmp1
    ldy #HUD_NT_HI
    lda tmp1
    jsr hud_open
    bcc @ok
    lda #1
    rts
@ok:
    ldy _hud_boss_table + 2
    lda _boss_state
    beq @bg
    lda _boss_def
    sta tmp3
    asl
    asl
    asl
    asl                                                 ; 16 * def (BR_SIZE)
    sta tmp3
    stx tmp4                                            ; (the ring index waits while X indexes the table)
    ldx tmp3
    lda _boss_table + 1,x                               ; the Boss's maximum Health
    sta tmp2
    ldx tmp4
    lda #0
    sta ptr2
    sta ptr2 + 1
@mul:
    lda ptr2                                            ; ptr2 = boss_bar_value * width
    clc
    adc _boss_bar_value
    sta ptr2
    bcc @mc
    inc ptr2 + 1
@mc:
    dey
    bne @mul
    lda #0
    sta ptr1
    sta ptr1 + 1                                        ; ptr1 = i * maximum Health
    lda _hud_boss_table + 3
    sta tmp3
    ldy _hud_boss_table + 2
@bar:
    lda ptr1
    cmp ptr2
    lda ptr1 + 1
    sbc ptr2 + 1                                        ; C clear: i * max < value * width: a full Tile
    lda tmp3
    adc #0                                              ; tile, or tile + 1 when C is set
    sta _ppu_buf,x
    RINC
    lda ptr1
    clc
    adc tmp2
    sta ptr1
    bcc @nc
    inc ptr1 + 1
@nc:
    dey
    bne @bar
    beq @pub                                            ; (always)
@bg:
    lda _hud_boss_table + 1
    cmp #2
    beq @blank
    lda _hud_boss_table + 0
    sta tmp3
@sl:
    lda tmp3
    and #1
    clc
    adc #HUD_STRIPE_TILE
    sta _ppu_buf,x
    RINC
    inc tmp3
    dey
    bne @sl
    beq @pub                                            ; (always)
@blank:
    lda #0
@bl:
    sta _ppu_buf,x
    RINC
    dey
    bne @bl
@pub:
    stx _ppu_tail
    lda _hud_cost
    sta ptr2                                            ; the bar's units
    ldy _hud_boss_table + 6                             ; the BOSS label (task 13A.12): `length` consecutive Tiles from the first Tile, the band's background when no Boss shows
    beq @done                                           ; no label element: nothing
    lda _hud_boss_table + 5
    asl
    asl
    asl
    asl
    asl
    clc
    adc _hud_boss_table + 4
    sta tmp2
    sty tmp1
    ldy #HUD_NT_HI
    lda tmp1
    jsr hud_open                                        ; (the room was tested above: it queues)
    ldy _hud_boss_table + 6
    lda _boss_state
    beq @lbg
    lda _hud_boss_table + 7
    sta tmp3
@ll:
    lda tmp3
    sta _ppu_buf,x
    RINC
    inc tmp3
    dey
    bne @ll
    beq @lpub                                           ; (always)
@lbg:
    lda _hud_boss_table + 5
    cmp #2
    beq @lblank
    lda _hud_boss_table + 4
    sta tmp3
@ls:
    lda tmp3
    and #1
    clc
    adc #HUD_STRIPE_TILE
    sta _ppu_buf,x
    RINC
    inc tmp3
    dey
    bne @ls
    beq @lpub                                           ; (always)
@lblank:
    lda #0
@lb:
    sta _ppu_buf,x
    RINC
    dey
    bne @lb
@lpub:
    stx _ppu_tail
    lda _hud_cost
    clc
    adc ptr2
    sta _hud_cost                                       ; both entries
@done:
    lda #0
    rts
.segment HUD_FIX
.endif
_hud_draw_all:
    jsr hud_pos_cache
    HUD_BANK6 hud_label_all                             ; the PLAYER label (static: drawn with the room, never queued)
@bar:
    lda _hud_table + T_FLAGS
    and #FL_BAR
    beq @meter
.ifdef HUD_FILL
    lda _hud_table + T_BAR_SEG
    beq @meter                                          ; task 31.4: a partial_fill bar is drawn by hud_fill_all below
.endif
    jsr hud_bar_prep
    lda #HUD_NT_HI
    sta PPU_ADDR
    lda _hud_bar_lo
    sta PPU_ADDR
    HUD_BAR_BODY 0
    lda tmp3
    sta _hud_nfull
    lda _hud_nsegt
    sta _hud_nseg
@meter:
    lda _hud_table + T_FLAGS
    and #FL_METER
    beq @wicon
    jsr hud_meter_key
    jsr hud_thr_set
    jsr hud_meter_prep
    sta tmp3
    lda #HUD_NT_HI
    sta PPU_ADDR
    lda _hud_meter_lo
    sta PPU_ADDR
    ldy #0
@ml: cpy tmp3
    bcs @msp
    lda _hud_mt,y
    bcc @mw                                             ; (always: C is clear here)
@msp:
    lda #0
@mw:
    sta PPU_DATA
    iny
    cpy _hud_table + T_MTR_W
    bne @ml
    lda _hud_nk
    sta _hud_mk
    lda _hud_nv
    sta _hud_mv
@wicon:
    HUD_BANK6 hud_wicon_all
@done:
    lda _hud_table + T_ICONS                            ; the item icons (part E)
    beq @idone
    HUD_BANK6 hud_icons_all
@idone:
.ifdef MANA
    jsr hud_mana_all                                    ; task 28.6: the Mana bar
.endif
.ifdef HUD_FILL
    jsr _hud_fill_all                                   ; task 31.4: the partial_fill bars and the Levitate bar (code bank 11)
.endif
.ifdef BOSS
    lda #0
    sta _hud_bon                                        ; the Room load redrew the band: no Boss bar shows (hud_boss_mark draws it again for a live Boss)
    sta _boss_bar
.endif
    lda #0
    sta _hud_fcur                                       ; the Room load wrote palette 3 from hud.yaml: colour 1 is the normal colour
    sta _hud_fiv                                        ; a flash that goes on begins a phase again, with the highlight
    sta _hud_fph
    lda _ph_health
    sta _hud_hp
    lda _ph_max_health
    sta _hud_mx
    lda _hud_fl
    ora _hud_thf
    beq @clean
    lda #HUD_D_FLASH
@clean:
    sta _hud_dirty
    rts
.ifdef HUD_FILL
; task 31.4: the calls into code bank 11 (hud_fill_a.s): two stubs in the fixed bank that map bank 11, call and map the previous bank back (the bank trampoline's job, without its 100 cycles of argument shuffling).
.import hud_fill_frame, hud_fill_all, mmc3_set_r6
.pushseg
.segment "LOWCODE"
_hud_fill_frame:
    lda _bank_r6
    pha
    lda #11
    jsr mmc3_set_r6
    jsr hud_fill_frame
    pla
    jmp mmc3_set_r6
_hud_fill_all:
    lda _bank_r6
    pha
    lda #11
    jsr mmc3_set_r6
    jsr hud_fill_all
    pla
    jmp mmc3_set_r6
.popseg
.endif
; Stand-ins that weapon.s imports and the --hud ROM has no code for (the arena has proj.s; the HUD demo shoots no projectiles): no live Player projectile, no full pool.
.ifndef COMBAT
_proj_active:
_proj_full:
    lda #0
    tax
    rts
.endif

.endif
