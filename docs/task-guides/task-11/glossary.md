# Task 11 glossary
Terms used across several tasks are in [../glossary.md](../glossary.md).
| Term | Meaning |
|---|---|
| Boss_Slot | The one slot of 64 bytes that holds the live Boss of a Room. |
| Boss_Vulnerable_Flag | A bit in the Boss_Slot. The Boss takes damage only while it is set. |
| Defeated_Flag | A saved bit per Boss. When it is set, the Room creates no Boss. |
| Title card | The name card shown the first time the Player enters a Boss Room. |
| Seal | Closing the exits of the Boss Room until the Boss is defeated. |
| Boss bar | The HUD bar that shows the Boss's Health during the fight. |
| Deflect | A rejected hit: no damage, no reaction, a hitting projectile is destroyed and a sound plays. |
| Phase_Runner | A Boss_Archetype that goes through phases as its Health drops. |
| Phase | One stage of a Phase_Runner Boss with its own attack and speed. |
| Threshold | The Health value at or below which the next phase starts. |
| Building block | An Enemy attack (such as a Shooter) that a phase reuses as the Boss's attack. |
| Scratch entry | An extra Enemy entry, used only in Boss ROMs, that holds the state of the running building block. |
| Hit_Reaction | What a hit does to a Boss or Enemy that survives it: nothing, a stun or a knockback. |
| Ability_Mask | The 16 bits that say which Abilities the Player has. |
| Ability_Gate | A rectangle of Metatiles, with guards, that is solid and locked until the Player has its Ability. |
| Guard | A Doorway, a Door or a Placed_Item that an Ability_Gate locks. |
| Locked exit | A guarded Doorway or Door. A locked Doorway starts no Room_Transition and a locked Door answers locked. |
| Override list | The list in RAM of the gates of the Room (up to 4). Collision reads it for dynamic Metatiles. |
| Twin Metatile | A copy of a Metatile with the dynamic bit set, used inside a gate rectangle. |
| Item | Something the Player picks up. It has one of 6 effects: restore Health, temporary weapon, ammo, raise maximum Health, grant an Ability, extra life. |
| Drop | An Item left by a defeated Enemy, by the Enemy's drop setting and probability. It expires and has no Collected_Flag. |
| Drop_Lifetime | The number of frames a Drop stays (480 by default), set in `physics.yaml`. The last Drop_Blink_Period frames (120) it blinks. |
| Drop_Eviction | When the pool of 6 is full, a new Drop removes the oldest Drop that is not protected. If that is not enough, the new Drop is not made. |
| Placed_Item | An Item put in a Room with Tiled. It has a Collected_Flag, so it is made once and never again after it is collected. |
| Collected_Flag | A saved bit that says a Placed_Item or a reward was collected. |
| reward | The Item a defeated Boss leaves. It appears again on each Room load until it is collected. |
| protected Item | An Item that never expires and is never evicted: a Placed_Item, a reward, or an Item that grants an Ability or raises maximum Health. |
| pending Item | A protected Item that found no room. It waits in a list of 4 and is made when room appears. |
