; The Enemy stand-ins of the arena in assembler (task 10.7 part D3, lever 1; the C version of part D1 cost 7,900 to 9,600 cycles with 5 live Enemies, this one about 1,300). Built only with -D ARENA,
; code bank 6 (the $8000 window, like arena_draw.c and spawn.s), no RAM of its own, nothing of the Engine changed.
;
; void enemy_draw(void): once per gameplay frame after enemy_frame (tour.c). Two solid 8 by 8 tiles (tile 1, palette 1; fix pass H1: the Enemy is 1 by 2 Tiles) one above the other from the top left of the hitbox of every entry of the Enemy_Pool that is
; not free (any Lifecycle_State), OAM entries 24 to 39: entry i of the pool uses OAM entries 24 + 2i and 25 + 2i (5 Enemies use 24 to 33). The hitbox is the row's (enemy_table, through the row address table enemy_row_lo/hi of
; combat.s): y = Enemy y + ER_OY; facing right x = Enemy x + ER_OX, facing left (EF_LEFT) x = Enemy x - (ER_OX + ER_W) (mirrored about the origin, enemy.h); ER_OX and ER_OY are signed bytes.
; The Camera is rl_cam along the Scroll_Axis (rl_type 2 = Vertical_Scrolling). All arithmetic is 16 bit unsigned as in arena_draw.c: x - Camera above 248 or y - Camera above 200 (a result
; of 256 or more, also a negative one wrapped) is off the screen and the entry is hidden (OAM Y $FF), as is a free entry and the entries behind the pool (up to entry 39).
; Scratch (the cc65 zero page, free between two C statements): ptr1 the row, ptr2 Camera x, ptr3 Camera y, ptr4+0 the OAM y of the entry being drawn, ptr4+1 its OAM offset;
; tmp1 the row byte, tmp2 and tmp3 the 16 bit coordinate (hi, lo), sreg the 16 bit x offset of a left-facing Enemy.
.export _hud_send, _hud_state, _hud_hp, _hud_velocity, _hud_digits3, _hud_weapon_name, _hud_weapon_count, _pt_draw_hud, _enemy_draw, _swing_draw, _box_oam, _box_style_oam, _pt_draw_box_at, _grapple_draw
.import _box_n, _box_dx, _box_dy, _box_style, _ph_hbx, _ph_hby, _ph_hbw, _ph_hbh, _ph_flags, _ph_state, _ph_inv, _playtest_frames, incsp4
.importzp sp
.import popax, popa
.import _hud_line, _state_names, _hud_cfg, _hw_no_ammo, _weapon_names, _hud_first, _hud_all, _hud_next, _hud_sent_state, _hud_sent_hp, _hud_sent_vy
.import _ph_paused, _ph_state, _ph_health, _ph_vy, _wpn_warn, _wpn_sel, _wpn_tmp_type, _wpn_tmp_val, _wpn_ammo, _weapon_table, _wpn_seconds, _call_bank
.import _temp_weapon_table, _wpn_swing_phase, _wpn_fire_id, _ph_x, _ph_y
.importzp _ppu_head, _ppu_tail
.import _ppu_buf
.import _enemy_state, _enemy_def, _enemy_xl, _enemy_xyhi, _enemy_yl, _enemy_flags, _enemy_row_lo, _enemy_row_hi, _enemy_pool_size, _rl_type, _rl_cam, _oam_buf, _rl_blob
.importzp ptr1, ptr2, ptr3, ptr4, tmp1, tmp2, tmp3, tmp4, sreg, regsave
ER_W         = 4
ER_OX        = 6
ER_OY        = 7
EF_LEFT      = $01
AD_FIRST     = 24
AD_COUNT     = 16
AD_TOP       = 31                                   ; OAM Y of Room pixel row 0
AD_TILE      = 1
AD_BAR_TILE  = 6                                    ; chr.s, ARENA: the top 4 rows filled; the Swing of a Melee_Hitbox of height 4 or less (engine fix list item 4)
AD_ATTR      = 1
RL_VERTICAL  = 2
AD_SWING_FIRST = 40
AD_SWING_LAST  = 47
AD_SWING_ATTR  = 3
.ifdef ARENA
.segment "BANK6"
_enemy_draw:
    lda #0
    sta ptr2
    sta ptr2+1
    sta ptr3
    sta ptr3+1
    lda _rl_type
    cmp #RL_VERTICAL
    beq @vertical
    lda _rl_cam
    sta ptr2
    lda _rl_cam+1
    sta ptr2+1
    jmp @start
@vertical:
    lda _rl_cam
    sta ptr3
    lda _rl_cam+1
    sta ptr3+1
@start:
    ldx #0
    lda #(AD_FIRST * 4)
    sta ptr4+1
@next:
    cpx _enemy_pool_size
    bcc @in
    jmp @rest
@in:
    lda _enemy_state,x
    bne @h1
    jmp @hide
@h1:
    ldy _enemy_def,x
    lda _enemy_row_lo,y
    sta ptr1
    lda _enemy_row_hi,y
    sta ptr1+1
    ; ---- y = Enemy y + ER_OY - Camera y
    ldy #ER_OY
    lda (ptr1),y
    sta tmp1
    lda _enemy_xyhi,x
    lsr a
    lsr a
    lsr a
    lsr a
    sta tmp2
    lda _enemy_yl,x
    clc
    adc tmp1
    sta tmp3
    lda tmp2
    adc #0                                          ; C is clear afterwards (a 12 bit coordinate)
    ldy tmp1
    bpl @ypos
    sbc #0                                          ; a negative offset: the high byte falls by 1 (C clear)
@ypos:
    sta tmp2
    lda tmp3
    sec
    sbc ptr3
    sta tmp3
    lda tmp2
    sbc ptr3+1
    beq @h2                                       ; 256 or more, or negative: off the screen
    jmp @hide
@h2:
    lda tmp3
    cmp #201
    bcc @h3
    jmp @hide
@h3:
    adc #AD_TOP                                     ; C is clear
    sta ptr4                                        ; OAM y
    ; ---- x
    ldy #ER_OX
    lda (ptr1),y
    sta tmp1
    lda _enemy_xyhi,x
    and #$0F
    sta tmp2
    lda _enemy_flags,x
    and #EF_LEFT
    bne @left
    lda _enemy_xl,x                                 ; facing right: Enemy x + ER_OX
    clc
    adc tmp1
    sta tmp3
    lda tmp2
    adc #0
    ldy tmp1
    bpl @xr
    sbc #0
@xr:
    sta tmp2
    jmp @cam
@left:
    ldy #ER_W                                       ; facing left: Enemy x - (ER_OX + ER_W)
    lda (ptr1),y
    clc
    adc tmp1
    sta sreg
    lda #0
    adc #0
    ldy tmp1
    bpl @tp
    sbc #0
@tp:
    sta sreg+1
    lda _enemy_xl,x
    sec
    sbc sreg
    sta tmp3
    lda tmp2
    sbc sreg+1
    sta tmp2
@cam:
    lda tmp3
    sec
    sbc ptr2
    sta tmp3
    lda tmp2
    sbc ptr2+1
    beq @h4
    jmp @hide
@h4:
    lda tmp3
    cmp #249
    bcc @h5
    jmp @hide
@h5:
    ldy ptr4+1                                      ; the two entries: y, tile, attribute, x (the top one, then the one 8 lines below)
    lda ptr4
    sta _oam_buf,y
    sta _oam_buf+4,y
    lda #AD_TILE
    sta _oam_buf+1,y
    sta _oam_buf+5,y
    lda #AD_ATTR
    sta _oam_buf+2,y
    sta _oam_buf+6,y
    lda tmp3
    sta _oam_buf+3,y
    sta _oam_buf+7,y
    lda ptr4
    clc
    adc #8
    bcc @low
    lda #$FF                                        ; the lower entry is below the screen
@low:
    sta _oam_buf+4,y
    jmp @advance
@hide:
    ldy ptr4+1
    lda #$FF
    sta _oam_buf,y
    sta _oam_buf+4,y
@advance:
    lda ptr4+1
    clc
    adc #8
    sta ptr4+1
    inx
    jmp @next
@rest:                                              ; the entries without a pool entry behind them (up to OAM entry 39)
    ldy ptr4+1
    cpy #((AD_FIRST + AD_COUNT) * 4)
    bcs @done
    lda #$FF
    sta _oam_buf,y
    tya
    clc
    adc #4
    sta ptr4+1
    bne @rest
@done:
    rts
; unsigned char __fastcall__ swing_draw(unsigned char after) (task 10.8 part 4: the C function of arena_draw.c and its tile loop swing_tiles in one assembler routine; the same OAM bytes). After pickup_frame:
; while the Swing is in its active phase, and for as many frames again afterwards (`after`, the frames still to draw after the active phase, kept by tour_run and returned), the Melee_Hitbox is covered
; with 8 by 8 tiles. Not in the active phase: nothing (and 0 returned) when after is 0, a new Swing starts (SW_STARTUP) or the Player is dead; else after counts down unless paused. In the active
; phase after = the row's active frames. The box (the weapon row through row_ptr's rule, weapon.s: weapon_table + 1 + 20 id, or temp_weapon_table + 1 + 21 (id - count)): its center x is the
; Player_Hitbox's center plus the row's s8 x offset (facing right), or minus the offset and the width (facing left); y is the hitbox center plus the s8 y offset. All 16 bit, wrapping.
; The tiles (tile 1, or the bar tile 6 for a box of height 4 or less; palette 3) go row by row from the top, each in the highest of the OAM entries 40 to 47 whose Y is still $FF (the pickups hide the
; ones they do not use); the last tile of a row or a column ends at the edge of the box (offset w - 8, h - 8, or 0 for a box of 8 or less). A tile whose x or y minus the Camera (rl_cam along the
; Scroll_Axis) is above 248 or 200 (16 bit unsigned) is hidden and still uses its entry. The loop ends when the box is covered or no entry is free.
; Zero page: tmp4 after; tmp1 w, tmp2 h; ptr1 the box x minus the Camera x, ptr2 its y minus the Camera y (16 bit); ptr3+0 the row offset, ptr3+1 the column offset; ptr4+0 the OAM y of the row
; ($FF: off the screen), ptr4+1 the OAM offset of the entry to try next; tmp3 the tile; sreg the s8 y offset, sreg+1 the s8 x offset; regsave the clamped column offset.
AD_SW_STARTUP = 1
AD_SW_ACTIVE  = 2
AD_PH_DEAD    = 6                                   ; physics.h PH_ST_DEAD
AD_FACING_LEFT = $02                                ; physics.h PH_FACING_LEFT
AD_ROW_W      = 8                                   ; weapon row: Melee_Hitbox width, height, s8 x and y offsets, active frames (weapons.py)
AD_ROW_ACTIVE = 13
; arow: ptr1 = the table row of Weapon id A (weapon.s row_ptr). Clobbers A, Y, tmp1, tmp2.
arow:
    cmp _weapon_table
    bcs @temp
    jsr amul20
    lda ptr1
    clc
    adc #<(_weapon_table + 1)
    sta ptr1
    lda ptr1+1
    adc #>(_weapon_table + 1)
    sta ptr1+1
    rts
@temp:
    sbc _weapon_table                               ; C set
    sta tmp2
    jsr amul20
    lda ptr1
    clc
    adc tmp2
    sta ptr1
    bcc :+
    inc ptr1+1
:   lda ptr1                                        ; 21 n
    clc
    adc #<(_temp_weapon_table + 1)
    sta ptr1
    lda ptr1+1
    adc #>(_temp_weapon_table + 1)
    sta ptr1+1
    rts
; amul20: ptr1 = 20 A (16 bit). Clobbers A, Y, tmp1.
amul20:
    ldy #0
    sty ptr1+1
    asl a
    rol ptr1+1
    asl a
    rol ptr1+1                                      ; 4 n
    sta ptr1
    ldy ptr1+1
    sty tmp1
    asl a
    rol ptr1+1
    asl a
    rol ptr1+1                                      ; 16 n
    clc
    adc ptr1
    sta ptr1
    lda ptr1+1
    adc tmp1
    sta ptr1+1
    rts
sw_none:
    lda #0
    tax
    rts
_swing_draw:
    sta tmp4
    lda _wpn_swing_phase
    cmp #AD_SW_ACTIVE
    beq @row
    ldx tmp4
    beq sw_none                                     ; nothing to draw (the common case, kept short)
    cmp #AD_SW_STARTUP
    beq sw_none                                     ; a new Swing starts
    lda _ph_state
    cmp #AD_PH_DEAD
    beq sw_none
    lda _ph_paused
    bne @row                                        ; a pause holds the frame count
    dec tmp4
@row:
    lda _wpn_fire_id
    jsr arow
    lda _wpn_swing_phase
    cmp #AD_SW_ACTIVE
    bne :+
    ldy #AD_ROW_ACTIVE
    lda (ptr1),y
    sta tmp4                                        ; drawn as many frames again after the active phase
:   ldy #AD_ROW_W
    lda (ptr1),y
    sta tmp1
    iny
    lda (ptr1),y
    sta tmp2
    iny
    lda (ptr1),y
    sta sreg+1                                      ; s8 x offset
    iny
    lda (ptr1),y
    sta sreg                                        ; s8 y offset
    lda _ph_hbw                                     ; x: the Player_Position + ph_hbx + ph_hbw / 2
    lsr a
    clc
    adc _ph_hbx
    sta ptr1
    lda #0
    rol a
    sta ptr1+1
    lda ptr1
    clc
    adc _ph_x+1
    sta ptr1
    lda ptr1+1
    adc _ph_x+2
    sta ptr1+1
    lda sreg+1                                      ; X = the sign extension of the x offset
    asl a
    ldx #0
    bcc :+
    dex
:   lda _ph_flags
    and #AD_FACING_LEFT
    beq @right
    lda ptr1                                        ; facing left: - offset - w
    sec
    sbc sreg+1
    sta ptr1
    stx ptr4
    lda ptr1+1
    sbc ptr4
    sta ptr1+1
    lda ptr1
    sec
    sbc tmp1
    sta ptr1
    bcs @xdone
    dec ptr1+1
    jmp @xdone
@right:
    lda ptr1
    clc
    adc sreg+1
    sta ptr1
    txa
    adc ptr1+1
    sta ptr1+1
@xdone:
    lda _ph_hbh                                     ; y: the Player_Position + ph_hby + ph_hbh / 2 + the y offset
    lsr a
    clc
    adc _ph_hby
    sta ptr2
    lda #0
    rol a
    sta ptr2+1
    lda ptr2
    clc
    adc _ph_y+1
    sta ptr2
    lda ptr2+1
    adc _ph_y+2
    sta ptr2+1
    lda sreg
    asl a
    ldx #0
    bcc :+
    dex
:   lda sreg
    clc
    adc ptr2
    sta ptr2
    txa
    adc ptr2+1
    sta ptr2+1
    lda _rl_type                                    ; minus the Camera along the Scroll_Axis
    cmp #RL_VERTICAL
    beq @vert
    lda ptr1
    sec
    sbc _rl_cam
    sta ptr1
    lda ptr1+1
    sbc _rl_cam+1
    sta ptr1+1
    jmp @tile
@vert:
    lda ptr2
    sec
    sbc _rl_cam
    sta ptr2
    lda ptr2+1
    sbc _rl_cam+1
    sta ptr2+1
@tile:
    lda tmp2                                        ; h <= 4: the thin bar Tile, else the solid one
    cmp #5
    lda #AD_TILE
    bcs :+
    lda #AD_BAR_TILE
:   sta tmp3
    lda #(AD_SWING_LAST * 4)
    sta ptr4+1
    lda #0
    sta ptr3
@rows:
    lda ptr3                                        ; the row offset is a multiple of 8 below h
    cmp tmp2
    bcc :+
    jmp @ret
:
    adc #8                                          ; C clear
    bcs @rclamp
    cmp tmp2
    beq @rplain
    bcs @rclamp
@rplain:
    lda ptr3
    jmp @rset
@rclamp:
    lda tmp2
    cmp #9
    bcc @rzero
    sbc #8
    jmp @rset
@rzero:
    lda #0
@rset:
    clc                                             ; the row's y on the screen: y + offset (16 bit)
    adc ptr2
    tay
    lda ptr2+1
    adc #0
    bne @rowoff
    cpy #201
    bcs @rowoff
    tya
    adc #AD_TOP                                     ; C clear
    sta ptr4
    jmp @cols
@rowoff:
    lda #$FF
    sta ptr4
@cols:
    lda #0
    sta ptr3+1
@col:
    lda ptr3+1
    cmp tmp1
    bcs @nextrow
    adc #8                                          ; C clear
    bcs @cclamp
    cmp tmp1
    beq @cplain
    bcs @cclamp
@cplain:
    lda ptr3+1
    jmp @cset
@cclamp:
    lda tmp1
    cmp #9
    bcc @czero
    sbc #8
    jmp @cset
@czero:
    lda #0
@cset:
    sta regsave
    ldy ptr4+1                                      ; the highest free entry from here down
@find:
    cpy #(AD_SWING_FIRST * 4)
    bcs :+
    jmp @ret                                        ; no entry left
:   lda _oam_buf,y
    cmp #$FF
    beq @got
    dey
    dey
    dey
    dey
    jmp @find
@got:
    tya
    sec
    sbc #4
    sta ptr4+1                                      ; the next entry
    ldx ptr4
    cpx #$FF
    beq @nextcol                                    ; the row is off the screen: the entry stays hidden ($FF)
    lda regsave                                     ; x + offset (16 bit)
    clc
    adc ptr1
    sta regsave
    lda ptr1+1
    adc #0
    bne @nextcol
    lda regsave
    cmp #249
    bcs @nextcol
    sta _oam_buf+3,y
    txa
    sta _oam_buf,y
    lda tmp3
    sta _oam_buf+1,y
    lda #AD_SWING_ATTR
    sta _oam_buf+2,y
@nextcol:
    lda ptr3+1
    clc
    adc #8
    sta ptr3+1
    bcs @nextrow
    jmp @col
@nextrow:
    lda ptr3
    clc
    adc #8
    sta ptr3
    bcs @ret
    jmp @rows
@ret:
    lda tmp4
    ldx #0
    rts
; ---- The Player's stand-in box of playtest.c (pt_draw_box_at and box_restyle, arena only): the loops in assembler. OAM entries 0 to box_n - 1.
; void __fastcall__ box_oam(unsigned int xy): A = bx, X = by, or X = $FF for a hidden box. Entry n: Y = by + box_dy[n] (or $FF), X = bx + box_dx[n]. Clobbers tmp1, tmp2, Y.
_box_oam:
    sta tmp1
    stx tmp2
    ldx #0
    ldy #0
@b:
    cpx _box_n
    bcs @bdone
    lda tmp2
    cmp #$FF
    beq @bhide
    clc
    adc _box_dy,x
    bcc @by                                         ; (by + dy stays below 256 for a box inside the Playfield)
@bhide:
    lda #$FF
@by:
    sta _oam_buf,y
    lda tmp1
    clc
    adc _box_dx,x
    sta _oam_buf+3,y
    iny
    iny
    iny
    iny
    inx
    bne @b
@bdone:
    rts
; void __fastcall__ box_style_oam(unsigned int attr_left): A = the palette attribute, X = 1 when facing left. Every entry: tile 1 (body), the attribute; then the eye entry (entry 1 when facing
; left and the box is more than one Sprite wide, else entry 0) gets tile 4 (the eye) and, facing left, the attribute with the horizontal flip ($40). Clobbers tmp1, tmp2, Y.
BOX_TILE_BODY = 1
BOX_TILE_EYE  = 4
_box_style_oam:
    sta tmp1
    stx tmp2
    ldx #0
    ldy #0
@s:
    cpx _box_n
    bcs @eye
    lda #BOX_TILE_BODY
    sta _oam_buf+1,y
    lda tmp1
    sta _oam_buf+2,y
    iny
    iny
    iny
    iny
    inx
    bne @s
@eye:
    ldy #0
    lda tmp2
    beq @put
    lda _box_n                                      ; box_cols > 1 is box_n > box_rows; the eye's entry is 1 when the box has a second Sprite in its top row: box_layout puts it at index 1
    cmp #2
    bcc @put
    lda _box_dx+1                                   ; entry 1 is the top row's first column only when the box is wider than one Sprite (its dy is 0 and dx is 0, entry 0 has dx > 0)
    bne @put
    lda _box_dx
    beq @put
    ldy #4
@put:
    lda #BOX_TILE_EYE
    sta _oam_buf+1,y
    lda tmp2
    beq @done2
    lda tmp1
    ora #$40
    sta _oam_buf+2,y
@done2:
    rts

; void pt_draw_box_at(int px, int py, unsigned char hidden): playtest.c's routine for the arena (the C version there is not built with -D ARENA). The Player's box at the screen position
; px, py (the Player_Position minus the Camera, or a Transition_Scroll's tx_px, tx_py) as in playtest.c: sx = px + ph_hbx, sy = py + ph_hby + 31 (PLAYFIELD_TOP - 1); the box is hidden when
; hidden is not 0, in the flicker frames of the invincibility (ph_inv not 0 and playtest_frames & 2), or when sx < 0, sx + ph_hbw > 256, sy < 31 or sy + ph_hbh > 239. The palette is 1 when
; the Player is DEAD, else 0; the style (palette | $80 facing left) is written to the tile and attribute bytes only when it differs from box_style. cc65 fastcall: hidden in A, py at (sp),
; px at (sp)+2. Clobbers ptr1, ptr2, tmp1 to tmp3, Y, X.
PH_FACING_LEFT = $02
PH_ST_DEAD     = 6
_pt_draw_box_at:
    sta tmp3                                        ; hide (not 0 = hidden)
    lda _ph_inv
    beq @noflick
    lda _playtest_frames
    and #2
    beq @noflick
    sta tmp3
@noflick:
    ldy #2                                          ; ptr1 = sx = px + ph_hbx
    lda (sp),y
    clc
    adc _ph_hbx
    sta ptr1
    iny
    lda (sp),y
    adc #0
    sta ptr1+1
    bmi @off                                        ; sx < 0
    lda ptr1                                        ; sx + ph_hbw > 256
    clc
    adc _ph_hbw
    tax
    lda ptr1+1
    adc #0
    beq @xin
    cmp #1
    bne @off
    cpx #1
    bcs @off
@xin:
    ldy #0                                          ; ptr2 = sy = py + ph_hby + 31
    lda (sp),y
    clc
    adc _ph_hby
    sta ptr2
    iny
    lda (sp),y
    adc #0
    sta ptr2+1
    lda ptr2
    clc
    adc #31
    sta ptr2
    lda ptr2+1
    adc #0
    sta ptr2+1
    bne @off                                        ; negative or 256 or more (then also below 31 or past 239)
    lda ptr2
    cmp #31
    bcc @off
    clc
    adc _ph_hbh
    bcs @off
    cmp #240
    bcc @style
@off:
    lda #1
    sta tmp3
@style:
    lda #0                                          ; X = left (0 or 1), A = the attribute
    tax
    lda _ph_flags
    and #PH_FACING_LEFT
    beq @r
    inx
@r:
    ldy #0
    lda _ph_state
    cmp #PH_ST_DEAD
    bne @live
    iny
@live:
    tya
@att:
    sta tmp1
    cpx #0
    beq @nolft
    ora #$80
@nolft:
    cmp _box_style
    beq @put
    sta _box_style
    lda tmp1
    jsr _box_style_oam                              ; A = attr, X = left; keeps ptr1, ptr2 and tmp3
@put:
    lda tmp3
    bne @hid
    ldx ptr2
    jmp @go
@hid:
    ldx #$FF
@go:
    lda ptr1
    jsr _box_oam
    jmp incsp4

; ---- void grapple_draw(void) (engine fix list item 6): once per gameplay frame after pickup_frame (tour.c). Every Grapple_Point of the loaded Room (the trailing section of the Room blob, as
; grapple.s reads it: 9 bytes a point, x u16, y u16 first; count at header byte 19) is drawn as the ring Tile $07 (chr.s, palette 1: a white ring, an orange centre) centred on the point, the n-th point in OAM entry 48 + n;
; at most 8 points are drawn. A point off the screen (x - 4 - Camera x above 248, y - 4 - Camera y above 200, as unsigned 16 bit values) and the entries past the Room's points are hidden.
; The Room's data bank is mapped while the Room is current (design 3.1, rule 1). Zero page: ptr1 the blob, ptr2 the point, ptr3 Camera x, ptr4 Camera y, tmp1 the points to draw,
; tmp2 the OAM offset, tmp3..tmp4 a 16 bit value, regsave the screen x. X counts the entries.
GD_OAM_FIRST = 48
GD_OAM_COUNT = 8
GD_TILE      = 7
GD_ATTR      = 1
GD_TOP       = 31                                   ; OAM Y of Room pixel row 0 (as PK_TOP)
GD_COUNT     = 19                                   ; Room_Header byte offsets (rooms.py, as grapple.s)
GD_WIDTH     = 2
GD_HEIGHT    = 4
GD_MAP       = 36
GD_SIZE      = 9
_grapple_draw:
    lda #0
    sta ptr3
    sta ptr3+1
    sta ptr4
    sta ptr4+1
    lda _rl_type
    cmp #RL_VERTICAL
    beq @vert
    lda _rl_cam
    sta ptr3
    lda _rl_cam+1
    sta ptr3+1
    jmp @blob
@vert:
    lda _rl_cam
    sta ptr4
    lda _rl_cam+1
    sta ptr4+1
@blob:
    lda _rl_blob
    sta ptr1
    lda _rl_blob+1
    sta ptr1+1
    ldy #GD_COUNT
    lda (ptr1),y
    bne :+
    ldy #GD_OAM_FIRST * 4                           ; no Grapple_Point (every Room but one): hide the 8 entries and stop, without the walk to the point section
    lda #$FF
@none:
    sta _oam_buf,y
    iny
    iny
    iny
    iny
    cpy #(GD_OAM_FIRST + GD_OAM_COUNT) * 4
    bne @none
    rts
:   cmp #GD_OAM_COUNT + 1
    bcc :+
    lda #GD_OAM_COUNT
:   sta tmp1
    ldy #GD_MAP                                     ; ptr2 = blob + map offset + width * height: the first point
    lda (ptr1),y
    clc
    adc ptr1
    sta ptr2
    iny
    lda (ptr1),y
    adc ptr1+1
    sta ptr2+1
    ldy #GD_WIDTH
    lda (ptr1),y
    sta tmp3
    ldy #GD_HEIGHT
    lda (ptr1),y
    tax
    beq @first
@mul:
    lda ptr2
    clc
    adc tmp3
    sta ptr2
    bcc :+
    inc ptr2+1
:   dex
    bne @mul
@first:
    lda #GD_OAM_FIRST * 4
    sta tmp2
    ldx #0
@point:
    cpx tmp1
    bcs @hide
    ldy #0                                          ; x - 4 - Camera x: 0 to 248
    lda (ptr2),y
    sec
    sbc #4
    sta tmp3
    iny
    lda (ptr2),y
    sbc #0
    sta tmp4
    lda tmp3
    sec
    sbc ptr3
    sta tmp3
    lda tmp4
    sbc ptr3+1
    bne @hide
    lda tmp3
    cmp #249
    bcs @hide
    sta regsave
    iny                                             ; y - 4 - Camera y: 0 to 200
    lda (ptr2),y
    sec
    sbc #4
    sta tmp3
    iny
    lda (ptr2),y
    sbc #0
    sta tmp4
    lda tmp3
    sec
    sbc ptr4
    sta tmp3
    lda tmp4
    sbc ptr4+1
    bne @hide
    lda tmp3
    cmp #201
    bcs @hide
    adc #GD_TOP                                     ; C clear
    ldy tmp2
    sta _oam_buf,y
    lda #GD_TILE
    sta _oam_buf+1,y
    lda #GD_ATTR
    sta _oam_buf+2,y
    lda regsave
    sta _oam_buf+3,y
    jmp @next
@hide:
    ldy tmp2
    lda #$FF
    sta _oam_buf,y
@next:
    lda ptr2
    clc
    adc #GD_SIZE
    sta ptr2
    bcc :+
    inc ptr2+1
:   lda tmp2
    clc
    adc #4
    sta tmp2
    inx
    cpx #GD_OAM_COUNT
    bcs :+
    jmp @point
:   rts
; ---- The status line (playtest.c, ARENA only; task 10.8 part 4: the C versions cost 3,000 to 6,500 cycles on a pass that queues a field). The text is the same, byte for byte.
HUD_LINE_ADDR = $2042                               ; PPU address of hud_line[0] (playtest.c)
HUD_HP_AT     = 8                                   ; offsets in hud_line (playtest.c ARENA layout)
HUD_V_AT      = 13
HUD_FONT_0    = 16
HUD_U         = 'U' - 32                            ; the font Tile of a character is its ASCII code minus 32
HUD_D         = 'D' - 32
; unsigned char __fastcall__ hud_send(unsigned char off, unsigned char len): ppu_queue(HUD_LINE_ADDR + off, hud_line + off, len) for 1 <= len <= 32 and off <= 26 (so the address low byte does not carry); 1 when
; queued, 0 when the buffer has no room (the same test as ppu_queue: len + 3 free bytes behind one that stays empty). The ring is 128 bytes (frame.h PPU_BUF_SIZE), so `inx; bpl` wraps the index.
.assert 128 = $80, error
_hud_send:
    sta tmp1                                        ; len
    jsr popa
    sta tmp2                                        ; off
; hud_sendt: the same with tmp1 = len and tmp2 = off (the callers in this file); Z is set when nothing was queued.
hud_sendt:
    lda _ppu_head
    clc
    sbc _ppu_tail                                   ; head - tail - 1
    and #$7F
    sec
    sbc #3
    bcc @full
    cmp tmp1
    bcc @full                                       ; free - 3 < len
    ldx _ppu_tail
    lda tmp1
    sta _ppu_buf,x
    inx
    bpl :+
    ldx #0
:   lda #>HUD_LINE_ADDR
    sta _ppu_buf,x
    inx
    bpl :+
    ldx #0
:   lda tmp2
    clc
    adc #<HUD_LINE_ADDR
    sta _ppu_buf,x
    inx
    bpl :+
    ldx #0
:   ldy tmp2
@byte:
    lda _hud_line,y
    sta _ppu_buf,x
    inx
    bpl :+
    ldx #0
:   iny
    dec tmp1
    bne @byte
    stx _ppu_tail                                   ; publish the whole entry with one byte store
    ldx #0
    lda #1
    rts
@full:
    lda #0
    tax
    rts
; hud_digits3: A = v (0 to 255) -> X = Tile of the hundreds, Y = of the tens, A = of the units. Clobbers tmp3.
_hud_digits3:
    ldx #HUD_FONT_0
:   cmp #100
    bcc :+
    sbc #100                                        ; C set
    inx
    bne :-
:   ldy #HUD_FONT_0
:   cmp #10
    bcc :+
    sbc #10
    iny
    bne :-
:   clc
    adc #HUD_FONT_0
    rts
; void __fastcall__ hud_hp(unsigned char v): the three digits of v at hud_line + HUD_HP_AT.
_hud_hp:
    jsr _hud_digits3
    sta _hud_line + HUD_HP_AT + 2
    sty _hud_line + HUD_HP_AT + 1
    stx _hud_line + HUD_HP_AT
    rts
; void __fastcall__ hud_state(unsigned char st): the 6 Tiles of state_names[st] at hud_line + 0.
_hud_state:
    asl
    sta tmp1                                        ; 2 st
    asl
    clc
    adc tmp1                                        ; 6 st
    tax
    lda _state_names,x
    sta _hud_line
    lda _state_names+1,x
    sta _hud_line+1
    lda _state_names+2,x
    sta _hud_line+2
    lda _state_names+3,x
    sta _hud_line+3
    lda _state_names+4,x
    sta _hud_line+4
    lda _state_names+5,x
    sta _hud_line+5
    rts
; void __fastcall__ hud_velocity(int vy): the sign Tile (U, D or the space) and two digits of tenths of a pixel a frame at hud_line + HUD_V_AT: a = |vy|, tenths = ((a * 8 + a * 2) mod 65536) >> 8 (as the C
; version), at most 99.
_hud_velocity:
    sta ptr1                                        ; lo
    stx ptr1+1                                      ; hi
    txa
    bmi @neg
    ora ptr1
    beq @zero
    lda #HUD_D
    bne @sign
@zero:
    lda #0
    beq @sign
@neg:
    sec
    lda #0
    sbc ptr1
    sta ptr1
    lda #0
    sbc ptr1+1
    sta ptr1+1
    lda #HUD_U
@sign:
    sta _hud_line + HUD_V_AT
    lda ptr1                                        ; ptr2 = a * 2, ptr3 = a * 8
    asl
    sta ptr2
    lda ptr1+1
    rol
    sta ptr2+1
    lda ptr2
    asl
    sta ptr3
    lda ptr2+1
    rol
    sta ptr3+1
    asl ptr3
    rol ptr3+1
    lda ptr2
    clc
    adc ptr3
    lda ptr2+1
    adc ptr3+1                                      ; the high byte of the sum (16 bit wrap as in C)
    cmp #100
    bcc :+
    lda #99
:   jsr _hud_digits3
    sta _hud_line + HUD_V_AT + 2
    sty _hud_line + HUD_V_AT + 1
    rts
; The status line's look of every frame (playtest.c, ARENA): pt_draw_hud, the fields and the weapon field, in assembler (task 10.8 part 4). The rules are the C ones that they replace:
; the first full line (hud_all above 0) is hud_first in C (three frames after a start); then, when playtest_frames & 3 is not 0 and the state, the Health and the velocity are the ones that were
; sent, nothing; else up to 5 fields from hud_next round robin (0 the state name, 1 the Health, 2 the weapon field on every 4th frame, 3 nothing, 4 the velocity) until one is queued.
; hud_cfg (playtest.c): START_MAIN_WEAPON, WPN_MAIN_COUNT, PH_ST_COUNT.
HUD_W_AT   = 17
HUD_SPACE  = 0
HUD_M      = 'M' - 32
HUD_O      = 'O' - 32
HUD_S      = 'S' - 32
HUD_DASH   = '-' - 32
WPN_ROW_AMMO_MAX = 1 + 18                           ; weapon_table: the count byte, then 20 bytes a row; byte 18 of a row is the Item_Ammo maximum (weapon.h)
; hud_st: A = the state shown (PH_ST_COUNT, the PAUSE name, while paused).
hud_st:
    lda _ph_paused
    beq :+
    lda _hud_cfg+2
    rts
:   lda _ph_state
    rts
_pt_draw_hud:
    lda _hud_all
    beq @run
    jsr hud_st
    jmp _hud_first
@run:
    lda _playtest_frames
    and #3
    beq @look
    jsr hud_st
    cmp _hud_sent_state
    bne @look
    lda _ph_health
    cmp _hud_sent_hp
    bne @look
    lda _ph_vy
    cmp _hud_sent_vy
    bne @look
    lda _ph_vy+1
    cmp _hud_sent_vy+1
    bne @look
    rts
@look:
    ldy #5                                          ; at most 5 fields, the count on the stack (the fields clobber the zero page scratch)
@loop:
    tya
    pha
    ldx _hud_next
    jsr hud_field
    tay                                             ; 1 when queued
    ldx _hud_next
    inx
    cpx #5
    bcc :+
    ldx #0
:   stx _hud_next
    pla
    cpy #0
    bne @ret
    tay
    dey
    bne @loop
@ret:
    rts
; hud_field: field X; A = 1 when an entry was queued, else 0.
hud_field:
    txa
    bne @f1
    jsr hud_st
    cmp _hud_sent_state
    beq @zero
    pha
    jsr _hud_state
    lda #6
    sta tmp1
    lda #0
    sta tmp2
    jsr hud_sendt
    tay
    pla
    cpy #0
    beq @zero
    sta _hud_sent_state
    lda #1
    rts
@zero:
    lda #0
    rts
@f1:
    dex
    bne @f2
    lda _ph_health
    cmp _hud_sent_hp
    beq @zero
    jsr _hud_hp
    lda #3
    sta tmp1
    lda #HUD_HP_AT
    sta tmp2
    jsr hud_sendt
    beq @zero
    lda _ph_health
    sta _hud_sent_hp
    lda #1
    rts
@f2:
    dex
    bne @f3
    lda _playtest_frames
    and #3
    bne @zero
    jmp hud_weapon
@f3:
    dex
    beq @zero
    lda _ph_vy                                      ; field 4
    ldx _ph_vy+1
    cmp _hud_sent_vy
    bne :+
    cpx _hud_sent_vy+1
    beq @zero
:   jsr _hud_velocity
    lda #3
    sta tmp1
    lda #HUD_V_AT
    sta tmp2
    jsr hud_sendt
    beq @zero
    lda _ph_vy
    sta _hud_sent_vy
    lda _ph_vy+1
    sta _hud_sent_vy+1
    lda #1
    rts
; hud_weapon: the name (Tiles 0 to 4) in a look with playtest_frames & 4 clear, the count (Tiles 5 to 8) in the other; queued when it changed. A full buffer spoils the part's first Tile ($FF is no font
; Tile), so the next look queues it again. A = 1 when queued.
hud_weapon:
    lda _playtest_frames
    and #4
    beq @name
    jsr _hud_weapon_count
    beq @no
    lda #4
    sta tmp1
    lda #HUD_W_AT + 5
    sta tmp2
    jsr hud_sendt
    bne @yes
    lda #$FF
    sta _hud_line + HUD_W_AT + 5
@no:
    lda #0
@yes:
    rts
@name:
    jsr _hud_weapon_name
    beq @no
    lda #5
    sta tmp1
    lda #HUD_W_AT
    sta tmp2
    jsr hud_sendt
    bne @yes
    lda #$FF
    sta _hud_line + HUD_W_AT
    lda #0
    rts
; hud_wid: the Weapon shown (weapon.s `equipped`): Y = 1 and A = WPN_MAIN_COUNT + wpn_sel - 1 for a selected Special_Item that weapon_table has, else Y = 2 and A = weapon_table[0] + wpn_tmp_type for a
; Temporary_Weapon, else Y = 0 and A = START_MAIN_WEAPON (all 8 bit).
hud_wid:
    lda _wpn_sel
    beq @tmp
    clc
    adc _hud_cfg+1
    sec
    sbc #1
    cmp _weapon_table
    bcs @tmp
    ldy #1
    rts
@tmp:
    lda _wpn_tmp_type
    cmp #$FF                                        ; WPN_NONE
    beq @main
    clc
    adc _weapon_table
    ldy #2
    rts
@main:
    lda _hud_cfg
    ldy #0
    rts
; unsigned char hud_weapon_name(void): Tiles 0 to 4 of the weapon field (the 4 letters of the name and a space, or NO AM while wpn_warn runs); 1 when one changed.
_hud_weapon_name:
    lda _wpn_warn
    beq @w
    lda #<_hw_no_ammo
    sta ptr1
    lda #>_hw_no_ammo
    sta ptr1+1
    lda #HUD_M
    bne @put
@w:
    jsr hud_wid
    ldx #0
    stx ptr1+1
    asl
    rol ptr1+1
    asl
    rol ptr1+1
    clc
    adc #<_weapon_names
    sta ptr1
    lda ptr1+1
    adc #>_weapon_names
    sta ptr1+1
    lda #HUD_SPACE
@put:
    sta tmp3                                        ; Tile 4
    lda #0
    sta tmp1
    ldy #0
@lp:
    lda (ptr1),y
    cmp _hud_line + HUD_W_AT,y
    beq :+
    sta _hud_line + HUD_W_AT,y
    inc tmp1
:   iny
    cpy #4
    bne @lp
    lda tmp3
    cmp _hud_line + HUD_W_AT + 4
    beq @end
    sta _hud_line + HUD_W_AT + 4
    inc tmp1
@end:
    ldx #0
    lda tmp1
    beq :+
    lda #1
:   rts
; unsigned char hud_weapon_count(void): Tiles 5 to 8 (three digits of the uses, the seconds with unit S or the Item_Ammo; a space and -- for none; MO and two spaces while wpn_warn runs); 1 when one changed.
; ptr1 and ptr1+1, tmp2 and tmp3 hold the 4 Tiles.
_hud_weapon_count:
    lda _wpn_warn
    beq @nw
    lda #HUD_M
    sta ptr1
    lda #HUD_O
    sta ptr1+1
    lda #HUD_SPACE
    sta tmp2
    sta tmp3
    jmp @put
@nw:
    jsr hud_wid
    cpy #1
    bne @t
    sta tmp1                                        ; the Special_Item: weapon_table[1 + 18 + 20 id] above 0 means it has Item_Ammo
    lda #0
    sta ptr1+1
    lda tmp1
    asl
    rol ptr1+1
    asl
    rol ptr1+1
    sta tmp2                                        ; tmp2:tmp3 = 4 id
    ldx ptr1+1
    stx tmp3
    asl
    rol ptr1+1
    asl
    rol ptr1+1                                      ; A:ptr1+1 = 16 id
    clc
    adc tmp2
    sta tmp1
    lda ptr1+1
    adc tmp3
    sta ptr1+1                                      ; tmp1:ptr1+1 = 20 id
    lda tmp1
    clc
    adc #<(_weapon_table + WPN_ROW_AMMO_MAX)
    sta ptr1
    lda ptr1+1
    adc #>(_weapon_table + WPN_ROW_AMMO_MAX)
    sta ptr1+1
    ldy #0
    lda (ptr1),y
    beq @none
    ldx _wpn_sel
    lda _wpn_ammo-1,x
    ldy #HUD_SPACE
    jmp @cnt
@t:
    cpy #2
    bne @none
    lda _wpn_tmp_val+1
    bpl @uses                                       ; bit 15 clear: a use limit
    lda #0
    sta tmp4
    lda #<_wpn_seconds
    sta ptr4
    lda #>_wpn_seconds
    sta ptr4+1
    jsr _call_bank                                  ; bank 0, at most 99
    ldy #HUD_S
    jmp @cnt
@uses:
    ldy #HUD_SPACE
    lda _wpn_tmp_val+1
    bne @cap
    lda _wpn_tmp_val
    cmp #$FF
    bne @cnt
@cap:
    lda #254                                        ; Temporary_Weapon maxima are below 255
@cnt:
    sty tmp3                                        ; Tile 8
    cmp #$FF                                        ; 255: no count (as the C version)
    beq @none
    jsr _hud_digits3
    stx ptr1
    sty ptr1+1
    sta tmp2
    jmp @put
@none:
    lda #HUD_SPACE
    sta ptr1
    sta tmp3
    lda #HUD_DASH
    sta ptr1+1
    sta tmp2
@put:
    lda #0
    sta tmp1
    ldx #0
@lp:
    lda ptr1,x
    cmp _hud_line + HUD_W_AT + 5,x
    beq :+
    sta _hud_line + HUD_W_AT + 5,x
    inc tmp1
:   inx
    cpx #2
    bne @lp
    ldx #0
:   lda tmp2,x
    cmp _hud_line + HUD_W_AT + 7,x
    beq :+
    sta _hud_line + HUD_W_AT + 7,x
    inc tmp1
:   inx
    cpx #2
    bne :--
    ldx #0
    lda tmp1
    beq :+
    lda #1
:   rts
.endif
