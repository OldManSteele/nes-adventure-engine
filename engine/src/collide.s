; Metatile lookup of the Collision_System (task 8.1; R9.12, R9.14, R9.23; design 5.2, D6). Documented in engine/docs/asm-routines.md.
;
; Pixel position in, Metatile out: divide x and y by 16 (R9.14), find the byte of the Room map, return the Metatile index or its props byte.
;   unsigned char __fastcall__ tile_at(unsigned int x, unsigned int y)    Metatile index at the pixel (x, y)
;   unsigned char __fastcall__ props_at(unsigned int x, unsigned int y)   props byte of that Metatile: Collision_Type in bits 0 to 2
;   void __fastcall__ col_set_room(unsigned char rows)                    prepare the lookup for the Room that is loaded
; A pixel outside the Room (x at or past width * 16, y at or past rows * 16, or a negative value, which is a large unsigned one) gives
; 0 from both functions: the callers clamp the Player and the Entities to the Room, and the lookup does not make up a Metatile.
;
; Room map access (design 5.2). The map is row-major, one byte per Metatile (R9.10). The map pointer and the width are the ones Streaming uses
; (`stream_map`, `stream_w`: the Room loader sets them), so the lookup adds no zero page. A Room that is 16 Metatiles wide (Vertical_Scrolling,
; Non_Scrolling) has up to 240 rows, and row * 16 is a shift. Any other width (Horizontal_Scrolling, 32 to 256, always 13 rows) uses a table of
; 13 row pointers that col_set_room builds at Room load, in RAM (not zero page: an indexed read costs the same). Both paths end with the
; column in Y and `lda (ptr3),y`.
;
; The map is in the data window ($A000) of the current Room: the Room loader maps its bank before it calls col_set_room, and the lookup never
; switches banks (design 3.1, rule 1). Scratch: ptr1, ptr2, ptr3 and tmp1 of the cc65 runtime, as the runtime's own routines use them; the
; routines are never called from the NMI or the IRQ.
.export _tile_at, _props_at, _col_set_room
.export col_find                                    ; the register interface for assembly callers (see below)
.export tile_at_after, props_at_after, tile_at_rts, props_at_rts                   ; harness timing hooks: the instruction after each `jsr col_find`, and the `rts` of each C entry
.export _col_ylim, _col_wlim, _col_mode, _col_rowlo, _col_rowhi
.importzp sp, ptr1, ptr2, ptr3, tmp1
.importzp _stream_map, _stream_w
.import _mt_props                                   ; props array of the Metatile_Table (bits 0 to 2: Collision_Type, 3 and 4: palette, 5: dynamic)

COL_TABLE_ROWS = 13                                 ; rows of a Room that is not 16 wide (R10.10)

.segment "BSS"
_col_ylim:   .res 2                                 ; rows * 16: the first y pixel below the Room (at most 13 rows when the width is not 16)
_col_wlim:   .res 1                                 ; width - 1, low byte (the last column; 255 for a width of 256)
_col_mode:   .res 1                                 ; 1: width 16, row * 16; 0: the table of row pointers
_col_rowlo:  .res COL_TABLE_ROWS                    ; address of the first Metatile of each row: low bytes
_col_rowhi:  .res COL_TABLE_ROWS                    ;   and high bytes

.segment "CODE"

; ---- col_set_room(rows): call after the Room loader has set stream_map and stream_w and mapped the Room's bank. A = rows (1 to 240).
_col_set_room:
    cmp #COL_TABLE_ROWS + 1
    bcc @rows_ok
    ldx _stream_w+1                                 ; more than 13 rows are only possible at width 16; clamp the others
    bne @clamp
    ldx _stream_w
    cpx #16
    beq @rows_ok
@clamp:
    lda #COL_TABLE_ROWS
@rows_ok:
    pha
    asl a
    asl a
    asl a
    asl a
    sta _col_ylim                                   ; rows * 16, low byte
    pla
    lsr a
    lsr a
    lsr a
    lsr a
    sta _col_ylim+1                                 ; and high byte
    lda _stream_w
    sec
    sbc #1
    sta _col_wlim
    lda _stream_w+1
    bne @table
    lda _stream_w
    cmp #16
    bne @table
    lda #1
    sta _col_mode
    rts
@table:
    lda #0
    sta _col_mode
    lda _stream_map
    sta ptr1
    lda _stream_map+1
    sta ptr1+1
    ldx #0
@row:
    lda ptr1
    sta _col_rowlo,x
    clc
    adc _stream_w
    sta ptr1
    lda ptr1+1
    sta _col_rowhi,x
    adc _stream_w+1
    sta ptr1+1
    inx
    cpx #COL_TABLE_ROWS
    bne @row
    rts

; ---- col_find: the register interface for assembly callers (task 8.2 and later).
; In: ptr1 = y pixel, ptr2 = x pixel (16 bits each). Out: C clear and A = Metatile index, or C set and A = 0 when the pixel is outside the Room.
; Clobbers X, Y, ptr1, ptr3, tmp1. It is also the body of tile_at and props_at.
; y is checked first against rows * 16 (16 bits). Width 16: the offset of the Metatile is (y & $FFF0) + x / 16 (the row times 16 is y with its
; low nibble cleared), so x must be below 256 and no shift of y is needed. Other widths: the row is y / 16 (y is below 208 here, so its high
; byte is 0), the column is x / 16 (12 bits), and the row pointer comes from the table.
col_find:
    lda _col_mode
    bne @wide16
    lda ptr1+1                                      ; table path: y is below 208, so its high byte is 0
    bne @out                                        ; (a negative y is a large unsigned one)
    lda ptr1
    cmp _col_ylim
    bcs @out
    lsr a
    lsr a
    lsr a
    lsr a
    tax                                             ; X = row
    lda ptr2+1
    cmp #$10                                        ; x of 4096 or more: outside (the Room is at most 256 columns)
    bcs @out
    asl a
    asl a
    asl a
    asl a
    sta tmp1
    lda ptr2
    lsr a
    lsr a
    lsr a
    lsr a
    ora tmp1                                        ; A = column = x / 16
    cmp _col_wlim
    beq @inside
    bcs @out
@inside:
    tay                                             ; Y = column
    lda _col_rowlo,x                                ; the pointer of the row
    sta ptr3
    lda _col_rowhi,x
    sta ptr3+1
    lda (ptr3),y
    clc
    rts
@wide16:
    lda ptr1+1
    cmp _col_ylim+1
    bcc @y_ok                                       ; high byte below the limit's: inside
    bne @out                                        ; above it: outside
    lda ptr1
    cmp _col_ylim
    bcs @out
@y_ok:
    lda ptr2+1
    bne @out                                        ; x of 256 or more
    lda ptr2
    lsr a
    lsr a
    lsr a
    lsr a
    sta tmp1                                        ; column, 0 to 15
    lda ptr1
    and #$F0
    ora tmp1                                        ; low byte of row * 16 + column
    clc
    adc _stream_map
    sta ptr3
    lda ptr1+1                                      ; high byte of row * 16
    adc _stream_map+1
    sta ptr3+1
    ldy #0
    lda (ptr3),y
    clc
    rts
@out:
    lda #0
    sec
    rts

; The C entries. __fastcall__: y arrives in A (low) and X (high), x was pushed on the cc65 software stack (low byte first at (sp),0), and the
; callee removes it. Both read the arguments, pop them by adding 2 to sp (low byte first, carry into the high byte, the way cc65's own incsp2
; does it), then call col_find.
.macro COL_ARGS after
    sta ptr1
    stx ptr1+1
    ldy #0
    lda (sp),y
    sta ptr2
    iny
    lda (sp),y
    sta ptr2+1
    lda sp
    clc
    adc #2
    sta sp
    bcc :+
    inc sp+1
:   jsr col_find
after:                                              ; the harness times col_find from its first instruction to here
.endmacro

_tile_at:
    COL_ARGS tile_at_after
    ldx #0
tile_at_rts:
    rts

_props_at:
    COL_ARGS props_at_after
    bcs @outside                                    ; outside the Room: 0 (collision type empty), not the props of Metatile 0
    tay
    lda _mt_props,y
@outside:
    ldx #0
props_at_rts:
    rts
.ifdef PLAYTEST
; ---- The hazard test of the stand-in loops (playtest.c, the 8.7 demo and the tour; task 9.7). Only in builds with -D PLAYTEST, so the view-only and task 9 test ROMs do not change.
;   unsigned char col_hazard_box(void)   1 when a cell under the box holds a hazard Metatile (Collision_Type 3), else 0
; In: col_hb_x0, col_hb_y0 = the pixel of the first cell (a multiple of 16, at least 0), col_hb_x1, col_hb_y1 = the last pixel of the box (16 bits each). Out: on a hit, col_hb_x0
; is the x pixel of the hazard cell. Each cell goes through col_find, so a cell past the right or the bottom edge is empty: the test works for a Room of any type and size.
.export _col_hazard_box, _col_hb_x0, _col_hb_y0, _col_hb_x1, _col_hb_y1
COL_HAZARD = 3
.segment "TESTBSS"                                  ; stand-in code: test segments, so the Engine figures of ram-budget.md do not change
_col_hb_x0:  .res 2
_col_hb_y0:  .res 2
_col_hb_x1:  .res 2
_col_hb_y1:  .res 2
.segment "TESTCODE"
_col_hazard_box:
@row:
    lda _col_hb_x0
    sta ptr2
    lda _col_hb_x0+1
    sta ptr2+1
@cell:
    lda _col_hb_y0
    sta ptr1
    lda _col_hb_y0+1
    sta ptr1+1
    jsr col_find                                    ; keeps ptr2
    bcs @next                                       ; outside the Room: empty
    tay
    lda _mt_props,y
    and #$07
    cmp #COL_HAZARD
    beq @hit
@next:
    lda ptr2                                        ; the next cell of the row while its pixel is not past the last pixel
    clc
    adc #16
    sta ptr2
    bcc :+
    inc ptr2+1
:   lda _col_hb_x1
    cmp ptr2
    lda _col_hb_x1+1
    sbc ptr2+1
    bcs @cell
    lda _col_hb_y0                                  ; the next row
    clc
    adc #16
    sta _col_hb_y0
    bcc :+
    inc _col_hb_y0+1
:   lda _col_hb_y1
    cmp _col_hb_y0
    lda _col_hb_y1+1
    sbc _col_hb_y0+1
    bcs @row
    lda #0
    tax
    rts
@hit:
    lda ptr2
    sta _col_hb_x0
    lda ptr2+1
    sta _col_hb_x0+1
    lda #1
    ldx #0
    rts
.endif
