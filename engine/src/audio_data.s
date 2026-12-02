; Test music and sound effect for the audio spike (task 3.1), in the data format of the FamiStudio 4.5.4 sound engine.
;
; This data is HAND-WRITTEN, not an export from FamiStudio. The songs that ship with the FamiStudio source tree are transcriptions of
; commercial game music and do not fit the spike configuration (they need volume tracks, slides, vibrato, arpeggios and release
; notes, and their DPCM data), so they are not used. The conversion from a FamiStudio export is task 3.2 (decision DR3).
; The format was taken from famistudio_ca65.s (famistudio_music_play, famistudio_advance_channel, the envelope readers).
;
; Everything lives in the music bank (bank 5, the $A000 window, one signature byte first, see banksig.c).
;
; Track: one song, 240 frames (4 seconds) long, looping. NTSC, FamiStudio tempo mode, 5 channel slots (the DPCM slot is empty):
;   pulse 1  lead, 8 notes of 30 frames. Its pitch envelope alternates by one period step every frame, so the pulse 1 period
;            register changes on every frame (the Verify line asks that the APU registers change each frame)
;   pulse 2  4 notes of 60 frames, duty 1, volume 12 (the effect plays on this channel, at volume 15)
;   triangle 2 notes of 120 frames
;   noise    24 hits of 10 frames with a short decay
; Channel data is read once per frame. A byte below $40 is a note (note index = byte + 12), $80 + 2 * n selects instrument n,
; $81 + 2 * (k - 1) holds the note for k more frames (k = 1 to 64), $42 followed by an address is a jump (the loop).

.export music_data, sounds

; Hold the previous note for k frames (1 to 64). The byte is the empty-notes code of the engine: bit 7 set, bit 0 set, repeat count k - 1.
.macro HOLD k
    .byte $81 + 2 * ((k) - 1)
.endmacro

.segment "BANK5"

music_data:
    .byte 1                                 ; number of songs
    .word instruments
    .word samples - 4                       ; DPCM sample list (DPCM is off in this build; the engine reads the pointer and never uses it)
    .word ch0, ch1, ch2, ch3, ch4           ; song 0: channel data, pulse 1, pulse 2, triangle, noise, DPCM
    .word tempo_env
    .byte 0, 0                              ; NTSC and PAL tempo selectors
samples:

tempo_env:
    .byte $03, $05, $80                     ; the tempo envelope of the engine's own demo: one engine step per frame on NTSC

; Instruments: volume, arpeggio, duty and pitch envelope, one word each.
instruments:
    .word env_vol_full, env_flat, env_duty0, env_pitch_jitter   ; 0 lead (pulse 1)
    .word env_vol_full, env_flat, env_duty0, env_pitch_flat     ; 1 bass (triangle: the duty word is not read)
    .word env_vol_hit,  env_flat, env_duty0, env_pitch_flat     ; 2 noise hit (noise has no pitch envelope: the word is not read)
    .word env_vol_p2,   env_flat, env_duty1, env_pitch_flat     ; 3 pulse 2 voice

; Envelopes: a byte of $80 or more is a value ($c0 = 0, $cf = 15); 1 to $7f repeats the last value that many more frames;
; 0 followed by an index loops to that index. A volume envelope starts at index 1 (index 0 is the release point),
; a pitch envelope at index 1 (index 0 is 0 for absolute values); arpeggio and duty envelopes start at index 0.
env_vol_full:    .byte $00, $cf, $7f, $00, $02
env_vol_p2:      .byte $00, $cc, $7f, $00, $02
env_vol_hit:     .byte $00, $cc, $02, $c8, $02, $c4, $02, $c0, $7f, $00, $08
env_flat:        .byte $c0, $7f, $00, $01
env_duty0:       .byte $c0, $7f, $00, $01
env_duty1:       .byte $c1, $7f, $00, $01
env_pitch_flat:  .byte $00, $c0, $7f, $00, $02
env_pitch_jitter: .byte $00, $c0, $c1, $00, $01

; ---- channel data ----
ch0:
    .byte $80                               ; instrument 0
ch0_loop:
    .byte $24
    HOLD 29
    .byte $27
    HOLD 29
    .byte $29
    HOLD 29
    .byte $2c
    HOLD 29
    .byte $29
    HOLD 29
    .byte $27
    HOLD 29
    .byte $24
    HOLD 29
    .byte $22
    HOLD 29
    .byte $42
    .word ch0_loop

ch1:
    .byte $86                               ; instrument 3
ch1_loop:
    .byte $18
    HOLD 59
    .byte $1b
    HOLD 59
    .byte $1d
    HOLD 59
    .byte $1b
    HOLD 59
    .byte $42
    .word ch1_loop

ch2:
    .byte $82                               ; instrument 1
ch2_loop:
    .byte $0c
    HOLD 60
    HOLD 59
    .byte $10
    HOLD 60
    HOLD 59
    .byte $42
    .word ch2_loop

ch3:
    .byte $84                               ; instrument 2
ch3_loop:
.repeat 12
    .byte $19
    HOLD 9
    .byte $14
    HOLD 9
.endrepeat
    .byte $42
    .word ch3_loop

ch4:                                        ; the DPCM slot: not run in this build
    .byte $42
    .word ch4

; ---- sound effects ----
; An effect stream writes the output buffer of the engine: byte $80 + n then a value writes buffer register n (0 to 2 pulse 1,
; 3 to 5 pulse 2, 6 to 8 triangle, 9 and 10 noise); 1 to 127 waits that many frames; 0 ends the effect. The engine lets an effect
; channel win over the music when its volume is at least the music's, and only on the channels that it wrote.
sounds:
    .word effects, effects                  ; NTSC and PAL lists (one list in this build)
effects:
    .word sfx_blip                          ; effect 0

sfx_blip:                                   ; pulse 2 only: duty 2, constant volume 15, a falling blip of 28 frames
    .byte $83, $bf, $84, $a0, $85, $00, $04
    .byte $84, $c0, $06
    .byte $84, $e0, $06
    .byte $84, $ff, $06
    .byte $85, $01, $84, $20, $06
    .byte $83, $30                          ; volume 0, so the music takes the channel back
    .byte $00
