/* The arena's explosion (explode.c, engine fix list item 13). */
#ifndef EXPLODE_H
#define EXPLODE_H
#define EX_NONE         0xFF    /* blast_t.slot: no projectile followed */
#define BLAST_FRAMES    12      /* passes the explosion is drawn */
typedef struct {
    int x, y;                   /* Room pixel of the center: the followed projectile's, then the explosion's */
    unsigned char t;            /* passes of the explosion left, 0 none */
    unsigned char slot;         /* the Player projectile slot followed, EX_NONE none */
    unsigned char room;         /* rl_index when last called */
    unsigned char shot;         /* set by the caller: a shot was fired this pass */
} blast_t;
#endif
