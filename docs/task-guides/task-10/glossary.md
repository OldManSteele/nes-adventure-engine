# Task 10 glossary
Terms used across several tasks are in [../glossary.md](../glossary.md).

| Term | Meaning |
|---|---|
| Main_Weapon | The weapon the Player always has. It never runs out. |
| Temporary_Weapon | A weapon picked up in the game. It lasts for a number of uses or seconds. |
| Special_Item | A tool such as dynamite. It needs an unlocked Ability and has its own ammo. |
| Item_Ammo | The ammo of a Special_Item. The Player keeps it after dying. |
| Aim_Direction | The way a shot goes: forward, up, up-forward or down-forward. |
| Swing | One melee attack. It has a startup, an active and a recovery part. |
| Detonation | An explosion that hurts every target in an area around a projectile. |
| Ammo_Warning | A short flash when the Player tries a Special_Item that has no ammo. |
| Enemy_Pool | The fixed list of 5 entries that holds the live Enemies. |
| Lifecycle_State | The stage of an Enemy: despawned, spawning, active, stunned, knocked back or dying. |
| Hit_Reaction | What a surviving Enemy does when hit: stun, Knockback, both or nothing. |
| Armor | A level an Enemy has. A weapon that is too weak for it does no damage. |
| Enemy_Weapon | The weapon a Shooter fires. |
| Patrol | An Enemy behaviour: walk back and forth and turn at walls and ledges. |
| Shooter | An Enemy behaviour: fire at the Player when the Player is in range. |
| Sine_Flyer | An Enemy behaviour: fly toward the Player in a wave. |
| Placement | A spot in a Room map where an Enemy may appear. |
| Spawn_Queue | The waiting list of placements that are close enough to appear. |
| Spawn_Margin | The distance from the view within which an Enemy may appear. |
| Despawn_Margin | The larger distance beyond which an Enemy is removed. |
| Enemy_Random | The random number source used only by Enemies. |
| Grapple_Point | A hook in a Room map. A grapple in range pulls the Player to its landing spot. |
| Lasso | The utility Special_Item that grapples. |
| GRAPPLING | The Player state during the pull. |
