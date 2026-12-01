/* The OAM_Shadow_Buffer. The OAM segment is placed at $0200 by the linker configuration. */
#include "oam.h"
#include "pool.h"

#pragma bss-name(push, "OAM")
unsigned char oam_buf[OAM_SIZE];
#pragma bss-name(pop)

STATIC_ASSERT_EQ(sizeof(oam_buf), 256, oam_buf_is_256_bytes);
STATIC_ASSERT_EQ(OAM_SPRITES * 4, OAM_SIZE, oam_has_64_sprites);

void oam_clear(void)
{
    unsigned char i = OAM_Y;
    unsigned char n;
    for (n = 0; n < OAM_SPRITES; ++n) {
        oam_buf[i] = OAM_HIDDEN_Y;
        i += 4;
    }
}
