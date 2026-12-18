# Requirement edits for tasks 13A and 13B: index and decisions for the user
Status: PROPOSED. No file under `.kiro/specs` has been edited. The exact current and proposed wording of every edit is in:
- `requirements-13ab-part1.md`: camera, aim, the whip and lasso, grapple, weapon removals, ammo, slide, key items and environments, Weak_Point (about 9 changes; tasks 13A.1 to 13A.3, 13A.7 to 13A.10).
- `requirements-13ab-part2.md`: the HUD redesign, lives on the Ready_Screen only, removal of the message line, the new Requirement 52 (Saves) and the hardware checklist item R49.21 (tasks 13A.4 to 13A.6, 13A.11, 13A.12).
Approval: when the user approves (all, or by group), 13B.5 applies the edits to the requirements and design files and re-checks the tasks that the two "Conflicts found" sections list.
## Decisions the drafts need from the user (orchestrator's recommendation first)
1. **When is a Save_Record written?** Recommended: whenever a Checkpoint is recorded (the Area-change entry of R13.8 and the Room Checkpoints of R44.6) and at a Boss defeat. The earlier proposal said "an Area change" only.
2. **Lives on title CONTINUE.** Recommended: CONTINUE from the title gives the starting lives, like the Game Over CONTINUE (R51.20), so lives are not stored in the Save_Record (part 2 drafts the saved lives; it changes if you agree).
3. **Maximum range of ammo upgrades.** Recommended: a projectile of a Temporary_Weapon flies at least the width of the Camera_View (256 pixels, the draft of R23.47) and ends at the Room edge or a solid Metatile.
4. **Armor_Level of the cannon.** It was planned at level 3 and level 3 ammo is now later TBD. Recommended: level 2 (armor-piercing ammo).
5. **Erase confirmation default** when NEW GAME meets a Save_Record: recommended NO selected.
6. **Part 1 gaps to know:** R39.13 and R39.14 name the Special_Item that uses a Grapple_Point; they change to the lasso upgrade flag.
