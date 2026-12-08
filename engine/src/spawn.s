; The spawn scan and the Spawn_Queue (task 10.4 part C1; R29.8, R29.17, R29.20 to R29.22; design 5.6). Built only with -D COMBAT. Code bank 2 (part C2: bank 4 was full; the combat build does not link the task 9 code
; of bank 2). enemy.c in bank 4 holds sp_queue, sp_armed, sp_win (RAM) and enemy_spawn, which this code reaches through the trampoline (call_bank, bank 4); the extra switch happens only on a frame that spawns.
;   unsigned char __fastcall__ spawn_frame(unsigned char margin, unsigned char maxsp, const unsigned char *blob)
; blob is the Room blob in the data window: the placement count is the byte at 14, the placements start at the offset at 26 (5 bytes: def u8, x u16, y u16, sorted by the Scroll_Axis, R29.21).
; margin is the Spawn_Margin in Metatiles (0 to 15), maxsp the Max_Spawns_Per_Frame. Returns the Enemies spawned.
; 1. Window (scrolling Rooms): sp_win[0] (sp_lo) is the first placement whose scroll coordinate is at least the view's low edge minus the margin, sp_win[1] (sp_hi) the first above the high edge plus
;    the margin; both move from where they were. A Non_Scrolling Room scans every placement.
; 2. Scan: an armed placement of the window whose distance to the view is at most the margin joins the queue and is disarmed (a full queue leaves it armed, R29.22).
; 3. Spawns: up to maxsp times the queued placement with the smallest distance (ties: the smaller index) goes to enemy_spawn at its position; a full pool leaves it queued (R29.17), and so does the
;    Enemies sprite budget (part C2, R29.18): the sprite counts of the live Enemies (enemy_param_table byte 7) plus that of the new one must not be above ENEMY_SPRITE_BUDGET_STUB (task 13.3 replaces it).
; Distance: 0 inside the view, else the gap to the nearest edge on the Scroll_Axis (R29.7), the larger gap of the two axes in a Non_Scrolling Room (view 0,0 to 255,207).
; The C stack holds, from the top: spawns done (0), the blob (1..2), maxsp (3), margin (4). Zero page (the cc65 scratch): ptr1 the placements, ptr2 a placement, ptr3 and ptr4 the view's edges
; on the axis, regsave+0..1 a coordinate, regsave+2..3 the best distance, tmp1 the index, tmp2 the count, tmp3 the best queue slot, tmp4 the best index, sreg the margin in pixels, sreg+1 the slot.
.export _spawn_frame, _spawn_despawn
.import _sp_queue, _sp_armed, _sp_win, _enemy_flags, _enemy_place, _enemy_spawn, _rl_type, _cam_x, _vcam_y
.import _call_bank, _enemy_state, _enemy_def, _enemy_param_table, _enemy_pool_size, _enemy_xl, _enemy_xyhi, _enemy_yl
.import pusha, pushax, incsp5
.importzp sp, ptr1, ptr2, ptr3, ptr4, tmp1, tmp2, tmp3, tmp4, sreg, regsave
SP_NONE = $FF
ENEMY_SPRITE_BUDGET_STUB = 8    ; Sprites of the live Enemies, a stand-in for the Enemies row of the Sprite_Budget until task 13.3 (the configured budget of 20 cannot be exceeded: R30.5 checks the count times Max_Active_Enemies)
.ifdef SPAWN_BANK6
.segment "BANK6"                ; the combined test ROM (task 10.5 part C2a, rom.py): bank 2 is full next to the task 9 code
.else
.segment "BANK2"
.endif
sp_bits: .byte 1, 2, 4, 8, 16, 32, 64, 128
; A = the Sprite count of Enemy definition A (byte 7 of its parameter row). Clobbers ptr3, Y; keeps X.
sp_cnt:
    sta ptr3
    lda #0
    sta ptr3+1
    asl ptr3
    rol ptr3+1
    asl ptr3
    rol ptr3+1
    asl ptr3
    rol ptr3+1
    clc
    lda ptr3
    adc #<(_enemy_param_table+8)
    sta ptr3
    lda ptr3+1
    adc #>(_enemy_param_table+8)
    sta ptr3+1
    ldy #0
    lda (ptr3),y
    rts
; ptr1 and tmp2 from the blob on the C stack
sp_setup:
    ldy #1
    lda (sp),y
    sta ptr2
    iny
    lda (sp),y
    sta ptr2+1
    ldy #14
    lda (ptr2),y
    sta tmp2
    ldy #26
    lda (ptr2),y
    clc
    adc ptr2
    sta ptr1
    iny
    lda (ptr2),y
    adc ptr2+1
    sta ptr1+1
    rts
; ptr2 = ptr1 + 5 * A (clobbers A, Y)
sp_ptr:
    sta ptr2
    ldy #0
    sty ptr2+1
    asl a
    rol ptr2+1
    asl a
    rol ptr2+1
    clc
    adc ptr2
    sta ptr2
    bcc @n
    inc ptr2+1
@n: clc
    lda ptr2
    adc ptr1
    sta ptr2
    lda ptr2+1
    adc ptr1+1
    sta ptr2+1
    rts
; ptr3 = the view's low edge on the scroll axis, ptr4 = the high edge; Y = the offset of that coordinate in a placement
sp_view:
    lda _rl_type
    cmp #1
    bne @v
    lda _cam_x
    sta ptr3
    clc
    adc #255
    sta ptr4
    lda _cam_x+1
    sta ptr3+1
    adc #0
    sta ptr4+1
    ldy #1
    rts
@v: lda _vcam_y
    sta ptr3
    clc
    adc #207
    sta ptr4
    lda _vcam_y+1
    sta ptr3+1
    adc #0
    sta ptr4+1
    ldy #3
    rts
; the distance of the coordinate at (ptr2),Y to ptr3..ptr4: A low, X high
sp_axis:
    lda (ptr2),y
    sta regsave
    iny
    lda (ptr2),y
    sta regsave+1
    lda regsave
    cmp ptr3
    lda regsave+1
    sbc ptr3+1
    bcs @nb
    sec                         ; below the view: low - c
    lda ptr3
    sbc regsave
    tay
    lda ptr3+1
    sbc regsave+1
    tax
    tya
    rts
@nb: lda ptr4
    cmp regsave
    lda ptr4+1
    sbc regsave+1
    bcs @in
    sec                         ; above: c - high
    lda regsave
    sbc ptr4
    tay
    lda regsave+1
    sbc ptr4+1
    tax
    tya
    rts
@in: lda #0
    tax
    rts
; the distance of the placement at ptr2 to the view: A low, X high
sp_dist:
    lda _rl_type
    cmp #1
    beq @sc
    cmp #2
    beq @sc
    lda #0                      ; Non_Scrolling: x against 0..255, y against 0..207
    sta ptr3
    sta ptr3+1
    sta ptr4+1
    lda #255
    sta ptr4
    ldy #1
    jsr sp_axis
    pha
    txa
    pha
    lda #207
    sta ptr4
    ldy #3
    jsr sp_axis
    sta regsave                 ; dy
    stx regsave+1
    pla
    sta ptr3+1                  ; dx
    pla
    sta ptr3
    lda regsave
    cmp ptr3
    lda regsave+1
    sbc ptr3+1
    bcs @dy
    lda ptr3
    ldx ptr3+1
    rts
@dy: lda regsave
    ldx regsave+1
    rts
@sc: jsr sp_view
    jmp sp_axis
; the scroll coordinate of placement A into regsave (clobbers A, Y, ptr2)
sp_coord:
    jsr sp_ptr
    ldy #1
    lda _rl_type
    cmp #1
    beq @r
    ldy #3
@r: lda (ptr2),y
    sta regsave
    iny
    lda (ptr2),y
    sta regsave+1
    rts
; move sp_win[X] to the first placement whose coordinate is at least regsave+2..3
sp_seek:
@up: lda _sp_win,x
    cmp tmp2
    bcs @dn
    jsr sp_coord
    lda regsave
    cmp regsave+2
    lda regsave+1
    sbc regsave+3
    bcs @dn
    inc _sp_win,x
    bne @up
@dn: lda _sp_win,x
    beq @x
    sec
    sbc #1
    jsr sp_coord
    lda regsave
    cmp regsave+2
    lda regsave+1
    sbc regsave+3
    bcc @x
    dec _sp_win,x
    jmp @dn
@x: rts
_spawn_frame:
    pha                         ; Max_Spawns_Per_Frame 0 (not a game value, R29.3): the probe's way to the despawn test (the fixed bank has no room for another probe call); the margin is then the Despawn_Margin
    ldy #0
    lda (sp),y
    bne @sf
    inc sp
    bne @sd
    inc sp+1
@sd: pla
    jmp _spawn_despawn
@sf: pla
    jsr pushax                  ; the blob
    lda #0
    jsr pusha                   ; spawns done
    jsr sp_setup
    ldy #4
    lda (sp),y
    asl a
    asl a
    asl a
    asl a
    sta sreg                    ; the margin in pixels
    lda _rl_type
    cmp #1
    beq @win
    cmp #2
    beq @win
    lda #0
    sta _sp_win
    lda tmp2
    sta _sp_win+1
    jmp @scan
@win: jsr sp_view               ; ptr3..ptr4, the view on the scroll axis
    sec                         ; low bound = low edge - margin, at least 0
    lda ptr3
    sbc sreg
    sta regsave+2
    lda ptr3+1
    sbc #0
    sta regsave+3
    bcs @l
    lda #0
    sta regsave+2
    sta regsave+3
@l: ldx #0
    jsr sp_seek
    clc                         ; high bound = high edge + margin + 1
    lda ptr4
    adc sreg
    sta regsave+2
    lda ptr4+1
    adc #0
    sta regsave+3
    inc regsave+2
    bne @h
    inc regsave+3
@h: ldx #1
    jsr sp_seek
@scan:
    lda _sp_win
    sta tmp1
@s: lda tmp1
    cmp _sp_win+1
    bcs @pick
    and #7
    tay
    lda sp_bits,y
    sta tmp3                    ; the mask
    lda tmp1
    lsr a
    lsr a
    lsr a
    tax
    lda _sp_armed,x
    and tmp3
    beq @nx
    lda tmp1
    jsr sp_ptr
    jsr sp_dist
    cpx #0
    bne @nx
    cmp sreg
    beq @in
    bcs @nx
@in: ldy #0
@fq: lda _sp_queue,y
    cmp #SP_NONE
    beq @put
    iny
    cpy #8
    bne @fq
    beq @nx                     ; the queue is full: stays armed
@put: lda tmp1
    sta _sp_queue,y
    lsr a
    lsr a
    lsr a
    tax
    lda tmp3
    eor #$FF
    and _sp_armed,x
    sta _sp_armed,x
@nx: inc tmp1
    jmp @s
@pick:
    ldy #0
    lda (sp),y
    ldy #3
    cmp (sp),y
    bcc @go
    jmp @end
@go:
    lda #SP_NONE
    sta tmp3
    lda #0
    sta sreg+1
@q: ldx sreg+1
    lda _sp_queue,x
    cmp #SP_NONE
    beq @nq
    sta tmp1
    jsr sp_ptr
    jsr sp_dist
    sta regsave
    stx regsave+1
    ldy tmp3
    cpy #SP_NONE
    beq @take
    lda regsave+1
    cmp regsave+3
    bcc @take
    bne @nq
    lda regsave
    cmp regsave+2
    bcc @take
    bne @nq
    lda tmp1
    cmp tmp4
    bcs @nq
@take: lda regsave
    sta regsave+2
    lda regsave+1
    sta regsave+3
    lda sreg+1
    sta tmp3
    lda tmp1
    sta tmp4
@nq: inc sreg+1
    lda sreg+1
    cmp #8
    bne @q
    lda tmp3
    cmp #SP_NONE
    bne @sp
    jmp @end                    ; nothing queued
@sp:
    lda tmp4
    jsr sp_ptr
    ldy #0                      ; the Enemies sprite budget (R29.18): the new Enemy plus the live ones
    lda (ptr2),y
    jsr sp_cnt
    sta sreg
    ldx #0
@b: cpx _enemy_pool_size
    beq @bc
    lda _enemy_state,x
    and #$E0
    beq @bn
    lda _enemy_def,x
    jsr sp_cnt
    clc
    adc sreg
    bcs @bd
    sta sreg
@bn: inx
    bne @b
@bc: lda sreg
    cmp #ENEMY_SPRITE_BUDGET_STUB+1
    bcc @bo
@bd: jmp @end                   ; over the budget: the placement stays queued
@bo:
    lda tmp3
    pha
    lda tmp4
    pha
    ldy #0
    lda (ptr2),y
    jsr pusha
    ldy #2
    lda (ptr2),y
    tax
    dey
    lda (ptr2),y
    jsr pushax
    ldy #4
    lda (ptr2),y
    tax
    dey
    lda (ptr2),y
    ldy #4
    sty tmp4                    ; the banked call of `#pragma wrapped-call(push, call_bank, 4)` written by hand: tmp4 the bank, ptr4 the address, A and X the argument
    ldy #<_enemy_spawn
    sty ptr4
    ldy #>_enemy_spawn
    sty ptr4+1
    jsr _call_bank
    cmp #$FF
    bne @ok
    pla                         ; the pool is full (R29.17): the placement stays queued
    pla
    jmp @end
@ok: tax
    lda _enemy_flags,x
    ora #$08                    ; EF_PLACED
    sta _enemy_flags,x
    pla
    sta _enemy_place,x
    pla
    tax
    lda #SP_NONE
    sta _sp_queue,x
    ldy #0
    lda (sp),y
    clc
    adc #1
    sta (sp),y
    jsr sp_setup
    jmp @pick
@end: ldy #0
    lda (sp),y
    pha
    jsr incsp5
    pla
    ldx #0
    rts

; ---- unsigned char __fastcall__ spawn_despawn(unsigned char margin, const unsigned char *blob)   (task 10.4 part D; R29.9 to R29.12, R29.19, R29.30; design 5.6 step 6)
; margin is the Despawn_Margin in Metatiles (0 to 16). Call it once a frame after enemy_frame. Returns the Enemies despawned.
; 1. An Enemy that is spawning, active, stunned or knocked_back and farther from the view than the margin (the distance of spawn_frame, from its x and y) is despawned: the state byte becomes 0
;    (R31.13; the entry and its Sprites are free). A placement index of 0xFF (a Summoner Minion) is exempt. The placement stays disarmed (R29.10).
; 2. A queued placement farther than the margin leaves the queue and is armed again (R29.19).
; 3. A disarmed placement farther than the margin is armed again (R29.12), unless it is queued or a pool entry that is not free still owns it (EF_PLACED and enemy_place), so that a placement
;    never has two Enemies. A defeat only frees the entry: the placement stays disarmed until the Player leaves the margin and returns (R29.11, R29.30).
; The scan skips every armed byte that is $FF. C stack from the top: the Enemy's x and y as a 5-byte placement (0..4, read by sp_dist), margin in pixels low and high (5, 6), the despawn count (7),
; the blob (8..9), the margin (10).
; A = placement index: sets its armed bit (clobbers A, X, Y, tmp3)
sp_arm:
    pha
    and #7
    tay
    lda sp_bits,y
    sta tmp3
    pla
    lsr a
    lsr a
    lsr a
    tax
    lda tmp3
    ora _sp_armed,x
    sta _sp_armed,x
    rts
; C = 1 when the distance of the placement at ptr2 (or the buffer) is above the margin on the stack (clobbers A, X, Y, regsave, ptr3, ptr4)
sp_far:
    jsr sp_dist
    sta regsave
    stx regsave+1
    ldy #5
    lda (sp),y
    cmp regsave
    iny
    lda (sp),y
    sbc regsave+1               ; margin - distance: borrow when the distance is larger
    bcs @no
    sec
    rts
@no: clc
    rts
_spawn_despawn:
    jsr pushax                  ; the blob
    lda #0
    jsr pusha                   ; count
    ldy #3
    lda (sp),y                  ; the margin in Metatiles
    pha
    lsr a
    lsr a
    lsr a
    lsr a
    jsr pusha                   ; pixels, high
    pla
    asl a
    asl a
    asl a
    asl a
    jsr pusha                   ; pixels, low
    lda #0
    jsr pusha
    jsr pusha
    jsr pusha
    jsr pusha
    jsr pusha                   ; the 5-byte buffer
    lda #0
    sta tmp1
@e: ldx tmp1
    cpx _enemy_pool_size
    bcs @q
    lda _enemy_state,x
    and #$E0
    beq @en
    cmp #$A0                    ; dying ends by itself
    bcs @en
    lda _enemy_place,x
    cmp #SP_NONE                ; a Minion
    beq @en
    ldy #1
    lda _enemy_xl,x
    sta (sp),y
    iny
    lda _enemy_xyhi,x
    and #$0F
    sta (sp),y
    iny
    lda _enemy_yl,x
    sta (sp),y
    iny
    lda _enemy_xyhi,x
    lsr a
    lsr a
    lsr a
    lsr a
    sta (sp),y
    lda sp
    sta ptr2
    lda sp+1
    sta ptr2+1
    jsr sp_far
    bcc @en
    ldx tmp1
    lda #0
    sta _enemy_state,x
    ldy #7
    lda (sp),y
    clc
    adc #1
    sta (sp),y
@en: inc tmp1
    jmp @e
@q: ldy #9                      ; ptr1 = the placements, tmp2 = their count
    lda (sp),y
    sta ptr2+1
    dey
    lda (sp),y
    sta ptr2
    ldy #14
    lda (ptr2),y
    sta tmp2
    ldy #26
    lda (ptr2),y
    clc
    adc ptr2
    sta ptr1
    iny
    lda (ptr2),y
    adc ptr2+1
    sta ptr1+1
    lda #0
    sta sreg+1                  ; the queue slot
@qs: ldx sreg+1
    lda _sp_queue,x
    cmp #SP_NONE
    beq @qn
    sta tmp1
    jsr sp_ptr
    jsr sp_far
    bcc @qn
    ldx sreg+1
    lda #SP_NONE
    sta _sp_queue,x
    lda tmp1
    jsr sp_arm
@qn: inc sreg+1
    lda sreg+1
    cmp #8
    bne @qs
    lda #0
    sta tmp1
@r: lda tmp1
    cmp tmp2
    bcs @done
    and #7
    bne @rb
    lda tmp1
    lsr a
    lsr a
    lsr a
    tax
    lda _sp_armed,x
    cmp #$FF
    bne @rb
    lda tmp1
    clc
    adc #8
    sta tmp1
    jmp @r
@rb: lda tmp1
    and #7
    tay
    lda sp_bits,y
    sta tmp3
    lda tmp1
    lsr a
    lsr a
    lsr a
    tax
    lda _sp_armed,x
    and tmp3
    bne @rn                     ; armed
    ldy #0                      ; queued?
@rq: lda _sp_queue,y
    cmp tmp1
    beq @rn
    iny
    cpy #8
    bne @rq
    ldx #0                      ; owned by a live Enemy?
@ro: cpx _enemy_pool_size
    beq @rf
    lda _enemy_state,x
    and #$E0
    beq @ron
    lda _enemy_flags,x
    and #$08
    beq @ron
    lda _enemy_place,x
    cmp tmp1
    beq @rn
@ron: inx
    bne @ro
@rf: lda tmp1
    jsr sp_ptr
    jsr sp_far
    bcc @rn
    lda tmp1
    jsr sp_arm
@rn: inc tmp1
    jmp @r
@done:
    ldy #7
    lda (sp),y
    pha
    lda sp
    clc
    adc #11
    sta sp
    bcc @x
    inc sp+1
@x: pla
    ldx #0
    rts
