# Proposal: drifting Metatiles (conveyor belts and streams)
Status: DECIDED by the user in conversation (the three recommendations and the two-Metatile art approach were agreed). No requirement, design or milestone text has changed; 13B.5 applies the wording and adds the build task (bullet in 13B.5 of tasks.md). Each decision can be reversed.
## 1. One kind: the belt
A solid or platform Metatile may carry a `drift`. An entity standing on it is carried sideways; an entity in the air is not. A conveyor belt and a stream flowing over a solid surface are the same thing to the Engine; the look comes from the art. There is no "current" (a push on any entity that overlaps an empty Metatile).
## 2. Configuration
In `metatiles.yaml`: `drift: {direction: left|right, speed: <pixels per frame>}`, optional, only on a Metatile whose `collision` is `solid` or `platform` (a drift on empty, hazard or ladder is a Config_Error). `speed` is a multiple of 1/256 pixel, 1/256 to 2.0 (to be confirmed in 13B.5: the cap keeps a belt slower than the Player's walk). `collision` keeps its five values. The Engine names no belt, stream, conveyor or river.
## 3. Who is carried
The Player and grounded Enemies. Flying Enemies, Projectiles, Items and Bosses are not. The push applies during a slide (the Player is still on the tile).
## 4. How it is carried
After the entity's own horizontal move, add the drift velocity as an extra move through the same Collision_System resolution, so nothing is pushed into a wall. The Player keeps full control and can walk against or with the drift. A push into a Room edge behaves as walking into it (a Doorway transition when walking would start one). No Save_Record change (the push depends only on the tile).
## 5. Art: the stream is two Metatiles
The Player rests on the top edge of the solid Metatile, as for every solid Metatile (collision stays on the 16 pixel grid; no per-Metatile surface offset, which would change the Collision_System and every pin). For a stream, the water graphic is in the bottom few pixels of the empty Metatile above the drifting floor Metatile, so the feet are drawn a few pixels into the water and the Player is drawn in front of it. The Build_Tool warns (not an error) when the Metatile above a drifting Metatile is solid; a belt in a low tunnel needs no water Metatile. Animation of the water uses the Tile_Animation of 13A.13 (the task comes after 13A.13).
## 6. Build switch and pins
The drift code is assembled only under a build switch (as `-D SLIDE`), set when a Metatile of the project has a `drift`, so every existing ROM keeps its bytes. The tick stays inside the physics row of the frame budget (engine/docs/cpu-budget.md).
## 7. Tests the build task needs
Host: schema and Config_Error fixtures at each boundary (speed 0 and above the cap, a bad direction, a drift on a non-solid Metatile, the warning for a solid Metatile above). Harness: the Player and a grounded Enemy are carried left and right at the speed; none in the air; a flying Enemy is not; no push into a wall; a slide on a belt; a belt at a Room edge; no lag frame; the ROMs of projects without a drift keep their pins.
