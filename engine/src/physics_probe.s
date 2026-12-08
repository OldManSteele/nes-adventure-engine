; Test probe for the Physics_Step (task 8.2). Built only in the view-only ROM and entered only when the harness sets `viewer_probe` to 2 (viewer.c); the tour
; and the Metatile lookup probe never run it. Guide: docs/engineering-notes/task-08/8.2-physics-step.md. Test: test_harness/tests/test_physics_step.py.
;
; The harness script drives it with exec hooks and no frame wait (the loop runs as fast as the emulator does):
;   - at pp_before it writes the Room (pp_map, pp_width, pp_rows) and sets pp_setup to 1, or writes the buttons of the next step to pp_pad and the Player state
;     (ph_x, ph_y, ph_vx, ph_vy, ph_flags, ph_drop, ph_prev, ph_hbx, ph_hby, ph_hbw, ph_hbh) directly;
;   - with pp_setup set the loop points stream_map and stream_w at pp_map and calls col_set_room, as room_load does, and clears pp_setup;
;   - otherwise it runs one physics_step(pp_pad), after the requests of the step: request_state (pp_req) and damage_player (pp_dreq, task 8.5);
;   - at pp_after the script reads the Player state.
; The script also puts hooks on _physics_step and ph_step_rts and counts the cycles between them.
; The map is in RAM here instead of the data window; the lookup does not care where the bytes are. Variables are in TESTBSS and are not Engine RAM.
.export _physics_probe, _pp_before, _pp_after
.export _pp_pad, _pp_read, _pp_req, _pp_res, _pp_mid, _pp_setup, _pp_width, _pp_rows, _pp_map
.export _pp_dreq, _pp_dmg, _pp_dkind, _pp_dsrc, _pp_dres, pp_damage_done
.import _physics_step, _pad_read_stable, _request_state, _damage_player, _col_set_room, _ph_state
.import pusha
.importzp _stream_map, _stream_w

PP_MAP_BYTES = 256                                  ; the largest map the probe takes: 16 x 16 or 19 x 13 Metatiles (any width but 16 uses the row pointer table of collide.s)

.segment "TESTBSS"
_pp_pad:    .res 1
_pp_read:   .res 1                                  ; non-zero: read the controller with pad_read_stable into pp_pad before the step (task 8.4)
_pp_req:    .res 1                                  ; non-zero: request_state(pp_req - 1) before the step; the probe clears it (task 8.4)
_pp_res:    .res 1                                  ; the result of that request: 1 = the Player_State changed, 0 = blocked
_pp_mid:    .res 1                                  ; the Player_State after the request and the damage and before the step
_pp_dreq:   .res 1                                  ; non-zero: damage_player(pp_dmg, pp_dkind, pp_dsrc) before the step, after the state request; the probe clears it (task 8.5)
_pp_dmg:    .res 1                                  ; the amount
_pp_dkind:  .res 1                                  ; the kind (DMG_HIT 0, DMG_HAZARD 1)
_pp_dsrc:   .res 2                                  ; the horizontal center of the damage source, signed, Room pixels
_pp_dres:   .res 1                                  ; the result of that call: DAMAGE_NONE 0, DAMAGE_HIT 1, DAMAGE_KILLED 2
_pp_setup:  .res 1
_pp_width:  .res 2                                  ; Room width in Metatiles
_pp_rows:   .res 1                                  ; Room height in Metatiles
_pp_map:    .res PP_MAP_BYTES

.segment "BANK0"
_physics_probe:
pp_loop:
    jsr _pp_before
    lda _pp_setup
    beq @step
    lda #<_pp_map
    sta _stream_map
    lda #>_pp_map
    sta _stream_map+1
    lda _pp_width
    sta _stream_w
    lda _pp_width+1
    sta _stream_w+1
    lda _pp_rows
    jsr _col_set_room
    lda #0
    sta _pp_setup
    beq pp_loop
@step:
    lda _pp_req
    beq @no_request
    sec
    sbc #1
    jsr _request_state                              ; task 8.4: a request for a Player_State before the step; A = 1 when the state changed
    sta _pp_res
    lda #0
    sta _pp_req
@no_request:
    lda _pp_dreq
    beq pp_no_damage
    lda _pp_dmg                                     ; task 8.5: the call is made as C makes it: the first two arguments on the software stack, the last in A and X
    jsr pusha
    lda _pp_dkind
    jsr pusha
    lda _pp_dsrc
    ldx _pp_dsrc+1
    jsr _damage_player
pp_damage_done:                                     ; harness timing hook: damage_player has returned
    sta _pp_dres
    lda #0
    sta _pp_dreq
pp_no_damage:
    lda _ph_state
    sta _pp_mid
    lda _pp_read
    beq @buttons
    jsr _pad_read_stable                            ; task 8.4: the step takes what the controller read returns (the harness presses the buttons)
    sta _pp_pad
@buttons:
    lda _pp_pad
    jsr _physics_step
    jsr _pp_after
    jmp pp_loop

_pp_before:
    rts
_pp_after:
    rts
