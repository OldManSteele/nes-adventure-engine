; Frame loop support (design 3.3, task 2.1): main-loop wait, PPU update buffer flush, register setup.
;
; Handshake between the main loop and the NMI:
;  - wait_frame sets main_waiting = 1 when the frame's logic and buffers are complete, then spins on frame_ready.
;  - The NMI looks at main_waiting. If it is 0 the logic is still running: the NMI sets lag_flag, counts the
;    lag frame and skips OAM DMA, the buffer flush and the register setup (the buffers may be half built).
;  - Otherwise the NMI clears main_waiting, does OAM DMA, flushes the buffer, sets the registers and finally
;    sets frame_ready, which releases wait_frame.
;
; The labels frame_end, frame_begin, nmi and nmi_ppu_done are the cycle counter hook: the harness reads the
; CPU cycle counter when execution reaches them.
;   logic cycles of a frame = cycles(frame_end) - cycles(frame_begin)
;   vblank work of the NMI  = cycles(nmi_ppu_done) - cycles(nmi)

.import stream_flush
.export _pad_read, _wait_frame, frame_begin, frame_end, ppu_flush, ppu_set_registers
.export _ppu_buf
.exportzp _lag_flag, _lag_count, _frame_ready, _main_waiting
.exportzp _ppu_head, _ppu_tail, _ppu_last_bytes, _ppu_deferred
.exportzp _ppu_ctrl, _ppu_mask, _scroll_x, _scroll_y

PPU_BUF_MASK       = $7F
PPU_ENTRY_OVERHEAD = 6
PPU_FLUSH_BUDGET   = 80
PPU_STREAM_COST    = 40         ; budget units that one Streaming column takes (task 2.4, about 720 cycles)
PPUADDR            = $2006
PPUDATA            = $2007
PPUSCROLL          = $2005
PPUCTRL            = $2000
PPUMASK            = $2001
PPUSTATUS          = $2002
JOY1               = $4016

.segment "ZEROPAGE"
_lag_flag:        .res 1
_lag_count:       .res 1
_frame_ready:     .res 1
_main_waiting:    .res 1
_ppu_head:        .res 1        ; next entry the NMI will flush
_ppu_tail:        .res 1        ; where the main loop appends
_ppu_last_bytes:  .res 1        ; data bytes written by the latest NMI
_ppu_deferred:    .res 1        ; NMIs that left entries behind
_ppu_ctrl:        .res 1
_ppu_mask:        .res 1
_scroll_x:        .res 1
_scroll_y:        .res 1
flush_budget:     .res 1
flush_len:        .res 1
flush_cost:       .res 1
pad_bits:         .res 1

.segment "BSS"
.ifdef GAME                     ; task 14.1: the game ROM keeps the ring in the unused low half of the stack page ($0100-$017F; the hardware stack is $0180-$01FF, twice the 64 bytes of design 3.2), freeing 128 bytes of RAM
.pushseg
.segment "PAGE1"
_ppu_buf:         .res 128
.popseg
.else
_ppu_buf:         .res 128
.endif

.segment "LOWCODE"

; Main loop side. Returns after the NMI has flushed this frame's PPU data and started the next frame.
_wait_frame:
frame_end:
    lda #0
    sta _frame_ready
    lda #1
    sta _main_waiting       ; from here the NMI may take the frame
@wait:
    lda _frame_ready
    beq @wait
frame_begin:
    rts

; Read controller 1 (task 4.1). Returns the buttons in A (X = 0): A = bit 7, B, Select, Start, Up, Down, Left, Right = bit 0.
; Strobe, then eight reads of bit 0 of $4016. Called from the main loop, never from the NMI.
_pad_read:
    lda #1
    sta JOY1
    lda #0
    sta JOY1                ; strobe off: the shift register now returns A first
    sta pad_bits
    ldy #8
@bit:
    lda JOY1
    lsr a                   ; bit 0 into carry
    rol pad_bits
    dey
    bne @bit
    lda pad_bits
    ldx #0
    rts

; NMI side. Writes whole entries from head to tail while their cost fits the budget; an entry that does
; not fit stays in the buffer for the next frame (entries are never split and never reordered).
ppu_flush:
    lda #0
    sta _ppu_last_bytes
    lda #PPU_FLUSH_BUDGET
    sta flush_budget
    jsr stream_flush        ; Streaming goes first (design 3.3, rule 2); carry set if it wrote a column
    bcc @nostream
    lda #(PPU_FLUSH_BUDGET - PPU_STREAM_COST)
    sta flush_budget        ; the generic entries get what is left of the vblank
@nostream:
    bit PPUSTATUS           ; reset the PPUADDR/PPUSCROLL write latch
@next:
    ldx _ppu_head
    cpx _ppu_tail
    beq @done
    lda _ppu_buf,x          ; data length
    sta flush_len
    clc
    adc #PPU_ENTRY_OVERHEAD
    sta flush_cost
    cmp flush_budget
    beq @fits
    bcs @defer              ; cost > budget left
@fits:
    lda flush_budget
    sec
    sbc flush_cost
    sta flush_budget
    inx
    bpl :+
    ldx #0                  ; wrap at the end of the 128 byte ring
:
    lda _ppu_buf,x          ; address high
    sta PPUADDR
    inx
    bpl :+
    ldx #0                  ; wrap at the end of the 128 byte ring
:
    lda _ppu_buf,x          ; address low
    sta PPUADDR
    inx
    bpl :+
    ldx #0                  ; wrap at the end of the 128 byte ring
:
    ldy flush_len
    beq @entry_done         ; a zero length entry writes nothing
@copy:
    lda _ppu_buf,x
    sta PPUDATA
    inx
    bpl :+
    ldx #0                  ; wrap at the end of the 128 byte ring
:
    dey
    bne @copy
@entry_done:
    stx _ppu_head
    clc
    lda _ppu_last_bytes
    adc flush_len
    sta _ppu_last_bytes
    jmp @next
@defer:
    inc _ppu_deferred
@done:
    rts

; Register setup after the flush: reset the address latch, scroll, then control and mask.
ppu_set_registers:
    bit PPUSTATUS
    lda #0
    sta PPUADDR
    sta PPUADDR
    lda _scroll_x
    sta PPUSCROLL
    lda _scroll_y
    sta PPUSCROLL
    lda _ppu_ctrl
    sta PPUCTRL
    lda _ppu_mask
    sta PPUMASK
    rts
