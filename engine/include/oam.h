#ifndef OAM_H
#define OAM_H
/* OAM_Shadow_Buffer (R9.2, design 3.2, task 2.2): 64 Sprites of 4 bytes at $0200, copied to the PPU by
 * OAM DMA at the start of every NMI (crt0.s). Sprites are 8x8 (R9.27). */
#define OAM_SIZE      256
#define OAM_SPRITES   64
#define OAM_Y         0     /* byte offsets inside one 4-byte entry */
#define OAM_TILE      1
#define OAM_ATTR      2
#define OAM_X         3
#define OAM_HIDDEN_Y  0xFF  /* a Sprite at Y = $FF is below the screen and not drawn */
extern unsigned char oam_buf[OAM_SIZE];
/* Hide every Sprite by setting its Y to OAM_HIDDEN_Y; tile, attribute and X bytes are left alone. */
void oam_clear(void);
#endif
