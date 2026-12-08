# Task 7 glossary
Terms used across tasks are in [../glossary.md](../glossary.md).

| Term | Meaning |
|---|---|
| Animation | A named list of steps. Each step shows one frame for a set number of game frames. |
| Area windows | The 192 sprite tiles that belong to one Area, such as its Enemies, bosses and items. |
| Backdrop colour | The one colour shown wherever a background pixel has the value 0. |
| Bank packer | The build step that decides which table goes into which bank of the ROM. |
| Content_Pipeline | The build steps that turn a game's data into ROM tables. |
| Defeated flag | A saved yes-or-no fact that a boss or miniboss has been beaten. |
| Flag number | The number of one saved yes-or-no fact, such as "this item was picked up". |
| Game_Hook | A function a game author writes that runs at an Engine event, such as entering a Room. |
| Golden file | A saved copy of correct output. A test compares the new output with it. |
| Hook_Table | Generated code that says which Game_Hook runs for which event. |
| Indexed-colour PNG | A picture file that stores a colour list and one list number for each pixel. |
| Map file | A text file that lists each table with its bank, address and size, and every flag number. |
| Metatile_Map | The grid of one Room. Each cell holds the number of a Metatile. |
| Physics_Report | The text the build prints with the jump heights and distance. |
| Property test | A test that states a rule and tries many generated inputs against it. |
| Reserve | Working memory that nothing uses. The Engine wants at least 205 bytes free. |
| Room blob | The bytes of one Room in the ROM: header, Doors, Doorways and the Metatile_Map. |
| Room index | The number of a Room. It follows the order of the Room lists in the Area file. |
| Round trip | Writing a record to bytes and reading it back to get the same record. |
| Shared_Sprite_Bank | The 64 sprite tiles that every Area uses, such as the Player and the weapons. |
| Sprite_Budget | The limit on how many sprites each kind of object may use. |
| Sprite_Definition | One entry in the sprite list: a drawable object with its sheet, frame size, hitbox and Animations. |
| Sprite sheet | A picture with all the frames of one object in a row. |
| Symbol file | A text file of labels and addresses that the test tools read. |
| Tour | The automatic walk through the sample Rooms that the viewing ROM performs. |
| View-only ROM | A ROM with no Player, Enemies or sound. It only draws and scrolls Rooms. |
