/* Spike code that lives in bank 0 (the $8000 window). */
#include "mmc3.h"

#pragma code-name(push, "BANK0")
#pragma rodata-name(push, "BANK0")

unsigned char bank0_which_r6;

unsigned char bank0_add(unsigned char a)
{
    bank0_which_r6 = bank_r6;       /* records which bank was mapped while running here */
    return (unsigned char)(a + 1);
}

#pragma rodata-name(pop)
#pragma code-name(pop)
