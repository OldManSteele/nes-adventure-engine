# Task 3: the audio spike
## Overview
- Proves the ROM can play music and sound effects every frame without disturbing the picture.
- Puts the FamiStudio sound engine into the ROM and runs it from the screen signal.
- Shows how music written in FamiStudio gets built into the ROM the same way every time.
- Finishes the audio part of the first technical test of the project.
## Description
Task 3 is the third part of the first technical test of the project. Tasks 1 and 2 gave a ROM with a frame loop, a HUD split and two kinds of scrolling Room. Task 3 adds sound and checks that sound and picture work together.

It has two parts:
- [3.1 The sound engine in the frame loop](3.1-famistudio-sound-engine.md) adds the FamiStudio sound engine, with checksums that pin its exact version. It plays a hand-written song and a sound effect, and measures the cost in time and memory.
- [3.2 How music gets into the ROM](3.2-audio-conversion-method.md) decides how a song saved from FamiStudio becomes data the sound engine reads. The build calls FamiStudio's own command line. The build also checks that the song uses only the engine features that are turned on.

The parts fit together. 3.1 shows that the sound engine can run last in each frame's screen update, with the music data in view, and that a late frame does not slow the music. 3.2 replaces the hand-written song with one converted from a real FamiStudio file, and measures how much time that costs. It found that a converted song can take too long for the first plan. The plan changed, with the user's approval. The sound update may now be interrupted by the HUD split, and the song's time budget is the frame, not the gap before the split.

Some things are not finished. Nothing has run on a real console, and only the Mesen emulator was used. The conversion and the emulator tests have not run on Linux. The rule that decides which sound effect wins, and the pause of music for a jingle, are not built. The normal test build still plays the hand-written song, and only the tests build with the converted one. Real songs, with volume tracks, slides and arpeggios, will cost more than either test song.
