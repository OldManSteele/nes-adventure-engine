; World: the Camera of the loaded Room, and (parts B and C of task 9.1, appended below) the Doorway and Door triggers. Built only with -D WORLD (the task 9
; test ROM and, later, the tour of task 9.6); the view-only and PLAYTEST ROMs do not link it. Documented in engine/docs/asm-routines.md.
; Guide: docs/engineering-notes/task-09/9.1-room-load-camera-and-triggers.md. R10.1 to R10.8, R10.12 to R10.17, R10.19, R11.4, R11.5, R11.10, R11.11, R11.23 to R11.25;
; design 4.1, 4.4, 5.19.
;
;   void camera_start(void)     the Camera for a Room that has just been opened: centred on the Player, clamped (Direct_Load, R14.20)
;   void camera_update(void)    one frame of the Camera: follow the Player, clamp, at most 16 pixels, queue the column or row that becomes visible
;
; The code is in code bank 2 (the $8000 window, DR5; task 9.4 moved it out of bank 0, which the Physics_Step fills), so C reaches it through the bank trampoline (world.h): one banked call per
; routine per frame. request_state (physics.s) is in bank 0, so the triggers reach it through request_state_b0 (a banked call, task 9.4). It calls the Streaming builders in the fixed bank ($E000:
; stream_build, stream_build_row). The Room is read through the data window ($A000), which the
; Room loader (rload.c, room_load) has mapped to the Room's bank for as long as the Room is the current one (design 3.1, rule 1).
;
; Camera rules (R10.12 to R10.17, design 5.19). The Camera has one coordinate, along the Scroll_Axis of the Room_Type: pixels from the start of the Room.
;   Non_Scrolling: fixed at 0 (R10.12). Horizontal_Scrolling: keeps the horizontal center of the Player_Hitbox on screen x 128 (R2.13, task 13A.1).
;   Vertical_Scrolling: keeps the vertical center of the Player_Hitbox on screen y 96 of the 192 line Playfield (R2.14). The Camera is clamped to 0 and to the extent of the Room minus one screen (R10.15, R10.16), moves at most 16 pixels a frame (design 5.19, 4.4 item 1),
;   and the Player keeps moving to the Room edge when the Camera is clamped (R10.17: the Camera does not look at the Player's position beyond the clamp).
; Streaming (R10.19): when the Camera crosses a 16 pixel boundary, one Metatile column (Horizontal_Scrolling) or row (Vertical_Scrolling) is built into
; stream_buf and published for the next NMI: moving forward the one 16 columns (13 rows) past the new first unit, moving back the new first unit. Rows are in a
; ring of 27 slots with Room row r in slot r mod 27 (origin 0, design 4.3).
; Camera staging: stream_cam_x, stream_cam_nt and stream_cam_y, which the NMI copies in the same vblank as the entry.
; Ring origin (task 9.2, rl_orig): a Room that a Transition_Scroll entered does not start at ring column or slot 0. Room column c is at ring column (c + rl_orig) mod 32,
; Room row r in slot (r + rl_orig) mod 27; a Direct_Load sets 0. queue_column, queue_row and cam_stage apply it; transition.c calls queue_column and queue_row too.
;
; Scratch: ptr1 to ptr4, tmp1 to tmp4 (cc65 runtime zero page; the routines are never called from the NMI or the IRQ).
.export _camera_start, _camera_update, camera_update_rts, camera_start_rts
.export _rl_type, _rl_cam, _rl_cam_max, _rl_ring, _rl_blob, _rl_orig
.export _queue_column, _queue_row, _queue_row_edge, _edge_capture
.import _ph_x, _ph_y, _ph_hbx, _ph_hby, _ph_hbw, _ph_hbh
.ifdef SLIDE
.import _ph_sby, _ph_sbh                            ; task 13A.9: the standing hitbox while the Player slides (the Camera follows the standing Player_Hitbox, R2.14)
.endif
.import stream_build, stream_build_row, _stream_buf
ROW_ATTR = 66                                       ; stream.s ROW_ATTR_OFFSET: the 8 attribute bytes of a row entry
.import _srow_edge, _srow_erow, _mt_pal                          ; 2026-12 (task 30.7 decision 1): the outgoing edge row of a vertical Transition_Scroll
.importzp _stream_map, _stream_cam_x, _stream_cam_nt, _stream_cam_y, _stream_pending, _stream_queued
.importzp _srow_ptr, _srow_ptr2, _srow_has2, _srow_bottom
.importzp ptr1, ptr2, ptr3, ptr4, tmp1, tmp2, tmp3, tmp4

RL_NON_SCROLLING = 0                                ; Room_Type codes of the Room_Header (rooms.py)
RL_HORIZONTAL    = 1
RL_VERTICAL      = 2
CAMERA_MAX_STEP  = 16
RING_SLOTS       = 27
RING_PIXELS      = 432
PAGE_B_PIXELS    = 192
ROWS_AHEAD       = 12                               ; moving down, the row that becomes visible is new_row + 12
COLUMNS_AHEAD    = 16

.segment "BSS"
_rl_type:    .res 1                                 ; Room_Type code of the loaded Room (RL_*)
_rl_cam:     .res 2                                 ; the Camera: pixels from the start of the Room along the Scroll_Axis
_rl_cam_max: .res 2                                 ; the largest Camera position: extent minus one screen (0 in a Non_Scrolling Room)
_rl_ring:    .res 2                                 ; Vertical_Scrolling: the ring pixel of the first Playfield scanline (0 to 431, design 4.3)
_rl_blob:    .res 2                                 ; the Room blob of the loaded Room, in the data window (Room_Header, Doors, Doorways, Metatile_Map)
_rl_orig:    .res 1                                 ; the ring origin (task 9.2): Horizontal_Scrolling: the ring column of Room column 0 (0 to 31, even); Vertical_Scrolling: the slot of
                                                    ; Room row 0 (0 to 26); 0 after a Direct_Load. A Non_Scrolling Room has the origin of the ring it rests in (transition.c)

.segment "BANK2"

; The three edges by Room_Type (index 0 is unused: a Non_Scrolling Room has no Camera movement).
edge_left:   .byte 0, 128, 96                      ; the Player's center is kept on this screen position (R2.13, R2.14, task 13A.1): both edges are the centre, no dead zone
edge_right:  .byte 0, 128, 96                      ;   the same value, so the Camera follows every pixel the Player moves (still at most 16 a frame)
centre:      .byte 0, 128, 96                      ; half a screen: the screen position that a Direct_Load puts the Player's center on

; ptr2 = the Player's center on the Scroll_Axis, in Room pixels (16 bit, two's complement: above the Room it is negative). Needs a scrolling Room_Type.
cam_axis:
    lda _rl_type
    cmp #RL_VERTICAL
    beq @vertical
    lda _ph_hbw
    lsr a
    clc
    adc _ph_hbx
    sta tmp1                                        ; hbx + hbw / 2 (a hitbox is inside a sprite of at most 64 pixels, so this fits a byte)
    lda _ph_x+1
    clc
    adc tmp1
    sta ptr2
    lda _ph_x+2
    adc #0
    sta ptr2+1
    rts
@vertical:
.ifdef SLIDE
    lda _ph_sbh                                     ; task 13A.9: while the hitbox is low, the center of the standing one (the screen does not jump when it shrinks)
    beq @standing
    lsr a
    clc
    adc _ph_sby
    jmp @center
@standing:
.endif
    lda _ph_hbh
    lsr a
    clc
    adc _ph_hby
@center:
    sta tmp1
    lda _ph_y+1
    clc
    adc tmp1
    sta ptr2
    lda _ph_y+2
    adc #0
    sta ptr2+1
    rts

; A = the Camera's first Metatile unit: cam / 16 (a byte: the largest Camera is below 4,096).
cam_unit:
    lda _rl_cam+1
    asl a
    asl a
    asl a
    asl a
    sta tmp4
    lda _rl_cam
    lsr a
    lsr a
    lsr a
    lsr a
    ora tmp4
    rts

; A = cam_max / 16 (cam_max is a multiple of 16 and below 4,096).
max_unit:
    lda _rl_cam_max+1
    asl a
    asl a
    asl a
    asl a
    sta tmp4
    lda _rl_cam_max
    lsr a
    lsr a
    lsr a
    lsr a
    ora tmp4
    rts

; Stage the Camera for the NMI (stream.s copies it together with the column or row, so the picture never shows one without the other).
cam_stage:
    lda _rl_type
    cmp #RL_VERTICAL
    beq @vertical
    lda _rl_orig                                    ; ring pixel = Camera + 16 * origin (task 9.2; the origin is 0 after a Direct_Load)
    lsr a
    lsr a
    lsr a
    lsr a
    sta tmp1                                        ; high byte of 16 * origin (0 or 1)
    lda _rl_orig
    asl a
    asl a
    asl a
    asl a
    clc
    adc _rl_cam
    sta _stream_cam_x
    lda _rl_cam+1
    adc tmp1
    and #1                                          ; the ring is 512 pixels wide: bit 8 selects the nametable
    sta _stream_cam_nt
    lda #48                                         ; the Playfield starts at nametable row 6
    sta _stream_cam_y
    rts
@vertical:
    lda #0
    sta _stream_cam_x
    lda _rl_ring+1
    bne @page_b                                     ; 256 or more: page B
    lda _rl_ring
    cmp #PAGE_B_PIXELS
    bcs @page_b
    clc
    adc #48
    sta _stream_cam_y
    lda #0
    sta _stream_cam_nt
    rts
@page_b:
    lda _rl_ring
    sec
    sbc #PAGE_B_PIXELS                              ; the low byte of ring - 192 (at most 239)
    sta _stream_cam_y
    lda #2
    sta _stream_cam_nt
    rts

; ---- Direct_Load Camera: centre the Player on the Scroll_Axis, clamp to the Room. The Room loader has set rl_type and rl_cam_max (and the Player is where the
; caller put it). A Non_Scrolling Room has Camera 0. Out: rl_cam, rl_ring, the staged Camera.
_camera_start:
    lda #0
    sta _rl_cam
    sta _rl_cam+1
    sta _rl_ring
    sta _rl_ring+1
    lda _rl_type
    beq @stage                                      ; Non_Scrolling: fixed Camera (R10.12)
    jsr cam_axis
    lda ptr2+1
    bmi @stage                                      ; the Player's center is before the start of the Room: Camera 0
    ldx _rl_type
    lda ptr2
    sec
    sbc centre,x
    sta ptr3
    lda ptr2+1
    sbc #0
    sta ptr3+1
    bcc @stage                                      ; closer to the start than half a screen: Camera 0
    lda _rl_cam_max                                 ; clamp: cam_max - want, a borrow means want is past the end
    cmp ptr3
    lda _rl_cam_max+1
    sbc ptr3+1
    bcs @take
    lda _rl_cam_max
    sta ptr3
    lda _rl_cam_max+1
    sta ptr3+1
@take:
    lda ptr3
    sta _rl_cam
    lda ptr3+1
    sta _rl_cam+1
    lda _rl_type
    cmp #RL_VERTICAL
    bne @stage
    lda _rl_cam                                     ; ring = cam mod 432 (Room row r is in slot r mod 27, so the ring pixel of the Camera is cam mod 432)
    sta _rl_ring
    lda _rl_cam+1
    sta _rl_ring+1
@mod:
    lda _rl_ring+1
    cmp #1
    bcc @stage
    bne @sub
    lda _rl_ring
    cmp #<RING_PIXELS
    bcc @stage
@sub:
    lda _rl_ring
    sec
    sbc #<RING_PIXELS
    sta _rl_ring
    lda _rl_ring+1
    sbc #>RING_PIXELS
    sta _rl_ring+1
    jmp @mod
@stage:
    jsr cam_stage
camera_start_rts:
    rts

; ---- One frame of the Camera. In: the Player_Position and Player_Hitbox of physics.s (the call comes after the Physics_Step of the frame).
_camera_update:
    lda _rl_type
    bne @scroll
    rts                                             ; Non_Scrolling: the Camera never moves (R10.12)
@scroll:
    jsr cam_axis                                    ; ptr2 = the Player's center
    ldx _rl_type
    lda ptr2+1
    bmi @zero                                       ; above or before the Room: the Camera wants 0
    clc                                             ; ptr4 = cam + left edge: the Player's center left of it pulls the Camera back
    lda _rl_cam
    adc edge_left,x
    sta ptr4
    lda _rl_cam+1
    adc #0
    sta ptr4+1
    lda ptr2
    cmp ptr4
    lda ptr2+1
    sbc ptr4+1
    bcs @not_left
    lda ptr2                                        ; want = center - left edge, or 0 when the center is nearer than that to the Room start
    sec
    sbc edge_left,x
    sta ptr3
    lda ptr2+1
    sbc #0
    sta ptr3+1
    bcs @clamp
@zero:
    lda #0
    sta ptr3
    sta ptr3+1
    beq @clamp
@not_left:
    clc                                             ; ptr4 = cam + right edge
    lda _rl_cam
    adc edge_right,x
    sta ptr4
    lda _rl_cam+1
    adc #0
    sta ptr4+1
    lda ptr4
    cmp ptr2
    lda ptr4+1
    sbc ptr2+1
    bcs @keep                                       ; the center is not right of the right edge: the Camera stays
    lda ptr2
    sec
    sbc edge_right,x
    sta ptr3
    lda ptr2+1
    sbc #0
    sta ptr3+1
    jmp @clamp
@keep:
    lda _rl_cam
    sta ptr3
    lda _rl_cam+1
    sta ptr3+1
@clamp:
    lda _rl_cam_max                                 ; want = min(want, cam_max) (R10.16)
    cmp ptr3
    lda _rl_cam_max+1
    sbc ptr3+1
    bcs @limited
    lda _rl_cam_max
    sta ptr3
    lda _rl_cam_max+1
    sta ptr3+1
@limited:
    lda ptr3                                        ; want against cam: C set when want >= cam
    cmp _rl_cam
    lda ptr3+1
    sbc _rl_cam+1
    bcs @forward_go
    jmp @backward
@forward_go:
    lda ptr3                                        ; forward: step = min(want - cam, 16)
    sec
    sbc _rl_cam
    sta tmp1
    lda ptr3+1
    sbc _rl_cam+1
    bne @forward_max
    lda tmp1
    bne @moves
    jmp @staged                                     ; want = cam: nothing moves
@moves:
    cmp #CAMERA_MAX_STEP + 1
    bcc @forward
@forward_max:
    lda #CAMERA_MAX_STEP
    sta tmp1
@forward:
    jsr cam_unit
    sta tmp3                                        ; the unit before the move
    lda _rl_cam
    clc
    adc tmp1
    sta _rl_cam
    bcc @fwd_ring
    inc _rl_cam+1
@fwd_ring:
    lda _rl_type
    cmp #RL_VERTICAL
    bne @fwd_unit
    lda _rl_ring                                    ; ring += step, modulo 432
    clc
    adc tmp1
    sta _rl_ring
    bcc @fwd_wrap
    inc _rl_ring+1
@fwd_wrap:
    lda _rl_ring+1
    beq @fwd_unit
    lda _rl_ring
    cmp #<RING_PIXELS
    bcc @fwd_unit
    sbc #<RING_PIXELS                               ; the carry is set
    sta _rl_ring
    lda #0
    sta _rl_ring+1
@fwd_unit:
    jsr cam_unit
    cmp tmp3
    bne @crossed
    jmp @staged                                     ; no 16 pixel boundary crossed
@crossed:
    sta tmp3                                        ; the new unit
    jsr max_unit
    cmp tmp3
    beq @none_ahead                                 ; new unit = cam_max / 16: no column (row) is left ahead
    bcs @ahead
@none_ahead:
    jmp @staged
@ahead:
    lda _rl_type                                    ; the one past the edge: 16 columns, or 12 rows, past the new first unit
    cmp #RL_VERTICAL
    beq @fwd_row
    lda tmp3
    clc
    adc #COLUMNS_AHEAD
    jsr queue_column
    jmp @staged
@fwd_row:
    lda tmp3
    clc
    adc #ROWS_AHEAD
    jsr queue_row
    jmp @staged
@backward:
    lda _rl_cam                                     ; back: step = min(cam - want, 16)
    sec
    sbc ptr3
    sta tmp1
    lda _rl_cam+1
    sbc ptr3+1
    bne @back_max
    lda tmp1
    cmp #CAMERA_MAX_STEP + 1
    bcc @back
@back_max:
    lda #CAMERA_MAX_STEP
    sta tmp1
@back:
    jsr cam_unit
    sta tmp3
    lda _rl_cam
    sec
    sbc tmp1
    sta _rl_cam
    bcs @back_ring
    dec _rl_cam+1
@back_ring:
    lda _rl_type
    cmp #RL_VERTICAL
    bne @back_unit
    lda _rl_ring                                    ; ring -= step, modulo 432
    sec
    sbc tmp1
    sta _rl_ring
    lda _rl_ring+1
    sbc #0
    sta _rl_ring+1
    bcs @back_unit
    lda _rl_ring                                    ; below 0: add 432
    clc
    adc #<RING_PIXELS
    sta _rl_ring
    lda _rl_ring+1
    adc #>RING_PIXELS
    sta _rl_ring+1
@back_unit:
    jsr cam_unit
    cmp tmp3
    beq @staged
    pha
    lda _rl_type
    cmp #RL_VERTICAL
    beq @back_row
    pla
    jsr queue_column                                ; moving back: the new first unit
    jmp @staged
@back_row:
    pla
    jsr queue_row
@staged:
    jsr cam_stage
camera_update_rts:                                  ; harness timing hook: the rts below
    rts

; ---- Publish a Metatile column. A = the Room column (0 to 255). The builder puts the column at ring column c mod 32 (a Direct_Load has origin 0); the Transition_Scroll of
; task 9.2 gives a Room an origin (the ring column of Room column 0, even so that the Attribute_Table pairs stay), so the address is moved to ring column (c + origin) mod 32.
; The attribute address of the NMI follows from the tile address, and the 7 attribute bytes (the pair of columns) do not change.
_queue_column:
queue_column:
    pha
    jsr stream_build
    pla
    clc
    adc _rl_orig
    and #31
    tax
    and #$10
    lsr a
    lsr a
    ora #$20                                        ; $20 (NT0) or $24 (NT1)
    sta _stream_buf
    txa
    and #$0F
    asl a
    ora #$C0                                        ; nametable row 6
    sta _stream_buf+1
    lda #1
    sta _stream_pending                             ; publish last: the NMI takes the entry only when this is set
    inc _stream_queued
    rts

; void __fastcall__ edge_capture(unsigned char row) (2026-12, task 30.7 decision 1): the palettes of Room row A of the current Room (call before the destination
; of a vertical Transition_Scroll is opened) into _srow_edge: byte j = n | n << 4, n = pal(2j) | pal(2j+1) << 2; _srow_erow = A + 1. Clobbers A, X, Y, ptr1, tmp1, tmp2, tmp4.
_edge_capture:
    jsr row_address
    ldy #15
    ldx #7
@j:
    lda (ptr1),y                                    ; Metatile 2j + 1
    sty tmp2
    tay
    lda _mt_pal,y
    asl a
    asl a
    sta tmp1
    ldy tmp2
    dey
    lda (ptr1),y                                    ; Metatile 2j
    sty tmp2
    tay
    lda _mt_pal,y
    ora tmp1                                        ; n
    sta tmp1
    asl a
    asl a
    asl a
    asl a
    ora tmp1
    sta _srow_edge,x                                ; n | n << 4
    ldy tmp2
    dey
    dex
    bpl @j
    lda tmp4                                        ; the row (row_address kept it here)
    clc
    adc #1
    sta _srow_erow
    rts
; ptr1 = _stream_map + A * 16: the first byte of Room row A. Clobbers tmp4.
row_address:
    sta tmp4
    lsr a
    lsr a
    lsr a
    lsr a
    sta ptr1+1
    lda tmp4
    asl a
    asl a
    asl a
    asl a
    clc
    adc _stream_map
    sta ptr1
    lda ptr1+1
    adc _stream_map+1
    sta ptr1+1
    rts

; ---- Publish a Metatile row. A = the Room row (0 to 239). The slot is the row mod 27; the partner row of the Attribute_Table byte is the other row that shares it
; (R45.20, task 30): slot 0 (page A tile rows 6 and 7) stands alone as the lower half of its byte, slots 1 to 10 pair as (1,2) (3,4) ..., slot 11 stands alone, slots 12 to 25 pair up from 12, slot 26 stands alone. A partner outside the Room counts
; as palette 0 (srow_has2 = 0).
; queue_row_edge (2026-12, task 30.7 decision 1): the first row of a vertical Transition_Scroll, the destination's edge row. Its Attribute byte can be shared with the
; outgoing Room's edge row (the ring has 27 slots, an odd number); its partner row is then outside the destination, and the partner half takes the outgoing row's
; palettes from _srow_edge (edge_capture, before the destination was opened) instead of palette 0.
_queue_row_edge:
    ldx #1
    jmp qr_mode
_queue_row:
queue_row:
    ldx #0
qr_mode:
    stx ptr2                                        ; 1: an outside partner is the outgoing Room's edge row
    sta tmp1                                        ; the row
    lda tmp1
@mod:
    cmp #RING_SLOTS
    bcc @slot
    sbc #RING_SLOTS                                 ; the carry is set
    bcs @mod
@slot:
    clc
    adc _rl_orig                                    ; slot = (row + origin) mod 27 (task 9.2; the origin is 0 after a Direct_Load)
    cmp #RING_SLOTS
    bcc @slot_ok
    sbc #RING_SLOTS
@slot_ok:
    sta tmp2                                        ; the slot
    lda tmp1
    jsr row_address
    lda ptr1
    sta _srow_ptr
    lda ptr1+1
    sta _srow_ptr+1
    lda #0
    sta _srow_has2
    sta _srow_bottom
    lda tmp2
    beq @slot0                                      ; slot 0: the lower half of its Attribute byte (the HUD's palette 3 is the upper half)
    cmp #11
    beq @built
    cmp #26
    beq @built
    cmp #12
    bcc @low
    sec
    sbc #12                                         ; slots 12 to 25: ((slot - 12) xor 1) + 12
    eor #1
    clc
    adc #12
    jmp @partner
@slot0:
    lda #1
    sta _srow_bottom
    jmp @built
@low:
    sec
    sbc #1                                          ; slots 1 to 10: ((slot - 1) xor 1) + 1
    eor #1
    clc
    adc #1
@partner:
    cmp tmp2
    bcc @above                                      ; the partner slot is below this slot's number: this row is the lower of the pair
    lda tmp1                                        ; the partner row is the next row
    clc
    adc #1
    sta tmp3
    jsr max_unit
    clc
    adc #ROWS_AHEAD                                 ; the Room height in rows
    cmp tmp3
    bcc @outside                                    ; (h <= r + 1: the next row is outside the Room)
    beq @outside
    lda tmp3
    bne @second
@above:
    lda #1
    sta _srow_bottom
    lda tmp1
    beq @outside                                    ; row 0 has no row above it
    sec
    sbc #1
@second:
    jsr row_address
    lda ptr1
    sta _srow_ptr2
    lda ptr1+1
    sta _srow_ptr2+1
    lda #1
    sta _srow_has2
    jmp @built
@outside:
    lda ptr2
    beq @built                                      ; palette 0 for a partner row outside the Room
    inc ptr2                                        ; 2: merge the outgoing Room's edge row into the empty half after the build (queue_row_edge)
@built:
    lda tmp2
    jsr stream_build_row
    lda ptr2
    cmp #2
    bne @published
    lda #$F0                                        ; the half to fill: the high one when this row is the upper one (the row builder left it 0), else the low one
    ldy _srow_bottom
    beq :+
    lda #$0F
:   sta tmp1
    ldx #7
@merge:
    lda _srow_edge,x
    and tmp1
    ora _stream_buf+ROW_ATTR,x
    sta _stream_buf+ROW_ATTR,x
    dex
    bpl @merge
@published:
    lda #1
    sta _stream_pending
    inc _stream_queued
    rts

; ==================================================================================================== the Doorway and Door triggers (task 9.1, parts B and C)
;
;   unsigned char __fastcall__ triggers_test(unsigned char pad)    A = the buttons held this frame (the same byte the Physics_Step got)
;
; Call once a frame, after the Physics_Step (design 5.19: "the Physics_Step end tests"), before the attack update of task 10. Returns TR_* in A (X = 0) and
; in tr_kind; for a hit, tr_index is the Doorway or Door index in the Room (the order of the Room blob, rooms.py) and tr_rec the address of its record in the
; data window, from which the transition (9.2, 9.3) reads the destination Room, the destination index, the Entry_Position and the mode.
;   TR_DOORWAY  (R11.4) the Player_Hitbox overlaps a Doorway trigger region and the Player moves in its Transition_Direction: left or right, the horizontal
;               velocity has that sign or the d-pad holds that direction (a Player clamped at the Room edge has a velocity of 0, physics.s); up or down, the
;               vertical velocity has that sign.
;   TR_DOOR     (R11.23) up newly pressed (held now, not in the previous call), the Player_State GROUNDED, the horizontal center of the Player_Hitbox
;               (x + hbx + hbw / 2, as damage_player) inside the Door's region and the hitbox overlapping it vertically, the Door not locked.
;   TR_LOCKED   (R11.25) the same press in front of a Door whose Ability_Gate is locked: no transition; the caller plays the blocked sound (task 13.4); it shows
;               no message and changes no HUD row (task 13A.11).
; A TR_DOORWAY or TR_DOOR result asks for PH_ST_IN_TRANSITION (request_state) on the same call: the Room_Transition begins on this frame, every later
; Doorway and Door test is skipped while it runs (R11.5, R11.24), and the state's button mask (0) lets no attack fire on this frame (R11.23).
; Nothing is tested while the Player is DEAD, FROZEN (R11.24) or IN_TRANSITION, while the game is paused, or while tr_sealed is set (a Boss
; seal, R11.10, R11.24). A Doorway or Door whose gate byte names a gate whose bit is set in tr_gates is locked (R11.11, R11.25).
;
; Inputs that later tasks own, as RAM the caller sets: tr_sealed (non-zero while the Room's exits are sealed: the Boss task), tr_gates (bit g set
; while Ability_Gate g of the Room is locked: the Ability_Gate tasks 11.4 and 19.1; the Build_Tool writes NO_GATE ($FF) in every gate byte today).
;
; Coordinates. The Player's edges are 16 bit and signed (the Player may be above the top of the Room); the regions are unsigned. Every value is compared with
; its high byte xor $80, which makes signed order unsigned. Scratch: ptr1 (record), ptr2 left, ptr3 right (exclusive), ptr4 top, sreg bottom (exclusive),
; tmp1 (records left), tmp2 (the up press), tmp3 and tmp4.
.export _triggers_test, triggers_test_rts
.export _tr_kind, _tr_index, _tr_rec, _tr_prev, _tr_sealed, _tr_gates, _tr_from
.import _request_state, _ph_state, _ph_paused, _ph_vx, _ph_vy
.ifdef DRIFT
.import _ph_drift                                   ; task 13B.6: 1 right, 2 left while a drifting Metatile carries the Player (R54.4: a push into a Doorway counts as walking into it)
.endif
.importzp sreg

TR_NONE    = 0
TR_DOORWAY = 1
TR_DOOR    = 2
TR_LOCKED  = 3
ST_GROUNDED      = 0                                ; Player_State codes (physics.s)
ST_DEAD          = 6
ST_FROZEN        = 7
ST_IN_TRANSITION = 8
ST_GRAPPLING     = 9
PAD_RIGHT = $01
PAD_LEFT  = $02
PAD_UP    = $08
HDR_DOORWAYS = 12                                   ; Room_Header (rooms.py, emit_room_blob): counts of Doorways and Doors, offsets of their sections
HDR_DOORS    = 13
HDR_DOORS_AT    = 22
HDR_DOORWAYS_AT = 24
DOORWAY_SIZE = 19                                   ; index, x, y, w, h (u16), direction, dest Room, dest index, entry x, y (u16), mode, flags, gate
DOORWAY_DIR  = 9
DOORWAY_GATE = 18
DOOR_SIZE    = 17                                   ; index, x, y, w, h (u16), dest Room, dest index, entry x, y (u16), flags, gate
DOOR_GATE    = 16
NO_GATE      = $FF

.segment "BSS"
_tr_kind:   .res 1                                  ; TR_* of the last call
_tr_index:  .res 1                                  ; the Doorway or Door index of a hit
_tr_rec:    .res 2                                  ; the address of its record in the data window
_tr_prev:   .res 1                                  ; the buttons of the previous call (an up press is up held now and not then)
_tr_from:   .res 1                                  ; task 9.4: the Player_State before the hit asked for IN_TRANSITION (the arrival rule of R14.23 needs CLIMBING)
_tr_sealed: .res 1                                  ; input: non-zero while a Boss seal is on (R11.10, R11.24)
_tr_gates:  .res 1                                  ; input: bit g set while Ability_Gate g of the Room is locked (R11.11, R11.25)

.segment "BANK2"
gate_bit:   .byte $01, $02, $04, $08, $10, $20, $40, $80

; C set when the region at (ptr1) + 1 (x, y, w, h, u16 each) overlaps [ptr2, ptr3) x [ptr4, sreg). Clobbers A, Y, tmp3, tmp4.
tr_overlap:
    ldy #1
    lda (ptr1),y
    sta tmp3
    iny
    lda (ptr1),y
    eor #$80
    sta tmp4                                        ; rx (biased)
    lda tmp3                                        ; rx < right
    cmp ptr3
    lda tmp4
    sbc ptr3+1
    bcs @no
    ldy #5
    lda tmp3
    clc
    adc (ptr1),y
    sta tmp3
    iny
    lda tmp4
    adc (ptr1),y
    sta tmp4                                        ; rx + w
    lda ptr2                                        ; left < rx + w
    cmp tmp3
    lda ptr2+1
    sbc tmp4
    bcs @no
    ldy #3
    lda (ptr1),y
    sta tmp3
    iny
    lda (ptr1),y
    eor #$80
    sta tmp4                                        ; ry
    lda tmp3                                        ; ry < bottom
    cmp sreg
    lda tmp4
    sbc sreg+1
    bcs @no
    ldy #7
    lda tmp3
    clc
    adc (ptr1),y
    sta tmp3
    iny
    lda tmp4
    adc (ptr1),y
    sta tmp4                                        ; ry + h
    lda ptr4                                        ; top < ry + h
    cmp tmp3
    lda ptr4+1
    sbc tmp4
    bcs @no
    sec
    rts
@no:
    clc
    rts

; Z clear (A non-zero) when the gate byte at (ptr1),Y names a locked gate.
tr_locked:
    lda (ptr1),y
    cmp #8
    bcs @open                                       ; NO_GATE, or a gate the bitmask cannot hold: not locked
    tay
    lda gate_bit,y
    and _tr_gates
    rts
@open:
    lda #0
    rts

; ptr1 = rl_blob + the 16 bit offset at rl_blob + Y.
tr_section:
    lda _rl_blob
    sta ptr1
    lda _rl_blob+1
    sta ptr1+1
    lda (ptr1),y
    clc
    adc _rl_blob
    tax
    iny
    lda (ptr1),y
    adc _rl_blob+1
    sta ptr1+1
    stx ptr1
    rts

; Advance ptr1 by A bytes.
tr_next:
    clc
    adc ptr1
    sta ptr1
    bcc @done
    inc ptr1+1
@done:
    rts

_triggers_test:
    tax                                             ; the buttons
    lda _tr_prev                                    ; the up press: held now, not in the previous call
    eor #$FF
    stx _tr_prev
    sta tmp2
    txa
    and tmp2
    and #PAD_UP
    sta tmp2
    lda #TR_NONE
    sta _tr_kind
    lda _ph_paused
    bne @out
    lda _tr_sealed
    bne @out
    lda _ph_state
    cmp #ST_DEAD                                    ; the held states: DEAD, FROZEN (R11.24), IN_TRANSITION (R11.5, R11.24)
    beq @out
    cmp #ST_FROZEN
    beq @out
    cmp #ST_IN_TRANSITION
    beq @out
    cmp #ST_GRAPPLING                               ; a Doorway reached during the pull is ignored until the pull ends (task 10.6, decision 7)
    beq @out
    lda _ph_hbx                                     ; the hitbox edges, biased
    clc
    adc _ph_x+1
    sta ptr2
    lda _ph_x+2
    adc #0
    eor #$80
    sta ptr2+1
    lda _ph_hbw
    clc
    adc ptr2
    sta ptr3
    lda ptr2+1
    adc #0
    sta ptr3+1
    lda _ph_hby
    clc
    adc _ph_y+1
    sta ptr4
    lda _ph_y+2
    adc #0
    eor #$80
    sta ptr4+1
    lda _ph_hbh
    clc
    adc ptr4
    sta sreg
    lda ptr4+1
    adc #0
    sta sreg+1
    jsr tr_doorways
    bcs @fired
    lda tmp2
    beq @out                                        ; no up press: no Door
    lda _ph_state
    bne @out                                        ; GROUNDED only (R11.23)
    jsr tr_doors
    bcc @out
    lda _tr_kind
    cmp #TR_LOCKED
    beq @out
@fired:
    lda _ph_state                                   ; the state the Player leaves (task 9.4, R14.23: a climbing Player may arrive climbing)
    sta _tr_from
    lda #ST_IN_TRANSITION                           ; the Room_Transition begins on this frame
    jsr request_state_b0
@out:
    lda _tr_kind
    ldx #0
triggers_test_rts:                                  ; harness timing hook: the rts below
    rts

; request_state (physics.s, bank 0) from this bank (task 9.4): both banks map at $8000, so a plain jsr would run bank 2's bytes. This is the banked call of
; `#pragma wrapped-call(push, call_bank, 0)` written by hand for the assembler: tmp4 = the bank, ptr4 = the address, A = the state (X = 0, the high byte of the
; argument), then a tail jump into the trampoline, which maps bank 0, calls, and maps this bank again. Returns what request_state returns (A = 1 changed, 0 blocked).
; Clobbers A, X, Y, tmp1 to tmp4, ptr4. It is the only way that code in this bank reaches the state machine; C code in this bank includes physics.h, which declares
; request_state as a banked call.
.export request_state_b0
.import _call_bank
request_state_b0:
    ldy #0
    sty tmp4
    ldy #<_request_state
    sty ptr4
    ldy #>_request_state
    sty ptr4+1
    ldx #0
    jmp _call_bank

; The Doorways of the Room. C set and tr_kind, tr_index, tr_rec filled on a hit. The buttons are tr_prev (stored by this call).
tr_doorways:
    ldy #HDR_DOORWAYS
    jsr tr_count
    beq @none
    ldy #HDR_DOORWAYS_AT
    jsr tr_section
    ldx #0
@loop:
    jsr tr_overlap
    bcc @next
    ldy #DOORWAY_DIR                                ; moving in the Transition_Direction (left 0, right 1, up 2, down 3)
    lda (ptr1),y
    beq @left
    cmp #1
    beq @right
    cmp #2
    beq @up
    lda _ph_vy+1                                    ; down: vy > 0
    bmi @next
    ora _ph_vy
    beq @next
    bne @gate
@up:
    lda _ph_vy+1                                    ; up: vy < 0
    bpl @next
    bmi @gate
@left:
    lda _tr_prev
    and #PAD_LEFT
    bne @gate
.ifdef DRIFT
    lda _ph_drift
    cmp #2
    beq @gate
.endif
    lda _ph_vx+1                                    ; vx < 0
    bpl @next
    bmi @gate
@right:
    lda _tr_prev
    and #PAD_RIGHT
    bne @gate
.ifdef DRIFT
    lda _ph_drift
    cmp #1
    beq @gate
.endif
    lda _ph_vx+1                                    ; vx > 0
    bmi @next
    ora _ph_vx
    beq @next
@gate:
    ldy #DOORWAY_GATE
    jsr tr_locked
    bne @next                                       ; a locked Ability_Gate guards it (R11.11)
    lda #TR_DOORWAY
    jmp tr_hit
@next:
    lda #DOORWAY_SIZE
    jsr tr_next
    inx
    cpx tmp1
    bne @loop
@none:
    clc
    rts

; The Doors of the Room (the caller has checked the up press and the GROUNDED state). The horizontal test is the center column [c, c + 1). C set on a hit
; (tr_kind TR_DOOR, or TR_LOCKED when its gate is locked).
tr_doors:
    ldy #HDR_DOORS
    jsr tr_count
    beq @none
    lda _ph_hbw                                     ; left = x + hbx + hbw / 2, right = left + 1
    lsr a
    clc
    adc _ph_hbx
    clc
    adc _ph_x+1
    sta ptr2
    lda _ph_x+2
    adc #0
    eor #$80
    sta ptr2+1
    lda ptr2
    clc
    adc #1
    sta ptr3
    lda ptr2+1
    adc #0
    sta ptr3+1
    ldy #HDR_DOORS_AT
    jsr tr_section
    ldx #0
@loop:
    jsr tr_overlap
    bcc @next
    ldy #DOOR_GATE
    jsr tr_locked
    beq @open
    lda #TR_LOCKED                                  ; R11.25: no transition
    jmp tr_hit
@open:
    lda #TR_DOOR
    jmp tr_hit
@next:
    lda #DOOR_SIZE
    jsr tr_next
    inx
    cpx tmp1
    bne @loop
@none:
    clc
    rts

; tmp1 = A = the count at rl_blob + Y (Z set when 0).
tr_count:
    lda _rl_blob
    sta ptr1
    lda _rl_blob+1
    sta ptr1+1
    lda (ptr1),y
    sta tmp1
    rts

; A hit: A = the TR_* kind, X = the index, ptr1 = the record. C set.
tr_hit:
    sta _tr_kind
    stx _tr_index
    lda ptr1
    sta _tr_rec
    lda ptr1+1
    sta _tr_rec+1
    lda _tr_kind                                    ; 2026-12 (task 30.7): a vertical Transition_Scroll Doorway keeps the outgoing edge row now (edge_capture), in the trigger frame,
    cmp #TR_DOORWAY                                 ; so that the first frame of the scroll does not pay for it (the Camera does not move before the scroll)
    bne @done
    ldy #16
    lda (ptr1),y
    bne @done                                       ; a Fade_Transition Doorway
    ldy #9
    lda (ptr1),y
    cmp #2
    bcc @done                                       ; left or right
    and #1
    beq :+
    lda #11                                         ; down: the bottom visible row; up: the top one
:   sta tmp2
    lda _rl_cam+1
    asl a
    asl a
    asl a
    asl a
    sta tmp1
    lda _rl_cam
    lsr a
    lsr a
    lsr a
    lsr a
    ora tmp1                                        ; the Camera row (the Camera is on a 16 pixel line, or the scroll is refused)
    clc
    adc tmp2
    jsr _edge_capture
@done:
    sec
    rts
