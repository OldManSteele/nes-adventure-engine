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
; Dirty flags (hud_dirty, bit values HUD_D_*): the order of design 5.10 is Weapon_Meter flash, Health, Weapon_Meter, (name: removed, bit reserved), item icons, Boss bar. Parts C2 and D build Health,
; the Weapon_Meter; the others are labelled hooks in hud_update, no code. Health is marked dirty by hud_update itself when ph_health or ph_max_health differs from what is drawn. An element is drawn only when
; it fits what is left of the frame's budget (HUD_FRAME_UNITS, the 40 units that the NMI flush leaves after a Streaming column, R45.13: an entry costs its data bytes + 6) and the ring has room;
; otherwise its bit stays set and the next frame tries again.
;
; The Health bar (decision 16, one Tile a segment): segment i (0 based) exists when max_health > i * segment_size and is full when ph_health > i * segment_size. A segment that holds any Health
; is full (a partial segment counts as full): the full segments are ceil(ph_health / segment_size). Full = the element's `tile`, empty = tile + 1, no segment = the space Tile. No multiply, no
; divide: the counts are made by subtraction (hud_ceil), the segment count of max_health is kept until max_health changes.
;
; The Weapon_Meter (part D, R45.4, R45.15, decision 7): hud_meter_key reads the weapon state (wpn_sel, the Temporary_Weapon, Item_Ammo; weapon.s) once a frame and makes a kind (KIND_*: 0 infinity,
; 1 uses, 2 seconds, 3 Item_Ammo) and a value; HUD_D_METER is set when either differs from what is shown (hud_mk, hud_mv). The infinity symbol is shown for the Main_Weapon and for a Special_Item
; without Item_Ammo. Up to three digits, left aligned, the rest of the element's width the space Tile; the digits are the meter's own 11 Tiles (hud table `tile`: digits 0 to 9, then infinity), made by
; subtraction (no divide, no multiply). Seconds are ceil(frames / 60) of wpn_tmp_val: the second that is shown has cached bounds (60 (S - 1) < frames <= 60 S), and a frame count outside them is searched in a table (hud_ceil60) in a frame of its own. Whether the selected Special_Item has
; Item_Ammo is a table look-up that is done again only when wpn_sel changes (hud_msel, hud_mam). weapon.s needs wpn_main, proj_active and proj_full: they are stand-ins at the end of this file (this ROM
; has no projectiles; the Main_Weapon is row 0, set by hud_new_game).
;
; The flash (part E, R45.15, R45.23, decision 7): the Weapon_Meter's digits and infinity Tiles use colour 1 of background palette 3 only (the stripes and everything else use colours 2 and 3), and the flash
; alternates that one entry between normal_color and highlight_color with a 1 byte entry at $3F0D in the ring (7 units). The flash runs while hud_fl (the frames left of an Ammo_Warning flash, set by
; hud_warn_hook, which weapon.s calls when it gives the Ammo_Warning; a further one restarts it) is not 0 or while the Temporary_Weapon's remaining uses or seconds are at most flash_threshold (hud_thr).
; Each running frame: the phase (hud_fph, 1 = highlight) is written when it differs from the palette's (hud_fcur), then the interval counts down (hud_fiv) and the phase flips at 0, so a phase lasts
; flash_interval_frames frames and an Ammo_Warning flash lasts flash_frames frames, the highlight first. When it stops, hud_fph is 0 and the normal colour is written. hud_dirty bit HUD_D_FLASH is set
; while any of hud_fl, hud_fiv, hud_fph, hud_fcur is not 0, so that the steady frame test does not skip the flash. The Fade_Transition never writes $3F0C to $3F0F (fade.c); the Room load that it makes
; writes palette 3 from hud.yaml (colour 1 = normal_color, the Build_Tool's rule for this ROM) and hud_draw_all sets hud_fcur to 0, so a flash that goes on across the fade starts again from the normal colour.
;
; The item icons (part E, R45.22): for each icon record of the hud table (7 bytes from offset 24: Ability id, x, y, width, height, tile, highlight_tile) the Tiles are drawn only while the Ability_Mask
; (weapon.s ability_mask, bit id & 7 of byte id >> 3) holds the Ability: the normal graphic, or the highlight graphic when that Ability is the equipped Special_Item's (hud_ia, from the weapon_table
; row of wpn_sel); Tile `tile + 16 * row + column` (decision 13); the space Tile 0 when the Ability is not held. A Passive_Item's Ability is never the equipped Special_Item's, so it never highlights. hud_im and hud_ih
; are the held and the highlighted bits as drawn. HUD_D_ICONS is set by hud_new_game, by ability_grant (weapon.s, -D HUD), by the revoke test action, and by hud_update when wpn_sel differs from hud_isel;
; one icon is drawn each frame until none differs. hud_draw_all draws all icons straight to the PPU.
;
; The HUD_Message_Line (part F, R45.27, decision 12): hud_message(id) (assembler: it stores the id in hud_mid and sets MS_NEW in hud_mst) asks for message id of the hud_msgs.s table (text.yaml `hud_messages`,
; generated, code bank 6). The work is in code bank 6 (hud_msg_frame), called at the head of hud_update when hud_mst is not 0 and either a job is running (MS_BUSY) or no element is dirty (the flash bit does not
; count); a frame in which it queued an entry, or marked the covered elements, ends there (the one step of a frame). A message is a job: one frame to set it up (MS_NEW: the string, the Tiles to write = the string or
; as many as an older message covered if that is more, so a shorter message leaves no rest of the older one), then one entry of at most MSG_SEG Tiles a frame (the string's Tiles, then the band's background:
; the stripe Tiles of the column in rows 0, 1 and 3, the space Tile in row 2), left aligned at the line's x. 28 Tiles in one entry would take about 960 cycles in a frame (over the 800 of the HUD row), 10 take about 700.
; When the last entry is queued hud_mtm = message_frames - 1 starts (the fixed bank counts it down at the end of every frame; it ends in MS_CLEAR, and the clear job's set-up frame is the missing one, so its first
; entry is queued message_frames frames after the message's last); a newer message sets MS_NEW again: its job starts after the one that runs and cancels a clear. MS_CLEAR is the same job with no string (background
; over hud_mon Tiles); it ends in MS_COVER, one frame that marks the elements that the Tiles covered as dirty (a rectangle test against the bar, the meter and the icons; the bar and the meter are forced by
; changing what they hold as drawn, the icons by making every icon's drawn state differ) so that the HUD draws them again (decision 12). MS_REDRAW (set at the end of a frame in which another element queued
; data while a message shows: it may have drawn over it) is the job that writes the string again. A job that finds the ring full waits a frame. hud_draw_all (Room load, rendering off) writes a shown message again
; after the elements. hud_mon = the Tiles that the line covers (the string, or more when it replaced a longer message; 0 = no message shows), hud_msid = the id that shows. No state of the line is read by the game:
; gameplay goes on (no freeze, no input lock).
; hud table (hud.py): 0 flags (bit 0 reserved, was the name; bit 1 health bar), 1 to 3 reserved (0; were the name x, y, length: saves and naming removed), 4 bar x, 5 bar y, 6 bar width, 7 segment_size, 8 bar tile..
.ifdef ARENA
; The arena (task 13.1 part H): the Weapon_Meter and its flash only, in place of the weapon field of the status line (playtest.c, arena_draw_a.s). The same code as the --hud ROM; the Health bar, the icons and the message line are not linked.
.export _hud_update, _hud_update_done, _hud_update_end, _hud_arena_init, _hud_dirty, _hud_units, _hud_warn_hook, _hud_thf, _hud_fl, _hud_fiv, _hud_fph, _hud_fcur
.export _hud_shi, _hud_ss, _hud_slow, _hud_mk, _hud_mv, _hud_nk, _hud_nv, _hud_msel, _hud_mam, _hud_mt
.import _hud_all, _playtest_frames                        ; playtest.c: the pieces of the first full status line still to queue (the meter waits for them); tour.c: the frame counter
.else
.export _hud_update, _hud_update_done, _hud_update_end, _hud_draw_all, _hud_queue, _hud_ceil
.export _ph_max_health, _hud_dirty, _hud_units, _hud_hp, _hud_mx
.export _hud_warn_hook, _hud_ir, _hud_thf, _hud_fl, _hud_fiv, _hud_fph, _hud_fcur, _hud_ia, _hud_isel, _hud_im, _hud_ih, _hud_mab
.export _hud_mjk, _hud_mps, _hud_mnx, _hud_mln, _hud_msg_frame, _hud_message, _hud_mst, _hud_mid, _hud_msid, _hud_mon, _hud_mtm
.export _hud_shi, _hud_ss, _hud_slow, _hud_mk, _hud_mv, _hud_nk, _hud_nv, _hud_msel, _hud_mam, _hud_mt, _wpn_main, _proj_active, _proj_full
.endif
.import _hud_table, _ph_health, _ppu_buf
.ifdef BOSS
.import _hud_boss_table, _boss_state, _boss_def, _boss_bar_value, _boss_bar, _boss_table      ; task 11.1 part F: the Boss bar (boss.c; hud_boss_table from hud.py boss_bar_table)
.endif
.ifndef ARENA
.import hud_msg_count, hud_msg_ptr                         ; hud_msgs.s (generated, code bank 6)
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
HUD_D_RESV   = $02                                      ; reserved (was the name; the bit does not move the others)
HUD_D_FLASH  = $04                                      ; the labelled hooks of the elements of later parts (no code yet)
HUD_D_METER  = $08
HUD_D_ICONS  = $10
HUD_D_BOSS   = $20
T_FLAGS    = 0
                                                        ; 1 to 3 reserved (0)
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
T_ICONS    = 22                                         ; the icon count, then the records from T_ICON0
T_ICON0    = 24
ICON_BYTES = 7
I_ID       = 0                                          ; the fields of an icon record
I_X        = 1
I_Y        = 2
I_W        = 3
I_H        = 4
I_TILE     = 5
I_HI       = 6
PAL_HI     = $3F                                        ; the palette 3 entry of the flash: $3F0D (colour 1 of background palette 3)
PAL_LO     = $0D
FL_BAR     = $02
FL_METER   = $04
KIND_INF   = 0                                          ; the Weapon_Meter kinds
KIND_USES  = 1
KIND_SEC   = 2
KIND_AMMO  = 3
W_ROW      = 20                                         ; weapon_table row size, the Ability index byte and the Item_Ammo maximum byte (weapons.py, weapon.s)
W_ABILITY  = 3
W_AMMO_MAX = 18
NONE       = $FF
T_MSG_X    = 17                                         ; the message line: x, y, width, message_frames (low byte, high byte)
T_MSG_Y    = 18
T_MSG_W    = 19
T_MSG_FR   = 20
FL_MSG     = $08
MS_NEW     = $01                                        ; hud_mst: a message was asked for, the time is up (clear), another element may have drawn over the message (redraw)
MS_CLEAR   = $02
MS_REDRAW  = $04
MS_COVER   = $08                                        ; after a clear: mark the covered elements dirty (a frame of its own)
MS_BUSY    = $10                                        ; a job (entries of MSG_SEG Tiles, one a frame) is running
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
_hud_mab:       .res 1                                  ; the Ability of the Special_Item that hud_sel_lookup found (not used here)
_hud_ss:        .res 1                                  ; the seconds that the cached bounds are for (hud_shi = 60 hud_ss)
_hud_shi:       .res 2
_hud_slow:      .res 1                                  ; set by hud_meter_key when it had to search the seconds (hud_ceil60)
_hud_mt:        .res 3                                  ; the digit Tiles of the meter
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
_ph_max_health: .res 1                                  ; the Player's maximum Health (decision 9): START_MAX_HEALTH from New Game (hud_new_game), the Health bar's scale
_hud_dirty:     .res 1
_hud_hp:        .res 1                                  ; the Health that the bar shows
.ifdef BOSS
_hud_bon:       .res 1                                  ; task 11.1 part F: 1 while the Boss bar is drawn (its value is boss_bar), 0 when the band holds the background there
.endif
_hud_mx:        .res 1                                  ; the maximum Health that the bar shows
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
_hud_ss:        .res 1                                  ; the seconds that the cached bounds are for (hud_shi = 60 hud_ss; hud_new_game sets hud_shi to 0: nothing cached)
_hud_shi:       .res 2
_hud_slow:      .res 1                                  ; set by hud_meter_key when it had to search the seconds (hud_ceil60)
_hud_mt:        .res 3                                  ; the digit Tiles of the meter
_hud_meter_lo:  .res 1                                  ; low byte of the PPU address of the meter's first Tile
_hud_fl:        .res 1                                  ; frames left of the Ammo_Warning flash (hud_warn_hook sets it to flash_frames)
_hud_fiv:       .res 1                                  ; frames left in the flash phase; 0 = the flash is not running
_hud_fph:       .res 1                                  ; the phase that is showing (0 normal_color, 1 highlight_color); the flash event flips it
_hud_fcur:      .res 1                                  ; the phase that palette 3 colour 1 holds (they differ only while a write waits for the ring)
_hud_thf:       .res 1                                  ; 1 while the Temporary_Weapon's remaining uses or seconds are at most flash_threshold (hud_thr_set)
_hud_ia:        .res 1                                  ; the Ability of the equipped Special_Item (NONE when the Main_Weapon or the Temporary_Weapon is equipped)
_hud_isel:      .res 1                                  ; the wpn_sel that hud_ia is for
_hud_mab:       .res 1                                  ; the Ability of the Special_Item that hud_sel_lookup found (for hud_msel)
_hud_im:        .res 2                                  ; the icons as drawn: the Abilities that show an icon (bit id & 7 of byte id >> 3), and the one that shows the highlight
_hud_ih:        .res 2
_hud_ihb:       .res 2                                  ; the bit of hud_ia in the mask
_hud_idf:       .res 2                                  ; the Abilities whose icon differs from what is drawn (hud_icon_find)
_hud_iy:        .res 1                                  ; the offset of the icon record being worked on
_hud_ii:        .res 1                                  ; icons left to look at
_hud_ist:       .res 1                                  ; the state of that icon: 0 blank, 1 normal, 2 highlight
_hud_it:        .res 1                                  ; the first Tile of the row being drawn
_hud_iw:        .res 1
_hud_ir:        .res 1                                  ; Tile rows left
_hud_ilo:       .res 1                                  ; the low byte of the address of the row being drawn
_hud_mst:       .res 1                                  ; the message line's work flags (MS_*): not 0 = hud_update calls code bank 6 in a frame that queued nothing else
_hud_mid:       .res 1                                  ; the message that hud_message asked for
_hud_msid:      .res 1                                  ; the message that shows
_hud_mon:       .res 1                                  ; the Tiles that the line covers: the string, or more when a shorter message replaced a longer one (0 = no message shows)
_hud_mtm:       .res 2                                  ; frames until the message is cleared (0 = no time running)
_hud_mps:       .res 1                                  ; the job: the next Tile, the end, the string length (0 = background only), the job (MS_NEW, MS_CLEAR, MS_REDRAW)
_hud_mnx:       .res 1
_hud_mln:       .res 1
_hud_mjk:       .res 1
_hud_msp:       .res 2                                  ; the job: the address of the string's first Tile, the low byte of the address of the line
_hud_mal:       .res 1
_hud_lx0:       .res 1                                  ; hud_msg_cover: the columns that the message covered (lx0 up to lx1 - 1) and its row
_hud_lx1:       .res 1
_hud_ly:        .res 1
_wpn_main:      .res 1                                  ; weapon.s: the Main_Weapon's weapon_table row (a stand-in of the Starting_State's main_weapon: hud_new_game passes row 0)
.endif
.ifdef ARENA
.segment "BANK6"
.else
.segment "TESTCODE"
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
    ldy #0
    cmp #0
    beq @z
    ldx _hud_table + T_BAR_SEG
    stx tmp4                                            ; (the segment size in the zero page: 3 cycles a pass instead of 4; part F gave back the cycles that the message line's tests take; X is not kept)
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
.ifdef ARENA
.segment "TESTCODE"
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
; hud_sel_lookup: A = wpn_sel (1 to 6): find the k-th Special_Item (the rows after the Main_Weapons, weapon.s first_special) and set hud_msel = k and hud_mam (see its variable).
hud_sel_lookup:
    sta _hud_msel
    sta tmp1                                            ; k
    lda #<(_weapon_table + 1)
    sta ptr1
    lda #>(_weapon_table + 1)
    sta ptr1 + 1
    ldx #0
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
    ldy #W_ABILITY
    lda (ptr1),y
    sta _hud_mab
    ldy #W_AMMO_MAX
    lda (ptr1),y
    beq @no
    lda #1
    .byte $2C                                           ; bit abs: skips the lda #0
@no:
    lda #0
    sta _hud_mam
    rts
; hud_meter_key: the kind and value of the Weapon_Meter now (R45.4) into hud_nk and hud_nv. The equipped Weapon is the selected Special_Item, else the Temporary_Weapon, else the Main_Weapon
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
    bne @inf                                            ; a Special_Item without Item_Ammo: infinity
    ldx _wpn_sel
    lda _wpn_ammo - 1,x
    ldx #KIND_AMMO
    bne @set
@tmp:
    lda _wpn_tmp_type
    cmp #NONE
    beq @inf
    lda _wpn_tmp_val + 1
    bmi @time                                           ; bit 15: a time limit
    beq @u
    lda #255                                            ; (more than 255 uses: the Build_Tool keeps max at most 255)
    bne @uset
@u: lda _wpn_tmp_val
@uset:
    ldx #KIND_USES
    bne @set
@inf:
    lda #0
    ldx #KIND_INF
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
.segment "BANK6"
.endif
; hud_meter_prep: the Tiles of hud_nk and hud_nv into hud_mt: the infinity Tile (meter tile + 10), or the digits without leading zeros (at least one; subtraction of 100 and 10, digit Tile = tile + digit).
; A = how many Tiles (1 to 3). Clobbers X, Y, tmp1, tmp2.
hud_meter_prep:
    lda _hud_table + T_MTR_TILE
    sta tmp1
    lda _hud_nk
    bne @num
    lda tmp1
    clc
    adc #10
    sta _hud_mt
    lda #1
    rts
@num:
    ldx #0                                              ; Tiles so far
    lda _hud_nv
    ldy #0
@h: cmp #100
    bcc @hd
    sbc #100                                            ; C set
    iny
    bcs @h                                              ; (always)
@hd:
    sta tmp2                                            ; below 100
    cpy #0
    beq @t
    tya
    clc
    adc tmp1
    sta _hud_mt
    inx
@t: lda tmp2
    ldy #0
@tl: cmp #10
    bcc @td
    sbc #10
    iny
    bcs @tl                                             ; (always)
@td:
    sta tmp2                                            ; the units
    cpy #0
    bne @wt
    cpx #0
    beq @u                                              ; no hundreds and no tens: only the units
@wt:
    tya
    clc
    adc tmp1
    sta _hud_mt,x
    inx
@u: lda tmp2
    clc
    adc tmp1
    sta _hud_mt,x
    inx
    txa
    rts
; The Weapon_Meter into the ring: the Tiles of hud_mt left aligned, the rest of the element's width the space Tile. C set when the ring had no room.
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
.segment "TESTCODE"                                       ; weapon.s (code bank 0) calls the hook: the fixed bank
.endif
; ---- the flash (part E)
; _hud_warn_hook: weapon.s calls it when it gives the Ammo_Warning (-D HUD): the flash (re)starts with the highlight colour (hud_fiv = 0 means "a phase begins", hud_fph = 0 so that the next phase is the highlight).
; Clobbers A.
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
.ifdef ARENA
.segment "BANK6"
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
; hud_thr_set: hud_thf = 1 when the Temporary_Weapon is at the flash threshold. Called when the Weapon_Meter's kind or value changed and, with the meter showing infinity or Item_Ammo, every frame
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
.segment "BANK6"
hud_bit:
    .byte $01, $02, $04, $08, $10, $20, $40, $80
; hud_isync: hud_isel = wpn_sel, hud_ia = the Ability of the equipped Special_Item (NONE for position 0 or an unknown row).
hud_isync:
    lda _wpn_sel
    sta _hud_isel
    beq @none
    cmp _hud_msel
    beq @c
    jsr hud_sel_lookup
@c: lda _hud_mam
    cmp #2
    bcs @none
    lda _hud_mab
    jmp @set
@none:
    lda #NONE
@set:
    sta _hud_ia
    lda #0                                              ; hud_ihb = the bit of that Ability in the mask (none for NONE)
    sta _hud_ihb
    sta _hud_ihb + 1
    lda _hud_ia
    cmp #16
    bcs @r
    pha
    and #7
    tax
    lda hud_bit,x
    sta tmp1
    pla
    lsr
    lsr
    lsr
    tax
    lda tmp1
    sta _hud_ihb,x
@r: rts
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
; hud_icon_state: Y = the icon's record offset (kept). Out: hud_ist and A = what the icon should show (0 blank, 1 normal, 2 highlight), tmp3, tmp4 as hud_icon_bit. Clobbers X.
hud_icon_state:
    jsr hud_icon_bit
    ldx tmp4
    lda _ability_mask,x
    and tmp3
    beq @r                                              ; not held: A = 0
    lda _hud_table + I_ID,y
    cmp _hud_ia
    beq @hi
    lda #1                                              ; another Ability (a Passive_Item's never is the equipped one): normal
    bne @r                                              ; (always)
@hi:
    lda #2
@r: sta _hud_ist
    rts
; hud_icon_shown: tmp3 = bit, tmp4 = byte -> A = the state that the icon is drawn in (0, 1, 2). Clobbers X.
hud_icon_shown:
    ldx tmp4
    lda _hud_im,x
    and tmp3
    beq @r
    lda _hud_ih,x
    and tmp3
    beq @one
    lda #2
    rts
@one:
    lda #1
@r: rts
; hud_icon_mark: hud_ist is drawn: set the bits of the Ability (tmp3, tmp4) in hud_im and hud_ih. Clobbers A, X, tmp1.
hud_icon_mark:
    ldx tmp4
    lda tmp3
    eor #$FF
    sta tmp1
    lda _hud_im,x
    and tmp1
    sta _hud_im,x
    lda _hud_ih,x
    and tmp1
    sta _hud_ih,x
    lda _hud_ist
    beq @r
    lda _hud_im,x
    ora tmp3
    sta _hud_im,x
    lda _hud_ist
    cmp #2
    bne @r
    lda _hud_ih,x
    ora tmp3
    sta _hud_ih,x
@r: rts
; hud_icon_find: the first icon whose drawn state differs from the one it should show. First the Abilities that differ as two bytes (held bits, and the highlight bit of the equipped Special_Item's Ability
; if it is held), then the icons in file order. C set: hud_iy = its record offset, hud_ist = the state it should show. C clear: none.
hud_icon_find:
    ldx #1
@d: lda _ability_mask,x
    eor _hud_im,x
    sta _hud_idf,x
    lda _hud_ihb,x
    and _ability_mask,x
    eor _hud_ih,x
    ora _hud_idf,x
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
; hud_icon_start: hud_ir = the Tile rows of the icon of hud_iy, hud_ilo = the low address of its first row, hud_it = the first Tile of the state hud_ist (the normal or the highlight graphic). Clobbers A, X, Y.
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
    ldx _hud_ist
    cpx #2
    bne @s
    lda _hud_table + I_HI,y
@s: sta _hud_it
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
; hud_icons_frame: the icons, in steps that each fit the HUD row of design 3.4 (no step queues more than one ring entry): (0) wpn_sel changed: the equipped Ability is looked up, (1) find the icon that differs
; (hud_ir = $FF), (2) start it and mark it as drawn, (3) one Tile row into the ring for each frame; a 2 by 2 icon takes two. The mark is made before the rows: an icon in progress is finished before the next
; one is looked for, and a change in the meantime shows as a difference at the next find. Out: A = 0 nothing differs (the icons are as they should be), 1 a row was queued (hud_cost = its units), 2 the ring
; had no room, 3 a step that queues nothing. hud_ir is the Tile rows left of the icon in progress (0 = none, $FF = found, not started).
hud_icons_frame:
    lda _wpn_sel
    cmp _hud_isel
    beq @s
    jsr hud_isync                                       ; the equipped Special_Item changed: the highlight moves (a frame of its own: the table look-up can take 250 cycles)
    lda #3
    rts
@s: lda _hud_ir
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
; hud_icons_all: every icon straight to the PPU (Room load, rendering off).
hud_icons_all:
    lda #0
    sta _hud_ir
    sta _hud_im
    sta _hud_im + 1
    sta _hud_ih
    sta _hud_ih + 1
    jsr hud_isync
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
; ---- the message line (part F), code bank 6. It uses the fixed bank's hud_open and the RAM and the hud table. A message is written as a job of entries of at most MSG_SEG Tiles, one entry a frame (each is one
; step of the HUD row of design 3.4: 14 Tiles in one entry cost 900 cycles with the bank switch, over the 800; the job is set up in a frame of its own and an entry of 10 Tiles is about 700): the Tiles of the string, then the background up to the end of what an older message covered; a clear is the
; same job with no string. hud_mps is the next Tile of the job, hud_mnx the end, hud_mln the length of the string (0 = background only), hud_mjk the job (MS_NEW, MS_CLEAR or MS_REDRAW).
MSG_SEG    = 10
; hud_msg_load: A = message id -> ptr1 = its first Tile, tmp3 = its length.
hud_msg_load:
    asl
    tax
    lda hud_msg_ptr,x
    sta ptr1
    lda hud_msg_ptr + 1,x
    sta ptr1 + 1
    ldy #0
    lda (ptr1),y
    sta tmp3
    inc ptr1
    bne @r
    inc ptr1 + 1
@r: rts
; hud_msg_addr: tmp2 = the low byte of the address of the line (y * 32 + x), Y = the high byte.
hud_msg_addr:
    lda _hud_table + T_MSG_Y
    asl
    asl
    asl
    asl
    asl
    clc
    adc _hud_table + T_MSG_X
    sta tmp2
    ldy #HUD_NT_HI
    rts
; hud_bg: A = a column -> A = the band's background Tile there, tmp4 = the value to XOR with it for the next column (row 2 is the space Tile, the other rows are the two stripe Tiles in turn). Keeps X and Y.
hud_bg:
    pha
    lda _hud_table + T_MSG_Y
    cmp #2
    beq @blank
    lda #1
    sta tmp4
    pla
    and #1
    clc
    adc #HUD_STRIPE_TILE
    rts
@blank:
    lda #0
    sta tmp4
    pla
    lda #0
    rts
; hud_msg_seg: the next entry of the job: the Tiles hud_mps up to MSG_SEG more (not past hud_mnx), the string Tiles first and the background after them. C set when the ring had no room (nothing changes).
; On success the entry's units are taken from hud_budget and hud_mps moves on.
hud_msg_seg:
    lda _hud_msp
    sta ptr1
    lda _hud_msp + 1
    sta ptr1 + 1                                        ; the string's Tiles (kept by the job's first frame)
    lda _hud_mnx
    sec
    sbc _hud_mps
    cmp #MSG_SEG + 1
    bcc @c
    lda #MSG_SEG
@c: sta tmp1                                            ; the Tiles of this entry
    lda _hud_mal
    clc
    adc _hud_mps
    sta tmp2                                            ; (the line is inside one Tile row: no carry)
    ldy #HUD_NT_HI
    lda tmp1
    jsr hud_open
    bcs @r
    lda #0
    sta _hud_lx1                                        ; the string Tiles of this entry
    lda _hud_mps
    cmp _hud_mln
    bcs @bg
    lda _hud_mln
    sec
    sbc _hud_mps
    cmp tmp1
    bcc @m
    lda tmp1
@m: sta _hud_lx1
    clc
    adc _hud_mps
    sta tmp2                                            ; the end of the string Tiles of this entry
    ldy _hud_mps
@s: lda (ptr1),y
    sta _ppu_buf,x
    RINC
    iny
    cpy tmp2
    bne @s
@bg:
    lda tmp1
    sec
    sbc _hud_lx1
    beq @pub
    sta tmp2                                            ; the Tiles of background
    lda _hud_table + T_MSG_X
    clc
    adc _hud_mps
    clc
    adc _hud_lx1
    jsr hud_bg
    ldy tmp2
@p: sta _ppu_buf,x
    RINC
    eor tmp4
    dey
    bne @p
@pub:
    stx _ppu_tail
    lda _hud_budget
    sec
    sbc _hud_cost
    sta _hud_budget
    lda _hud_mps
    clc
    adc tmp1
    sta _hud_mps
    clc
@r: rts
; hud_ovl: A = the width and X = the first column of an element: C set when its columns share one with the columns of the message (hud_lx0 to hud_lx1 - 1). Keeps Y.
hud_ovl:
    stx tmp1
    clc
    adc tmp1
    cmp _hud_lx0
    beq @no
    bcc @no                                             ; the element ends at or before the message
    lda tmp1
    cmp _hud_lx1
    bcs @no                                             ; it starts at or after the end
    sec
    rts
@no:
    clc
    rts
; hud_msg_cover: the message was cleared: mark the elements that its Tiles covered as dirty so that the HUD draws them again (decision 12). The bar and the meter by their bit and by
; changing what they hold as drawn (the bar's maximum Health, the meter's kind), so that the redraw does not find "nothing changed"; an icon by its drawn bit (it differs from the Ability_Mask).
hud_msg_cover:
    lda _hud_table + T_MSG_X
    sta _hud_lx0
    clc
    adc _hud_mon
    sta _hud_lx1
    lda _hud_table + T_MSG_Y
    sta _hud_ly
    lda _hud_table + T_FLAGS
    and #FL_BAR
    beq @meter
    lda _hud_table + T_BAR_Y
    cmp _hud_ly
    bne @meter
    ldx _hud_table + T_BAR_X
    lda _hud_table + T_BAR_W
    jsr hud_ovl
    bcc @meter
    lda _ph_max_health
    eor #$FF
    sta _hud_mx                                         ; the bar as drawn has another maximum: the whole bar is sent
    lda _hud_dirty
    ora #HUD_D_HEALTH
    sta _hud_dirty
@meter:
    lda _hud_table + T_FLAGS
    and #FL_METER
    beq @icons
    lda _hud_table + T_MTR_Y
    cmp _hud_ly
    bne @icons
    ldx _hud_table + T_MTR_X
    lda _hud_table + T_MTR_W
    jsr hud_ovl
    bcc @icons
    lda #NONE
    sta _hud_mk                                         ; the meter as drawn has no such kind: it is sent
    lda _hud_dirty
    ora #HUD_D_METER
    sta _hud_dirty
@icons:
    lda _hud_table + T_ICONS
    beq @done
    sta _hud_ii
    ldy #T_ICON0
@il:
    lda _hud_ly
    cmp _hud_table + I_Y,y
    bcc @next                                           ; the line is above the icon
    lda _hud_table + I_Y,y
    clc
    adc _hud_table + I_H,y
    cmp _hud_ly
    beq @next
    bcc @next                                           ; the line is below it
    ldx _hud_table + I_X,y
    lda _hud_table + I_W,y
    jsr hud_ovl
    bcc @next
    ldx #1                                              ; an icon was covered: every icon is drawn again (the drawn state is made the opposite of the Ability_Mask, so all differ; an icon that
@fl:                                                    ; the line did not cover is drawn the same as it was)
    lda _ability_mask,x
    eor #$FF
    sta _hud_im,x
    dex
    bpl @fl
    lda _hud_dirty
    ora #HUD_D_ICONS
    sta _hud_dirty
    rts
@next:
    tya
    clc
    adc #ICON_BYTES
    tay
    dec _hud_ii
    bne @il
@done:
    rts
; hud_msg_frame: the message line's work for one frame (hud_update calls it first when hud_mst is not 0: a job runs on, or no element is dirty). Out: A = 1 when the frame is spent (an entry was queued, or the
; covered elements were marked), 0 when it was not (the other elements go on). Priority for a new job: a new message, the clear, the cover step after a clear, the redraw.
_hud_msg_frame:
hud_msg_frame:
    lda _hud_mst
    and #MS_BUSY
    beq @nb
    jmp @seg                                            ; a job runs on (the usual call)
@nb:
    lda _hud_table + T_FLAGS
    and #FL_MSG
    bne @has
    sta _hud_mst                                        ; hud.yaml has no message_line: nothing to show
    rts
@has:
    lda _hud_mst
    and #MS_NEW
    bne @new
    lda _hud_mst
    and #MS_CLEAR
    beq @nc0
    jmp @clear
@nc0:
    lda _hud_mst
    and #MS_COVER
    beq @nc
    jmp @cover
@nc:
    lda _hud_mon                                        ; only a redraw is left
    bne @rd
    jmp @drop
@rd:
    lda _hud_msid
    jsr hud_msg_load
    lda tmp3
    sta _hud_mln
    sta _hud_mnx
    lda #MS_REDRAW
    bne @start                                          ; (always)
@new:
    lda _hud_mst
    and #<~MS_NEW
    sta _hud_mst                                        ; asked for: a message that comes in the next frames sets it again
    lda _hud_mid
    cmp hud_msg_count
    bcc @ok
    jmp @none                                           ; no such message
@ok:
    sta _hud_msid
    jsr hud_msg_load
    lda tmp3
    sta _hud_mln
    cmp _hud_mon                                        ; the Tiles to write: the string, or as many as the older message covered if that is more
    bcs @n
    lda _hud_mon
@n: sta _hud_mnx
    sta _hud_mon                                        ; the line covers that many from now on
    lda #MS_NEW
    bne @start                                          ; (always)
@clear:
    lda _hud_mon
    bne @cl
    jmp @drop                                           ; nothing shows
@cl:
    sta _hud_mnx
    lda #0
    sta _hud_mln
    lda #MS_CLEAR
@start:
    sta _hud_mjk
    lda ptr1
    sta _hud_msp
    lda ptr1 + 1
    sta _hud_msp + 1                                    ; (hud_msg_load's pointer; for a clear it is not read)
    jsr hud_msg_addr
    lda tmp2
    sta _hud_mal
    lda #0
    sta _hud_mps
    lda _hud_mst
    ora #MS_BUSY
    sta _hud_mst
    jmp @spent                                          ; the job is set up in a frame of its own (no entry: that is the longest step); its entries follow, one a frame
@seg:
    jsr hud_msg_seg
    bcs @none                                           ; the ring was full: the job goes on in a later frame
    lda _hud_mps
    cmp _hud_mnx
    bcc @spent
    lda _hud_mst                                        ; the job is done
    and #<~MS_BUSY
    sta _hud_mst
    lda _hud_mjk
    cmp #MS_CLEAR
    beq @cleared
    cmp #MS_NEW
    bne @redrawn
    lda _hud_mst
    and #<~(MS_CLEAR | MS_REDRAW | MS_COVER)           ; a clear that waited and a cover step are for the older message; the time of this one starts now
    sta _hud_mst
    lda _hud_table + T_MSG_FR                           ; the time: message_frames frames from this frame (the last entry), the first entry of the clear is queued that many frames later: the countdown
    sec                                                 ; is one short because the clear job is set up in a frame of its own first
    sbc #1
    sta _hud_mtm
    lda _hud_table + T_MSG_FR + 1
    sbc #0
    sta _hud_mtm + 1
    jmp @spent
@cleared:
    lda _hud_mst
    and #<~(MS_CLEAR | MS_REDRAW)
    ora #MS_COVER                                       ; the elements are marked in the next frame
    sta _hud_mst
    bne @spent                                          ; (always)
@redrawn:
    lda _hud_mst
    and #<~MS_REDRAW
    sta _hud_mst
@spent:
    lda #1
    rts
@cover:
    jsr hud_msg_cover
    lda #0
    sta _hud_mon
    sta _hud_mst
    beq @spent2                                         ; (always)
@drop:
    lda _hud_mst
    and #<~(MS_CLEAR | MS_REDRAW | MS_COVER)
    sta _hud_mst
@none:
    lda #0
    rts
@spent2:
    lda #1
    rts
; hud_msg_all: the shown message again, straight to the PPU (Room load, rendering off): the Room load wrote the band over it. Not when it is being cleared.
hud_msg_all:
    lda _hud_mon
    beq @r
    lda _hud_mst
    and #MS_COVER
    bne @r
    lda _hud_mst
    and #MS_BUSY
    beq @d
    lda _hud_mjk
    cmp #MS_CLEAR
    beq @r
@d: lda _hud_msid
    jsr hud_msg_load
    jsr hud_msg_addr
    lda #HUD_NT_HI
    sta PPU_ADDR
    lda tmp2
    sta PPU_ADDR
    ldy #0
@l: lda (ptr1),y
    sta PPU_DATA
    iny
    cpy tmp3
    bne @l
@r: rts
.endif
.ifdef ARENA
.segment "BANK6"
.else
.segment "TESTCODE"
.endif
; hud_bank6: call the bank 6 routine in A (low byte) and X (high byte)... no: the target is hud_bank6_target; returns its A in A (flags set). Switches the $8000 window to bank 6 and back (the NMI restores the window from _bank_r6).
.macro HUD_BANK6 target
    lda _bank_r6
    pha
    lda #6
    jsr mmc3_set_r6
    jsr target
    tay                                                 ; (mmc3_set_r6 keeps X and Y)
    pla
    jsr mmc3_set_r6
    tya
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
    lda _hud_dirty                                      ; as the --hud ROM: an element or the flash is dirty, or the weapon is not the Main_Weapon showing infinity: the meter code looks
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
.ifdef BOSS
    jsr hud_boss_mark                                   ; task 11.1 part F: HUD_D_BOSS when the Boss bar differs from the Boss_Slot
.endif
    lda _hud_dirty
    beq @quiet
    cmp #HUD_D_FLASH
    bne hud_hook_flash                                  ; an element is dirty: it goes first (a frame with an element costs 2 cycles for this test)
    lda _hud_mst                                        ; only the flash runs: a message may start
    beq hud_hook_flash
    bne @msg                                            ; (always)
@quiet:                                                 ; the message line (part F): nothing is dirty. A job that runs, or a new one, is a frame of its own (an entry is the longest step: the frame ends after it)
    lda _hud_mst
    beq @steady
@msg:
    HUD_BANK6 hud_msg_frame
    beq @after
    lda _hud_fiv                                        ; the frame belongs to the message: a flash phase that runs goes on counting (its event waits for the next frame if it ends now)
    beq @nf
    dec _hud_fiv
@nf:
    lda #HUD_FRAME_UNITS
    sec
    sbc _hud_budget
    sta _hud_units
    jmp hud_msg_tick                                    ; (no redraw request: this frame's entry is the message itself)
@after:
    lda _hud_dirty                                      ; (the message line did nothing: the frame goes on as it would have)
    bne hud_hook_flash
@steady:
    lda _wpn_sel                                        ; nothing is dirty: the steady frame is over when the Main_Weapon is equipped and the meter shows infinity (the Weapon_Meter's own test, below, is for the rest)
    ora _hud_isel                                       ; (and the icons show no highlight)
    bne hud_hook_flash
    lda _wpn_tmp_type
    cmp #NONE
    bne hud_hook_flash
    lda _hud_mk
    ora _hud_mv
    bne hud_hook_flash
    jmp _hud_update_done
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
    jsr hud_flash_event
    bcs hud_hook_health                                 ; the ring was full: the event comes again next frame
    lda _hud_cost
    beq hud_hook_health
    lda _hud_budget
    sec
    sbc _hud_cost                                       ; the 7 units of the entry
    sta _hud_budget
    lda #NONE                                           ; (marks the entry as the palette write for the message line's test at the end of the frame: it does not draw over a message, so no redraw request)
    sta _hud_cost
    jmp _hud_update_done
.ifdef ARENA
hud_hook_health:                                        ; (no Health bar in the arena) the meter looks and draws only in the frames with playtest_frames & 3 = 0, the frame of the old weapon field's look (the
    lda _playtest_frames                                ; spawn frame has another phase, decision 15 of combat-10-7.md: no new lag, decisions 17 and 38); the flash above counts every frame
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
; the Main_Weapon is equipped, infinity is shown and nothing waits: a few loads and compares. Otherwise hud_meter_key makes the kind and value, and the bit is set when they differ from what is shown.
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
    lda _hud_nk                                         ; (part E) the meter shows infinity or Item_Ammo with a Temporary_Weapon in the bag: its threshold is tested every frame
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
; hooks, in this order (later parts): Boss bar (HUD_D_BOSS, task 11.1)
; the item icons (part E; HUD_D_ICONS): one Tile row of one icon a frame (hud_icons_frame, bank 6)
hud_hook_icons:
    lda _hud_table + T_ICONS
    beq @icons_done
    lda _hud_dirty
    and #HUD_D_ICONS
    bne @go
    lda _wpn_sel
    cmp _hud_isel
    beq @icons_done                                     ; nothing changed
    lda _hud_dirty                                      ; the equipped Special_Item changed: the highlight moves
    ora #HUD_D_ICONS
    sta _hud_dirty
@go:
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
_hud_update_done:
    lda #HUD_FRAME_UNITS
    sec
    sbc _hud_budget
    sta _hud_units
.ifdef ARENA
_hud_update_end:
    rts
.else
; the message line (part F, see the top of the file). A frame with no message that shows or waits ends here after 11 cycles. Otherwise: a frame in which an element queued data while a message shows asks for a
; redraw (the element may have drawn over the message), and the countdown of the message time runs (it ends in MS_CLEAR; the job itself is in hud_update's head).
    lda _hud_mon
    ora _hud_mst
    beq _hud_update_end
    lda _hud_units
    beq hud_msg_tick
    lda _hud_mon
    beq hud_msg_tick
    lda _hud_cost
    cmp #NONE
    beq hud_msg_tick                                    ; (the flash's palette write)
    lda #MS_REDRAW
    ora _hud_mst
    sta _hud_mst
hud_msg_tick:
    lda _hud_mtm
    ora _hud_mtm + 1
    beq _hud_update_end
    lda _hud_mtm
    bne @lo
    dec _hud_mtm + 1
@lo:
    dec _hud_mtm
    lda _hud_mtm
    ora _hud_mtm + 1
    bne _hud_update_end
    lda #MS_CLEAR
    ora _hud_mst
    sta _hud_mst
_hud_update_end:
    rts
.endif
.ifndef ARENA
; void __fastcall__ hud_message(unsigned char id): show message id of hud_msgs.s (text.yaml hud_messages) in the HUD_Message_Line; a newer message replaces the one that shows.
_hud_message:
    sta _hud_mid
    lda #MS_NEW
    ora _hud_mst
    sta _hud_mst
    rts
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
.segment "BANK6"
hud_boss_ring:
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
    lda #0
    rts
.segment "TESTCODE"
.endif
_hud_draw_all:
    jsr hud_pos_cache
    lda _hud_table + T_FLAGS
    and #FL_BAR
    beq @meter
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
    beq @done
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
@done:
    lda _hud_table + T_ICONS                            ; the item icons (part E)
    beq @idone
    HUD_BANK6 hud_icons_all
@idone:
    lda _hud_mon                                        ; a message that shows is drawn again over the band (part F)
    beq @mdone
    HUD_BANK6 hud_msg_all
@mdone:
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
; Stand-ins that weapon.s imports and the --hud ROM has no code for (the arena has proj.s; the HUD demo shoots no projectiles): no live Player projectile, no full pool.
_proj_active:
_proj_full:
    lda #0
    tax
    rts

.endif
