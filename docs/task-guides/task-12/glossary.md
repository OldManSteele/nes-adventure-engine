# Task 12 glossary
Terms used across several tasks are in [../glossary.md](../glossary.md).
| Term | Meaning |
|---|---|
| Checkpoint | A place in a Room where the Player returns after a death. A Room has at most one. |
| Respawn_Location | The Room and the place the Player returns to after a death. Three RAM values: `rs_room`, `rs_x`, `rs_y`. |
| Area entry | The first Room of a new Area that the Player enters through a Fade_Transition. It is the Respawn_Location unless the Room has a Checkpoint. |
| Ready_Screen | The screen with the ready text and the remaining lives, shown after a new game, a death with lives left or a Continue. It lasts the ready time. |
| Game Over | The screen after the last life is lost: the game over text for the game over time, then the choice CONTINUE or END. |
| Continue | The choice that gives the starting lives again and puts the Player back at the Respawn_Location. Flags, Abilities, Item_Ammo and maximum values stay. |
| Title screen | The first screen after power on and after END: the game title and "PRESS START". START begins a new game. |
| Story_Scroll | The story text of `text.yaml`, scrolled up over the title after the title idle time. Any button or the end of the story brings the title back. |
| Idle time | The frames on the title without a button press before the Story_Scroll begins (`title_idle_frames`, default 900). |
