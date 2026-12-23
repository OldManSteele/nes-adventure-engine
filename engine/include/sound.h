#ifndef SOUND_H
#define SOUND_H
/* Sound events (task 13.4 part C, engine/src/sound.inc). Only a ROM built with -D SOUND_EVENTS (the `--sound` build option) has these functions; the events are the AEV_* of
 * the generated audio_events.h. They live in the fixed bank and only write request bytes (the NMI carries them out, see audio.h), so any code bank can call them directly.
 * Priority (R46.9): a request with a higher priority than the effect that plays on its stream (or than a request not yet started) wins; equal or lower is dropped. */
/* SOUND_EVENT(id) (task 13.4 part D1): the gameplay event hook. C code calls it with an AEV_* id; it is empty unless the ROM is built with -D SOUND_EVENTS (the arena and the --sound ROM). The assembler
 * sources use the macro of the same name in sound_hook.inc. */
#ifdef SOUND_EVENTS
#define SOUND_EVENT(id) sound_event(id)
#else
#define SOUND_EVENT(id) ((void)0)
#endif
void __fastcall__ sound_event(unsigned char event);     /* an event of R46.1 (AEV_*); one without a sound in audio.yaml is ignored */
void __fastcall__ sound_jingle(unsigned char song);     /* play the jingle song; its length is known from the Build_Tool (AUDIO_FRAMES_*), after which the Area song restarts from its start (R46.5, decision 2) */
void __fastcall__ sound_intro(unsigned char song);     /* the Area_Intro jingle: plays once, then silence until fade.c's MU_AREA (sound_music) at the fade-in; no restart of the Area song (task 13.4 part E) */
void __fastcall__ sound_music(unsigned char song);      /* play an Area song and remember it as the one that follows a jingle */
void sound_stop(void);                                  /* stop the music (AUDIO_STOP_MUSIC); a jingle count in progress ends */
void sound_frame(void);                                 /* once a frame: the low-health loop of R46.6 (reads ph_health and sound_max_health) */
#ifndef GAME
extern unsigned char sound_max_health;                  /* the Player's maximum Health, set by the main loop before sound_frame (the game ROM reads ph_max_health of the HUD instead, task 15 part B5) */
#endif
#endif
