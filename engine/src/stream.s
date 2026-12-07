; Streaming (design 4.4, task 2.4; R10.19, R9.15 to R9.18, R9.23).
;
; A Metatile column is two tile columns (26 Tiles each, nametable rows 4 to 29) plus 7 Attribute_Table bytes (attribute
; rows 1 to 7; row 0 is the HUD's). The main loop calls _stream_build, which fills _stream_buf from the map, and then
; sets _stream_pending. The NMI calls stream_flush from ppu_flush, before the generic PPU buffer (design 3.3, rule 2).
;
; _stream_buf layout (61 bytes):
;    0   high byte of the PPU address of the first Tile ($20 or $24: NT0 or NT1)
;    1   low byte ($80 + 2 * (column and 15): nametable row 4, tile column of the left Tile)
;    2   left tile column, 26 bytes, top to bottom      (Tile 0 of Metatile row r is at 2 + 2r, Tile 1 at 3 + 2r)
;   28   right tile column, 26 bytes
;   54   attribute bytes for attribute rows 1 to 7
;
; Attribute bytes are recomputed from the map, never read back and merged (design 4.4, item 3): a byte holds four
; 2-bit palettes: top-left, top-right, bottom-left, bottom-right Metatile of a 2 x 2 group. The group is the pair of
; columns (even, even+1) and the pair of rows (2a, 2a+1). So building column c reads the map cells of both columns of
; its pair. If the partner column is outside the Room (odd width, last column), its palette is 0. The bottom row of
; the Room (row 12) has no partner row below, its bottom quadrants are 0.
;
; The same bytes are written by the same code in the NMI (stream_flush) and at Room load (_stream_write_now): the
; two tile columns with PPUCTRL increment 32, then the attribute bytes one at a time.
;
; A Vertical_Scrolling Room streams a Metatile row instead (task 2.5, design 4.3 and 4.4 item 8). The same buffer holds it
; (_stream_kind = 1), 74 bytes:
;    0   high byte of the PPU address of the first Tile of the slot's first tile row ($20 to $23: page A, $28 to $2B: page B)
;    1   low byte
;    2   first tile row, 32 Tiles   (Tile 0 of Metatile m is at 2 + 2m, Tile 1 at 3 + 2m)
;   34   second tile row, 32 Tiles  (the two rows are adjacent in the nametable, so one run of 64 bytes)
;   66   8 attribute bytes of one Attribute_Table row, recomputed from the map
; The attribute byte of a pair of slots holds the palettes of both Metatile rows. It pairs the physical slots (R45.20,
; ring_partner table): the builder gets the Room row of the partner slot from the caller (or none) and whether this row
; is the upper or the lower one of the pair.

.export _stream_build, stream_build, stream_build_done
.export stream_flush, stream_flush_done, stream_flush_none, _stream_write_now
.export _stream_buf, _stream_build_row, stream_build_row, stream_build_row_done, stream_build_row_own_done
.ifdef WORLD
.export _stream_mirror
.endif
.exportzp _srow_ptr, _srow_ptr2, _srow_has2, _srow_bottom, _stream_kind, _stream_cam_y
.exportzp _stream_pending, _stream_queued, _stream_flushed, _stream_active
.exportzp _stream_cam_x, _stream_cam_nt, _stream_map, _stream_w
.import _mt_tl, _mt_tr, _mt_bl, _mt_br, _mt_pal
.importzp _ppu_ctrl, _camera_x, _camera_y, _camera_nt

PPUCTRL   = $2000
PPUSTATUS = $2002
PPUADDR   = $2006
PPUDATA   = $2007

ATTR_OFFSET = 54
ROW_ATTR_OFFSET = 66
STREAM_BUF_SIZE = 74        ; the larger of a column (61) and a row (74), design 4.4 item 8

.segment "ZEROPAGE"
_stream_pending: .res 1     ; 1: _stream_buf is ready for the next NMI
_stream_active:  .res 1     ; non-zero in a Room: the NMI copies the staged Camera
_stream_cam_x:   .res 1
_stream_cam_nt:  .res 1
_stream_cam_y:   .res 1     ; staged PPU Y scroll (a Vertical_Scrolling Room moves it; a horizontal Room keeps 32)
_stream_kind:    .res 1     ; 0: _stream_buf holds a column, 1: a row
_srow_ptr:       .res 2     ; row builder inputs: the Room row's 16 map bytes,
_srow_ptr2:      .res 2     ;   the partner row's 16 map bytes (if _srow_has2),
_srow_has2:      .res 1     ;   1: there is a partner row inside the Room (else its palettes count as 0),
_srow_bottom:    .res 1     ;   1: this row is the lower one of the pair (its palettes go in the high nibble)
                            ; (the row builder borrows the column builder's temporaries sb_col, sb_pl, sb_mask: they never run together)
_stream_map:     .res 2     ; Room map in the $A000 window
_stream_w:       .res 2     ; Room width in Metatiles (32 to 256)
sb_col:          .res 1     ; builder temporaries
sb_ptr:          .res 2
sb_mask:         .res 1     ; $FF if the partner column exists, 0 if it is past the end of the Room
sb_pl:           .res 1
sb_t:            .res 1
sw_ctl:          .res 1     ; PPUCTRL value for the writer (without the increment bit)
; Test-only counters: only the tests read them (task 5, build_tool/tests/test_test_segments.py).
.segment "TESTZP" : zeropage
_stream_queued:  .res 1     ; entries published (wraps)
_stream_flushed: .res 1     ; entries written by the NMI (wraps)

.segment "BSS"
_stream_buf:     .res STREAM_BUF_SIZE
.ifdef WORLD
_stream_mirror:  .res 1     ; the nametable mirroring that belongs to the staged Camera (task 9.2): the NMI writes it to $A000 first, then copies the Camera and writes the entry,
                            ; so a Room_Transition changes the mirroring, the scroll and the Streaming entry in the same vblank (R12.13). 0: vertical, 1: horizontal (R10.18)
.endif

.segment "LOWCODE"

; ---------------------------------------------------------------------------------------------------------
; Builder (main loop). A = Room column. The map is row-major, so the cells of one column are W bytes apart: sb_ptr
; points at the pair's left cell and moves down one row at a time. Each row reads the left and the right cell of the
; pair: the palettes come from both, the Tiles from the column's own cell. The code exists twice, for an even column
; (own = left cell) and an odd column (own = right cell), and the 13 rows are unrolled, so that no index has to be
; computed and every store is absolute. This is the hot path of Streaming (R9.23): about 1400 cycles (a loop
; version took 1658, over the 1500 of design 3.4). It costs about 1.9 KB of fixed-bank code.
.macro TILES r
    lda _mt_tl,y
    sta _stream_buf+2+2*(r)
    lda _mt_bl,y
    sta _stream_buf+3+2*(r)
    lda _mt_tr,y
    sta _stream_buf+28+2*(r)
    lda _mt_br,y
    sta _stream_buf+29+2*(r)
.endmacro

; Leaves the 4-bit palette group of row r (left palette, right palette << 2) in A and moves sb_ptr to the next row.
.macro ROW own, r
    ldy #0
    lda (sb_ptr),y
    tay
    lda _mt_pal,y
    sta sb_pl
  .if own = 0
    TILES r
  .endif
    ldy #1
    lda (sb_ptr),y
    tay
  .if own = 1
    TILES r
  .endif
  .if (r) < 12
    clc
    lda sb_ptr
    adc _stream_w
    sta sb_ptr
    lda sb_ptr+1
    adc _stream_w+1
    sta sb_ptr+1
  .endif
    lda _mt_pal,y
    and sb_mask             ; 0 if the partner column is past the end of the Room
    asl
    asl
    ora sb_pl
.endmacro

.macro BUILD own
    .repeat 6, k
    ROW own, 2*k
    sta sb_t                ; palettes of the upper row of the pair
    ROW own, 2*k+1
    asl
    asl
    asl
    asl                     ; lower row: bits 4 to 7
    ora sb_t
    sta _stream_buf+ATTR_OFFSET+k
    .endrepeat
    ROW own, 12             ; row 12 has no row below it: the bottom quadrants stay 0
    sta _stream_buf+ATTR_OFFSET+6
    jmp stream_build_done
.endmacro

_stream_build:
stream_build:
    sta sb_col
    and #$10                ; nametable: columns 16 to 31 of the ring are in NT1
    lsr
    lsr
    ora #$20
    sta _stream_buf
    lda sb_col
    and #$0F
    asl
    ora #$80                ; row 4 of the nametable: 4 * 32 = $80
    sta _stream_buf+1
    lda #0
    sta _stream_kind
    lda #$FF
    sta sb_mask
    lda _stream_w+1
    bne @mask_done          ; width 256: every column has a partner
    lda sb_col
    ora #1                  ; the partner column of the pair
    cmp _stream_w
    bcc @mask_done
    lda #0
    sta sb_mask
@mask_done:
    lda sb_col              ; ptr = map + first column of the pair
    and #$FE
    clc
    adc _stream_map
    sta sb_ptr
    lda _stream_map+1
    adc #0
    sta sb_ptr+1
    lda sb_col
    and #1
    beq @even
    jmp build_odd           ; the two code copies are too long for a branch
@even:
    BUILD 0
build_odd:
    BUILD 1
stream_build_done:
    rts

; ---------------------------------------------------------------------------------------------------------
; NMI side. Called by ppu_flush in every non-lag NMI, before the generic buffer. In a Room it moves the Camera that
; the main loop staged, so the new column and the new scroll appear in the same vblank (a lag frame does neither).
; Returns with carry set when it wrote an entry, so ppu_flush can charge its cost against the vblank budget.
stream_flush:
    lda _stream_active
    beq stream_flush_none
.ifdef WORLD
    lda _stream_mirror      ; before the entry is written: its address is a nametable of this mirroring
    sta $A000
.endif
    lda _stream_cam_x
    sta _camera_x
    lda _stream_cam_nt
    sta _camera_nt
    lda _stream_cam_y
    sta _camera_y
    lda _stream_pending
    beq stream_flush_none
    lda #0
    sta _stream_pending
    inc _stream_flushed
    lda _stream_kind
    bne stream_flush_row
    lda _ppu_ctrl
    jsr stream_write
stream_flush_done:
    sec
    rts
stream_flush_none:
    clc
    rts
stream_flush_row:
    jsr stream_write_row
    jmp stream_flush_done

; Room load, rendering and the NMI off: PPUCTRL stays 0 apart from the increment bit.
_stream_write_now:
    lda _stream_kind
    beq @column
    jmp stream_write_row
@column:
    lda #0
    ; falls through

; A = PPUCTRL value to return to. Writes the two tile columns with increment 32, then the 7 attribute bytes.
; About 700 cycles, all unrolled: the NMI has about 1500 cycles for it after OAM DMA and the split.
stream_write:
    sta sw_ctl
    bit PPUSTATUS
    ora #$04                ; increment 32: the next write goes one tile row down
    sta PPUCTRL
    lda _stream_buf
    sta PPUADDR
    lda _stream_buf+1
    sta PPUADDR
    .repeat 26, i
    lda _stream_buf+2+i
    sta PPUDATA
    .endrepeat
    lda _stream_buf
    sta PPUADDR
    ldx _stream_buf+1
    inx                     ; right tile column
    stx PPUADDR
    .repeat 26, i
    lda _stream_buf+28+i
    sta PPUDATA
    .endrepeat
    lda sw_ctl
    sta PPUCTRL             ; increment 1 again
    lda _stream_buf         ; attribute table of the same nametable: $23C0 or $27C0
    and #$04
    ora #$23
    tay
    lda _stream_buf+1       ; tile column = low byte - $80; attribute column = tile column / 4
    and #$1F
    lsr
    lsr
    ora #$C8                ; attribute row 1 ($C0 + 8)
    tax
    .repeat 7, i
    sty PPUADDR
    stx PPUADDR
    lda _stream_buf+ATTR_OFFSET+i
    sta PPUDATA
    .if i < 6
    txa
    clc
    adc #8                  ; next attribute row
    tax
    .endif
    .endrepeat
    rts

; ---------------------------------------------------------------------------------------------------------
; Row builder (main loop, Vertical_Scrolling Room). A = ring slot (0 to 27). Inputs in zero page: _srow_ptr (the 16 map
; bytes of the Room row), _srow_ptr2 and _srow_has2 (the partner row), _srow_bottom. The 16 Metatiles are unrolled, as in
; the column builder, so every store is absolute. The own palettes go into the attribute bytes first (low nibble of byte
; m/2 holds Metatiles 2j and 2j+1: 2-bit palettes at bits 0-1 and 2-3), then the partner's are merged into the other
; nibble.
.macro ROWTILES m
    ldy #(m)
    lda (_srow_ptr),y
    tay
    lda _mt_tl,y
    sta _stream_buf+2+2*(m)
    lda _mt_tr,y
    sta _stream_buf+3+2*(m)
    lda _mt_bl,y
    sta _stream_buf+34+2*(m)
    lda _mt_br,y
    sta _stream_buf+35+2*(m)
    lda _mt_pal,y
  .if ((m) .mod 2) = 0
    sta sb_t
  .else
    asl
    asl
    ora sb_t
    sta _stream_buf+ROW_ATTR_OFFSET+(m)/2
  .endif
.endmacro

; Palettes of the partner row's Metatiles 2j and 2j+1 as a nibble, merged into attribute byte j. top = 1: the own
; palettes are the low nibble, so the partner's go in the high nibble.
.macro PARTNER j, top
    ldy #(2*(j))
    lda (_srow_ptr2),y
    tay
    lda _mt_pal,y
    sta sb_t
    ldy #(2*(j)+1)
    lda (_srow_ptr2),y
    tay
    lda _mt_pal,y
    asl
    asl
    ora sb_t
  .if top
    asl
    asl
    asl
    asl
    ora _stream_buf+ROW_ATTR_OFFSET+(j)
  .else
    sta sb_t
    lda _stream_buf+ROW_ATTR_OFFSET+(j)
    asl
    asl
    asl
    asl
    ora sb_t
  .endif
    sta _stream_buf+ROW_ATTR_OFFSET+(j)
.endmacro

_stream_build_row:
stream_build_row:
    sta sb_col
    lda #1
    sta _stream_kind
    ; PPU address of the slot's first tile row: page A $2080 + 64 * slot, page B $2800 + 64 * (slot - 13)
    lda sb_col
    cmp #13
    bcs @page_b
    lsr
    lsr
    sta sb_pl                   ; slot / 4
    lda sb_col
    and #3
    lsr
    ror
    ror                         ; (slot and 3) * 64
    clc
    adc #$80
    sta sb_mask
    lda sb_pl
    adc #$20
    sta sb_pl
    jmp @addr_done
@page_b:
    sec
    sbc #13
    sta sb_mask
    lsr
    lsr
    clc
    adc #$28
    sta sb_pl
    lda sb_mask
    and #3
    lsr
    ror
    ror
    sta sb_mask
@addr_done:
    lda sb_pl
    sta _stream_buf
    lda sb_mask
    sta _stream_buf+1
    .repeat 16, m
    ROWTILES m
    .endrepeat
stream_build_row_own_done:
    lda _srow_has2
    bne @has_partner
    jmp @no_partner
@has_partner:
    lda _srow_bottom
    beq @partner_above
    jmp @partner_below
@partner_above:
    .repeat 8, j
    PARTNER j, 1
    .endrepeat
    jmp stream_build_row_done
@partner_below:
    .repeat 8, j
    PARTNER j, 0
    .endrepeat
    jmp stream_build_row_done
@no_partner:
    lda _srow_bottom
    bne @shift_own
    jmp stream_build_row_done   ; upper row: the high nibbles stay 0
@shift_own:
    .repeat 8, j
    lda _stream_buf+ROW_ATTR_OFFSET+j
    asl
    asl
    asl
    asl
    sta _stream_buf+ROW_ATTR_OFFSET+j
    .endrepeat
stream_build_row_done:
    rts

; NMI side (also Room load with rendering off): 64 Tiles in one run with increment 1, then the 8 attribute bytes of the
; Attribute_Table row of the slot. The attribute address follows from the tile address: the byte row is
; (address and $3FF) / 128, in the page's attribute table ($23C0 or $2BC0). PPUCTRL keeps increment 1.
stream_write_row:
    bit PPUSTATUS
    lda _stream_buf
    sta PPUADDR
    lda _stream_buf+1
    sta PPUADDR
    .repeat 64, i
    lda _stream_buf+2+i
    sta PPUDATA
    .endrepeat
    lda _stream_buf
    and #$0C
    ora #$23
    tay                         ; $23 (page A) or $2B (page B)
    lda _stream_buf
    and #3
    asl
    sta sw_ctl                  ; (high byte and 3) * 2
    lda _stream_buf+1
    asl                         ; carry = bit 7 of the low byte
    lda #0
    rol                         ; 0 or 1
    ora sw_ctl                  ; attribute row k = (address and $3FF) / 128
    asl
    asl
    asl                         ; 8 * k
    ora #$C0
    tax
    sty PPUADDR
    stx PPUADDR
    .repeat 8, i
    lda _stream_buf+ROW_ATTR_OFFSET+i
    sta PPUDATA
    .endrepeat
    rts
