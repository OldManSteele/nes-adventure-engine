; pickup_frame of the arena in assembler (task 10.7 part D3, lever 4; the C version of part C cost 2,800 cycles in a Room without pickups and 4,300 to 9,000 in Rooms with them, this one 300 to 1,000).
; Built only with -D ARENA, code bank 6, no RAM of its own (pk_mask, pk_loads, pk_room stay in pickup.c). Same behaviour as pickup.c's description (decision 1, part C):
;   void pickup_frame(void): once per gameplay frame after combat_frame. A Room load (rl_loads or rl_index changed since pk_loads and pk_room were set) clears pk_mask. The live Player_Hitbox
;   (ph_state not PH_ST_DEAD) overlapping an uncollected pickup box (8 by 8, top left x, y in Room pixels) of the loaded Room collects it: pk_mask bit n is set and pickup_collect (pickup.c,
;   wpn_pickup_temp or wpn_pickup_special) runs after the scan. At most ONE pickup is collected in a frame (a second overlapped one is collected in the next frame: its bit is not set yet).
;   Draw: OAM entries 40 to 47, entry 40 + n for the n-th pickup record of the Room (the record's letter Tile, palette 2); collected, off-screen (x - Camera above 248, y - Camera above 200 as unsigned 16 bit values)
;   and unused entries are hidden (Y $FF); a hidden entry writes only its Y.
; The table (pickup_table, generated, 8 byte records: room, x 16 bit, y 16 bit, kind, value, the letter Tile; ended by $FF) is sorted by Room (pickups.py), so the scan stops at the first record of a later Room.
; Zero page (cc65 scratch, free between two C statements): ptr1 the record, ptr2 the left edge of the Player_Hitbox, ptr3 the top edge, ptr4 the right edge, regsave+0..1 the bottom edge,
; regsave+2..3 the Camera x, sreg..sreg+1 the Camera y (one of the two is 0), tmp1 the slot (bits 0 to 3) with bit 7 = a collect is waiting, tmp2 the slot's bit then the screen x,
; tmp3..tmp4 a 16 bit coordinate. A waiting collect keeps the record address on the hardware stack (2 bytes) until the scan has ended.
.export _pickup_frame
.import _pk_mask, _pk_loads, _pk_room, _rl_loads, _rl_index, _rl_type, _rl_cam, _ph_state, _ph_x, _ph_y, _ph_hbx, _ph_hby, _ph_hbw, _ph_hbh, _pickup_table, _oam_buf, _pickup_collect
.importzp ptr1, ptr2, ptr3, ptr4, tmp1, tmp2, tmp3, tmp4, sreg, regsave
PK_RECORD    = 8                                    ; engine fix list item 5: byte 7 is the letter Tile
PK_OAM_FIRST = 40
PK_OAM_COUNT = 8
PK_TOP       = 31
PH_ST_DEAD   = 6
RL_VERTICAL  = 2
.ifdef ARENA
.segment "BANK6"
pk_bits: .byte 1, 2, 4, 8, 16, 32, 64, 128
_pickup_frame:
    lda _pk_loads
    cmp _rl_loads
    bne @reset
    lda _pk_room
    cmp _rl_index
    beq @scan
@reset:
    lda _rl_loads
    sta _pk_loads
    lda _rl_index
    sta _pk_room
    lda #0
    sta _pk_mask
@scan:
    lda _ph_x+1                                     ; left = x + ph_hbx, right = left + ph_hbw (Room pixels, 16 bit)
    clc
    adc _ph_hbx
    sta ptr2
    lda _ph_x+2
    adc #0
    sta ptr2+1
    lda ptr2
    clc
    adc _ph_hbw
    sta ptr4
    lda ptr2+1
    adc #0
    sta ptr4+1
    lda _ph_y+1                                     ; top = y + ph_hby, bottom = top + ph_hbh
    clc
    adc _ph_hby
    sta ptr3
    lda _ph_y+2
    adc #0
    sta ptr3+1
    lda ptr3
    clc
    adc _ph_hbh
    sta regsave
    lda ptr3+1
    adc #0
    sta regsave+1
    lda #0                                          ; the Camera along the Scroll_Axis
    sta regsave+2
    sta regsave+3
    sta sreg
    sta sreg+1
    lda _rl_type
    cmp #RL_VERTICAL
    beq @vertical
    lda _rl_cam
    sta regsave+2
    lda _rl_cam+1
    sta regsave+3
    jmp @begin
@vertical:
    lda _rl_cam
    sta sreg
    lda _rl_cam+1
    sta sreg+1
@begin:
    lda #0
    sta tmp1
    lda #<_pickup_table
    sta ptr1
    lda #>_pickup_table
    sta ptr1+1
@record:
    ldy #0
    lda (ptr1),y
    cmp #$FF
    bne @notend
    jmp @fill
@notend:
    cmp _rl_index
    beq @mine
    bcc @advance
    jmp @fill                                       ; a later Room: the table is sorted by Room
@advance:
    lda ptr1
    clc
    adc #PK_RECORD
    sta ptr1
    bcc @record
    inc ptr1+1
    jmp @record
@mine:
    lda tmp1
    and #$0F
    cmp #PK_OAM_COUNT
    bcc @slot
    jmp @fill
@slot:
    tax
    lda pk_bits,x
    sta tmp2
    lda _pk_mask                                    ; already collected: no test
    and tmp2
    bne @draw
    lda _ph_state
    cmp #PH_ST_DEAD
    beq @draw
    lda tmp1                                        ; a collect is waiting: this one next frame
    bmi @draw
    ldy #1
    lda (ptr1),y
    sta tmp3
    iny
    lda (ptr1),y
    sta tmp4
    lda tmp3                                        ; x < right
    cmp ptr4
    lda tmp4
    sbc ptr4+1
    bcs @draw
    lda ptr2                                        ; left < x + 8
    sec
    sbc tmp3
    tax
    lda ptr2+1
    sbc tmp4
    bcc @xok
    bne @draw
    cpx #8
    bcs @draw
@xok:
    ldy #3
    lda (ptr1),y
    sta tmp3
    iny
    lda (ptr1),y
    sta tmp4
    lda tmp3                                        ; y < bottom
    cmp regsave
    lda tmp4
    sbc regsave+1
    bcs @draw
    lda ptr3                                        ; top < y + 8
    sec
    sbc tmp3
    tax
    lda ptr3+1
    sbc tmp4
    bcc @yok
    bne @draw
    cpx #8
    bcs @draw
@yok:
    lda _pk_mask                                    ; collected
    ora tmp2
    sta _pk_mask
    lda ptr1+1
    pha
    lda ptr1
    pha
    lda tmp1
    ora #$80
    sta tmp1
@draw:
    lda tmp1                                        ; Y = the OAM offset of the entry
    and #$0F
    asl a
    asl a
    clc
    adc #(PK_OAM_FIRST * 4)
    tay
    lda _pk_mask
    and tmp2
    bne @hide
    sty tmp4                                        ; (the record is read through Y below)
    ldy #1                                          ; x - Camera x: 0 to 248
    lda (ptr1),y
    sec
    sbc regsave+2
    sta tmp3
    iny
    lda (ptr1),y
    sbc regsave+3
    bne @hide1
    lda tmp3
    cmp #249
    bcs @hide1
    sta tmp2
    ldy #3                                          ; y - Camera y: 0 to 200
    lda (ptr1),y
    sec
    sbc sreg
    sta tmp3
    iny
    lda (ptr1),y
    sbc sreg+1
    bne @hide1
    lda tmp3
    cmp #201
    bcs @hide1
    ldy #7                                          ; the letter Tile of the record (engine fix list item 5)
    lda (ptr1),y
    ldy tmp4
    sta _oam_buf+1,y
    lda tmp3
    clc
    adc #PK_TOP
    sta _oam_buf,y
    lda #2
    sta _oam_buf+2,y
    lda tmp2
    sta _oam_buf+3,y
    jmp @next
@hide1:
    ldy tmp4
@hide:
    lda #$FF
    sta _oam_buf,y
@next:
    inc tmp1
    jmp @advance
@fill:                                              ; the entries behind the last pickup of the Room
    lda tmp1
    and #$0F
    tax
@fillnext:
    cpx #PK_OAM_COUNT
    bcs @end
    txa
    asl a
    asl a
    clc
    adc #(PK_OAM_FIRST * 4)
    tay
    lda #$FF
    sta _oam_buf,y
    inx
    bne @fillnext
@end:
    lda tmp1
    bmi @collect
    rts
@collect:
    pla
    tay
    pla
    tax
    tya
    jmp _pickup_collect                             ; __fastcall__ pickup_collect(const unsigned char *record), pickup.c
.endif
