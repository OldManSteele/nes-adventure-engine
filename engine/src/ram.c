/* Engine RAM declarations that are not owned by one feature yet (task 2.2).
 * Shows the two patterns every later task uses: zero-page variables and structure-of-arrays pools. */
#include "ppu.h"
#include "zp.h"
#include "pool.h"

/* Zero-page loop temporaries (design 3.2). */
ZP_BEGIN
unsigned char zp_tmp[4];
ZP_END

/* A small pool that exercises the macros and the budget checks: 4 entries of 3 one-byte fields = 12 bytes. */
#pragma bss-name(push, "TESTBSS")       /* the probe pool is a test fixture, not Engine RAM (task 5) */
#define PROBE_COUNT  4
#define PROBE_BUDGET 12
POOL_U8(probe, PROBE_COUNT, x);
POOL_U8(probe, PROBE_COUNT, y);
POOL_U8(probe, PROBE_COUNT, state);
#pragma bss-name(pop)
POOL_ASSERT(probe, PROBE_COUNT, PROBE_BUDGET, sizeof(probe_x) + sizeof(probe_y) + sizeof(probe_state));
