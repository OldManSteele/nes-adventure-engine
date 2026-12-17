; SOUND_EVENT id: the gameplay event hook of task 13.4 part D1 (R46.1). Empty unless the ROM is built with -D SOUND_EVENTS (the arena and the --sound ROM), so every other ROM keeps its bytes.
; With it, the macro calls sound_event (sound.inc, fixed bank) with the event id AEV_* (generated audio_events_ids.inc) and keeps A, X, Y (the flags are not kept). sound_event only writes
; request bytes (the NMI carries them out), uses no zero page and is safe to call from any bank and from code that holds registers.
.ifdef SOUND_EVENTS
.include "audio_events_ids.inc"
.import _sound_event
.macro SOUND_EVENT id
    pha
    txa
    pha
    tya
    pha
    lda #id
    jsr _sound_event
    pla
    tay
    pla
    tax
    pla
.endmacro
.else
.macro SOUND_EVENT id
.endmacro
.endif
