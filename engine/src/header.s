; iNES 1.0 header: mapper 4 (MMC3), battery bit set, 8 KB of PRG-RAM at $6000-$7FFF (task 13A.4, R52.1: only the Save_Slot lives there).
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
    .byte $42               ; flags 6: mapper low nibble 4, battery bit (task 13A.4; was $40)
    .byte $00               ; flags 7: mapper high nibble 0
    .byte 1                 ; PRG-RAM size in 8 KB units (8 KB, task 13A.4; was 0)
    .byte 0, 0, 0, 0, 0, 0, 0
