#ifndef MMC3_H
#define MMC3_H

/* Bank currently mapped at $8000 and $A000, and the last value written to the $8000 select register. */
extern unsigned char bank_r6;
extern unsigned char bank_r7;
extern unsigned char mmc3_select;
#pragma zpsym("bank_r6")
#pragma zpsym("bank_r7")
#pragma zpsym("mmc3_select")

void __fastcall__ mmc3_set_r6(unsigned char bank);
void __fastcall__ mmc3_set_r7(unsigned char bank);

/* Wrapper used by #pragma wrapped-call. The pragma requires a literal bank number. */
void call_bank(void);

#endif
