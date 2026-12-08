# Task 4 glossary
Terms used across tasks are in [../glossary.md](../glossary.md).

| Term | Meaning |
|---|---|
| Artifacts | The files a failed test leaves behind: the failure text, the recording, the seed and a copy of the game's memory. |
| Checklist | The list of things a person looks and listens for when trying the demo on emulators and on a console. |
| Fixture | A file a test loads, such as a Room, a physics file, a game project or a recording. |
| Frame state | A list of named numbers read at the end of one frame, such as the Player position and the Camera position. |
| Label file | A file the build writes beside the game file. It lists the name and address of each variable, so tests can read memory by name. |
| Lag flag | A mark the game sets when a frame's logic did not finish before the next screen refresh. |
| Manual and automatic mode | In the demo, automatic means the Camera moves by itself. Manual means the player's buttons move it. |
| Marker | The small box that stands for the Player in the demo Rooms. |
| Profile | The style of a generated button sequence: walking, running, a mix, or long holds. |
| Regression recording | A failing sequence stored in the project for good, so the bug stays covered. |
| Replay | Running the same game with the same recording again. It must give the same fingerprint in every frame. |
| Scroll check | A test that checks on every frame that the HUD stays still and the Playfield scrolls to the Camera position. |
| Seed | A whole number that makes the generator give the same button sequence every time. |
| Session | One recording that walks and runs through both test Rooms. |
| Stack | A small area of memory the game uses to remember where to return and to hold temporary values. The game has a hardware stack and a software stack. |
| Symbol | The name of a variable in the game, which a test can use instead of an address. |
