#ifndef PADMAP_H
#define PADMAP_H
/* Spike controller mapping (task 4.3), shared by the harness main loop (main.c) and the demo (demo.c, task 4.5).
 * Only the spike has it; the real Player gets its speed from physics in task 5.
 * With t_pad_mode set, each frame's controller byte sets the scripted Player's step t_player_dx:
 *   Horizontal Room (t_room_mode 1): Right = +step, Left = -step.   Vertical Room (t_room_mode 2): Down = +step, Up = -step.
 *   B held = run (PAD_RUN pixels a frame, the Camera speed limit), otherwise walk (PAD_WALK).
 *   Both directions of one axis, the other axis and A, Select, Start do nothing.
 * t_pad_mode 0 (the default of every other test) does not touch t_player_dx: the harness sets it. */
#define PAD_B       0x40
#define PAD_WALK    2
#define PAD_RUN     16
static signed char pad_step(unsigned char pad, unsigned char vertical)
{
    /* Right = bit 0, Left = bit 1; Down = bit 2, Up = bit 3: a Vertical Room reads the pair two bits up, so 1 = forward, 2 = back */
    signed char step = (pad & PAD_B) ? PAD_RUN : PAD_WALK;
    if (vertical) {
        pad >>= 2;
    }
    pad &= 3;
    if (pad == 2) {
        step = -step;
    } else if (pad != 1) {
        step = 0;
    }
    return step;
}
#endif
