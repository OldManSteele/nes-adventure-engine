; game_sound.s (task 29.2 sounds, R46.13): the sound hooks of the game ROM that combat.s, weapon.s and physics.s call, in the $C000 code area (the $E000 bank of a game ROM has no room for them).
; Assembled only with -D GAME_SOUNDS (a --game ROM whose audio.yaml names one of the events enemy_hit, enemy_death, boss_hit, boss_death, levitate, thaw, lava_fireball, enemy_fire or whose Weapons have a
; `fire_sound` or `hit_sound`), so every other ROM keeps its bytes. Each routine is a jsr or jmp from code that needs no register afterwards (A, X, Y are clobbered). weapon_sound_table (generated, fixed bank)
; has 2 bytes for every Weapon id: the event row of its fire sound (the event weapon_fire when it has none) and of its hit sound ($FF: none). The jmp ones end like the code they replace: the result
; A = HIT_* and rts to the caller of apply_core or apply_boss. _sound_event (sound.inc) only writes request bytes and ignores an event row without a sound.
.ifdef GAME_SOUNDS
.include "sound_hook.inc"                           ; the AEV_* ids and the import of _sound_event
.import _weapon_sound_table, _proj_owner, _wpn_fire_id, cb_wid
.importzp pj_i
.export gs_wfire, gs_levitate, gs_det, gs_hit_defl, gs_dmg, gs_kill, gs_bhit, gs_bkill
HIT_DAMAGE  = 1                                     ; combat.s
HIT_DEFLECT = 2
HIT_KILL    = 3
.segment "CODE"
gs_levitate:                ; physics.s: the start of a hover (ph_lev_step needs no register after it)
    lda #AEV_LEVITATE
    jmp _sound_event
gs_wfire:                   ; weapon.s: the fire sound of the Weapon wpn_fire_id
    lda _wpn_fire_id
    asl a
    tax
    lda _weapon_sound_table,x
    jmp _sound_event
gs_det:                     ; combat.s detonate_slot: the hit sound of the Weapon of slot pj_i, if it has one
    ldx pj_i
    lda _proj_owner,x
gs_hit:                     ; A = the Weapon id: its hit sound if it has one
    asl a
    tax
    lda _weapon_sound_table+1,x
    jmp _sound_event
gs_hit_defl:                ; apply_core: a freezing or stunning hit (no damage): the Weapon's hit sound, A = HIT_DEFLECT
    lda cb_wid
    jsr gs_hit
    lda #HIT_DEFLECT
    rts
gs_dmg:                     ; apply_core: a damaging hit that does not kill: the Weapon's hit sound, else the event enemy_hit; A = HIT_DAMAGE
    lda cb_wid
    asl a
    tax
    lda _weapon_sound_table+1,x
    cmp #$FF
    bne :+
    lda #AEV_ENEMY_HIT
:   jsr _sound_event
    lda #HIT_DAMAGE
    rts
gs_kill:                    ; apply_core: the killing hit on an Enemy; A = HIT_KILL
    lda #AEV_ENEMY_DEATH
    jsr _sound_event
    lda #HIT_KILL
    rts
gs_bhit:                    ; apply_boss_t: a damaging hit on a Boss; A = HIT_DAMAGE
    lda #AEV_BOSS_HIT
    jsr _sound_event
    lda #HIT_DAMAGE
    rts
gs_bkill:                   ; apply_boss_t: the killing hit on a Boss; A = HIT_KILL
    lda #AEV_BOSS_DEATH
    jsr _sound_event
    lda #HIT_KILL
    rts

.endif
