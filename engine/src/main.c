/* Milestone 1 spike: exercises the bank layout. The harness reads these variables by symbol. */
#include "spike.h"

extern unsigned char nmi_frames;
extern unsigned char nmi_flag;
extern unsigned char nmi_errors;
#pragma zpsym("nmi_frames")
#pragma zpsym("nmi_flag")
#pragma zpsym("nmi_errors")

#define WIN8000 (*(volatile unsigned char *)0x8000)
#define WINA000 (*(volatile unsigned char *)0xA000)

unsigned char t_ret0;           /* bank0_add(41) -> 42 */
unsigned int  t_ret2;           /* bank2_mix(0x1234) -> 0x486E */
unsigned char t_ret0b;          /* bank0_add(1) while bank 2 is mapped -> 2 */
unsigned char t_r6_before;
unsigned char t_r6_after;
unsigned char t_r6_after2;      /* must be 2: the previous bank is restored */
unsigned char t_r6_in0;
unsigned char t_r6_in2;
unsigned char t_sig_in0;        /* signature read at $8000 while bank0_add ran (hardware view) */
unsigned char t_data3;          /* first table byte of bank 3, read with R7 = 3 */
unsigned char t_done;
unsigned int  t_iters;          /* stress loop iterations */
unsigned char t_errors;         /* stress loop mismatches between expected and mapped bank */

void main(void)
{
    t_r6_before = bank_r6;
    t_ret0 = bank0_add(41);
    t_r6_in0 = bank0_which_r6;
    t_ret2 = bank2_mix(0x1234);
    t_r6_in2 = bank2_which_r6;
    t_r6_after = bank_r6;

    mmc3_set_r6(2);                 /* previous bank 2 must survive a call into bank 0 */
    t_ret0b = bank0_add(1);
    t_r6_after2 = bank_r6;
    mmc3_set_r6(0);

    mmc3_set_r7(3);
    t_data3 = bank3_table[0];
    mmc3_set_r7(1);

    t_done = 1;

    /* Stress: switch banks continuously while the NMI also switches R7 at unrelated moments. */
    for (;;) {
        mmc3_set_r6(0);
        if (WIN8000 != 0xB0) ++t_errors;
        mmc3_set_r7(3);
        if (WINA000 != 0xA3) ++t_errors;
        mmc3_set_r6(2);
        if (WIN8000 != 0xB2) ++t_errors;
        mmc3_set_r7(1);
        if (WINA000 != 0xA1) ++t_errors;
        if (bank0_add(3) != 4) ++t_errors;     /* wrapped call, switches R6 to 0 and back */
        if (bank_r6 != 2 || WIN8000 != 0xB2) ++t_errors;
        ++t_iters;
    }
}
