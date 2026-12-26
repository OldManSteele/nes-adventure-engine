; Light sources of the game ROM (task 28.5; R58.1 to R58.6; design 5.24; decisions D9 to D11). Code bank 6 (bank 7 keeps its free bytes for the Study code of task 28.9); assembled only under -D LIGHTS (the --game ROM of a project with a `lights` entry or an
; unlit Room), so every other ROM keeps its bytes. Calls (game.c, rload.c, through call_bank, bank 6):
;   void light_room(void)    a Room has just been opened (room_load): lt_on from lt_rooms (an unlit Room of any Room_Type; part 2B-1 added the Vertical_Scrolling Room), every Light off.
;   unsigned char light_exit(void)  a Transition_Scroll Doorway was hit (rules.c, before the scroll begins): every Light ends and the outgoing screen is rebuilt dim; 1 while bytes are left or not yet written.
;   void light_load(void)    the end of the Room draw with the NMI and rendering off: the Lights of the frame are written straight into the Attribute bytes of the nametables.
;   void light_force(void)   a Message_Screen or popup closed: every slot is rebuilt (its columns were queued again, dim).
;   void light_frame(unsigned char quiet)   once in a gameplay frame, after the Camera has moved and streamed its column: the Light list, the dirty bytes, at most LIGHTS_BYTES entries into the generic PPU
;                            buffer; on a quiet frame (the spawn phases of game.c with an Enemy live, task 28.5 part 2B-2) the list only, no byte.
; The picture. An unlit Room's map holds dim twin Metatiles (palette 2, build_tool/nesbuild/unlit.py), so the Streaming builders draw it dim with no change. A Light only has to give the cells inside it
; their map palette back: lt_litpal[twin - lt_first] is the palette of the twin's source Metatile (light.c). The code never reads an Attribute byte back: a byte is built from the map and the Light list.
; The Light list. LIGHTS_MAX slots of (cell column, cell row, radius in cells; radius $FF = off): lt_cx/lt_cy/lt_cr is the list of this frame (slot 0 is the Player's, from ph_x and ph_y and lt_pt, the frames
; the Player's Light has left; the others are for the projectiles, part 2), lt_ax/lt_ay/lt_ar the applied list: the Lights that the nametables were last rebuilt for. The byte builder reads the applied list.
; Dirty tracking. A slot is dirty when its current Light differs from its applied one or its lt_force bit is set. One flight at a time (lt_r not LT_OFF): lt_start takes the highest dirty slot (a projectile's Light before the Player's: the Player's running must not hold back a shot, fix after 28.5), makes its box (the cells of the
; applied and the current rectangle, clipped to the Room and to the 17 columns of the Camera window), sets applied = current and clears the force bit; lt_step walks the box in Attribute bytes (2 x 2 cells),
; row by row, and builds and queues each byte whose columns are in the window. A byte is always built from the whole applied list, so a flight rebuilds exactly the bytes that a change of its slot can touch and a
; Light that moves on during a flight is covered by the next flight (box = the position the flight built for and the new one). A Light that moves faster than the budget catches up on later frames; a Light that ends
; or leaves has cr = $FF, so its old cells are rebuilt without it (the dim palette). The Streaming entry is never touched: lt_window sets the force bit of a slot whose applied rectangle meets the columns that
; the Camera has just streamed in (built dim from the twins), and the next flight lights them.
; The vertical ring (task 28.5 part 2B-1; stream_mirror 1: a Vertical_Scrolling Room, or a Non_Scrolling Room that a vertical Transition_Scroll left in that ring). The window is rows (lt_v0, the rows v0 to
; v0 + 13 that the Camera has built), the columns are all 16 (lt_w0 = 0). An Attribute byte holds a pair of ring slots (group_rows of stream.s: page A pairs (0,1) to (10,11), page B (13,14) to (25,26), slots 12
; and 27 alone), so the cursor steps by slot: lt_sl is the slot of the byte's upper row, lt_lo is 1 when the byte's upper slot holds row -1 (the Room's row 0 is the lower half), and the address is the
; Attribute row of the slot ($23C0 + 8 * (1 + slot / 2), or $2BC0 + 8 * ((slot - 13) / 2)). A row that Streaming builds rewrites the whole Attribute row of its pair, so lt_window counts the partner row
; as new as well.
; Cost (measured, docs/maintainer-notes/task-28/28.5-plan.md): the idle frame, the byte builder, the queue entry.
; Zero page: tmp1 to tmp3, ptr1 to ptr3 (ptr3 is the row pointer of lt_q). Clobbers A, X, Y.
.include "config_generated.inc"                     ; LIGHTS_MAX, LIGHTS_BYTES, LIGHTS_PLAYER_R
.importzp tmp1, tmp2, tmp3, tmp4, ptr1, ptr2, ptr3, ptr4, _stream_map, _ppu_head, _ppu_tail, _stream_pending
.import _ph_x, _ph_y, _ph_hbx, _ph_hby, _ph_hbw, _ph_hbh, _ph_paused, _rl_cam, _rl_orig, _rl_h, _rl_index, _rl_type
.ifdef LIGHTS_FADE
.import _call_bank, lt_tiles                        ; fade: light_b.s (code bank 8) writes the Tiles of the cells
.export lt_hm, lt_wm
.endif
.import _col_wlim, _col_mode, _col_rowlo, _col_rowhi, _mt_pal, _ppu_buf, _lt_rooms, _lt_first, _lt_litpal
.import _ph_state, _stream_mirror, _tr_kind, _tr_rec
.import _enemy_state, _enemy_pool_size                ; task 28.5 part 2B-2: the quiet frames (light_frame)
.ifdef LIGHTS_PROJ
.import _proj_kind, _proj_age, _proj_xhi, _proj_yhi, _proj_owner, _lt_wlight       ; task 28.5 part 2A: the Player projectiles and the radius of each Weapon id
.endif
.export _light_frame, _light_room, _light_load, _light_force, _light_exit
.export lt_cx, lt_cy, lt_cr, lt_ax, lt_ay, lt_ar, lt_pt, lt_on, lt_force, lt_w0, lt_c, lt_r, lt_x0, lt_x1, lt_y1, lt_v0, lt_sl, lt_lo    ; the harness reads and writes them
.export lt_byte, lt_run, lt_step, lt_start, lt_emit, lt_window, lt_player                                      ; the measuring tool times them
.if .defined(LIGHTS_PROJ) .and LIGHTS_MAX > 1
.export lt_proj
.endif
lt_bud = ptr2                                       ; the bytes this frame may still queue (zero page scratch, not kept from one call to the next)
lt_steps = ptr2+1                                   ; the positions this frame may still walk
lt_wl = tmp2                                        ; lt_window: the span of the window in units less one (16 columns, 13 rows)
lt_t = ptr1                                         ; the byte being built
lt_ta = ptr1                                        ; the first and the last new column of lt_window
lt_tb = ptr1+1
PPUADDR = $2006
PPUDATA = $2007
PPUSTATUS = $2002
LT_OFF = $FF
.ifdef LIGHTS_FADE
LT_NA = LIGHTS_MAX+1
.else
LT_NA = LIGHTS_MAX
.endif
LT_STEPS = 8                                        ; the most positions (processed or skipped) of the box that one frame walks
RL_VERTICAL = 2
ST_DEAD = 6                                         ; physics.h PH_ST_DEAD
ST_TRANS = 8                                        ; physics.h PH_ST_IN_TRANSITION
TR_DOORWAY = 1                                      ; world.h
.if LIGHTS_PLAYER_R < 1
LT_PR = 1                                           ; the light spell's Light is at least radius 1 (task 28.5 part 2A)
.else
LT_PR = LIGHTS_PLAYER_R
.endif
.segment "BSS"
lt_on:    .res 1                                    ; 1: the Room is unlit and the Lights run (bit 7 as well: light_load, rendering off, writes the bytes straight into the PPU)
lt_cx:    .res LIGHTS_MAX                           ; the Light list of this frame (cell column, cell row, radius or LT_OFF)
lt_cy:    .res LIGHTS_MAX
lt_cr:    .res LIGHTS_MAX
lt_ax:    .res LT_NA                                ; the applied list: the Lights that the nametables were rebuilt for (LIGHTS_FADE: one entry more, the applied Light of the slot before the flight began)
lt_ay:    .res LT_NA
lt_ar:    .res LT_NA
.ifdef LIGHTS_FADE
lt_hm:    .res 1                                    ; fade: the quadrants of the byte at the cursor that show the half-lit twin (lit, but not the centre of any Light)
lt_wm:    .res 1                                    ; fade: the quadrants whose 4 Tiles are rewritten (half-lit now, or half-lit in the old Light of the slot)
.endif
lt_pt:    .res 1                                    ; the frames the Player's Light has left (0: off); the light spell sets it (part 2), the harness may write it
lt_force: .res 1                                    ; bit s: rebuild the rectangle of slot s although it did not change (columns streamed in under it)
lt_w0:    .res 1                                    ; the first Metatile column of the Camera window (rl_cam / 16): the window is lt_w0 to lt_w0 + 16
lt_x0:    .res 1                                    ; the box of the flight: first column (even), last column, last row
lt_x1:    .res 1
lt_y1:    .res 1
lt_c:     .res 1                                    ; the cursor: the upper left cell (even column, even row) of the Attribute byte
lt_r:     .res 1                                    ; LT_OFF: no flight is running
lt_v0:    .res 1                                    ; task 28.5 part 2B-1, a Room in the vertical ring (stream_mirror 1: a Vertical_Scrolling Room or a Non_Scrolling Room that rests in the vertical ring): the first Metatile row of the Camera window (rl_cam / 16); the rows v0 to v0 + 13 are built
lt_sl:    .res 1                                    ; vertical ring: the ring slot of the upper row of the byte at the cursor (the slot of its Attribute row)
lt_lo:    .res 1                                    ; vertical ring: 1 when the byte at the cursor is the lower half of a pair whose upper row is row -1 (lt_r is then its lower row, 0)
.ifdef LIGHTS_PROJ
lt_pa:    .res LIGHTS_MAX                           ; the age of the projectile in each slot (slots 1 and up): the newest projectiles keep the slots
.endif
.segment "BANK6"
lt_bits: .byte 1, 2, 4
; void light_room(void)
_light_room:
    ldx _rl_index
    lda _lt_rooms,x
    sta lt_on                                       ; part 2B-1: a Vertical_Scrolling Room has Lights too (the row path below)
    lda #LT_OFF
    ldx #LIGHTS_MAX-1
:   sta lt_ar,x
    sta lt_cr,x
    dex
    bpl :-
    sta lt_r
    lda #0
    sta lt_force
    sta lt_pt                                       ; task 28.5 part 2A: a Room opened (a load, a respawn, a Transition_Scroll) ends the Player's Light (the spell's time): every Light clears with the Room (R58.6)
    rts
; void light_load(void): the Room is drawn (rendering and the NMI off): the Lights of this moment, straight into the Attribute bytes.
_light_load:
    lda lt_on
    beq @rts
    jsr lt_first_col
    ldx _stream_mirror
    beq :+
    sta lt_v0                                       ; the vertical ring: the window is rows, the columns are all 16
    lda #0
:   sta lt_w0
    jsr lt_player
    lda #$81
    sta lt_on
@again:
    lda #255
    sta lt_bud
    sta lt_steps
    jsr lt_run
    bcs @again
    lda #1
    sta lt_on
@rts:
    rts
; void light_frame(unsigned char quiet): A = quiet. Not 0 on a frame of the spawn scan or the despawn test (game.c: every other gameplay frame, the two phases of GAME_SPAWN_MASK) or, since the fix after 28.5, when stream_pending is set (Streaming built a column or a row in this frame). On such a frame,
; while an Enemy of the pool is live, the window, the Player's Light and the projectile Lights are updated (they are state, kept exact in every frame), but no flight starts and no byte is built, so the
; frame's Light cost is the idle part (task 28.5 part 2B-2: the worst-case frame, R58.8; a byte frame costs up to about 2,300 cycles, the spare of the worst frame is about 1,300 to 1,900, and the spawn
; scan is up to 3,800). The flights run on the other frames, and in every frame while no Enemy is live.
_light_frame:
    ldx lt_on
    beq @rts
    ora _stream_pending                             ; fix after 28.5: a frame whose Streaming entry waits for the NMI (a column or a row built in this frame) is quiet as well while an Enemy is live (its bytes move to the next frame)
    pha
    jsr lt_window
    jsr lt_player
.if .defined(LIGHTS_PROJ) .and LIGHTS_MAX > 1
    jsr lt_proj
.endif
    pla
    beq @go
    ldx _enemy_pool_size                            ; a quiet frame is quiet only while an Enemy is live (the spawn scan and the despawn test of an empty pool cost little, and a Room with no
@live:                                              ; live Enemy has no Enemy and combat work in its frame): the Lights of a Room without Enemies keep one flight step in every frame
    dex
    bmi @go
    lda _enemy_state,x
    beq @live
    rts
@go:
    lda #LIGHTS_BYTES
    sta lt_bud
    lda #LT_STEPS
    sta lt_steps
    jmp lt_run
@rts:
    rts
; void light_force(void): a Message_Screen or a popup has just queued the Room's columns again (the Streaming builder draws them dim): every slot's rectangle is rebuilt from the Light list (task 28.5 part 2A).
_light_force:
    lda #(1 << LIGHTS_MAX) - 1
    sta lt_force
    rts
; unsigned char light_exit(void): a Transition_Scroll is about to begin (rules.c, the frames before begin): every Light ends (R58.6) and its cells are rebuilt dim while the outgoing Room is still the
; loaded one, at most LT_XBYTES bytes a call (they fit the vblank next to a Streaming unit). Returns 1 while the scroll must wait: bytes were queued and the NMI has not written them all, or bytes are left;
; 0 when every cell of the outgoing screen agrees with the empty Light list (task 28.5 part 2B-1). Bit 1 of lt_on: this call queued bytes. A Room that is not unlit returns 0 at once.
LT_XBYTES = 5
_light_exit:
    lda lt_on
    beq @done
    lda _ph_state                                   ; only a Transition_Scroll Doorway: IN_TRANSITION, tr_kind TR_DOORWAY, mode byte 16 of the record 0 (a fade darkens the screen itself)
    cmp #ST_TRANS
    bne @done
    lda _tr_kind
    cmp #TR_DOORWAY
    bne @done
    lda _tr_rec
    sta ptr1
    lda _tr_rec+1
    sta ptr1+1
    ldy #16
    lda (ptr1),y
    bne @done
    lda lt_on
    and #2
    beq @run
    lda _ppu_head
    cmp _ppu_tail
    bne @wait                                       ; the bytes of the call before are not all written yet
@run:
    lda #0
    sta lt_pt
    lda #LT_OFF
    ldx #LIGHTS_MAX-1
:   sta lt_cr,x
    dex
    bpl :-
    lda #$41
    sta lt_on
    lda #LT_XBYTES
    sta lt_bud
    lda #255
    sta lt_steps
    jsr lt_run
    php
    lda #1
    ldx lt_bud
    cpx #LT_XBYTES
    beq :+
    lda #3                                          ; bytes queued: wait for the NMI
:   sta lt_on
    plp
    bcs @wait                                       ; work left (the budget or a full queue)
    cmp #3
    beq @wait
@done:
    lda #0
    tax
    rts
@wait:
    lda #1
    ldx #0
    rts
; A = the first Metatile column of the Camera window: rl_cam / 16 (a Room is at most 4096 pixels wide).
lt_first_col:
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
    ora tmp1
    rts
; The Camera window moved: the slots whose applied rectangle meets the columns that came in (the Streaming builder drew them dim) get their force bit.
; New window f (lt_w0 after this), old window o (tmp1): the new columns are lt_ta to lt_tb.
lt_window:
    lda _stream_mirror
    bne @vert
    lda #16
    sta lt_wl
    jmp lt_win_run
@vert:                                              ; the vertical ring: the same walk on the rows (lt_w0 holds the row window while it runs; the column window stays 0)
    lda lt_v0
    sta lt_w0
    lda #13
    sta lt_wl
    jsr lt_win_run
    lda lt_w0
    sta lt_v0
    lda #0
    sta lt_w0
    rts
lt_win_run:
    jsr lt_first_col
    cmp lt_w0
    bne @moved
    rts
@moved:
    ldx lt_w0
    stx tmp1                                        ; o
    sta lt_w0                                       ; f (the carry of the compare stays: set when f > o)
    bcc @left
    txa                                             ; f > o: the columns o + 17 to f + 16 (f on, after a jump) are new
    sec
    adc lt_wl                                       ; o + wl + 1
    bcc :+
    rts                                             ; o + 17 is past the last column: nothing is new
:   cmp lt_w0
    bcs @a
    lda lt_w0
@a: sta lt_ta
    lda lt_w0
    clc
    adc lt_wl
    bcc @b
    lda #$FF
@b: sta lt_tb
    jmp @span
@left:                                              ; f < o: the columns f to min(o - 1, f + 16) are new
    lda lt_w0
    sta lt_ta
    clc
    adc lt_wl
    bcc @c
    lda #$FF
@c: sta lt_tb
    lda tmp1
    sec
    sbc #1
    cmp lt_tb
    bcs @span
    sta lt_tb
@span:
    lda _stream_mirror
    bne @spanv
    lda lt_ta                                       ; whole Attribute bytes: from the even column to the odd one
    and #$FE
    sta lt_ta
    lda lt_tb
    ora #1
    sta lt_tb
    jmp @slots
@spanv:                                             ; the vertical ring: a row that is built rewrites the whole Attribute byte of its pair, so the partner row (the row above or below) is new as well
    lda lt_ta
    beq :+
    sec
    sbc #1
    sta lt_ta
:   lda lt_tb
    cmp #$FF
    beq @slots
    clc
    adc #1
    sta lt_tb
@slots:
    ldx #LIGHTS_MAX-1
@slot:
    lda lt_ar,x
    cmp #LT_OFF
    beq @next
    tay
    lda _stream_mirror
    bne @vy
    lda lt_ax,x
    jmp @sp
@vy:
    lda lt_ay,x
@sp:
    stx tmp3
    jsr lt_span_y                                   ; A = first column, Y = last column of the rectangle
    ldx tmp3
    cpy lt_ta
    bcc @next                                       ; last column < first new column
    cmp lt_tb
    beq @hit
    bcs @next                                       ; first column > last new column
@hit:
    lda lt_bits,x
    ora lt_force
    sta lt_force
@next:
    dex
    bpl @slot
@rts:
    rts
; A = centre, Y = radius -> A = centre - radius (0 at least), Y = centre + radius (255 at most). Clobbers tmp1, tmp2.
lt_span_y:
    sta tmp1
    sty tmp2
    sec
    sbc tmp2
    bcs :+
    lda #0
:   pha
    lda tmp1
    clc
    adc tmp2
    bcc :+
    lda #$FF
:   tay
    pla
    rts
; Slot 0, the Player's Light: its cell is the centre of the hitbox, its radius LIGHTS_PLAYER_R while lt_pt is not 0 (it counts down one a frame, not in a pause).
lt_player:
    lda _ph_state
    cmp #ST_DEAD
    bne :+
    lda #0
    sta lt_pt                                       ; the death ends the Player's Light (and lt_proj the projectiles'): the respawn load shows the Room dim
:   lda lt_pt
    bne @on
    lda #LT_OFF
    sta lt_cr
    rts
@on:
    lda _ph_paused
    bne :+
    dec lt_pt
:   lda _ph_hbw
    lsr a
    clc
    adc _ph_hbx
    clc
    adc _ph_x+1
    sta tmp1
    lda _ph_x+2
    adc #0
    jsr lt_cell
    sta lt_cx
    lda _ph_hbh
    lsr a
    clc
    adc _ph_hby
    clc
    adc _ph_y+1
    sta tmp1
    lda _ph_y+2
    adc #0
    jsr lt_cell
    sta lt_cy
    lda #LT_PR
    sta lt_cr
    rts
.if .defined(LIGHTS_PROJ) .and LIGHTS_MAX > 1
; Slots 1 to LIGHTS_MAX-1: the Lights of the live Player projectiles whose Weapon has a light_radius (lt_wlight; 255 = none), the cell of the projectile's centre (proj_xhi and proj_yhi are the Metatile
; column and row: the position is 12.4 pixels). More lit projectiles than slots: the newest keep the slots (the smallest proj_age; on a tie the lower projectile slot). Slot 0 is the Player's and is never taken.
; Written every frame before the diff, so a projectile that ends or leaves has radius LT_OFF and its cells go back to the dim palette (R58.3, R58.6). The death frame lights no projectile.
lt_proj:
    ldx #LIGHTS_MAX-1
    lda #LT_OFF
:   sta lt_cr,x
    dex
    bne :-
    lda _ph_state
    cmp #ST_DEAD
    beq @rts
    ldy #0
@next:
    lda _proj_kind,y
    beq @skip
    ldx _proj_owner,y
    lda _lt_wlight,x
    cmp #LT_OFF
    beq @skip
    sta tmp1                                        ; the radius
    lda _proj_age,y
    sta tmp2                                        ; the age of this projectile
    ldx #LIGHTS_MAX-1
    lda #0
    sta tmp3
@scan:
    lda lt_cr,x
    cmp #LT_OFF
    beq @use                                        ; a free slot
    lda lt_pa,x
    cmp tmp3
    bcc @nx
    sta tmp3                                        ; the oldest taken so far (its age; the slot is in tmp1+1 below)
    stx ptr1
@nx:
    dex
    bne @scan
    lda tmp3                                        ; no free slot: this one replaces the oldest only when it is newer
    cmp tmp2
    bcc @skip
    beq @skip
    ldx ptr1
@use:
    lda tmp1
    sta lt_cr,x
    lda tmp2
    sta lt_pa,x
    lda _proj_xhi,y
    sta lt_cx,x
    lda _proj_yhi,y
    bpl :+
    lda #0                                          ; above the Room
:   sta lt_cy,x
@skip:
    iny
    cpy #4
    bne @next
@rts:
    rts
.endif
; A = high byte, tmp1 = low byte of a pixel coordinate -> A = its cell (/ 16; 0 when negative).
lt_cell:
    bmi @zero
    asl a
    asl a
    asl a
    asl a
    sta tmp2
    lda tmp1
    lsr a
    lsr a
    lsr a
    lsr a
    ora tmp2
    rts
@zero:
    lda #0
    rts
; Runs the flights. C set: it stopped with work left (the byte budget, the step budget or a full queue, or a flight began). A frame either starts a flight (lt_start, up to 600 cycles) or builds bytes,
; never both, so no frame pays for both; light_load (bit 7 of lt_on) runs without those limits.
lt_run:
@loop:
    lda lt_r
    cmp #LT_OFF
    bne @fly
    bit lt_on
    bmi @start
    bvs @start                                      ; light_exit (bit 6): the flights follow each other in one call
    lda lt_bud
    cmp #LIGHTS_BYTES
    bne @more                                       ; bytes were built in this frame: the next flight starts in a later one
@start:
    jsr lt_start
    bcc @idle                                       ; C clear: every slot is current
    bit lt_on
    bmi @fly
    bvs @fly
    rts                                             ; C set: the flight is built from the next frame on
@fly:
    lda lt_bud
    beq @more
    lda lt_steps
    beq @more
    dec lt_steps
    jsr lt_step
    bcc @loop
@more:
    sec
@idle:
    rts
; Starts the flight of the first dirty slot. C set: a flight runs (lt_r not LT_OFF); C clear: no slot is dirty.
lt_start:
    ldx #LIGHTS_MAX-1                               ; the highest dirty slot first: a projectile's Light moves a cell in about 5 frames, the Player's in about 10, so the Player's running must not hold back the shot (the Player's slot 0 goes last and catches up when the shot's flights are done)
@next:
    lda lt_force
    and lt_bits,x
    bne @go
    lda lt_cr,x
    cmp lt_ar,x
    bne @go
    cmp #LT_OFF
    beq @nx                                         ; off and applied off: the cell does not matter
    lda lt_cx,x
    cmp lt_ax,x
    bne @go
    lda lt_cy,x
    cmp lt_ay,x
    bne @go
@nx:
    dex
    bpl @next
    clc
    rts
@go:
    lda lt_bits,x
    eor #$FF
    and lt_force
    sta lt_force
    stx tmp3
.ifdef LIGHTS_FADE
    lda lt_ax,x                                     ; fade: the applied Light of the slot before this flight (slot LIGHTS_MAX): its edge cells may show the half-lit twin and are rewritten
    sta lt_ax+LIGHTS_MAX
    lda lt_ay,x
    sta lt_ay+LIGHTS_MAX
    lda lt_ar,x
    sta lt_ar+LIGHTS_MAX
.endif
    lda #$FF
    sta lt_x0                                       ; the box: x0 and y0 (lt_r) are minima, x1 and y1 maxima
    sta lt_r
    lda #0
    sta lt_x1
    sta lt_y1
    lda lt_ar,x                                     ; the applied rectangle
    cmp #LT_OFF
    beq :+
    tay
    lda lt_ax,x
    jsr lt_span_y
    jsr lt_grow_x
    ldx tmp3
    ldy lt_ar,x
    lda lt_ay,x
    jsr lt_span_y
    jsr lt_grow_y
    ldx tmp3
:   lda lt_cr,x                                     ; the current rectangle
    cmp #LT_OFF
    beq :+
    tay
    lda lt_cx,x
    jsr lt_span_y
    jsr lt_grow_x
    ldx tmp3
    ldy lt_cr,x
    lda lt_cy,x
    jsr lt_span_y
    jsr lt_grow_y
    ldx tmp3
:   lda lt_cx,x                                     ; applied = current
    sta lt_ax,x
    lda lt_cy,x
    sta lt_ay,x
    lda lt_cr,x
    sta lt_ar,x
    lda lt_x1                                       ; nothing: both rectangles off
    cmp lt_x0
    bcs :+
    jmp @skip
:
    lda lt_w0                                       ; clip the columns to the window (the byte left of it too: its odd column may be in it) and to the Room
    beq :+
    sec
    sbc #1
    cmp lt_x0
    bcc :+
    sta lt_x0
:   lda lt_w0
    clc
    adc #16
    bcc :+
    lda #$FF
:   cmp lt_x1
    bcs :+
    sta lt_x1
:   lda _col_wlim
    cmp lt_x1
    bcs :+
    sta lt_x1
:   lda _rl_h
    sec
    sbc #1
    cmp lt_y1
    bcs :+
    sta lt_y1
:   lda _stream_mirror
    beq :+
    lda lt_r                                        ; the vertical ring: only the rows v0 to v0 + 13 are built (the other slots hold other rows)
    cmp lt_v0
    bcs @y0
    lda lt_v0
    sta lt_r
@y0:
    lda lt_v0
    clc
    adc #13
    bcc @y1
    lda #$FF
@y1:
    cmp lt_y1
    bcs :+
    sta lt_y1
:   lda lt_x1
    cmp lt_x0
    bcc @skip
    lda lt_y1
    cmp lt_r
    bcc @skip
    lda #0
    sta lt_lo
    lda _stream_mirror
    bne @valign
    lda lt_x0                                       ; whole Attribute bytes: even column and row
    and #$FE
    sta lt_x0
    sta lt_c
    lda lt_r
    and #$FE
    sta lt_r
    ldx tmp3
    sec
    rts
@valign:                                            ; the vertical ring pairs ring slots (group_rows in stream.s): the cursor starts at the upper row of the pair that holds row y0
    lda lt_x0
    and #$FE
    sta lt_x0
    sta lt_c
    lda lt_r
    jsr lt_slot
    sta lt_sl
    cmp #12
    beq @vtop                                       ; slots 12 and 27 stand alone
    cmp #27
    beq @vtop
    cmp #13
    and #1                                          ; (the compare's carry stays) page A: even slots are the upper row of a pair, page B: odd slots
    bcs @pb
    beq @vtop
    bne @vlow
@pb:
    bne @vtop
@vlow:
    dec lt_sl                                       ; the lower row of its pair: the byte starts one slot up
    lda lt_r
    bne :+
    inc lt_lo                                       ; row 0: the upper row is outside the Room, the cursor stays on row 0 as the lower row
    jmp @vtop
:   dec lt_r
@vtop:
    ldx tmp3
    sec
    rts
@skip:
    lda #LT_OFF
    sta lt_r
    ldx tmp3
    jmp @nx
; A = Room row -> A = its ring slot (row mod 28 + rl_orig) mod 28 (the slot_of of stream.s).
lt_slot:
    cmp #28
    bcc :+
    sbc #28
    bcs lt_slot
:   clc
    adc _rl_orig
    cmp #28
    bcc :+
    sbc #28
:   rts
; A = first, Y = last column: x0 = min, x1 = max.
lt_grow_x:
    cmp lt_x0
    bcs :+
    sta lt_x0
:   tya
    cmp lt_x1
    bcc :+
    sta lt_x1
:   rts
lt_grow_y:
    cmp lt_r
    bcs :+
    sta lt_r
:   tya
    cmp lt_y1
    bcc :+
    sta lt_y1
:   rts
; One position of the box. C set: stop (the queue is full).
lt_step:
    lda lt_c                                        ; the byte's columns c and c + 1 must meet the window lt_w0 to lt_w0 + 16
    clc
    adc #1
    cmp lt_w0
    bcc @skip
    lda lt_w0
    clc
    adc #16
    bcs :+
    cmp lt_c
    bcc @skip
:   jsr lt_byte
.ifdef LIGHTS_FADE
    pha
    jsr lt_room                                     ; fade: the byte and its edge cells go to the queue together (C set: no room yet)
    pla
    bcs @rts
    jsr lt_emit
    bcs @rts
    jsr lt_far
.else
    jsr lt_emit
    bcs @rts
.endif
    dec lt_bud
@skip:
    jsr lt_adv
    clc
@rts:
    rts
; The cursor to the next Attribute byte of the box; the flight ends after the last.
lt_adv:
    lda lt_c
    clc
    adc #2
    bcs @row
    cmp lt_x1
    beq @col
    bcc @col
@row:
    lda lt_x0
    sta lt_c
    lda _stream_mirror
    bne @vrow
    lda lt_r
    clc
    adc #2
    bcs @end
@set:
    sta lt_r
    cmp lt_y1
    beq @ok
    bcc @ok
@end:
    lda #LT_OFF
    sta lt_r
@ok:
    rts
@col:
    sta lt_c
    rts
@vrow:                                              ; the vertical ring: a pair is 2 rows, a slot that stands alone (12, 27) 1 row; the first byte of a pair at row 0 has used only 1 row
    lda lt_sl
    ldy #2
    cmp #12
    beq @one
    cmp #27
    bne @adv
@one:
    ldy #1
@adv:
    sty tmp1
    clc
    adc tmp1
    cmp #28
    bcc :+
    sbc #28
:   sta lt_sl
    lda tmp1
    sec
    sbc lt_lo
    sta tmp1
    lda #0
    sta lt_lo
    lda lt_r
    clc
    adc tmp1
    bcc @set
    bcs @end
; One quadrant q of the byte (the four are unrolled): outside the Room 0 (nothing to add), inside a Light the map palette, else the Dim_Palette 2, shifted to bits 2q and 2q + 1 of lt_t.
.macro QUAD q
.local @dim, @done
    lda tmp2
    and #(1 << (q))
    beq @done
    lda tmp1
    and #(1 << (q))
    beq @dim
    ldx #q
    jsr lt_litq
    .repeat 2 * (q)
    asl a
    .endrepeat
    ora lt_t
    sta lt_t
    jmp @done
@dim:
    lda lt_t
    ora #(2 << (2 * (q)))
    sta lt_t
@done:
.endmacro
; A = the Attribute byte of cells (lt_c, lt_r) to (lt_c + 1, lt_r + 1), built from the map and the applied list: a quadrant outside the Room is 0, inside a Light the palette of the map (lt_litpal),
; else the Dim_Palette 2. Bits: upper left, upper right, lower left, lower right. A mask of 4 bits (quadrant q = 2 * row + column) is made once for the byte: tmp2 the quadrants inside the Room, tmp1 the
; quadrants inside a Light (for each Light the columns and the rows of the byte that are within its radius, lt_axis, and the product of the two, lt_prod); only a lit quadrant reads the map.
; A byte with no lit quadrant inside the Room is $AA.
lt_byte:
    lda _col_wlim                                   ; the columns of the byte inside the Room: bit 0 for c, bit 1 for c + 1
    sec
    sbc lt_c
    bcc @c0
    beq @c1
    lda #3
    bne @cs
@c1:
    lda #1
    bne @cs
@c0:
    lda #0
@cs:
    sta tmp3
    lda _rl_h                                       ; the rows: bit 0 for r, bit 1 for r + 1
    sec
    sbc lt_r
    bcc @r0
    beq @r0
    cmp #2
    bcs @r3
    lda #1
    bne @rs
@r3:
    lda #3
    bne @rs
@r0:
    lda #0
@rs:
    ldx _stream_mirror
    beq :+
    jsr lt_vrows                                    ; the vertical ring: the pair's rows
:   asl a
    asl a
    ora tmp3
    tax
    lda lt_prod,x
    sta tmp2                                        ; the quadrants inside the Room
    lda #0
    sta tmp1
.ifdef LIGHTS_FADE
    sta lt_wm                                       ; fade: the quadrants that are the centre of a Light (until the old Light below)
.endif
    ldx #LIGHTS_MAX-1
@slot:
    lda lt_ar,x
    bmi @nx
.ifdef LIGHTS_FADE
    txa
    pha
    jsr lt_fslot                                    ; A = the centre quadrants, ptr1+1 = the plus (centre and edge cells) of this Light
    ora lt_wm
    sta lt_wm
    lda ptr1+1
    ora tmp1
    sta tmp1
    pla
    tax
.else
    sta tmp3                                        ; the radius
    lda lt_c
    sec
    sbc lt_ax,x
    jsr lt_axis
    beq @nx                                         ; no column of the byte is within the radius: the rows need not be tested
    sta ptr1+1
    lda lt_r
    sec
    sbc lt_ay,x
    jsr lt_axis
    ldy lt_lo
    beq :+
    asl a                                           ; the byte's upper row is row -1: the lower row (lt_r) is bit 1
    and #3
:   asl a
    asl a
    ora ptr1+1
    tay
    lda lt_prod,y
    ora tmp1
    sta tmp1
.endif
@nx:
    dex
    bpl @slot
.ifdef LIGHTS_FADE
    lda lt_wm                                       ; half-lit quadrants = lit and not the centre of any Light (the brightest step wins)
    eor #$FF
    and tmp1
    sta lt_hm
    lda lt_ar+LIGHTS_MAX                            ; the old Light of the flight's slot: its edge cells (plus without centre) are rewritten even when they are not half-lit now
    bmi @noold
    ldx #LIGHTS_MAX
    jsr lt_fslot
    eor #$FF
    and ptr1+1
    ora lt_hm
    jmp @haveW
@noold:
    lda lt_hm
@haveW:
    and tmp2
    sta lt_wm
.endif
    lda tmp1
    bne @general
.ifdef LIGHTS_FADE
    lda lt_wm
    bne @general
.endif
    lda tmp2
    cmp #15
    bne @general
    lda #$AA                                        ; the usual byte of a flight: no quadrant lit, none outside the Room
    rts
@general:
    lda #0
    sta lt_t
    lda #$FF
    sta ptr1+1                                      ; the row that ptr3 points to (none yet)
    QUAD 0
    QUAD 1
    QUAD 2
    QUAD 3
    lda lt_t
    rts
; The vertical ring: A = the rows of the byte inside the Room as lt_byte counted them for rows lt_r and lt_r + 1 (bit 0 upper, bit 1 lower) -> the rows of the pair: a slot that stands alone has no lower row, and the
; byte whose upper row is row -1 (lt_lo) has only the lower row.
lt_vrows:
    ldy lt_lo
    beq :+
    lda #2
    rts
:   ldy lt_sl
    cpy #12
    beq @one
    cpy #27
    bne @rts
@one:
    and #1
@rts:
    rts
; A = the coordinate of the byte minus the centre of the Light (C clear when it borrowed), tmp3 = the radius -> A = bit 0 when the coordinate and bit 1 when the coordinate + 1 is within the radius.
lt_axis:
    bcs @pos
    eor #$FF
    adc #1                                          ; the distance, 1 to 255
    cmp tmp3
    bcc @both
    beq @both
    sbc tmp3
    cmp #1
    beq @two
@none:
    lda #0
    rts
@two:
    lda #2
    rts
@pos:
    cmp tmp3
    bcc @both
    beq @one
    lda #0
    rts
@one:
    lda #1
    rts
@both:
    lda #3
    rts
; X = the quadrant (2 * row + column) of the byte at (lt_c, lt_r), lit -> A = the palette of its cell in the map (X kept). ptr1+1 = the row that ptr3 points to ($FF: none).
lt_litq:
    txa
    pha
    lsr a
    clc
    adc lt_r
    sec
    sbc lt_lo                                       ; the byte with the upper row -1: its lower quadrants are on row lt_r
    cmp ptr1+1
    beq @have                                       ; the row pointer of the quadrant before
    sta ptr1+1
    tax
    jsr lt_rowptr
    sta ptr3
    sty ptr3+1
@have:
    pla
    tax
    and #1
    clc
    adc lt_c
    tay
    lda (ptr3),y
    sec
    sbc _lt_first
    bcc @base                                       ; not a twin (a lit Room's cell): its own palette
    tay
    lda _lt_litpal,y
    rts
@base:
    lda (ptr3),y
    tay
    lda _mt_pal,y
    rts
; X = row -> A = low, Y = high byte of the pointer to the row's cells (the lookup of cell_mt in stream.s).
lt_rowptr:
    lda _col_mode
    bne @w16
    lda _col_rowhi,x
    tay
    lda _col_rowlo,x
    rts
@w16:
    txa
    lsr a
    lsr a
    lsr a
    lsr a
    sta tmp3
    txa
    asl a
    asl a
    asl a
    asl a
    clc
    adc _stream_map
    pha
    lda tmp3
    adc _stream_map+1
    tay
    pla
    rts
lt_bit:
    .byte 1, 2, 4, 8
; index = 4 * (the rows of the byte inside the Light, bit 0 for r, bit 1 for r + 1) + the columns -> the quadrants (bit 2 * row + column) inside
lt_prod:
    .repeat 16, i
    .byte (((i >> 2) & i & 1)) | ((((i >> 2) & (i >> 1)) & 1) << 1) | ((((i >> 3) & i) & 1) << 2) | ((((i >> 3) & (i >> 1)) & 1) << 3)
    .endrepeat
; A = the byte for the Attribute byte of cells (lt_c, lt_r): queued in the generic PPU buffer (one entry: 1, address high, address low, data) or, with bit 7 of lt_on, written into the PPU.
; The address of a horizontal ring: Room column c is ring column (c + rl_orig) mod 32, nametable $23C0 (or $27C0 for ring columns 16 to 31) + 8 * (1 + row / 2) + (ring column mod 16) / 2.
; C set: the queue has no room (nothing written).
lt_emit:
    sta lt_t
    lda _stream_mirror
    beq @horiz
    lda lt_sl                                       ; the vertical ring: the Attribute row of the slot, page A ($23C0, tile rows 4 + 2 * slot) or page B ($2BC0, tile rows 2 * (slot - 13))
    ldx #$23
    cmp #13
    bcc @pa
    sbc #13
    ldx #$2B
    lsr a
    jmp @pk
@pa:
    lsr a
    clc
    adc #1
@pk:
    asl a
    asl a
    asl a
    sta tmp1
    lda lt_c
    lsr a
    ora tmp1
    ora #$C0
    sta tmp1                                        ; the address low byte
    stx tmp2                                        ; the address high byte
    jmp @addr
@horiz:
    lda lt_c
    clc
    adc _rl_orig
    and #31
    tax
    lda lt_r
    lsr a
    clc
    adc #1
    asl a
    asl a
    asl a
    sta tmp1
    txa
    and #15
    lsr a
    ora tmp1
    ora #$C0
    sta tmp1                                        ; the address low byte
    txa
    and #16
    lsr a
    lsr a
    ora #$23
    sta tmp2                                        ; the address high byte
@addr:
    lda lt_on
    bmi @direct
    lda _ppu_head                                   ; free = (head - tail - 1) and $7F, at least 4
    clc
    sbc _ppu_tail
    and #$7F
    cmp #4
    bcc @full
    ldx _ppu_tail
    lda #1
    jsr lt_put
    lda tmp2
    jsr lt_put
    lda tmp1
    jsr lt_put
    lda lt_t
    jsr lt_put
    stx _ppu_tail                                   ; one store publishes the entry
    clc
    rts
@full:
    sec
    rts
@direct:
    lda PPUSTATUS
    lda tmp2
    sta PPUADDR
    lda tmp1
    sta PPUADDR
    lda lt_t
    sta PPUDATA
    clc
    rts
.ifdef LIGHTS_FADE
; Fade (experiment, docs/maintainer-notes/task-28/28.5-fade-experiment.md). Every Light has radius 1 (a Config_Error otherwise): its picture is a plus. The centre cell shows the map's Metatile and palette, the 4 edge cells the
; map's palette and the half-lit twin Metatile (dim twin + LIGHTS_TWINS), the 4 corners stay dim. The Attribute byte of a Light is the plus, the nametable part writes the 4 Tiles of each cell in the byte that is half-lit now
; (lt_hm) or was half-lit in the slot's Light before the flight (the old list entry, slot LIGHTS_MAX): a cell that stops being half-lit gets the dim twin back. Cells that no Light touches are never written.
; X = a slot of the list (LIGHTS_MAX: the old Light), its radius is not LT_OFF -> A = the quadrants of the byte at the cursor that are the centre cell of the Light, ptr1+1 = the quadrants of its plus (centre and edges).
; The quadrant mask of rows R and columns C (lt_axis bits: bit 0 the first, bit 1 the second of the pair) is lt_prod[4 * R + C]; the plus is (centre row x square columns) or (square rows x centre column). Clobbers X, Y, tmp3, ptr1.
lt_fslot:
    lda #1
    sta tmp3
    lda lt_c
    sec
    sbc lt_ax,x
    jsr lt_axis
    sta ptr1+1                                      ; the columns within radius 1
    bne :+
    rts                                             ; none: A = 0 and ptr1+1 = 0
:   lda #0
    sta tmp3
    lda lt_c
    sec
    sbc lt_ax,x
    jsr lt_axis
    pha                                             ; the centre column
    lda lt_r
    sec
    sbc lt_ay,x
    jsr lt_axis
    jsr lt_flo
    pha                                             ; the centre row
    lda #1
    sta tmp3
    lda lt_r
    sec
    sbc lt_ay,x
    jsr lt_axis
    jsr lt_flo
    asl a
    asl a
    sta tmp3                                        ; the rows within radius 1, times 4
    pla
    asl a
    asl a
    tay                                             ; the centre row, times 4
    pla
    sta ptr1                                        ; the centre column
    tya
    ora ptr1+1
    tax
    lda lt_prod,x                                   ; centre row x square columns
    sta ptr1+1
    lda tmp3
    ora ptr1
    tax
    lda lt_prod,x                                   ; square rows x centre column
    ora ptr1+1
    sta ptr1+1
    tya
    ora ptr1
    tax
    lda lt_prod,x                                   ; the centre cell
    rts
; A = the row bits of lt_axis -> the same for the byte whose upper row is row -1 (lt_lo): the lower row is bit 1 then.
lt_flo:
    ldy lt_lo
    beq :+
    asl a
    and #3
:   rts
; C set: the queue cannot take the byte and its cells (4 + 4 cells x 2 rows x 5 bytes = 44 free bytes) while the byte has cells to write; a direct write (light_load) always has room.
lt_room:
    lda lt_wm
    beq @ok
    bit lt_on
    bmi @ok
    lda _ppu_head
    clc
    sbc _ppu_tail
    and #$7F
    cmp #44
    bcs @ok
    sec
    rts
@ok:
    clc
    rts
;
; The Tiles of the cells of lt_wm: light_b.s (code bank 8; call_bank from here: the code of bank 6 does not fit the 4 Tile writes).
lt_far:
    lda #8
    sta tmp4
    lda #<lt_tiles
    sta ptr4
    lda #>lt_tiles
    sta ptr4+1
    jmp _call_bank
.endif
lt_put:
    sta _ppu_buf,x
    inx
    txa
    and #$7F
    tax
    rts
