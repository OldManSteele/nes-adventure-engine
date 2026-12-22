; Spike CHR-ROM (task 2.3): four 2 KB halves, one solid-colour tile in each, so the harness can see which bank
; pair the PPU used for a scanline. Everything else is blank. The Build_Tool writes the real CHR in task 7.
;
;   $0000-$07FF  HUD bank,  R0 = 0   tile $01 = colour 1, tile $02 = colour 3
;   $0800-$0FFF  (unused: the HUD owns only R0, see split.s)
;   $1000-$17FF  Area bank,  R0 = 4   tile $01 = colour 2, $02 = colour 1, $03 = colour 3
;   $1800-$1FFF  Area bank,  R1 = 6   tile $81 = colour 3, $82 = colour 1
; (R0 and R1 are 2 KB banks; the register value counts 1 KB units, so 0, 2, 4 and 6 are the four halves.)
; A tile is 16 bytes: 8 bytes of bit plane 0, then 8 bytes of bit plane 1. Colour = plane0 + 2 * plane1.

.segment "CHARS"
; Tile 0 is blank. Tiles 1 to 3 are solid colours, each given as bit plane 0 and bit plane 1 fill bytes.
.macro half_head p1_0, p1_1, p2_0, p2_1, p3_0, p3_1
    .res 16, $00                ; tile $00 (or $80) stays blank
    .res 8, p1_0
    .res 8, p1_1
    .res 8, p2_0
    .res 8, p2_1
    .res 8, p3_0
    .res 8, p3_1
.endmacro
.macro half p1_0, p1_1, p2_0, p2_1, p3_0, p3_1
    half_head p1_0, p1_1, p2_0, p2_1, p3_0, p3_1
    .res $800 - 64, $00
.endmacro
.ifdef VIEWER
    ; View-only ROM (task 7.9, part C): the HUD bank is the game's own, 128 Tiles that the Build_Tool converted from hud.png (data/hud_chr.bin).
    ; The last two Tiles ($7E, $7F: ASCII 126 and 127, which no font draws) are overwritten by the two stripe Tiles of the HUD_Band.
    .incbin "hud_chr.bin", 0, $7E * 16
.if .defined(HUD) .or .defined(ARENA)
    ; The --hud ROM and the arena (task 13.1 parts E and H, decision 7): palette 3 colour 1 is the flashing Weapon_Meter entry, so the stripes use colours 2 and 3 only.
    .res 8, $00                                ; Tile $7E: colour 2
    .res 8, $FF
.else
    .res 8, $FF                                ; Tile $7E: colour 1
    .res 8, $00
.endif
    .res 8, $FF                                ; Tile $7F: colour 3
    .res 8, $FF
.elseif .defined(DEMO)
    ; Demo build (task 4.5): the HUD bank also holds the font of the HUD text: Tiles $10 to $39 (engine/src/demo_font.inc).
    half_head $FF, $00, $FF, $FF, $00, $00     ; HUD R0: tile $01 colour 1, tile $02 colour 3
    .res $10 * 16 - 64, $00
    .include "demo_font.inc"
    .res $800 - $10 * 16 - DEMO_FONT_TILES * 16, $00
.else
    half $FF, $00, $FF, $FF, $00, $00     ; HUD R0: tile $01 colour 1, tile $02 colour 3
.endif
    half $00, $00, $00, $00, $00, $00     ; unused
.ifdef DEMO
    ; Demo build: Area R0 is also the Sprite pattern table ($1000-$13FF through R2, crt0.s), so tile $04 is the player marker
    ; (follow-up to task 4.5): an 8x8 box, outline = colour 1, inside = colour 2 (colours of the Sprite palette 0, demo.c).
    half_head $00, $FF, $FF, $00, $FF, $FF     ; Area R0: tile $01 colour 2, $02 colour 1, $03 colour 3 (task 2.4 uses all three)
    .byte $FF, $81, $81, $81, $81, $81, $81, $FF     ; tile $04, bit plane 0: the outline
    .byte $00, $7E, $7E, $7E, $7E, $7E, $7E, $00     ; tile $04, bit plane 1: the inside
    .res $800 - 80, $00
.elseif .defined(PLAYTEST)
    ; Playable stand-in demo (task 8.7): the same three solid Tiles, plus Tile $04, the "face" of the stand-in box: colour 2 with a 2 by 2 pixel eye of
    ; colour 3 at columns 4 and 5, rows 2 and 3. The sprite pattern table is $1000 (R2 = 4, crt0.s), so these are the sprite tile numbers 1 to 4.
    half_head $00, $FF, $FF, $00, $FF, $FF
    .byte $00, $00, $0C, $0C, $00, $00, $00, $00     ; tile $04, bit plane 0: the eye
    .byte $FF, $FF, $FF, $FF, $FF, $FF, $FF, $FF     ; tile $04, bit plane 1: the body
.ifdef ARENA
    ; The arena only (task 13.3 part F1): R2 maps the Shared_Sprite_Bank (the real Sprites, tile numbers 0 to 63 of the sprite pattern table, crt0.s chr_init), so the stand-in Tiles that the
    ; arena's own draws still use (until part F2 moves them to the builder) are above 63: Tile $5B the solid colour 2 (the Swing and the explosion; it was Tile $01), $5C the thin Swing
    ; stand-in, the top 4 rows of colour 2 (engine fix list item 4; was $06; swing_draw uses it for a Melee_Hitbox of height 4 or less), $5D the Grapple_Point marker (engine fix list item 6; was $07),
    ; a ring of colour 3 (white) with a 2 by 2 centre of colour 1 (grapple_draw; white shows on the blue sky of Meadow and the orange of Canyon).
    ; Tiles $41 to $5A (engine fix list item 5): the pickup letters A to Z at their ASCII codes, a box of colour 1 with the letter in colour 3 from the game's HUD font
    ; (data/pickup_letters.bin, nesbuild/pickups.py letter_chr). pickup_frame draws each pickup with the letter of its record (byte 7).
    .res $41 * 16 - 80, $00
    .incbin "pickup_letters.bin"
    .byte $00, $00, $00, $00, $00, $00, $00, $00     ; tile $5B, bit plane 0
    .byte $FF, $FF, $FF, $FF, $FF, $FF, $FF, $FF     ; tile $5B, bit plane 1
    .byte $00, $00, $00, $00, $00, $00, $00, $00     ; tile $5C, bit plane 0
    .byte $FF, $FF, $FF, $FF, $00, $00, $00, $00     ; tile $5C, bit plane 1
    .byte $3C, $42, $81, $99, $99, $81, $42, $3C     ; tile $5D, bit plane 0
    .byte $3C, $42, $81, $81, $81, $81, $42, $3C     ; tile $5D, bit plane 1
    ; Tile $5E (task 13A.3 part C): the grapple rope, a round knot of colour 3 (a Tile every 8 pixels on the line from the Player to the Grapple_Point while the pull runs; oam_build.s gen_rope).
    .byte $00, $00, $18, $3C, $3C, $18, $00, $00     ; tile $5E, bit plane 0
    .byte $00, $00, $18, $3C, $3C, $18, $00, $00     ; tile $5E, bit plane 1
    .res $800 - $5F * 16, $00
.else
    .res $800 - 80, $00
.endif

.elseif .defined(GAME)
    ; The game ROM (task 14.1 part B): the Area R0 half, Tiles $01 to $03 as in the other ROMs, and the Tiles above 63 of the sprite pattern table (chr_init: R3 is this half's second KB) that the OAM builder draws without a
    ; Sprite_Definition: $5B the solid colour 2 (the Swing), $5C the thin Swing (the top 4 rows), $5D the Grapple_Point ring, $5E the grapple rope knot (as the arena above; the pickup letters $41 to $5A are not used).
    half_head $00, $FF, $FF, $00, $FF, $FF
    .res $5B * 16 - 64, $00
    .byte $00, $00, $00, $00, $00, $00, $00, $00     ; tile $5B, bit plane 0
    .byte $FF, $FF, $FF, $FF, $FF, $FF, $FF, $FF     ; tile $5B, bit plane 1
    .byte $00, $00, $00, $00, $00, $00, $00, $00     ; tile $5C, bit plane 0
    .byte $FF, $FF, $FF, $FF, $00, $00, $00, $00     ; tile $5C, bit plane 1
    .byte $3C, $42, $81, $99, $99, $81, $42, $3C     ; tile $5D, bit plane 0
    .byte $3C, $42, $81, $81, $81, $81, $42, $3C     ; tile $5D, bit plane 1
    .byte $00, $00, $18, $3C, $3C, $18, $00, $00     ; tile $5E, bit plane 0
    .byte $00, $00, $18, $3C, $3C, $18, $00, $00     ; tile $5E, bit plane 1
    ; The knife of the Swing (oam_build.s swing_emit, game ROM only), drawn facing right in sprite palette 3 (1 the grip and edge, 2 the lower edge and the grip's wrap, 3 the steel): $5F the grip and
    ; crossguard, $60 the blade, $61 the point. A Swing to the left draws them mirrored, in reverse order.
    .byte $00, $03, $01, $FD, $A9, $01, $03, $00     ; tile $5F, bit plane 0
    .byte $00, $00, $02, $02, $56, $02, $00, $00     ; tile $5F, bit plane 1
    .byte $00, $00, $FF, $FF, $FF, $00, $00, $00     ; tile $60, bit plane 0
    .byte $00, $00, $00, $FF, $FF, $FF, $00, $00     ; tile $60, bit plane 1
    .byte $00, $00, $FC, $FF, $E2, $10, $00, $00     ; tile $61, bit plane 0
    .byte $00, $00, $00, $FC, $FC, $E0, $00, $00     ; tile $61, bit plane 1
    .res $800 - $62 * 16, $00
.else
    half $00, $FF, $FF, $00, $FF, $FF     ; Area R0: tile $01 colour 2, $02 colour 1, $03 colour 3 (task 2.4 uses all three)
.endif
    half $FF, $FF, $FF, $00, $00, $00     ; Area R1: tile $81 colour 3, $82 colour 1
