; Sound events (task 13.4 part C; R46.1, R46.5, R46.6, R46.9; docs/spec-proposals/audio-13-4.md decisions 1, 2, 4, 7, 8).
; Included by audio.s under `.ifdef SOUND_EVENTS` only (the --sound ROM), so every other ROM keeps its bytes. It is part of the assembly unit of audio.s,
; in the AUDIO segment of the fixed bank, so it reaches the FamiStudio labels and the audio_* requests directly.
;
; Two halves. The MAIN LOOP half (sound_event, sound_jingle, sound_music, sound_frame) only writes request bytes: the engine is not re-entrant (audio.s). The NMI half (sound_nmi,
; called by audio_nmi after the music and effect requests and before famistudio_update, with the music bank mapped) carries them out:
;   * Priority (R46.9). Each effect stream has the priority of the effect last started on it (snd_pri) and one pending request (snd_req = effect + 1, snd_rpri). The main loop keeps the
;     pending request with the higher priority (equal or lower is dropped). The NMI starts it when the stream is idle (FamiStudio's famistudio_sfx_ptr_hi of the stream is 0 once the
;     effect has read its end byte) or when the request is higher than the priority of the effect that still plays; an equal or lower one is dropped. Idle is judged by the engine, so
;     the effect lengths need no table.
;   * Jingle (decision 2). sound_jingle(song) posts snd_jreq; the NMI plays the song and loads snd_jt with its frame count (audio_jingle_frames, from the Build_Tool). Each following NMI
;     counts it down and, when it reaches 0, plays the Area song (snd_area) from its start. The count is in NMIs, as the song's own ticks are, so lag frames count. Any music request
;     (audio.s) clears snd_jt: a new Area song or a stop replaces the jingle.
;   * Low health (R46.6). sound_frame, once a frame, compares ph_health with the threshold percent of sound_max_health. While below, the low-health effect is posted on stream 1 every
;     AUDIO_LOW_HEALTH_LOOP_FRAMES frames at its own (lowest) priority; the triangle channel is not touched (the effect writes pulse 2 only). When Health recovers (or is 0) the NMI clears
;     stream 1 if the low-health effect is what plays there. The events use stream 0 (audio_event_stream), so the two never fight for a stream.
; Two builds (task 13.4 part D1). -D SOUND_EVENTS alone (the arena) has the event half only: stream 0, priorities, the NMI start of a request (RAM: snd_req, snd_rpri, snd_pri = 3 bytes; the arena has
; no room for more). -D SOUND_EVENTS -D SOUND_JINGLES (the --sound ROM) adds the second stream, the jingles, the Area song memory and the low-health loop (the RAM below).
; RAM (SOUND_JINGLES): snd_req 2, snd_rpri 2, snd_pri 2, snd_jreq 1, snd_jt 2, snd_area 1, snd_low 1, snd_lt 1, sound_max_health 1 and the multiply temporaries 7 = 20 bytes.
; The game ROM (-D GAME, task 15 part B5): no sound_max_health (ph_max_health is read), the Health cache snd_lph and snd_lmx 2, the idle flag snd_any 1, the multiply 5 = 20 bytes, 17 more than the
; event half; sound_frame and snd_mul8 are in code bank 6 (their caller flow_frame is there).
.segment "AUDIO"
.include "audio_events.inc"             ; generated: audio_event_effect/priority/stream, audio_jingle_frames, AEV_COUNT and AUDIO_LOW_HEALTH_*
.import _ph_health
_item_jingle = item_jingle                 ; task 13.4 part D2: the C name of the Item jingle table (item.c)
.export _item_jingle
.export _sound_event
.export sound_nmi, sound_nmi_end
.export famistudio_sfx_ptr_hi              ; the stream state the harness reads (an equate of famistudio_ca65.s)
.export snd_req, snd_rpri, snd_pri
.ifdef SOUND_JINGLES
.export _sound_jingle, _sound_intro, _sound_music, _sound_frame, _sound_stop
.export snd_jreq, snd_jt, snd_area, snd_low, snd_lt
.ifndef GAME
.export _sound_max_health
.else
.import _ph_max_health                  ; task 15 part B5: the game ROM reads the HUD's maximum Health itself (no copy byte for the main loop to keep)
.export snd_any                         ; the harness writes a jingle request as sound_jingle does (test_game_jingles.py)
.endif
SND_STREAMS = 2
.else
SND_STREAMS = 1
.endif
.segment "BSS"
snd_req:    .res SND_STREAMS                      ; the pending effect request of stream 0 and 1: effect + 1, 0 = none, $FF = silence the stream (low health ended)
snd_rpri:   .res SND_STREAMS                      ; the priority of the pending request
snd_pri:    .res SND_STREAMS                      ; the priority of the effect last started on the stream
.ifdef SOUND_JINGLES
snd_jreq:   .res 1                      ; the jingle song + 1 that the NMI starts, 0 = none
snd_jt:     .res 2                      ; NMIs of the jingle left, 0 = no jingle plays
snd_area:   .res 1                      ; the Area song that follows a jingle (song index; 0 at boot: the music of Area 0)
snd_low:    .res 1                      ; 1 while the low-health loop runs
snd_lt:     .res 1                      ; frames until the next restart of the low-health effect
.ifndef GAME
_sound_max_health: .res 1               ; the Player's maximum Health, kept by the main loop (START_MAX_HEALTH, or ph_max_health with the HUD)
.else
snd_any:    .res 1                      ; task 15 part B5 (the game ROM): not 0 while sound_nmi has work (a request on a stream, a jingle request or a jingle count); 0 lets the NMI return at once
snd_lph:    .res 1                      ; task 15 part B5 (the game ROM): the Health and the maximum Health of the last sound_frame that did the arithmetic, so a frame with both unchanged skips the two multiplies
snd_lmx:    .res 1
.endif
.ifndef GAME
snd_ml:     .res 1                      ; multiply: the multiplicand (16 bit while shifting) and the multiplier
snd_mh:     .res 1
snd_q:      .res 1
.else
snd_ml:     .res 1                      ; multiply (the game ROM, task 15 part B5): the multiplicand; the multiplier is shifted out of snd_rl as the product shifts in
.endif
snd_rl:     .res 1                      ; the product of the last multiply
snd_rh:     .res 1
snd_ll:     .res 1                      ; ph_health * 100
snd_lh:     .res 1
.endif
.segment "AUDIO"
SND_STREAM_OFFSET1 = 15                 ; FAMISTUDIO_SFX_STRUCT_SIZE: the stream 1 offset; stream 0 is 0
; ---- main loop half (the C functions are __fastcall__ with one byte argument in A)
; Keep the request of the higher priority: in A the priority, X the stream index (0, 1), Y the effect + 1. Clobbers A.
snd_post:
    pha
    lda snd_req,x
    beq @set
    pla
    pha
    cmp snd_rpri,x          ; the new priority against the pending one
    beq @drop
    bcc @drop
@set:
    lda #0
    sta snd_req,x           ; the NMI never sees an old effect with the new priority
    pla
    sta snd_rpri,x
    tya
    sta snd_req,x
.if .defined(GAME) .and .defined(SOUND_JINGLES)
    sta snd_any             ; after the request: an NMI between the two writes sees the old flag and the request waits one NMI, it is never lost
.endif
    rts
@drop:
    pla
    rts
; void sound_event(unsigned char event): the event of R46.1 (AEV_* of audio_events.h). An unknown event or one without a sound is ignored.
_sound_event:
    cmp #AEV_COUNT
    bcs @out
    tax
    lda audio_event_effect,x
    cmp #$FF
    beq @out
    tay
    iny                     ; effect + 1
.ifdef SOUND_JINGLES
    lda audio_event_stream,x
    beq @s0
    lda audio_event_priority,x
    ldx #1
    jmp snd_post
@s0:
.endif
    lda audio_event_priority,x
    ldx #0
    jmp snd_post
@out:
    rts
.ifdef SOUND_JINGLES
; void sound_jingle(unsigned char song): play the jingle song; the Area song restarts after its length (audio_jingle_frames).
_sound_jingle:
    clc
    adc #1
    sta snd_jreq
.ifdef GAME
    sta snd_any
.endif
    rts
; void sound_intro(unsigned char song): the Area_Intro jingle (task 13.4 part E). It plays once, and at its end the music STOPS (snd_area = $FF): the owner of the Area music start is fade.c, whose MU_AREA
; request at the first fade-in frame (R13.7, R14.14) plays the Area song (sound_music). The Area_Intro lasts longer than the jingle (fd_intro 60 to 600 frames, default 180), so the screen is silent
; for the rest of it and the song never loops.
_sound_intro:
    ldx #$FF
    stx snd_area
    clc
    adc #1
    sta snd_jreq
.ifdef GAME
    sta snd_any
.endif
    rts
; void sound_music(unsigned char song): play an Area song and remember it as the one that follows a jingle.
_sound_music:
    sta snd_area
    clc
    adc #1
    sta _audio_music_req
    rts
; void sound_stop(void): stop the music (the NMI also clears the jingle count).
_sound_stop:
    lda #$FF
    sta _audio_music_req
    rts
.ifdef GAME
.segment "BANK6"                        ; task 15 part B5: in the game ROM the multiply and sound_frame are in code bank 6, next to their only caller (flow.c flow_frame), so the fixed $E000 half keeps its room
.endif
; 8 x 8 bit multiply: A * X -> snd_rh:snd_rl. Clobbers A, X.
.ifdef GAME
snd_mul8:                   ; task 15 part B5: the shift-and-add with the multiplier in the low byte of the product (3 bytes of RAM instead of 5, about 150 cycles instead of about 300)
    sta snd_ml
    stx snd_rl
    lda #0
    ldx #8
    lsr snd_rl              ; bit 0 of the multiplier
@bit:
    bcc @skip
    clc
    adc snd_ml
@skip:
    ror a                   ; the carry of the add is bit 8 of the partial product
    ror snd_rl              ; the low bit of the product in, the next bit of the multiplier out to the carry
    dex
    bne @bit
    sta snd_rh
    rts
.else
snd_mul8:
    sta snd_ml
    stx snd_q
    lda #0
    sta snd_mh
    sta snd_rl
    sta snd_rh
    ldx #8
@bit:
    lsr snd_q
    bcc @skip
    clc
    lda snd_rl
    adc snd_ml
    sta snd_rl
    lda snd_rh
    adc snd_mh
    sta snd_rh
@skip:
    asl snd_ml
    rol snd_mh
    dex
    bne @bit
    rts
.endif
; void sound_frame(void): once a frame from the main loop. Starts, repeats and ends the low-health loop (needs sound_max_health set by the caller).
_sound_frame:
.ifdef AUDIO_LOW_HEALTH_EFFECT
.ifdef GAME
    lda _ph_health          ; task 15 part B5: the answer only changes with the Health or its maximum; the same pair as last time leaves snd_low as it is (about 25 cycles instead of about 550)
    cmp snd_lph
    bne @calc
    lda _ph_max_health
    cmp snd_lmx
    bne @calc
    lda snd_low
    bne @loop
    rts
@calc:
    lda _ph_health
    sta snd_lph
    lda _ph_max_health
    sta snd_lmx
    lda _ph_health
.else
    lda _ph_health
.endif
    beq @recovered          ; dead: no loop (the death sound plays)
    ldx #100
    jsr snd_mul8            ; ph_health * 100
    lda snd_rl
    sta snd_ll
    lda snd_rh
    sta snd_lh
.ifdef GAME
    lda _ph_max_health
.else
    lda _sound_max_health
.endif
    ldx #AUDIO_LOW_HEALTH_PERCENT
    jsr snd_mul8            ; percent * max
    lda snd_ll              ; low when ph_health * 100 < percent * max (R46.6: below the threshold percent of the maximum)
    cmp snd_rl
    lda snd_lh
    sbc snd_rh
    bcs @recovered
    lda snd_low
    bne @loop
    lda #1
    sta snd_low
    sta snd_lt              ; the first beep at once
@loop:
    dec snd_lt
    bne @done
    lda #AUDIO_LOW_HEALTH_LOOP_FRAMES
    sta snd_lt
    ldy #AUDIO_LOW_HEALTH_EFFECT + 1
    lda #AUDIO_LOW_HEALTH_PRIORITY
    ldx #1
    jmp snd_post
@recovered:
    lda snd_low
    beq @done
    lda #0
    sta snd_low
    lda #$FF
    sta snd_req+1           ; the NMI silences stream 1 if the low-health effect is what plays there
.ifdef GAME
    sta snd_any
.endif
@done:
.endif
    rts
.ifdef GAME
.segment "AUDIO"
.endif
.endif                      ; SOUND_JINGLES
; ---- NMI half
.macro SND_STREAM idx, off
    .local done, play, drop, silence
    lda snd_req+idx
    beq done
    cmp #$FF
    beq silence
    lda famistudio_sfx_ptr_hi+off
    beq play                ; the stream is idle
    lda snd_rpri+idx
    cmp snd_pri+idx
    beq drop                ; equal: dropped
    bcc drop                ; lower: dropped
play:
    lda snd_rpri+idx
    sta snd_pri+idx
    lda snd_req+idx
    sec
    sbc #1
    ldx #off
    jsr famistudio_sfx_play
    jmp drop
silence:
.ifdef AUDIO_LOW_HEALTH_EFFECT
    lda snd_pri+idx
    cmp #AUDIO_LOW_HEALTH_PRIORITY
    bne drop
    ldx #off
    jsr famistudio_sfx_clear_channel
.endif
drop:
    lda #0
    sta snd_req+idx
done:
.endmacro
sound_nmi:
.if .defined(GAME) .and .defined(SOUND_JINGLES)
    lda snd_any             ; task 15 part B5: nothing to do (the common NMI): 7 cycles, as the one-stream check of the ROM without the jingles
    bne @busy
    rts
@busy:
.endif
.ifdef SOUND_JINGLES
    lda snd_jreq
    beq @no_jingle
    sec
    sbc #1
    pha
    jsr famistudio_music_play
    pla
    asl a
    tax
    lda audio_jingle_frames,x
    sta snd_jt
    lda audio_jingle_frames+1,x
    sta snd_jt+1
    lda #0
    sta snd_jreq
    jmp @streams            ; the jingle's first update is this NMI's: the count starts on the next one
@no_jingle:
    lda snd_jt
    ora snd_jt+1
    beq @streams
    lda snd_jt
    bne @lo
    dec snd_jt+1
@lo:
    dec snd_jt
    lda snd_jt
    ora snd_jt+1
    bne @streams
    lda snd_area            ; the jingle has played its frames: the Area song from its start
    cmp #$FF
    bne @restart
    jsr famistudio_music_stop   ; the Area_Intro jingle (sound_intro): fade.c starts the Area music at the fade-in
    jmp @streams
@restart:
    jsr famistudio_music_play
@streams:
.endif
    SND_STREAM 0, 0
.ifdef SOUND_JINGLES
    SND_STREAM 1, SND_STREAM_OFFSET1
.endif
.if .defined(GAME) .and .defined(SOUND_JINGLES)
    lda snd_jreq            ; the work left for the next NMI (an NMI cannot be interrupted by the main loop, so the flag is exact here)
    ora snd_jt
    ora snd_jt+1
    ora snd_req
    ora snd_req+1
    sta snd_any
.endif
sound_nmi_end:
    rts
