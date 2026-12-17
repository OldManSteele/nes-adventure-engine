# Glossary

This page lists terms used across several tasks; each task folder has its own glossary.md for the terms of that task only.

## The NES

| Term | Meaning |
|---|---|
| APU | The NES sound chip. The game can send it settings but cannot read anything back. |
| Bank | One slice of the cartridge's program memory. The NES sees only a few banks at a time, and the game swaps which ones are visible. |
| Cartridge | The plug-in game board. Here that means a real cartridge or a flash cartridge such as the Everdrive N8 Pro. |
| CHR | The picture memory on the cartridge. It holds the small graphics squares (Tiles) that the screen and the sprites are drawn from. |
| Flicker_Policy | What the OAM builder does when a category has more Sprites than its budget: it drops different ones each frame, so each object blinks instead of one object vanishing for good. |
| Fixed bank | A bank that is always visible. Startup code and the code that swaps the other banks live there. |
| Fixed_Point_8_8 | A way to store a number with a fraction using whole numbers. Each unit is split into 256 parts, so 0.5 is stored as 128. |
| Frame | One picture on the screen. The NES draws 60 frames a second, and the game logic runs once per frame. |
| Lag frame | A frame where the game logic was not finished in time. The picture for that frame is skipped and the game visibly slows down. |
| Mapper | Extra chips on the cartridge that swap banks. This project uses the MMC3 mapper. |
| MMC3 | The mapper chip used here. It swaps banks and can interrupt the screen drawing at a chosen line. |
| NES | The Nintendo Entertainment System, the console this engine makes games for. |
| NMI | The signal the NES sends at the start of each frame's blank period. The game runs its screen updates and music in response. |
| OAM | The 64 entries that tell the PPU which Sprites to draw and where. The game builds them in RAM and the NMI copies them to the PPU every frame. |
| OAM builder | The engine routine that fills the 64 OAM entries once per frame from the Player, projectiles, Bosses, Enemies, drops and effects. |
| Overscan | The edge of the picture that some televisions cut off. |
| Palette | A small set of colours. Tiles and sprites each pick one palette. |
| Playfield offset | The 32 pixels the Playfield starts below the top of the picture (the HUD band). An OAM entry holds y + 31, so a Sprite shows at y + 32. |
| PPU | The NES picture chip. It draws the background and sprites on the screen. |
| RAM | The console's working memory. It is very small, so the engine counts every byte. |
| ROM | The game file or the fixed program memory it holds. A `.nes` file is a ROM. |
| Scroll_Split | Changing the scroll position partway down the screen, for example to keep the HUD still while the Playfield moves. |
| Sprite | A movable picture, such as the Player or an Enemy, drawn on top of the background. |
| Sprite_Budget | The number of OAM entries each category of objects may use (Player, Bosses, Enemies and so on). The seven budgets add up to at most 64. |
| Tile | An 8 by 8 pixel graphics square. All pictures are built from Tiles. |
| Vblank | The short blank period between frames when the screen can be safely updated. |
| Zero page | The first 256 bytes of RAM. They are faster to use, so the engine keeps its most used variables there. |

## Building a game

| Term | Meaning |
|---|---|
| Archetype | A built-in behaviour that a data record picks by name and tunes with numbers, such as Patrol or Hopper. |
| Build_Tool | The program (`nesbuild`) that reads a Game_Project and produces the ROM. |
| Config_Error | A build error that names what is wrong in the game's files, so the author can fix it. |
| Deterministic build | Building the same sources twice gives exactly the same file. |
| Engine | The shared program code that every game made with this project runs on. |
| Game_Project | The folder of a game's own files: maps, graphics, music and settings. |
| Generated file | A file the Build_Tool writes. It is never edited by hand. |
| Limit_Report | The table the build prints, showing how much of each limit (memory, Rooms and so on) the game uses. |
| Metatile_Table | The list of Metatiles, each defined by four Tiles and a palette. |
| ROM_Data_Table | A block of data the Build_Tool writes into the ROM, such as the Metatile_Table or one Room's data. |
| Schema | The rules that say which fields a game's data files must have and what values are allowed. |
| Stage | One named step of the build, such as loading the files. A stage finishes or stops with a reason. |
| Tiled map | A map made in the Tiled editor. The Build_Tool reads these for the Rooms. |

## The world

| Term | Meaning |
|---|---|
| Area | A group of Rooms that belong together, such as a forest or a castle. |
| Area_Intro | The screen that shows an Area's name, with a short jingle, when the Player enters the Area. |
| Camera | The scroll position of the Playfield, which decides which part of the Room is on screen. |
| Direct_Load | Drawing a Room from scratch with the Player standing still at the Entry_Position. Respawns and New Game use it. |
| Door | A rectangle inside a Room. The Player stands in front of it and presses up to go through. |
| Doorway | An opening at the edge of a Room that leads to the next Room. |
| Entry_Position | The place in a Room where the Player appears after arriving. |
| Fade_Transition | The screen fades to black and back when the Player moves between Areas or through a Door. |
| HUD | The status display at the top of the screen. |
| HUD_Band | The top strip of the screen that holds the HUD. |
| Metatile | A 16 by 16 pixel block made of four Tiles. Room maps are built from Metatiles. |
| Playfield | The part of the screen below the HUD where the game is played. |
| Respawn_Location | The Room and Entry_Position the Player returns to after a death. |
| Room | One map the Player can walk around in. A Room can be a single screen or scroll sideways or up and down. |
| Room_Type | Whether a Room is a single screen, scrolls horizontally or scrolls vertically. |
| Streaming | Drawing the next column or row of a scrolling Room just before it scrolls into view. |
| Transition_Scroll | The screen slides from one Room to the next. |
| World_Map | The whole set of Rooms and how they connect. |

## The Player

| Term | Meaning |
|---|---|
| Coyote_Time | A short grace period after walking off a ledge during which a jump still works. |
| Drop_Through | Falling through a thin platform by pressing down together with jump. |
| Full_Jump, Tap_Jump | A full jump happens when the jump button is held. A tap jump happens when it is released early, and goes lower. |
| Physics_Step | What the game does to the Player each frame: move sideways, then up or down, checking for solid ground. |
| Player | The character the person playing controls. |
| Player_Hitbox | The rectangle used to check the Player's collisions. It can be smaller than the picture. |
| Player_State | What the Player is doing right now, such as standing, jumping, knocked back or dead. |

## Combat and Enemies

| Term | Meaning |
|---|---|
| Boss | A large Enemy, usually fought once at the end of an Area. |
| Enemy | A character that opposes the Player. |
| Knockback | The push that sends a character backward when it is hit. |
| Weapon | Something the Player uses to damage Enemies, such as a melee swing or a projectile. |

## Sound

| Term | Meaning |
|---|---|
| Music bank | The bank of the cartridge that holds the songs and sound effects. |
| Sound_Engine | The music player code (FamiStudio) plus the few lines that connect it to the game. |

## Testing

| Term | Meaning |
|---|---|
| Coverage | The share of code lines that ran at least once during the tests. A line that never ran has never been checked. |
| Cycle budget | The number of processor steps each part of the game may use in a frame. Tests fail when a measured worst case goes over. |
| Demo ROM | A ROM built from the early test code that runs without the test harness. It can be copied to a flash cartridge. |
| Group check | The last sub-task of a task group. It runs the whole test suite before the next group starts. |
| Harness | The test setup that runs the game in an emulator and feeds it recorded button presses. |
| Headless | Running without a window on screen. |
| Mesen | The emulator used to play the ROMs on the computer and to run the tests. |
| PLAYTEST | A build of the game you can play, with a main loop for walking around Rooms. |
| Recording | A text file listing the buttons held on controller 1 in each frame. Replaying it repeats a play session exactly. |
| Soak | A very long test run with all checks on every frame. |
| Spike ROM | A throw-away ROM built to try out an idea. |
| State hash | A fingerprint of the game's state in every frame. Equal fingerprints mean two runs were identical. |
