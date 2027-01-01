; Streaming (design 4.4, task 2.4; R10.19, R9.15 to R9.18, R9.23).
;
; A Metatile column is two tile columns (24 Tiles each, nametable rows 6 to 29) plus 7 Attribute_Table bytes (attribute
; rows 1 to 7; row 0 is the HUD's, and the upper half of row 1 is the HUD's too: task 30, the HUD_Band is 6 tile rows). The main loop calls _stream_build, which fills _stream_buf from the map, and then
; sets _stream_pending. The NMI calls stream_flush from ppu_flush, before the generic PPU buffer (design 3.3, rule 2).
;
; _stream_buf layout (57 bytes):
;    0   high byte of the PPU address of the first Tile ($20 or $24: NT0 or NT1)
;    1   low byte ($C0 + 2 * (column and 15): nametable row 6, tile column of the left Tile)
;    2   left tile column, 24 bytes, top to bottom      (Tile 0 of Metatile row r is at 2 + 2r, Tile 1 at 3 + 2r)
;   26   right tile column, 24 bytes
;   50   attribute bytes for attribute rows 1 to 7 (byte 0: Metatile row 0 in the lower half, the HUD's palette 3 in the upper half; byte k: rows 2k - 1 and 2k)
;
; Attribute bytes are recomputed from the map, never read back and merged (design 4.4, item 3): a byte holds four
; 2-bit palettes: top-left, top-right, bottom-left, bottom-right Metatile of a 2 x 2 group. The group is the pair of
; columns (even, even+1) and the pair of rows (2a - 1, 2a). So building column c reads the map cells of both columns of
; its pair. If the partner column is outside the Room (odd width, last column), its palette is 0. The bottom row of
; the Room (row 11) has no partner row below, its bottom quadrants are 0.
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
.ifdef WORLD
.export _srow_edge, _srow_erow
.endif
.exportzp _stream_pending, _stream_queued, _stream_flushed, _stream_active
.exportzp _stream_cam_x, _stream_cam_nt, _stream_map, _stream_w
.import _mt_tl, _mt_tr, _mt_bl, _mt_br, _mt_pal
.importzp _ppu_ctrl, _camera_x, _camera_y, _camera_nt
.if .defined(GATES) .and .defined(WORLD)
; task 11.4 part D: the picture of an Ability_Gate (gate_patch, _gate_redraw at the end of this file)
.export _gate_redraw, _gate_room
.import _ov_list, ov_bits, _ability_mask, _col_mode, _col_rowlo, _col_rowhi, _col_wlim
.import _rl_index, _rl_h, _rl_type, _rl_orig, _rl_cam, _ppu_buf, _wait_frame
.importzp _ppu_head, _ppu_tail
.ifdef GAME
.import _call_bank
.importzp tmp4, ptr4
.endif
.endif

PPUCTRL   = $2000
PPUSTATUS = $2002
PPUADDR   = $2006
PPUDATA   = $2007

ATTR_OFFSET = 50            ; task 30: a column is 2 + 24 + 24 tile bytes, then 7 attribute bytes (57 bytes)
ROW_ATTR_OFFSET = 66
STREAM_BUF_SIZE = 74        ; the larger of a column (57) and a row (74), design 4.4 item 8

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
.segment "EDGE"                 ; the bottom of the stack page (rom.py link_config: no RAM of the RAM area; the hardware stack never reaches it)
_srow_edge:      .res 8     ; 2026-12 (task 30.7 decision 1): the palettes of the outgoing Room's edge row of a vertical Transition_Scroll, one byte an Attribute byte: the nibble
                            ; n = pal(2j) | pal(2j+1) << 2 in both halves (n | n << 4), the partner half of the destination's first row (world.s queue_row_edge masks and merges it)
_srow_erow:      .res 1     ; the Room row + 1 that _srow_edge holds (edge_capture), 0: none; transition_begin reads it once and clears it, and captures itself when it is 0     ; 2026-12 (task 30.7 decision 1): the palettes of the outgoing Room's edge row of a vertical Transition_Scroll, one nibble an Attribute byte
                            ; (byte k: nibble 2k low, 2k+1 high; a nibble is pal(2j) | pal(2j+1) << 2), the partner half of the destination's first row (world.s queue_row_edge merges it after the build)
.segment "BSS"
_stream_mirror:  .res 1     ; the nametable mirroring that belongs to the staged Camera (task 9.2): the NMI writes it to $A000 first, then copies the Camera and writes the entry,
                            ; so a Room_Transition changes the mirroring, the scroll and the Streaming entry in the same vblank (R12.13). 0: vertical, 1: horizontal (R10.18)
.endif

.segment "LOWCODE"

; ---------------------------------------------------------------------------------------------------------
; Builder (main loop). A = Room column. The map is row-major, so the cells of one column are W bytes apart: sb_ptr
; points at the pair's left cell and moves down one row at a time. Each row reads the left and the right cell of the
; pair: the palettes come from both, the Tiles from the column's own cell. The code exists twice, for an even column
; (own = left cell) and an odd column (own = right cell), and the 12 rows are unrolled, so that no index has to be
; computed and every store is absolute. This is the hot path of Streaming (R9.23): about 1400 cycles (a loop
; version took 1658, over the 1500 of design 3.4). It costs about 1.9 KB of fixed-bank code.
.macro TILES r
    lda _mt_tl,y
    sta _stream_buf+2+2*(r)
    lda _mt_bl,y
    sta _stream_buf+3+2*(r)
    lda _mt_tr,y
    sta _stream_buf+26+2*(r)
    lda _mt_br,y
    sta _stream_buf+27+2*(r)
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
  .if (r) < 11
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
    ; Task 30: the HUD_Band is 6 tile rows, so Metatile row 0 (tile rows 6 and 7) is the lower half of Attribute byte row 1, whose upper half is the HUD (palette 3, bits 0 to 3 = $F).
    ; Attribute byte k then holds Metatile rows 2k - 1 (upper) and 2k (lower): byte 0 row 0 only, bytes 1 to 5 rows 1 to 10 in pairs, byte 6 row 11 only (its lower half is below the Playfield).
    ROW own, 0
    asl
    asl
    asl
    asl                     ; row 0: bits 4 to 7
    ora #$0F                ; the HUD's half: palette 3
    sta _stream_buf+ATTR_OFFSET
    .repeat 5, k
    ROW own, 2*k+1
    sta sb_t                ; palettes of the upper row of the pair
    ROW own, 2*k+2
    asl
    asl
    asl
    asl                     ; lower row: bits 4 to 7
    ora sb_t
    sta _stream_buf+ATTR_OFFSET+1+k
    .endrepeat
    ROW own, 11             ; row 11 has no row below it: the bottom quadrants stay 0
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
    ora #$C0                ; row 6 of the nametable: 6 * 32 = $C0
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
.if .defined(GATES) .and .defined(WORLD)
    jmp gate_patch
.else
    rts
.endif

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
    .repeat 24, i
    lda _stream_buf+2+i
    sta PPUDATA
    .endrepeat
    lda _stream_buf
    sta PPUADDR
    ldx _stream_buf+1
    inx                     ; right tile column
    stx PPUADDR
    .repeat 24, i
    lda _stream_buf+26+i
    sta PPUDATA
    .endrepeat
    lda sw_ctl
    sta PPUCTRL             ; increment 1 again
    lda _stream_buf         ; attribute table of the same nametable: $23C0 or $27C0
    and #$04
    ora #$23
    tay
    lda _stream_buf+1       ; tile column = low byte - $C0; attribute column = tile column / 4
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
; Row builder (main loop, Vertical_Scrolling Room). A = ring slot (0 to 26). Inputs in zero page: _srow_ptr (the 16 map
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
    ; PPU address of the slot's first tile row: page A $20C0 + 64 * slot, page B $2800 + 64 * (slot - 12)
    lda sb_col
    cmp #12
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
    adc #$C0
    sta sb_mask
    lda sb_pl
    adc #$20
    sta sb_pl
    jmp @addr_done
@page_b:
    sec
    sbc #12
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
    lda sb_col
    beq @shift_hud          ; task 30: slot 0 (tile rows 6 and 7) is the lower half of Attribute byte row 1, the upper half is the HUD's palette 3
    .repeat 8, j
    lda _stream_buf+ROW_ATTR_OFFSET+j
    asl
    asl
    asl
    asl
    sta _stream_buf+ROW_ATTR_OFFSET+j
    .endrepeat
    jmp stream_build_row_done
@shift_hud:
    .repeat 8, j
    lda _stream_buf+ROW_ATTR_OFFSET+j
    asl
    asl
    asl
    asl
    ora #$0F
    sta _stream_buf+ROW_ATTR_OFFSET+j
    .endrepeat
stream_build_row_done:
.if .defined(GATES) .and .defined(WORLD)
    jmp gate_patch
.else
    rts
.endif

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
.if .defined(GATES) .and .defined(WORLD)
; ---------------------------------------------------------------------------------------------------------
; Task 11.4 part D (R39.5, R39.6): the picture of an Ability_Gate. The Room map holds the twin Metatile of every cell of a gate rectangle; a cell of an open gate shows the replacement
; Metatile of its override entry (ov_list, collide.s; Metatile 0). cell_mt is the lookup of the picture with the rule of collide.s col_ov_props: the first entry whose rectangle holds the
; cell decides, its Ability held (ability_mask) gives the replacement, missing gives the map's twin. Two users:
;   gate_patch   the end of both builders: for each open gate that covers the column (or its attribute partner) or the row (or its partner row), the Tiles of the cells inside the
;                rectangle and the Attribute bytes that hold them are built again through cell_mt (task 15 part B1; before, the whole entry was). So a column or row that scrolls in, and a
;                Room drawn while the Ability is held, show the gate open. In the game ROM the body is in code bank 7.
;   _gate_redraw gate g changed state while its Room is on screen (gate_update, item.c): the visible cells of its rectangle get their four Tiles (two entries of 2 Tiles) and their
;                Attribute byte (one entry, recomputed from the map and the override list) through the generic PPU buffer (frame.s), written by the next NMI. When the 128-byte
;                ring is full it waits for a frame (wait_frame) and goes on; a grant freezes the game for its message anyway (R39.4).
; ov_list belongs to Room _gate_room (item.c gate_room_open sets it before the Room is drawn or streamed in); for another Room the builders' output is left as it is.
; Scratch: the builders' zero page temporaries sb_ptr, sb_t, sb_pl and sb_mask (main loop only, the builders have finished) and the bytes below.
gt_t = sb_t
gt_v = sb_pl
gt_k = sb_mask
.segment "BSS"
_gate_room: .res 1          ; the Room index that ov_list was filled for ($FF: none)
.ifdef WEAK
; Task 29 part C4 (RAM of the game ROM with weak walls): the 12 scratch bytes below are the cc65 runtime's zero page scratch instead of BSS. They are live only inside gate_patch_b and _gate_redraw,
; which run in the main loop, call no C code (their only calls are the routines of this section and _wait_frame) and are entered through _call_bank, which writes tmp1 to tmp4 and ptr4 only before
; and after the callee. Their callers (world.s queue_column and queue_row, rload.c, popup.c, message.c, fade.c, item.c gate_update) keep nothing in these bytes across the call. No NMI or IRQ
; handler uses them. tmp4 and ptr4 (the trampoline's) are not used.
.importzp ptr1, ptr2, ptr3, tmp1, tmp2, tmp3, sreg, regsave
gt_c        = ptr1
gt_r        = ptr1+1
gt_rt       = ptr2
gt_rb       = ptr2+1
gt_c0       = ptr3
gt_c1       = ptr3+1
gt_r0       = tmp1
gt_r1       = tmp2
gt_d0       = tmp3
gt_d1       = sreg
gt_alo      = sreg+1
gt_ahi      = regsave
.else
gt_c:       .res 1          ; the cell (Room column, Room row)
gt_r:       .res 1
gt_rt:      .res 1          ; the two rows of an Attribute_Table byte (upper, lower; $FF or a row past the Room: palettes 0)
gt_rb:      .res 1
gt_c0:      .res 1          ; _gate_redraw: the visible part of the rectangle
gt_c1:      .res 1
gt_r0:      .res 1
gt_r1:      .res 1                          ; _gate_redraw: the visible rows; gate_patch: the Room row of a row build
gt_d0:      .res 1          ; gq: the data, the PPU address
gt_d1:      .res 1
gt_alo:     .res 1
gt_ahi:     .res 1
.endif
.segment "LOWCODE"
.ifdef GAME
; Task 15 part B1: only the cells inside the rectangle of an open gate are patched (the builders have already put the map's twin Metatiles into _stream_buf). The first entry that holds a cell decides
; (cell_mt), so the result is the same as building every cell through cell_mt. Scratch: gt_d0 the entry offset, gt_c0/gt_c1 the first and last+1 row (column) or column (row) of the rectangle,
; gt_r0 the Attribute byte index, gt_r1 the Room row of a row build.
.ifdef STUDIES
GATE_PATCH_BANK = 6                             ; task 29.4 (the first mage Boss): the Boss's Defeated_Flag and the Collected_Flag of the tome (save.c, code bank 7) filled bank 7 past 98 percent (99.5); the body (378 bytes) is in code bank 6 in a game with Studies
.else
GATE_PATCH_BANK = 7
.endif
gate_patch:
    lda #GATE_PATCH_BANK                        ; the game ROM: the body is in code bank 7 (the $E000 bank has no room for it); a banked call that returns to the builder's caller
    sta tmp4
    lda #<gate_patch_b
    sta ptr4
    lda #>gate_patch_b
    sta ptr4+1
    ldx #0
    jmp _call_bank
.ifdef STUDIES
.segment "BANK6"
.else
.segment "BANK7"
.endif
gate_patch_b:
    lda _gate_room
    cmp _rl_index
    bne @rts
    lda _stream_kind
    bne @row
    lda sb_col                                  ; a column: its Metatile column, and the pair of columns that shares the Attribute bytes
    sta gt_c
    ldx #0
@cnext:
    stx gt_d0
    jsr gp_col_entry
    ldx gt_d0
    txa
    clc
    adc #OV_SIZE
    tax
    cpx #OV_ENTRIES * OV_SIZE
    bcc @cnext
@rts:
    rts
@row:
    lda _srow_ptr                               ; the Room row: (srow_ptr - stream_map) / 16
    sec
    sbc _stream_map
    sta gt_t
    lda _srow_ptr+1
    sbc _stream_map+1
    asl a
    asl a
    asl a
    asl a
    sta gt_r
    lda gt_t
    lsr a
    lsr a
    lsr a
    lsr a
    ora gt_r
    sta gt_r
    sta gt_r1
    lda sb_col                                  ; the ring slot
    jsr group_rows                              ; gt_rt, gt_rb: the rows of the Attribute bytes (attr_calc keeps them)
    ldx #0
@rnext:
    stx gt_d0
    jsr gp_row_entry
    ldx gt_d0
    txa
    clc
    adc #OV_SIZE
    tax
    cpx #OV_ENTRIES * OV_SIZE
    bcc @rnext
    rts
; Entry X of ov_list into the column build of gt_c.
gp_col_entry:
    lda _ov_list+5,x
    bmi @out
    jsr held
    beq @out
    lda sb_col                                  ; the pair of columns must meet the rectangle
    and #$FE
    sec
    sbc _ov_list,x
    cmp _ov_list+2,x
    bcc @cyes
    lda sb_col
    ora #1
    sec
    sbc _ov_list,x
    cmp _ov_list+2,x
    bcc @cyes
@out:
    rts
@cyes:
    lda _ov_list+1,x                            ; rows gt_c0 to gt_c1 - 1 of the rectangle inside the 12 rows
    cmp #12
    bcs @out
    sta gt_c0
    clc
    adc _ov_list+3,x
    cmp #13
    bcc @c1
    lda #12
@c1:
    sta gt_c1
    lda gt_c
    sec
    sbc _ov_list,x
    cmp _ov_list+2,x
    bcs @cattrs                                 ; only the partner column is in the rectangle: no Tile of this column changes
    lda gt_c0
    sta gt_r
@ctile:
    jsr cell_mt
    tay
    lda gt_r
    asl a
    tax
    lda _mt_tl,y
    sta _stream_buf+2,x
    lda _mt_bl,y
    sta _stream_buf+3,x
    lda _mt_tr,y
    sta _stream_buf+26,x
    lda _mt_br,y
    sta _stream_buf+27,x
    inc gt_r
    lda gt_r
    cmp gt_c1
    bcc @ctile
@cattrs:
    lda gt_c0                                   ; task 30: Attribute byte k holds the rows 2k - 1 and 2k, so the first byte of row gt_c0 is (gt_c0 + 1) / 2
    clc
    adc #1
    lsr a
    sta gt_r0
@cattr:
    lda gt_r0
    asl a
    sta gt_rb
    jsr col_rows_of_byte
    jsr attr_calc
    ldx gt_r0
    sta _stream_buf+ATTR_OFFSET,x
    inc gt_r0
    lda gt_r0
    asl a
    cmp gt_c1
    bcc @cattr
    beq @cattr
    rts
; Entry X of ov_list into the row build of Room row gt_r1.
gp_row_entry:
    lda _ov_list+5,x
    bmi @out
    jsr held
    beq @out
    lda gt_rt                                   ; the rows gt_rt or gt_rb must meet the rectangle
    sec
    sbc _ov_list+1,x
    cmp _ov_list+3,x
    bcc @ryes
    lda gt_rb
    sec
    sbc _ov_list+1,x
    cmp _ov_list+3,x
    bcc @ryes
@out:
    rts
@ryes:
    lda _ov_list,x                              ; columns gt_c0 to gt_c1 - 1 of the rectangle inside the 16
    cmp #16
    bcs @out
    sta gt_c0
    clc
    adc _ov_list+2,x
    cmp #17
    bcc @r1
    lda #16
@r1:
    sta gt_c1
    lda gt_r1
    sec
    sbc _ov_list+1,x
    cmp _ov_list+3,x
    bcs @rattrs                                 ; only the partner row is in the rectangle: no Tile of this row changes
    lda gt_r1
    sta gt_r
    lda gt_c0
    sta gt_c
@rtile:
    jsr cell_mt
    tay
    lda gt_c
    asl a
    tax
    lda _mt_tl,y
    sta _stream_buf+2,x
    lda _mt_tr,y
    sta _stream_buf+3,x
    lda _mt_bl,y
    sta _stream_buf+34,x
    lda _mt_br,y
    sta _stream_buf+35,x
    inc gt_c
    lda gt_c
    cmp gt_c1
    bcc @rtile
@rattrs:
    lda gt_c0
    lsr a
    sta gt_r0
@rattr:
    lda gt_r0
    asl a
    sta gt_c
    jsr attr_calc
    ldx gt_r0
    sta _stream_buf+ROW_ATTR_OFFSET,x
    inc gt_r0
    lda gt_r0
    asl a
    cmp gt_c1
    bcc @rattr
    rts
.ifdef WEAK
.segment "CODE"                                 ; task 29 part C4: the game ROM with weak walls: the helpers below (shared by banks 7 and 8) go to the $C000 code area, which has room; the $E000 bank is 98 percent full
.else
.segment "LOWCODE"
.endif
.else
; The other ROMs (no code bank 7 for it; the fixed $E000 half of the --flow-sound ROM has no room for the code above) keep the patch of task 11.4 part D: when an open gate covers the unit, every
; Tile and Attribute byte of the entry is built again through cell_mt.
gate_patch:
    lda _gate_room
    cmp _rl_index
    bne @rts
    lda _stream_kind
    bne @row
    lda sb_col                                  ; a column: its pair of columns
    sta gt_c
    and #$FE
    sta gt_rt
    ora #1
    sta gt_rb
    ldy #0
    jsr any_open
    bcc @rts
    lda #0
    sta gt_r
@ctile:
    jsr cell_mt
    tay
    lda gt_r
    asl a
    tax
    lda _mt_tl,y
    sta _stream_buf+2,x
    lda _mt_bl,y
    sta _stream_buf+3,x
    lda _mt_tr,y
    sta _stream_buf+26,x
    lda _mt_br,y
    sta _stream_buf+27,x
    inc gt_r
    lda gt_r
    cmp #12
    bcc @ctile
    ldx #0
@cattr:
    stx gt_k
    txa
    asl a
    sta gt_rb
    jsr col_rows_of_byte
    jsr attr_calc
    ldx gt_k
    sta _stream_buf+ATTR_OFFSET,x
    inx
    cpx #7
    bcc @cattr
@rts:
    rts
@row:
    lda _srow_ptr                               ; the Room row: (srow_ptr - stream_map) / 16
    sec
    sbc _stream_map
    sta gt_t
    lda _srow_ptr+1
    sbc _stream_map+1
    asl a
    asl a
    asl a
    asl a
    sta gt_r
    lda gt_t
    lsr a
    lsr a
    lsr a
    lsr a
    ora gt_r
    sta gt_r
    lda sb_col                                  ; the ring slot
    jsr group_rows
    ldy #1
    jsr any_open
    bcc @rts
    lda #0
    sta gt_c
@rtile:
    jsr cell_mt
    tay
    lda gt_c
    asl a
    tax
    lda _mt_tl,y
    sta _stream_buf+2,x
    lda _mt_tr,y
    sta _stream_buf+3,x
    lda _mt_bl,y
    sta _stream_buf+34,x
    lda _mt_br,y
    sta _stream_buf+35,x
    inc gt_c
    lda gt_c
    cmp #16
    bcc @rtile
    ldx #0
@rattr:
    stx gt_k
    txa
    asl a
    sta gt_c
    jsr attr_calc
    ldx gt_k
    sta _stream_buf+ROW_ATTR_OFFSET,x
    inx
    cpx #8
    bcc @rattr
    rts
.endif
; Z clear (A != 0) when the Ability of override entry X is held. Keeps X. Clobbers Y, gt_t.
held:
    lda _ov_list+5,x
    and #7
    tay
    lda _ov_list+5,x
    lsr a
    lsr a
    lsr a
    stx gt_t
    tax
    lda _ability_mask,x
    ldx gt_t
    and ov_bits,y
    rts
.ifndef GAME
; C set when an entry whose Ability is held covers unit gt_rt or gt_rb: Y = 0 columns, Y = 1 rows. Clobbers A, X, Y, gt_t, gt_k.
any_open:
    sty gt_k
    ldx #0
@next:
    lda _ov_list+5,x
    bmi @skip                                   ; unused entry
    jsr held
    beq @skip
    txa
    pha
    clc
    adc gt_k
    tax
    lda gt_rt
    sec
    sbc _ov_list,x
    cmp _ov_list+2,x
    bcc @yes
    lda gt_rb
    sec
    sbc _ov_list,x
    cmp _ov_list+2,x
    bcc @yes
    pla
    tax
@skip:
    txa
    clc
    adc #OV_SIZE
    tax
    cpx #OV_ENTRIES * OV_SIZE
    bcc @next
    clc
    rts
@yes:
    pla
    sec
    rts
.endif
OV_SIZE = 7
.ifdef WEAK
.include "save_record.inc"                      ; task 29 part C4: OV_ENTRIES of the game (collide.s)
.else
OV_ENTRIES = 4
.endif
; A = the Metatile that cell (gt_c, gt_r) shows (inside the Room). Clobbers X, Y, gt_t, sb_ptr.
cell_mt:
    ldx #0
@next:
    lda _ov_list+5,x
    bmi @skip
    lda gt_c
    sec
    sbc _ov_list,x
    cmp _ov_list+2,x
    bcs @skip
    lda gt_r
    sec
    sbc _ov_list+1,x
    cmp _ov_list+3,x
    bcs @skip
    jsr held                                    ; the first entry that holds the cell decides
    beq @map
    lda _ov_list+4,x                            ; open: the replacement Metatile
    rts
@skip:
    txa
    clc
    adc #OV_SIZE
    tax
    cpx #OV_ENTRIES * OV_SIZE
    bcc @next
@map:
    ldy gt_r
    lda _col_mode
    beq @table
    tya                                         ; width 16: map + 16 * row
    lsr a
    lsr a
    lsr a
    lsr a
    sta sb_ptr+1
    tya
    asl a
    asl a
    asl a
    asl a
    clc
    adc _stream_map
    sta sb_ptr
    lda sb_ptr+1
    adc _stream_map+1
    sta sb_ptr+1
    jmp @read
@table:
    lda _col_rowlo,y
    sta sb_ptr
    lda _col_rowhi,y
    sta sb_ptr+1
@read:
    ldy gt_c
    lda (sb_ptr),y
    rts
; A = the palette (0 to 3) of cell (gt_c, gt_r); 0 for a cell outside the Room (the builders' rule for a missing partner).
cell_pal:
    lda _col_wlim
    cmp gt_c
    bcc @zero
    lda gt_r
    cmp _rl_h
    bcs @zero
    jsr cell_mt
    tay
    lda _mt_pal,y
    rts
@zero:
    lda #0
    rts
; A = the Attribute_Table byte of the column pair of gt_c and the rows gt_rt (bits 0 to 3) and gt_rb (bits 4 to 7). Keeps gt_c; clobbers gt_r, gt_v.
attr_calc:
    lda gt_c
    pha
    ora #1
    sta gt_c
    lda gt_rb
    jsr qpal                                    ; bottom right
    dec gt_c
    lda gt_rb
    jsr qpal                                    ; bottom left
    inc gt_c
    lda gt_rt
    jsr qpal                                    ; top right
    dec gt_c
    lda gt_rt
    jsr qpal                                    ; top left
    pla
    sta gt_c
    lda gt_rt
    cmp #$FE                                    ; task 30: the HUD's half of Attribute byte row 1 (rows 4 and 5 of the nametable) is palette 3
    bne @plain
    lda gt_v
    ora #$0F
    rts
@plain:
    lda gt_v
    rts
.ifdef WEAK
.pushseg
.segment "LOWCODE"                              ; task 30: the $C000 code area of the game ROM with weak walls is full; these three helpers go to the $E000 bank, which has room
.endif
; gt_rb = 2k (the lower Metatile row of Attribute byte k of a column entry): gt_rt = 2k - 1, or $FE (the HUD) for k = 0. Task 30.
col_rows_of_byte:
    lda gt_rb
    bne @k
    lda #$FE
    sta gt_rt
    rts
@k:
    sec
    sbc #1
    sta gt_rt
    rts
qpal:
    sta gt_r
    asl gt_v
    asl gt_v
    jsr cell_pal
    ora gt_v
    sta gt_v
    rts
; gt_rt, gt_rb = the rows of the Attribute_Table byte of Room row gt_r. A Horizontal or Non_Scrolling Room pairs rows 2a and 2a + 1; a Vertical_Scrolling Room pairs ring slots
; (A = the slot of the row; R45.20, the ring_partner rule of rload.c and world.s): slot 0 is the lower half of its byte (the HUD is the upper half), slots 11 and 26 stand alone (the lower half is 0), else the lower slot of the pair is the upper row.
group_rows:
    ldx _rl_type
    cpx #2
    beq @vertical
    lda gt_r                                    ; task 30: Attribute byte k holds the rows 2k - 1 (upper) and 2k (lower); row 0 is the lower half of byte 0 (the upper half is the HUD, $FE)
    and #1
    bne @odd
    lda gt_r
    sta gt_rb
    beq @hud
    sec
    sbc #1
    sta gt_rt
    rts
@hud:
    lda #$FE
    sta gt_rt
    rts
@odd:
    lda gt_r
    sta gt_rt
    clc
    adc #1
    sta gt_rb
    rts
@vertical:
    cmp #0
    beq @hud0                                   ; slot 0 (tile rows 6 and 7): the lower half of Attribute byte row 1, the HUD above it
    cmp #11
    beq @alone
    cmp #26
    beq @alone
    cmp #12
    bcc @page_a
    sbc #12                                     ; carry set: slots 12 to 25 pair up from 12
    jmp @low
@page_a:
    sec
    sbc #1                                      ; slots 1 to 10 pair up from 1
@low:
    and #1
    bne @lower
    lda gt_r
    sta gt_rt
    clc
    adc #1
    sta gt_rb
    rts
@lower:
    lda gt_r
    sta gt_rb
    sec
    sbc #1
    sta gt_rt                                   ; row 0 gives $FF: outside the Room
    rts
@alone:
    lda gt_r
    sta gt_rt
    lda #$FF
    sta gt_rb
    rts
@hud0:
    lda gt_r
    sta gt_rb
    lda #$FE
    sta gt_rt
    rts
.ifdef WEAK
.popseg
.endif
; A = the ring slot of Room row A: (row mod 27 + rl_orig) mod 27.
slot_of:
    cmp #RING_SLOTS
    bcc @mod
    sbc #RING_SLOTS
    bcs slot_of
@mod:
    clc
    adc _rl_orig
    cmp #RING_SLOTS
    bcc @done
    sbc #RING_SLOTS
@done:
    rts
RING_SLOTS = 27
.ifdef GAME
.segment "BANK8"                                ; task 14.2 part B2: the game ROM with gates: code bank 0 is full there; item.c calls it with bank 8
.elseif .defined(MESSAGES)
.segment "BANK0"                                ; task 13.5 part D: the $C000 code area of the message ROM is full; _gate_redraw runs in code bank 0 (wrapped call from item.c, bank 6)
.else
.segment "CODE"                                 ; the rest is only for _gate_redraw: the $C000 code area of this ROM (the $E000 bank is full)
.endif
; gt_alo, gt_ahi = the PPU address of the upper left Tile of cell (gt_c, gt_r): Room column c at ring column (c + rl_orig) mod 32, nametable row 6 + 2 * row; Room row r of a
; Vertical_Scrolling Room in slot s: page A $20C0 + 64 * s, page B $2800 + 64 * (s - 12), Tile column 2 * c. Clobbers X, Y, gt_t.
tile_addr:
    lda _rl_type
    cmp #2
    beq @vertical
    lda gt_c
    clc
    adc _rl_orig
    and #31
    tax
    and #15
    asl a
    ora #$C0
    sta gt_alo
    txa
    and #16
    lsr a
    lsr a
    ora #$20
    sta gt_ahi
    lda gt_r
    jmp @add
@vertical:
    lda gt_r
    jsr slot_of
    ldx #$20
    ldy #$C0
    cmp #12
    bcc @page
    sbc #12
    ldx #$28
    ldy #0
@page:
    stx gt_ahi
    sty gt_t
    tax
    lda gt_c
    asl a
    ora gt_t
    sta gt_alo
    txa
@add:                                           ; + 64 * A
    pha
    lsr a
    lsr a
    clc
    adc gt_ahi
    sta gt_ahi
    pla
    and #3
    lsr a
    ror a
    ror a                                       ; (A and 3) * 64
    clc
    adc gt_alo
    sta gt_alo
    bcc @rts
    inc gt_ahi
@rts:
    rts
; The Tile address in gt_alo, gt_ahi becomes the address of its Attribute_Table byte: (a and $0C00) + $23C0 + ((a >> 4) and $38) + ((a >> 2) and 7).
attr_addr:
    lda gt_alo
    lsr a
    lsr a
    and #7
    sta gt_t
    lda gt_alo
    and #$80
    lsr a
    lsr a
    lsr a
    lsr a
    ora gt_t
    sta gt_t
    lda gt_ahi
    and #3
    asl a
    asl a
    asl a
    asl a
    ora gt_t
    ora #$C0
    sta gt_alo
    lda gt_ahi
    and #$0C
    ora #$23
    sta gt_ahi
    rts
; Queue gt_k (1 or 2) bytes gt_d0, gt_d1 for PPU address gt_ahi, gt_alo in the generic ring (the format of ppu_queue.c). Waits for a frame while the ring has no room.
gq:
    lda _ppu_head
    clc
    sbc _ppu_tail                               ; head - tail - 1
    and #$7F
    sec
    sbc #3
    bcc @full
    cmp gt_k
    bcs @room
@full:
    jsr _wait_frame
    jmp gq
@room:
    ldx _ppu_tail
    lda gt_k
    jsr @put
    lda gt_ahi
    jsr @put
    lda gt_alo
    jsr @put
    lda gt_d0
    jsr @put
    lda gt_k
    lsr a
    beq @publish
    lda gt_d1
    jsr @put
@publish:
    stx _ppu_tail                               ; one store publishes the entry
    rts
@put:
    sta _ppu_buf,x
    inx
    txa
    and #$7F
    tax
    rts
; void __fastcall__ gate_redraw(unsigned char g): the visible cells of gate g (entry g of ov_list) drawn again (see above). Called from code bank 6 (item.c gate_update).
_gate_redraw:
    sta gt_t
    asl a
    asl a
    asl a
    sec
    sbc gt_t                                    ; 7 * g
    tax
    lda _ov_list,x
    sta gt_c0
    clc
    adc _ov_list+2,x
    sec
    sbc #1
    sta gt_c1
    lda _ov_list+1,x
    sta gt_r0
    clc
    adc _ov_list+3,x
    sec
    sbc #1
    sta gt_r1
    lda _col_wlim                               ; clip to the Room
    cmp gt_c1
    bcs :+
    sta gt_c1
:   ldx _rl_h
    dex
    cpx gt_r1
    bcs :+
    stx gt_r1
:   lda _rl_cam+1                               ; the first visible unit: Camera / 16
    asl a
    asl a
    asl a
    asl a
    sta gt_t
    lda _rl_cam
    lsr a
    lsr a
    lsr a
    lsr a
    ora gt_t
    ldx _rl_type
    cpx #2
    beq @vertical
    cmp gt_c0                                   ; columns first to first + 16 (the 16 on the screen and the one ahead)
    bcc :+
    sta gt_c0
:   clc
    adc #16
    bcs @clipped
    cmp gt_c1
    bcs @clipped
    sta gt_c1
    jmp @clipped
@vertical:
    cmp gt_r0                                   ; rows first to first + 12 (VROOM_ROWS_AHEAD)
    bcc :+
    sta gt_r0
:   clc
    adc #12
    bcs @clipped
    cmp gt_r1
    bcs @clipped
    sta gt_r1
@clipped:
    lda gt_c1
    cmp gt_c0
    bcc @rts
    lda gt_r1
    cmp gt_r0
    bcs @draw
@rts:
    rts
@draw:
    lda gt_c0
    sta gt_c
@col:
    lda gt_r0
    sta gt_r
@cell:
    jsr cell_mt
    tay
    lda _mt_tl,y
    sta gt_d0
    lda _mt_tr,y
    sta gt_d1
    lda _mt_br,y
    pha
    lda _mt_bl,y
    pha
    jsr tile_addr
    lda #2
    sta gt_k
    jsr gq
    pla
    sta gt_d0
    pla
    sta gt_d1
    lda gt_alo
    clc
    adc #32                                     ; the lower tile row
    sta gt_alo
    bcc :+
    inc gt_ahi
:   jsr gq
    jsr tile_addr
    jsr attr_addr
    lda gt_r
    pha
    jsr slot_of
    jsr group_rows
    jsr attr_calc
    sta gt_d0
    pla
    sta gt_r
    lda #1
    sta gt_k
    jsr gq
    lda gt_r
    cmp gt_r1
    beq @next_col
    inc gt_r
    jmp @cell
@next_col:
    lda gt_c
    cmp gt_c1
    beq @done
    inc gt_c
    jmp @col
@done:
    rts
.endif
