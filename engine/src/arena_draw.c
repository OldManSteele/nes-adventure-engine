/* Stand-in drawing of the arena: the Enemies (assembler since task 10.7 part D3: arena_draw_a.s) and the melee Swing (task 10.7 part D1; assembler since task 10.8 part 4, decisions 2 and 9 of docs/spec-proposals/combat-10-7.md). Built only with -D ARENA, code in bank 6.
 * Rectangle and tile stand-ins until the Sprite system (task 13.3) exists; no RAM of its own.
 *
 * enemy_draw(), once per gameplay frame after enemy_frame: one solid 8 by 8 tile (the tile of the Player's box) at the top left of the hitbox of every entry of the Enemy_Pool that is not free
 * (any Lifecycle_State), OAM entries 24 to 39. The hitbox is the row's, facing right at origin + offset and mirrored about the origin when the Enemy faces left (enemy.h). The pool holds
 * Max_Active_Enemies entries (4 by default since task 10.8, 16 at most for these entries); an entry that is free or off the screen is hidden. Entry i of the pool uses OAM entry 24 + i, so nothing flickers.
 * Palette 1 for every Enemy (one tile and one palette for all Archetypes).
 *
 * swing_draw(), after pickup_frame: while the Swing is in its active phase, and for as many frames again afterwards, the Melee_Hitbox (combat.s build_melee_box: the weapon row's width, height and offset from the center of the
 * Player_Hitbox, mirrored when facing left) is covered with 8 by 8 tiles (palette 3), taking the OAM entries of 40 to 47 that the pickups do not use. pickup_frame rewrites all eight every
 * frame and hides the ones it does not use (and the collected and off-screen ones), so a hidden entry is a free one; the Swing fills from entry 47 downward and stops when none is left. */
#ifdef ARENA
/* Since task 10.8 part 4 swing_draw is in assembler too (arena_draw_a.s, with the tile loop that was swing_tiles; the same OAM bytes, about a third of the cycles), so this file has no code left. */
#endif /* ARENA */
