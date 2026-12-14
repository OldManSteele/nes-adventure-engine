; iNES 1.0 header: mapper 4 (MMC3), no battery, no PRG-RAM (saves removed; the Engine uses nothing at $6000-$7FFF).
; The mirroring bit is ignored by the MMC3; the Engine sets mirroring through $A000.
.segment "HEADER"
    .byte "NES", $1A
.ifdef VIEWER               ; view-only ROM (task 7.9): the Build_Tool gives the sizes of the packed ROM on the command line
    .byte VIEWER_PRG_UNITS  ; PRG-ROM size in 16 KB units
    .byte VIEWER_CHR_UNITS  ; CHR-ROM size in 8 KB units
.else
    .byte 4                 ; PRG-ROM size in 16 KB units (64 KB)
    .byte 1                 ; CHR-ROM size in 8 KB units
.endif
    .byte $40               ; flags 6: mapper low nibble 4, no battery (saves removed; was $42)
    .byte $00               ; flags 7: mapper high nibble 0
    .byte 0                 ; PRG-RAM size in 8 KB units (saves removed: none)
    .byte 0, 0, 0, 0, 0, 0, 0
