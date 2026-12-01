/* Main-loop side of the PPU update buffer (design 3.3). The NMI side is ppu_flush in frame.s. */
#include "frame.h"

unsigned char ppu_queue(unsigned int addr, const unsigned char *src, unsigned char len)
{
    unsigned char t;
    unsigned char i;
    unsigned char free_bytes;

    if (len == 0 || len > PPU_ENTRY_MAX) {
        return 0;
    }
    /* One slot stays empty so that head == tail always means "empty". */
    free_bytes = (unsigned char)((ppu_head - ppu_tail - 1) & PPU_BUF_MASK);
    if (free_bytes < (unsigned char)(len + 3)) {
        return 0;
    }
    t = ppu_tail;
    ppu_buf[t] = len;
    t = (unsigned char)((t + 1) & PPU_BUF_MASK);
    ppu_buf[t] = (unsigned char)(addr >> 8);
    t = (unsigned char)((t + 1) & PPU_BUF_MASK);
    ppu_buf[t] = (unsigned char)addr;
    t = (unsigned char)((t + 1) & PPU_BUF_MASK);
    for (i = 0; i < len; ++i) {
        ppu_buf[t] = src[i];
        t = (unsigned char)((t + 1) & PPU_BUF_MASK);
    }
    ppu_tail = t;               /* publish the whole entry with one byte store */
    return 1;
}
