# Task 8 glossary
Cross-task terms are in [../glossary.md](../glossary.md).

| Term | Meaning |
|---|---|
| Collision type | The kind of a Metatile: empty, solid, platform, hazard or ladder. One more number is reserved. |
| Solid | A Metatile that blocks the Player from every side. |
| Platform | A Metatile that blocks only a Player coming down onto it from above. The demo calls it a plank. |
| Hazard | A Metatile that hurts the Player on touch, such as spikes. |
| Flush | Touching with no gap and no overlap. |
| Corner landing | Coming down so the hitbox overlaps a block by as little as one pixel. The Player still lands on it. |
| Jump_Buffer | A short memory of a jump press that could not be used. If the Player lands in time, the jump starts at once. |
| Landing frame | The landing animation, counted by a timer that starts when the Player lands. |
| Extra airborne jump | A jump made in the air, such as a double jump. An Ability sets how many. |
| Invincibility | A short time after a hit in which the Player takes no more damage. |
| Held state | Dead, frozen or in a Room change. The movement step does nothing in these states. |
| Blocked transition | A change of state that the table forbids. The state stays as it was. |
| State transition table | The table of allowed changes between Player states. |
| Pause | A new press of Start stops the movement until the next new press. |
| Controller read | The way the game reads the buttons. It repeats until two reads in a row agree. |
| Stand-in box | The demo's Player, drawn as a plain box the size of its hitbox. |
| Hub Room | The one test Room of the demo. |
| Status line | The line of text in the demo that shows state, Health, position and vertical speed. |
| Property | A rule that must hold for every input. Tests check it on many random sequences. |
| Mixed play | A random sequence in which walking, jumps, hits, death, pause and state requests all happen in one run. |
| Mutation check | A deliberate bug put in by hand to see that a test fails. It is removed afterward. |
| Replay | Running one recording twice and checking that every frame matches. |
