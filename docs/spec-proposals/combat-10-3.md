# Task 10.3 decisions (2026-12-08, approved by the user: "implement your recommendations")
1. Horizontal movement: direction in EF_LEFT, speed from the `enemy_table` row, no velocity byte; one shared assembler `enemy_walk` with edge and wall results.
2. Timers in `enemy_atimer` (Sine phase, Shooter fire interval).
3. Enemy projectile code in bank 4 (`eproj.s`); the projectile starts at the Enemy hitbox center and flies straight (no homing or detonation for Enemy projectiles); passes through the Player during invincibility. 8 fixed OAM entries (16 to 23).
4. `enemy_param_table` (8 bytes per Enemy) and a 64-byte quarter-wave `sine_table`; Config_Error when the sine error exceeds 1 pixel; a weapon damage byte was added (R24.13).
5. Sine_Flyer has no wall reversal (R25.11): it stops flush at a wall.
6. A Shooter's first shot is delayed by 7 frames per pool index so five Shooters never fire on one frame.
7. Cycle overruns of the Archetypes are tracked and the optimisation, the cap on live Enemy projectiles and the re-measure are in task 10.8; the R27.2 sprite-count skip is in 13.3; the shared-projectile Config_Error is in 16.3.
