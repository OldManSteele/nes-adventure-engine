# Task 9: Rooms, the Camera and the transitions
## Overview
- Task 9 makes the world move. Before it, the game could load one Room and draw it.
- Now the Camera follows the Player through Rooms larger than the screen.
- Rooms in the same Area join with a sliding scroll.
- A Door, or a move into another Area, fades through black. An Area change shows the Area name and a jingle.
- One set of rules holds during every transition: no normal play runs.
- A playable tour of six Rooms in two Areas, and three generated tours, let you try all of it.
- There are no Enemies, Items, saves, Minimap or real HUD yet. Those come in tasks 10 to 19.
## Description
Each frame, the game moves the Player, then moves the Camera, then tests whether the Player has entered a Doorway or a Door. A hit starts a trip: a scroll if the two Rooms can scroll into each other, a fade otherwise. If a scroll cannot run safely, it becomes a fade. The build tool checks the links between Rooms. Doorways that face each other must cover the same span, and the arrival area must be free of solid blocks.

The sub-task guides are:
- [9.1](9.1-room-load-camera-and-triggers.md): the Camera, Doorways and Doors.
- [9.2](9.2-transition-scroll.md): the sliding scroll between Rooms.
- [9.3](9.3-fade-transition-and-direct-load.md): the fade, the Area name and the respawn.
- [9.4](9.4-transition-rules.md): the rules for every transition, and the move of the code to a second code bank.
- [9.5](9.5-transition-suite.md): tests that cover every promise about Rooms and transitions.
- [9.6](9.6-tour.md): the six-Room tour and the three generated tours.
- [9.7](9.7-group-check.md): the final check of task 9, with the deferred items closed.

To try it, open the tour ROM. The controls, the route and what to try are in the 9.6 guide. The three generated tours open the same way.

We know it works because each part has its own tests, and they compare every frame with a separate model. A recorded play session of the tour and of each generated tour is replayed as a test. Two replays of one recording give the same result on every frame. The whole test suite passed.

Several things are not done yet. Enemies, Items, saves, the Minimap and the real HUD come in tasks 10 to 19. The real Area jingle is task 13.4, and the "get ready" screen after a death is task 12.4. Build-time checks of odd Room sizes are task 16.8, and settings keys are task 16.3. Ladders are task 18.3, and re-measuring time budgets is task 15. Playing on a television or cartridge is your own testing.

The terms that only task 9 uses are in the [glossary](glossary.md).
