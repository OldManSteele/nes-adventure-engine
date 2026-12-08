# Task 10.1 decisions (approved by the user, 2026-12-07)
The planning pass of task 10.1 (docs/maintainer-notes/task-10/10.1-plan.md) found 12 gaps. The user accepted every recommendation:
1. `apply_player_damage_to_target` is built in 10.1 against stand-in targets; 10.2 connects it to the Enemy_Pool and the Boss_Slot (tasks.md 10.2).
2. A detonating projectile also detonates on impact; the area damage replaces the direct hit; a fuse longer than the lifetime is a Config_Error (R23.6, R23.40).
3. Drop gating by Ability: 10.1 tests the Ability check only; 11.3 tests it with real Drops (tasks.md 11.3).
4. A 2-byte stand-in Ability_Mask until task 11.4 (design 5.5).
5. One fire timer shared by all Weapons, so SELECT does not fire sooner (R23.3).
6. One owning-Weapon byte per Player projectile slot, 4 bytes (design 5.5, ram-budget.md).
7. An 8-byte homing heading array; the 64-step heading table is built in 10.1 and reused by the Chaser of 17.1 (design 5.5, tasks.md 17.1).
8. A shot starts at the front edge of the Player_Hitbox at mid-height; the melee box is offset from the hitbox center and mirrored when facing left (design 5.5).
9. Picking up a Temporary_Weapon while a Special_Item is selected equips the Temporary_Weapon (R23.41).
10. The Ammo_Warning equips the Main_Weapon as R23.13 says and changes no ammo or projectile state (design 5.5).
11. A detonation damages no Player (R23.6; R23.38 already said so for the screen radius).
12. The Player RAM row grows by 1 byte (the 2-byte time counter); combat code goes in code bank 0, the Enemy code of 10.2 to 10.4 in code bank 4 (tasks.md 10.2). The projectile row of design 3.4 (1,500 cycles) is measured and tracked, not taken from the reserve.

## Second set (approved by the user, 2026-12-07, after parts A to E)
13. Homing: one homing projectile searches per frame, in turn; the others keep their last target (design 5.5).
14. The projectile cycle row is set in 10.2 from a measurement with real Enemies; fallback: 3 Player projectiles instead of 4 (tasks.md 10.2).
15. The 608 bytes of combat lookup tables move from bank 0 to the fixed bank once its room is measured (tasks.md 10.2).
16. The detonation square is center - 16 x radius to center + 16 x radius - 1; the Camera_View is 256 by 208; nearest is the shortest distance between centers; a target straight behind turns counterclockwise; a projectile on its last lifetime frame hits nothing (design 5.5).

## Third set (approved by the user, 2026-12-07)
17. Homing still cost 10,748 cycles with 4 projectiles after decision 13: in 10.2, steer each homing projectile every other frame, in turn, and allow at most 2 homing projectiles at once (tasks.md 10.2).
18. RAM: the projectile row is 112 (the kept target, 4 bytes); the 10 bytes of combat.s state take the Palette buffer row's 10 unused bytes (new row "Combat state"); the general RAM reserve goes from 93 to 89 (ram-budget.md).
