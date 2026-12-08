# Task 3 glossary
Terms used across tasks are in [../glossary.md](../glossary.md).

| Term | Meaning |
|---|---|
| .NET runtime | The Microsoft program that FamiStudio's command line needs in order to run. The setup command downloads it. |
| Command line | Running a program by typing a command, without opening its window. |
| Effect stream | One slot that plays a sound effect. This build has two, so two effects can play at once. |
| Feature flag | A setting that turns an optional part of the sound engine on, such as vibrato or slides. A song that needs a feature that is off would crash, so the build checks. |
| Interrupts held off | The processor ignores interrupt signals for a while. The screen update does its picture work this way. |
| Loop tick | The frame where a song jumps back to its loop point. |
| Mailbox | A few bytes where the game logic leaves a sound request. The next screen update carries it out. |
| Sound update (tick) | One run of the sound engine. It happens once per frame, 60 times a second. |
| Text export | The text file FamiStudio saves. The build reads it to make the song data. |
| Vendored | A third-party file copied into the repository unchanged, with its checksum pinned. |
