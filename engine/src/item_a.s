; item_frame of the Items pool in assembler (task 11.3 part C; R41.7, R42.3 to R42.5, R42.16, R43.8). Built only with -D ITEMS, code bank 6. The pool is ordinary RAM (item.c, item.h).
;   void item_frame(void): once per gameplay frame. For each live entry, in this order:
;     0. (all entries first) an entry with IF_EXPIRE counts its timer down; at 0 (DROP_LIFETIME frames after item_create) the entry is freed (R42.3); then item_pending_retry (Drop_Eviction, R42.15), then:
;     2. the first frame on which the live Player_Hitbox (ph_state not PH_ST_DEAD) overlaps the hitbox of the Item's Sprite_Definition (origin + hitbox offset, size) marks the entry for collection (R41.7);
;     3. an expiring entry whose timer is at most item_blink and odd is not drawn (the alternating frames of R42.4);
;     4. the first Sprite of frame 0 of the Sprite_Definition is written to OAM entry 48 + n (screen x 0 to 248, y 0 to 200 of the Camera, palette of the definition), else the entry's Y is $FF.
;   Free and collected entries write Y = $FF. Entries marked in 2 are collected after the scan with the data bank restored (item_collect, item.c: flag, effect, free), so expiry comes before
;   collection and both before the OAM of the next frame (R42.16). Several entries can be collected in one frame.
; The Sprite_Definition (sprites.py): sprite_table entry, byte 0 Sprite count, 4 palette, 6 hitbox w, 7 hitbox h, 8 hitbox x offset (s8), 9 hitbox y offset (s8), 10 frame 0: tile, s8 x, s8 y offset.
; Scratch of its own: ia_* below (the Items zero-page move after task 11.4: 4 bytes of zero page, 10 of BSS). cc65 scratch: ptr1, ptr2 (the item_table row, the sprite entry), ptr3 and ptr4 (the Camera x and y), tmp1, tmp2, tmp3, tmp4, sreg.
.export _item_frame
.import _item_collect, _item_pending_retry, _ph_state, _ph_x, _ph_y, _ph_hbx, _ph_hby, _ph_hbw, _ph_hbh, _sprite_table, _item_table, _oam_buf, _item_blink
.ifdef COMBAT
.import _cam_x, _vcam_y                 ; the Camera_View of combat.h (the probe's in the combat ROMs, room.c and vroom.c in a game)
.else
.import _rl_type, _rl_cam               ; the --hud ROM has no Camera_View: rl_cam along the Scroll_Axis (as pickup_a.s)
RL_VERTICAL    = 2
.endif
.import mmc3_set_r7
.import _item_retry, _pend_id, _item_id, _item_fl, _item_xlo, _item_xhi, _item_ylo, _item_yhi, _item_tlo, _item_thi
.importzp _bank_r7, _sprite_table_bank
.importzp ptr1, ptr2, ptr3, ptr4, tmp1, tmp2, tmp3, tmp4, sreg
ITEM_SLOTS     = 6
PEND_SLOTS     = 4
ITEM_OAM_FIRST = 48
IF_EXPIRE      = $08
PH_ST_DEAD     = 6
PLAYFIELD_TOP  = 32
SPR_COUNT      = 0
SPR_PALETTE    = 4
SPR_HBW        = 6
SPR_HBH        = 7
SPR_HBX        = 8
SPR_HBY        = 9
SPR_FRAME0     = 10
.segment "ZEROPAGE"                     ; the Items zero-page move after task 11.4: only the 4 bytes that axis and the draw read most stay in zero page
ia_c:    .res 2                         ; axis: the Item's coordinate (also the screen x and y of the draw)
ia_t:    .res 1                         ; axis: the sign byte of the hitbox offset
ia_i:    .res 1                         ; the entry
.segment "BSS"
ia_ph:   .res 8                         ; the Player_Hitbox: left, right, top, bottom (Room pixels, 16 bit each); axis reads it at ia_ph,x
ia_pl    = ia_ph
ia_pr    = ia_ph + 2
ia_pt    = ia_ph + 4
ia_pb    = ia_ph + 6
ia_mask: .res 1                         ; bit n: entry n is collected
ia_bank: .res 1                         ; the data bank on entry
ia_r     = sreg                         ; axis scratch in the cc65 scratch bytes: sreg (2) and tmp3, tmp4 (ia_s), free while axis runs (no C call inside the slot loop)
.segment "BANK6"
bits: .byte 1, 2, 4, 8, 16, 32
; axis: X = 0 (x axis: ia_pl near edge, ia_pr far edge) or 4 (y axis: ia_pt, ia_pb), ia_c = the Item's coordinate, tmp1 = hitbox offset (s8), tmp2 = hitbox size. C set when the Player's span overlaps the Item's:
; (far - c) > offset and (offset + size) > (near - c), 16 bit signed.
axis:
    ldy #0
    lda tmp1
    bpl @p
    dey
@p: sty ia_t
    lda ia_ph+2,x                       ; the far edge
    sec
    sbc ia_c
    sta ia_r
    lda ia_ph+3,x
    sbc ia_c+1
    sta ia_r+1
    lda ia_r
    sec
    sbc tmp1
    sta ia_r
    lda ia_r+1
    sbc ia_t
    bmi @no
    ora ia_r
    beq @no
    lda tmp1
    clc
    adc tmp2
    sta ia_r
    lda ia_t
    adc #0
    sta ia_r+1
    lda ia_ph,x                         ; the near edge
    sec
    sbc ia_c
    sta tmp3
    lda ia_ph+1,x
    sbc ia_c+1
    sta tmp4
    lda ia_r
    sec
    sbc tmp3
    sta ia_r
    lda ia_r+1
    sbc tmp4
    bmi @no
    ora ia_r
    beq @no
    sec
    rts
@no:
    clc
    rts
; hide: OAM entry of ia_i gets Y $FF. Preserves X, Y not.
hide:
.ifdef BOSS_SPRITES
    rts                                 ; task 13.3 part E2: the OAM builder (oam_build.s) draws the Items in the boss sprite ROM; item_frame writes no OAM entry there
.endif
    lda ia_i
    asl a
    asl a
    tay
    lda #$FF
    sta _oam_buf + ITEM_OAM_FIRST * 4, y
    rts
_item_frame:
    ldx #ITEM_SLOTS - 1                 ; 1. expiry of every entry (R42.3), before any eviction (R42.16)
@exp:
    lda _item_id,x
    cmp #$FF
    beq @expnext
    lda _item_fl,x
    and #IF_EXPIRE
    beq @expnext
    lda _item_tlo,x                     ; 16 bit timer - 1
    bne @declo
    dec _item_thi,x
@declo:
    dec _item_tlo,x
    lda _item_tlo,x
    ora _item_thi,x
    bne @expnext
    lda #$FF                            ; expired
    sta _item_id,x
@expnext:
    dex
    bpl @exp
    lda _item_retry                     ; a flagged Item found the pending slots full (part F): the call retries the Room load
    bne @retry
    ldx #PEND_SLOTS - 1                 ; nothing pending: no call (the usual case)
@pend:
    lda _pend_id,x
    cmp #$FF
    bne @retry
    dex
    bpl @pend
    bmi @nopend
@retry:
    jsr _item_pending_retry             ; 2. pending Protected_Items, with Drop_Eviction (R42.15, R42.16); the entries are then drawn
@nopend:
    ldx #ITEM_SLOTS - 1
@any:
    lda _item_id,x
    cmp #$FF
    bne @live
    dex
    bpl @any
    ldx #ITEM_SLOTS - 1                 ; nothing live: every entry hidden
@clear:
    stx ia_i
    jsr hide
    ldx ia_i
    dex
    bpl @clear
    rts
@live:
    lda _ph_x+1                         ; the Player_Hitbox
    clc
    adc _ph_hbx
    sta ia_pl
    lda _ph_x+2
    adc #0
    sta ia_pl+1
    lda ia_pl
    clc
    adc _ph_hbw
    sta ia_pr
    lda ia_pl+1
    adc #0
    sta ia_pr+1
    lda _ph_y+1
    clc
    adc _ph_hby
    sta ia_pt
    lda _ph_y+2
    adc #0
    sta ia_pt+1
    lda ia_pt
    clc
    adc _ph_hbh
    sta ia_pb
    lda ia_pt+1
    adc #0
    sta ia_pb+1
.ifdef COMBAT
    lda _cam_x                          ; the Camera: ptr3 x, ptr4 y
    sta ptr3
    lda _cam_x+1
    sta ptr3+1
    lda _vcam_y
    sta ptr4
    lda _vcam_y+1
    sta ptr4+1
.else
    lda #0
    sta ptr3
    sta ptr3+1
    sta ptr4
    sta ptr4+1
    lda _rl_type
    cmp #RL_VERTICAL
    beq :+
    lda _rl_cam
    sta ptr3
    lda _rl_cam+1
    sta ptr3+1
    jmp :++
:   lda _rl_cam
    sta ptr4
    lda _rl_cam+1
    sta ptr4+1
:
.endif
    lda _bank_r7
    sta ia_bank
    lda #_sprite_table_bank
    jsr mmc3_set_r7
    lda #0
    sta ia_mask
    sta ia_i
@slot:
    ldx ia_i
    lda _item_id,x
    cmp #$FF
    bne @alive
    jsr hide
    jmp @next
@alive:
@noexp:
    lda _item_id,x                      ; ptr1 = 6 x id + item_table + 1 + 4: the Sprite_Definition index of the row
    asl a
    sta ptr1
    lda #0
    rol a
    sta ptr1+1
    lda ptr1
    asl a
    sta ptr2
    lda ptr1+1
    rol a
    sta ptr2+1
    lda ptr1
    clc
    adc ptr2
    sta ptr1
    lda ptr1+1
    adc ptr2+1
    sta ptr1+1
    lda ptr1
    clc
    adc #<(_item_table + 5)
    sta ptr1
    lda ptr1+1
    adc #>(_item_table + 5)
    sta ptr1+1
    ldy #0
    lda (ptr1),y                        ; the Sprite_Definition index
    asl a
    sta ptr1
    lda #0
    rol a
    sta ptr1+1
    lda ptr1
    clc
    adc #<(_sprite_table + 1)
    sta ptr1
    lda ptr1+1
    adc #>(_sprite_table + 1)
    sta ptr1+1
    ldy #0
    lda (ptr1),y
    clc
    adc #<_sprite_table
    sta ptr2
    iny
    lda (ptr1),y
    adc #>_sprite_table
    sta ptr2+1                          ; ptr2 = the sprite_table entry
    lda _ph_state                       ; a dead Player collects nothing
    cmp #PH_ST_DEAD
    bne :+
    jmp @draw
:   lda _item_xlo,x                     ; x axis
    sta ia_c
    lda _item_xhi,x
    sta ia_c+1
    ldy #SPR_HBX
    lda (ptr2),y
    sta tmp1
    ldy #SPR_HBW
    lda (ptr2),y
    sta tmp2
    ldx #0
    jsr axis
    bcs :+
    jmp @draw
:   ldx ia_i                            ; y axis
    lda _item_ylo,x
    sta ia_c
    lda _item_yhi,x
    sta ia_c+1
    ldy #SPR_HBY
    lda (ptr2),y
    sta tmp1
    ldy #SPR_HBH
    lda (ptr2),y
    sta tmp2
    ldx #4
    jsr axis
    bcs :+
    jmp @draw
:   ldx ia_i                            ; collected: after the scan
    lda ia_mask
    ora bits,x
    sta ia_mask
    jsr hide
    jmp @next
@draw:
.ifdef BOSS_SPRITES
    jmp @next                           ; nothing is drawn here (oam_build.s draws the whole Sprite_Definition and the blink)
.endif
    ldx ia_i
    lda _item_fl,x                      ; the blink: an expiring entry at or below item_blink frames left, odd frames hidden
    and #IF_EXPIRE
    beq @show
    lda _item_blink
    cmp _item_tlo,x
    lda _item_blink+1
    sbc _item_thi,x
    bcc @show                           ; blink < timer: not yet
    lda _item_tlo,x
    and #1
    beq @show
    jsr hide
    jmp @next
@show:
    ldy #SPR_COUNT
    lda (ptr2),y
    bne :+
    jsr hide
    jmp @next
:   ldy #SPR_FRAME0 + 1                 ; x = item x + offset - Camera x: 0 to 248
    lda (ptr2),y
    sta tmp1
    ldy #0
    lda tmp1
    bpl :+
    dey
:   sty tmp2                            ; the sign of the offset
    lda _item_xlo,x
    clc
    adc tmp1
    sta tmp3
    lda _item_xhi,x
    adc tmp2
    sta tmp4
    lda tmp3
    sec
    sbc ptr3
    sta tmp3
    lda tmp4
    sbc ptr3+1
    beq :+
    jsr hide
    jmp @next
:   lda tmp3
    cmp #249
    bcc :+
    jsr hide
    jmp @next
:   sta ia_c                            ; screen x
    ldy #SPR_FRAME0 + 2                 ; y = item y + offset - Camera y: 0 to 200
    lda (ptr2),y
    sta tmp1
    ldy #0
    lda tmp1
    bpl :+
    dey
:   sty tmp2
    lda _item_ylo,x
    clc
    adc tmp1
    sta tmp3
    lda _item_yhi,x
    adc tmp2
    sta tmp4
    lda tmp3
    sec
    sbc ptr4
    sta tmp3
    lda tmp4
    sbc ptr4+1
    beq :+
    jsr hide
    jmp @next
:   lda tmp3
    cmp #201
    bcc :+
    jsr hide
    jmp @next
:   clc
    adc #PLAYFIELD_TOP - 1              ; the OAM y is the scanline minus 1
    sta ia_c+1
    txa
    asl a
    asl a
    tax
    lda ia_c+1
    sta _oam_buf + ITEM_OAM_FIRST * 4, x
    ldy #SPR_FRAME0
    lda (ptr2),y
    sta _oam_buf + ITEM_OAM_FIRST * 4 + 1, x
    ldy #SPR_PALETTE
    lda (ptr2),y
    and #3
    sta _oam_buf + ITEM_OAM_FIRST * 4 + 2, x
    lda ia_c
    sta _oam_buf + ITEM_OAM_FIRST * 4 + 3, x
@next:
    inc ia_i
    lda ia_i
    cmp #ITEM_SLOTS
    beq :+
    jmp @slot
:   lda ia_bank
    jsr mmc3_set_r7
    lda #0
    sta ia_i
@collect:
    ldx ia_i
    lda ia_mask
    and bits,x
    beq @skip
    txa
    jsr _item_collect                   ; __fastcall__ item_collect(slot); preserves nothing, so the entry is kept in ia_i
@skip:
    inc ia_i
    lda ia_i
    cmp #ITEM_SLOTS
    bne @collect
    rts
