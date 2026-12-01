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
.macro half p1_0, p1_1, p2_0, p2_1, p3_0, p3_1
    .res 16, $00                ; tile $00 (or $80) stays blank
    .res 8, p1_0
    .res 8, p1_1
    .res 8, p2_0
    .res 8, p2_1
    .res 8, p3_0
    .res 8, p3_1
    .res $800 - 64, $00
.endmacro
    half $FF, $00, $FF, $FF, $00, $00     ; HUD R0: tile $01 colour 1, tile $02 colour 3
    half $00, $00, $00, $00, $00, $00     ; unused
    half $00, $FF, $FF, $00, $FF, $FF     ; Area R0: tile $01 colour 2, $02 colour 1, $03 colour 3 (task 2.4 uses all three)
    half $FF, $FF, $FF, $00, $00, $00     ; Area R1: tile $81 colour 3, $82 colour 1
