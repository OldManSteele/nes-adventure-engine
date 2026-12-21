# Task 13A: Slice rework
## Overview
- Tasks 13A.1 to 13A.14 are done.
- The Camera keeps the Player at the centre of the screen while a Room scrolls.
- The Player's shots go up or forward only.
- An Item can upgrade the melee Main_Weapon, and the lasso draws a rope while it pulls.
- The Engine can save progress to the cartridge in two alternating records.
- The title menu offers CONTINUE and NEW GAME, and the Engine saves at each new Checkpoint and Boss defeat.
- The hardware checklist has a save item (H10).
- The pickaxe, the flare, the sword and the spear are gone; rapid fire counts rounds and every project starts with a melee weapon.
- Ammo shots fly to the Room edge, armor-piercing ammo (level 2) exists as a test row, and ammo is lost at death and never saved.
- A slide Ability lets the Player slide under one-Metatile gaps; the new `games/slide_demo` has low passages to try it.
- Key items (a canteen, a lantern, coloured keys) open gates and protect against a desert that drains Health and a mine that is dark.
- The one-line HUD message is removed; a locked Door plays the blocked sound only.
- The HUD has a 2 x 2 weapon icon, a two-digit counter, the labels PLAYER and BOSS and key item icons; no lives counter and no Special_Item row.
## Description
Task 13A changes the slice before the template ROM (task 14): a centred Camera, aiming without diagonals, a knife as the first weapon, saves, the new HUD and animated background Tiles. This overview is completed when the last sub-task is done. The guides are:
- [13A.1 Camera](13A.1-camera.md): the Player at the centre of the screen while a Room scrolls.
- [13A.2 Aim](13A.2-aim.md): the Player's shots go up or forward only.
- [13A.3 Knife and lasso](13A.3-knife-lasso.md): the `upgrade_main_weapon` Item effect, the lasso rope and the swing in the air.
- [13A.4 Save](13A.4-save.md): the Save_Record, two alternating slots and power-cut safety.
- [13A.5 Save menu](13A.5-save-menu.md): the title menu (CONTINUE, NEW GAME, erase confirmation) and when the Engine saves.
- [13A.6 Save hardware item](13A.6-save-hardware.md): the save item H10 on the hardware checklist.
- [13A.7 Weapon removals](13A.7-weapon-removals.md): the removed weapons and Abilities, rapid fire in rounds, the melee start.
- [13A.8 Ammo](13A.8-ammo.md): the range rule for ammo projectiles, armor-piercing ammo, ammo lost at death and not saved.
- [13A.9 Slide](13A.9-slide.md): the slide Ability, the low hitbox, the low passage check and the slide demo.
- [13A.10 Key items](13A.10-key-items.md): key items, gates that need them, the drain and the dark Room.
- [13A.11 Message line removal](13A.11-message-line-removal.md): the HUD message line is gone, a locked Door gives the blocked sound only.
- [13A.12 HUD](13A.12-hud.md): the redesigned HUD with the weapon icon, the two-digit counter, the PLAYER and BOSS labels and the key item icons.
- [13A.13 Tile animation](13A.13-tile-animation.md): animated background Tiles (water, lava, torches) by switching a graphics bank, and the `anim_demo` ROM.
- [13A.14 Group check](13A.14-group-check.md): the tests of 13A ran together, and a Boss defeat now has a test that writes a save.
Terms are explained in the [task 10 glossary](../task-10/glossary.md).
| Sub-task | Status |
|---|---|
| 13A.1 | Done |
| 13A.2 | Done |
| 13A.3 | Done |
| 13A.4 | Done |
| 13A.5 | Done |
| 13A.6 | Done |
| 13A.7 | Done |
| 13A.8 | Done |
| 13A.9 | Done |
| 13A.10 | Done |
| 13A.11 | Done |
| 13A.12 | Done |
| 13A.13 | Done |
| 13A.14 | Done |
