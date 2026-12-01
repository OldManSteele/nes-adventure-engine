/* One signature byte at the start of each spike bank, so tests can read what the hardware has mapped.
 * This module is linked first, so each signature sits at the start of its window. */
#pragma rodata-name(push, "BANK0")
const unsigned char bank0_sig = 0xB0;
#pragma rodata-name(pop)
#pragma rodata-name(push, "BANK1")
const unsigned char bank1_sig = 0xA1;
#pragma rodata-name(pop)
#pragma rodata-name(push, "BANK2")
const unsigned char bank2_sig = 0xB2;
#pragma rodata-name(pop)
#pragma rodata-name(push, "BANK3")
const unsigned char bank3_sig = 0xA3;
#pragma rodata-name(pop)
#pragma rodata-name(push, "BANK5")
const unsigned char bank5_sig = 0xA5;   /* stands in for the music bank that the NMI maps at $A000 */
#pragma rodata-name(pop)
