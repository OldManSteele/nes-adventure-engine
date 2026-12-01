#ifndef PPU_H
#define PPU_H
/* PPUCTRL bits and the Engine's fixed video configuration (R9.27, task 2.2). */
#include "pool.h"
#define PPUCTRL_NMI          0x80   /* NMI at the start of vblank */
#define PPUCTRL_SPR_8X16     0x20   /* clear: 8x8 Sprites */
#define PPUCTRL_BG_TABLE     0x10   /* set: background patterns at $1000; clear: $0000 */
#define PPUCTRL_SPR_TABLE    0x08   /* set: sprite patterns at $1000; clear: $0000 */
/* 8x8 Sprites, background table $0000, sprite table $1000: the MMC3 scanline counter sees one A12 rising
 * edge per scanline. The reset code in crt0.s loads this value; a test reads it back from the ROM. */
#define PPUCTRL_ENGINE       (PPUCTRL_NMI | PPUCTRL_SPR_TABLE)
STATIC_ASSERT_EQ(PPUCTRL_ENGINE, 0x88, ppuctrl_engine_value);
STATIC_ASSERT_EQ(PPUCTRL_ENGINE & (PPUCTRL_SPR_8X16 | PPUCTRL_BG_TABLE), 0, ppuctrl_8x8_bg0000);
#endif
