/* Spike code that lives in bank 0 (the $8000 window). */
#include "mmc3.h"

#pragma code-name(push, "BANK0")
#pragma rodata-name(push, "BANK0")

#pragma bss-name(push, "TESTBSS")      /* a test fixture, not Engine RAM */
unsigned char bank0_which_r6;
#pragma bss-name(pop)

unsigned char bank0_add(unsigned char a)
{
    bank0_which_r6 = bank_r6;       /* records which bank was mapped while running here */
    return (unsigned char)(a + 1);
}

#pragma rodata-name(pop)
#pragma code-name(pop)
