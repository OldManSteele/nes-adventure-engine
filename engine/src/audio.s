; Sound_Engine (task 3.1, R46.4, R46.10, design 5.12, 3.1 and 3.3): the FamiStudio sound engine in the fixed bank, run from the NMI.
;
; The engine file is vendored unchanged in engine/third_party/famistudio (4.5.4, checksums pinned in tools.toml). This file sets its
; configuration, includes it, and adds the glue:
;   audio_init      called once by the main code: maps the music bank, loads the music and the effects, starts song 0
;   audio_nmi       called by the NMI on every frame, lag frames included, after the PPU work (see crt0.s)
;   requests        the main loop never calls the engine: it is not re-entrant (it keeps its temporaries in zero page), so an NMI
;                   in the middle of a call from the main loop would corrupt it. The main loop stores a request in
;                   audio_music_req or audio_sfx_req and the next NMI executes it just before the update, with the music bank mapped.
;                   A music change is therefore in effect on the frame after the request, as design 5.12 asks (R46.3).
;
; Configuration (see the task 3.1 guide for the measured cost of every option):
;   NTSC only, no expansion audio, no DPCM, no equalizer, no smooth vibrato, no PAL, FamiStudio tempo mode,
;   sound effects on, 2 effect streams (one event effect and the low-health loop at the same time, R46.6, R46.9),
;   no optional track features (volume track, slides, vibrato, arpeggio effect, release notes ...): the test track uses none.
;   A Game_Project enables more of them only when its music uses them (R46.12); the Build_Tool will generate this block.
;
; Bank rule (design 3.1, rule 2): the NMI saves the select value and R7, maps the music bank at $A000, runs the engine, then puts R7
; and the select value back. The RAM copy of the select value is what the main code updated before it wrote the register, so
; restoring from the copy closes the race between the select write and the data write.
;
; The NMI does its PPU work with IRQs masked, then executes `cli` (crt0.s, label nmi_irq_on) and calls audio_nmi, so the split IRQ
; (scanline 30) can interrupt the update (DR9). That is safe because the IRQ handler (split.s) saves A, X and Y, uses only its own
; zero page (never the engine's), and restores $8000 from the RAM copy _mmc3_select. Every write to $8000 below (inside mmc3_set_r7
; and the final restore) is preceded by the update of that copy, so an IRQ between `sta $8000` and `sta $8001` restores the right
; select value. The update's cost is bounded by the frame, not by the split; the harness measures it.

FAMISTUDIO_CFG_EXTERNAL     = 1
FAMISTUDIO_CFG_NTSC_SUPPORT = 1
FAMISTUDIO_CFG_SFX_SUPPORT  = 1
FAMISTUDIO_CFG_SFX_STREAMS  = 2

.define FAMISTUDIO_CA65_ZP_SEGMENT   ZEROPAGE
.define FAMISTUDIO_CA65_RAM_SEGMENT  BSS
.define FAMISTUDIO_CA65_CODE_SEGMENT AUDIO

.import music_data, sounds              ; audio_data.s, in the music bank
.import mmc3_set_r7
.importzp _mmc3_select, _bank_r7
.importzp _nmi_errors

.export _audio_init, audio_nmi
.export audio_update_begin, audio_update_end, audio_code_begin, audio_code_end
.export _audio_music_req, _audio_sfx_req, _audio_sfx_stream, _audio_enabled, _audio_ticks

MUSIC_BANK = 5                          ; the music bank, in the $A000 window
MUSIC_SIG  = $A5                        ; its signature byte (banksig.c), read back by the NMI as a bank check

.segment "AUDIO"
audio_code_begin:

.include "famistudio_ca65.s"

; The engine labels that the harness and the guide refer to.
.export famistudio_song_speed, famistudio_chn_ptr_lo, famistudio_chn_ptr_hi

.segment "BSS"
_audio_music_req:   .res 1              ; song index + 1 requested by the main loop, 0 = none
_audio_sfx_req:     .res 1              ; effect index + 1 requested by the main loop, 0 = none
_audio_sfx_stream:  .res 1              ; effect stream for the request: FAMISTUDIO_SFX_CH0 or FAMISTUDIO_SFX_CH1
_audio_enabled:     .res 1              ; 1 once audio_init has finished: the NMI runs the update only then
_audio_ticks:       .res 2              ; sound updates done (wraps at 65536)

.segment "AUDIO"

; C: void audio_init(void). Loads the music and the effects and starts song 0. Safe with the NMI running: the NMI does not touch the
; engine until audio_enabled is set, and the bank it saves and restores is the one this routine has mapped.
_audio_init:
    lda _bank_r7
    pha                     ; the main code's R7
    lda #MUSIC_BANK
    jsr mmc3_set_r7
    lda #1                  ; NTSC (ignored by a build with one region)
    ldx #<music_data
    ldy #>music_data
    jsr famistudio_init
    ldx #<sounds
    ldy #>sounds
    jsr famistudio_sfx_init
    lda #0
    jsr famistudio_music_play
    pla
    jsr mmc3_set_r7         ; the main code's R7 again
    lda #1
    sta _audio_enabled
    rts

; NMI part. Called after the OAM DMA, the PPU buffer flush, the PPU registers and the Scroll_Split set-up, and after the `cli`: the split IRQ can
; land anywhere in here. Keep this rule: update _mmc3_select BEFORE every write to $8000.
audio_nmi:
    lda _audio_enabled
    beq audio_nmi_out
    lda _mmc3_select
    pha                     ; select value of the interrupted code
    lda _bank_r7
    pha                     ; R7 bank of the interrupted code
    lda #MUSIC_BANK
    jsr mmc3_set_r7
    lda $A000
    cmp #MUSIC_SIG
    beq @bank_ok
    inc _nmi_errors         ; the music bank was not mapped
@bank_ok:
    lda _audio_music_req
    beq @no_music
    sec
    sbc #1
    jsr famistudio_music_play
    lda #0
    sta _audio_music_req
@no_music:
    lda _audio_sfx_req
    beq @no_sfx
    sec
    sbc #1
    ldx _audio_sfx_stream
    jsr famistudio_sfx_play
    lda #0
    sta _audio_sfx_req
@no_sfx:
audio_update_begin:
    jsr famistudio_update
audio_update_end:
    inc _audio_ticks
    bne @ticked
    inc _audio_ticks+1
@ticked:
    pla
    jsr mmc3_set_r7         ; restore R7
    pla
    sta _mmc3_select        ; restore the select value
    sta $8000
audio_nmi_out:
    rts

audio_code_end:
