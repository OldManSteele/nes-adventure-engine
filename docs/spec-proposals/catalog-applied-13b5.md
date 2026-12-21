# Proposal: the exact edits that apply the 13B catalog (task 13B.5)
Status: APPROVED by the user (Health scale 20 with a pickup of 5 and a Health Upgrade of 5; drift cap 2.0; all edits as written; the Boss armor route warning is R48.53 and the new tasks are 13B.6 and 16.9). Applied in task 13B.5. Sources: docs/spec-proposals/catalog-13b.md sections 6 to 8 and docs/spec-proposals/drift-tiles.md.
## A. Requirements (07-presentation-and-reference-game.md, Requirement 48)
1. **R48.9** gets a second sentence: "The five Bosses are the Bandit Chief (Frontier Town), The Train (Desert Canyon), the Rock Golem (Abandoned Mine), The Gunslinger (Saloon) and the Skeleton Outlaw (Bone Gulch)."
2. **R48.12 and R48.13** (Health scale, needs the user's answer, see C.1): "100 maximum Health" becomes 20; "restores 25 Health" and "raises maximum Health by 25" become the approved numbers.
3. **R48.15** adds: "and a final Boss music track for the last Boss, distinct from the Boss track of the other Bosses".
4. **R48.27** is replaced: "THE Reference_Game SHALL use four Built_In_Boss_Archetypes in its Boss definitions: a Phase_Runner (the Bandit Chief), a Segmented (The Train), a Background_Boss (the Rock Golem) and a Duelist (The Gunslinger)."
5. **R48.28** names the Custom Boss: "the Skeleton Outlaw".
6. **New R48.50 (Abilities):** "THE Reference_Game SHALL give the Player no Ability at the start and SHALL define the Abilities Slide (id 1, Boss reward of the Bandit Chief), Double_Jump (id 2, Boss reward of The Train), Dynamite (id 3) and Lasso (id 4) as pickups, and the key items Canteen (id 10), Lantern (id 11), Red_Key, Blue_Key, Yellow_Key and Saloon_Key (ids 12 to 15, the Saloon_Key being the Boss reward of The Gunslinger); the ids 5 and 6 stay reserved."
7. **New R48.51 (key items and environments):** "THE Reference_Game SHALL define a desert Environment (kind drain, protected by the Canteen, 1 Health every 240 frames) and a mine Environment (kind dark, protected by the Lantern, with a dimmed palette set), and at least one gate that names a coloured key."
8. **New R48.52 (Boss numbers):** "THE Reference_Game SHALL define the Bosses with the Health, contact damage and Armor_Level of catalog-13b.md section 8 as defaults: Bandit Chief 24 / 2 / 0, The Train 6 per part / 2 / 0, Rock Golem 8 per Weak_Spot / 2 / 1, The Gunslinger 30 / 2 / 1, Skeleton Outlaw 36 / 2 / 2." 
9. **New R16-area rule for the Build_Tool (R11.12 group):** "IF a Boss Room can be reached on a route on which the Player cannot hold a Weapon with an Armor_Piercing_Level of at least the Armor_Level of the Boss, THEN THE Build_Tool SHALL emit a warning naming the Boss and the Armor_Level." (Task 16.9.)
10. **New Requirement 54: Drifting Metatiles** (in 02-world-and-rooms.md, after the last requirement of that file): 
   - "THE Game_Config SHALL accept on a Metatile of `metatiles.yaml` whose `collision` is solid or platform the optional field `drift`, with `direction` (left or right) and `speed` (1/256 to 2.0 pixels a frame, in steps of 1/256), and THE Build_Tool SHALL emit a Config_Error naming the file and the field for a drift on any other collision type, a bad direction or a speed outside the range."
   - "WHILE the Player or a grounded Enemy stands on a Metatile with a drift, THE Engine SHALL, after the entity's own horizontal move, move it by the drift speed in the drift direction through the Collision_System, so that it is never moved into a solid Metatile; THE Engine SHALL not move an entity that is in the air, a flying Enemy, a Projectile, an Item or a Boss."
   - "THE drift SHALL apply during a slide, SHALL leave the Player's control unchanged, and SHALL treat a push into a Room edge as walking into it."
   - "THE Build_Tool SHALL emit a warning when the Metatile above a Metatile with a drift is solid, unless the drift Metatile lies in a passage the Player cannot stand up in."
   - "FOR ALL entities standing on a Metatile with a drift, the displacement over N frames without other movement SHALL equal N times the drift speed in the drift direction, or less when a wall stops it (invariant property)."
   - Cap: the speed cap 2.0 equals the walking speed of R48.17 (confirmed in this task; the cap keeps a belt no faster than a walk).
## B. Design (06-verification.md section 5.20)
- Abilities row: "Slide, Double_Jump (both Boss rewards), Dynamite, Lasso, the key items Canteen, Lantern and four keys; 16-bit mask, ids 5 and 6 reserved".
- Bosses row: "Bandit Chief (Phase_Runner), The Train (Segmented), Rock Golem (Background_Boss), The Gunslinger (Duelist), Skeleton Outlaw (Custom_Boss_Archetype)".
- Starting_State and economy row: replace "100 Health, 30 Ammo, pistol with Ammo cost 0" with "20 Health (the approved scale), the pocketknife, no Ammo and no Ability".
- The Build_Tool-only list gets the Boss armor route warning (R16.9) and the drift Config_Errors and warning (R54).
- A short subsection "Drifting Metatiles" in design 3 (physics row of the frame budget, the `-D DRIFT` build switch, no Save_Record change), copied from drift-tiles.md sections 4 to 6.
## C. Tasks (tasks.md)
1. **Rewrite 23.2** from "Double_Jump, Dynamite_Blast, Pickaxe, Rifle" to "Define the Abilities of R48.50 and place their gates" (Slide and Double_Jump granted by the Boss rewards of 25.2).
2. **Rewrite 25.2** to name the five Bosses of R48.9 with the numbers of R48.52, the Rock Golem's `boss_defeated` layer, and the Saloon_Key reward.
3. **New 13B.6 Drifting Metatiles** (after 13A.13), the build task of drift-tiles.md section 7, with docs in docs/task-guides/task-13b/13B.6-drift.md.
4. **New 16.9 Boss armor route warning**, with host tests.
5. Remove from 14.1 and 14.2 the bullets that this catalog supersedes or keep them as they stand: the 14.1 bullet on the per-gate message stays marked SUPERSEDED; the 14.2 bullets of 13A.3, 13A.8 and 13A.10 match the catalog and stay; add to 14.1 "set `max_health` to the approved scale (the template says 50)".
6. The 13B.5 doc: docs/task-guides/task-13b/13B.5-catalog-applied.md.
## Questions for the user
1. Health scale: Player Health 20 (section 6) against the 100 of R48.12 and the pickups of 25. Recommended: maximum 20, the Health pickup restores 5 (30 percent drop), the Health Upgrade (Rock Golem) raises the maximum by 5 (to 25).
2. Drift cap: speed up to 2.0 (the walking speed). Confirmed?
3. Are all the edits above approved as written?
