#ifndef AUDIO_H
#define AUDIO_H
/* Sound_Engine (task 3.1, design 5.12, engine/src/audio.s). The FamiStudio engine runs in the NMI, once per frame, with the
 * music bank mapped at $A000. The main loop never calls it: it is not re-entrant. It posts a request, and the next NMI
 * carries it out just before the update. */

/* Load the music and the effects and start song 0. Call once, before the frame loop. */
void audio_init(void);

extern unsigned char audio_music_req;     /* song index + 1, 0 = no request; cleared by the NMI */
extern unsigned char audio_sfx_req;       /* effect index + 1, 0 = no request; cleared by the NMI */
extern unsigned char audio_sfx_stream;    /* effect stream for the request: 0 or 15 (FAMISTUDIO_SFX_CH0, FAMISTUDIO_SFX_CH1) */
extern unsigned char audio_enabled;       /* 1 once audio_init has finished */
extern unsigned int  audio_ticks;         /* sound updates done; one per NMI, lag frames included */

#define AUDIO_PLAY_MUSIC(song)        (audio_music_req = (unsigned char)((song) + 1))
#define AUDIO_PLAY_SFX(effect, stream) (audio_sfx_stream = (unsigned char)(stream), audio_sfx_req = (unsigned char)((effect) + 1))
/* Stop the music (task 9.6). Only a ROM built with -D TOUR or -D SOUND_EVENTS handles this request (engine/src/audio.s): in any other build $FF would start a song that does not exist. */
#define AUDIO_STOP_MUSIC()            (audio_music_req = 0xFF)
#define AUDIO_SFX_STREAM0 0
#define AUDIO_SFX_STREAM1 15

#endif
