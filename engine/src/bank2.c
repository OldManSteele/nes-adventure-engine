/* Spike code that lives in bank 2 (the $8000 window, second code bank). */
#include "mmc3.h"

#pragma code-name(push, "BANK2")
#pragma rodata-name(push, "BANK2")

#pragma bss-name(push, "TESTBSS")      /* a test fixture, not Engine RAM */
unsigned char bank2_which_r6;
#pragma bss-name(pop)

unsigned int bank2_mix(unsigned int v)
{
    bank2_which_r6 = bank_r6;
    return v ^ 0x5A5A;
}

#pragma rodata-name(pop)
#pragma code-name(pop)
