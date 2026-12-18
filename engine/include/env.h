/* The Environments of task 13A.10 (R10.26, R39.15; design 5.21). Built and linked only with -D ENV (the --flow ROM of a project whose areas.yaml defines an Environment); code bank 7 (env.c). */
#ifndef ENV_H
#define ENV_H
#include "mmc3.h"
#ifndef IN_BANK7
#pragma wrapped-call(push, call_bank, 7)
#endif
void env_frame(void);       /* once a frame of the PLAY phase (flow_frame): the drain and the dark palette set of the Room that rl_index names */
#ifndef IN_BANK7
#pragma wrapped-call(pop)
#endif
#endif
