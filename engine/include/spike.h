#ifndef SPIKE_H
#define SPIKE_H
#include "mmc3.h"

/* Functions in the $8000 window, reached through the bank trampoline. */
#pragma wrapped-call(push, call_bank, 0)
unsigned char bank0_add(unsigned char a);
#pragma wrapped-call(pop)
#pragma wrapped-call(push, call_bank, 2)
unsigned int bank2_mix(unsigned int v);
#pragma wrapped-call(pop)

extern const unsigned char bank3_table[4];
extern unsigned char bank0_which_r6;
extern unsigned char bank2_which_r6;
#endif
