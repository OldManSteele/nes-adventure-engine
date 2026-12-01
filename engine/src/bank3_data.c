/* Spike data that lives in bank 3 (the $A000 window). */
#pragma rodata-name(push, "BANK3")
const unsigned char bank3_table[4] = { 0xA3, 0xB3, 0xC3, 0xD3 };
#pragma rodata-name(pop)
