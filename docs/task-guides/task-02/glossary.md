# Task 2 glossary
Terms used across tasks are in [../glossary.md](../glossary.md).

| Term | Meaning |
|---|---|
| Attribute_Table | The grid that says which palette each part of the background uses. |
| Background table | The set of tile pictures used for the background. Sprites use a different set. |
| Fault injection | A test that breaks the ROM on purpose and expects a check to notice. |
| Handshake | The agreement between the game logic and the screen update about who may touch shared data. The logic says "my data is complete" and the update says "taken". |
| Interrupt (IRQ) | A signal that makes the processor stop and run special code. Here the cartridge chip raises one at a chosen line. |
| Lag flag, lag count | Variables that record that a frame's logic ran late. |
| Line (scanline) | One row of dots across the screen. The picture has 240 lines. |
| Nametable | The background grid of tile numbers. The NES holds two. |
| OAM, sprite list | The picture chip's list of 64 Sprites. The game keeps a copy and copies it over each frame. |
| Pool | A fixed-size list of the same kind of thing, such as five Enemies. Nothing is created or freed while the game runs. |
| Ring | The set of columns or rows that the two background screens hold at one time. A new one is written over the one that just left. |
| Round trip | Reading the background back, decoding it into Metatile numbers and comparing with the map. |
| Second split | In a tall Room, the extra scroll write where the picture wraps back to the top of the ring. |
| Wrap point | The place where the picture reaches the end of the ring. |
