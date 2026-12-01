#ifndef ZP_H
#define ZP_H
/* Zero-page layout (design 3.2, task 2.2).
 *
 * Zero page is $0002-$00FF (ld65 memory ZP). The linker places the ZEROPAGE segment in this order:
 *   1. cc65 runtime (sp, sreg, ptr1-4, tmp1-4, regbank)
 *   2. assembly variables in crt0.s, mmc3.s and frame.s (frame handshake, scroll shadows, bank state)
 *   3. C variables declared between ZP_BEGIN and ZP_END
 * The budget for all of it is `zeropage_max` in ram-budget.md; a test fails if the link map exceeds it.
 *
 * To put a C variable in zero page, define it between ZP_BEGIN and ZP_END in ONE .c file, and declare it
 * in a header with extern plus #pragma zpsym("name"), so every other file also uses zero-page addressing. */
#define ZP_BEGIN _Pragma("bss-name(push, \"ZEROPAGE\")")
#define ZP_END   _Pragma("bss-name(pop)")
#endif
