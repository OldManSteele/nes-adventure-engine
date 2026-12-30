# Mage game sounds: more sound events, a sound for each spell, and the sounds of the Enemy and the Boss
Status: APPROVED by the user (2026-12: "yes to adding engine events for the list you made. i want per weapon sounds"; "any questions, go with recommendations") and BUILT as task 29.2, the audio pass (notes docs/engineering-notes/task-29/29.2-sounds.md, plan docs/maintainer-notes/task-29/29.2-sounds-plan.md). The text of R46.13 is in `requirements/07-presentation-and-reference-game.md`.
## What the Engine had and lacked
| Need | State | Where |
|---|---|---|
| A sound when the Player shoots | one event for every Weapon (`weapon_fire`) | `weapon.s` |
| A sound when a shot hits an Enemy, or an Enemy dies | missing | `combat.s` `apply_core` |
| A sound when the Player is hurt | `damage` exists | `physics.s` |
| A sound for a Boss that is hit or dies | missing (`boss_defeat` plays when the reward is made) | `combat.s` `apply_boss_t` |
| A sound for each spell (shot and hit) | missing | |
| Sounds for the start of a hover, for a frozen Enemy that thaws, and for the lava fireball | missing | `physics.s`, `enemy_a.s` |
| Pickups, spell tomes, no Mana, a locked Door, extra life | exist (`item_collect`, `ability_acquired`, `insufficient_ammo`, `blocked`, `extra_life`); the mage game named none of them | `item.c`, `weapon.s` |
## Decisions (the user's answers, then the recommendations taken where the user said to)
| Question | Decision | Why |
|---|---|---|
| New events | `enemy_hit`, `enemy_death`, `boss_hit`, `boss_death`, `levitate`, `thaw`, `lava_fireball`, appended after the 12 events of task 13.4 | the user's list; appended so that no id moves |
| Sound for each spell | a Weapon has `fire_sound` and `hit_sound` (Weapon fields, not events) | the user: "per weapon sounds" |
| A Weapon with no `fire_sound` or `hit_sound` | the events `weapon_fire` and `enemy_hit` apply | a game with one sound for all stays simple |
| What the hit sound covers | a damaging hit, a freezing hit, a stunning hit and every detonation (an explosion on a wall too) | "per spell hit sounds" |
| A killing hit | `enemy_death` only (it has the higher priority, so the hit sound of the same pass does not hide it) | one effect stream |
| A hit on a Boss | `boss_hit` or `boss_death`, for every Weapon | the user: Bosses make their own sounds |
| The boss defeat fanfare | the `boss_defeat` event with a longer effect (about 1.2 seconds) | a song needs a new jingle path: decided later, with the first Boss (task 29.4) |
| Mana regeneration, an empty Mana pool | no sound | the user's order |
| Low health | no sound | the user's order; not raised again |
| Room and Area changes | no new sound (the Area_Intro jingle exists) | the screen is faded; recommendation |
| Win jingle | not set (the mage game has no win condition yet) | task 29.4 |
| Placeholder sounds | written by `build_tool/scripts/make_mage_sounds.py`, one flat note a channel (the fanfare has a short run), CC0 | the user: "put placeholder sounds in" |
| Other ROMs | keep their bytes: the new hooks and rows exist only in a `--game` ROM whose config names a new event or a Weapon sound (`-D GAME_SOUNDS`) | the pin rule |
## Priorities of the mage game
Player death 7, boss defeat fanfare 6, player damage 5, boss death 5, spell pickup 4, no Mana 4, enemy death 4, every hit 3 (the fireball blast too), pickups 3, locked door 3, lightning cast 3, the other casts 2, lava fireball 2, levitate 1, thaw 1. A higher priority replaces a lower one that is playing; an equal one is dropped (R46.9).
## Requirement text (added as R46.13)
13. THE Game_Config audio file SHALL accept the events `enemy_hit`, `enemy_death`, `boss_hit`, `boss_death`, `levitate`, `thaw` and `lava_fireball`, and a Weapon SHALL accept `fire_sound` and `hit_sound`. WHEN the Player fires a Weapon, THE Engine SHALL play its `fire_sound`, or the event `weapon_fire` when it has none. WHEN a Weapon hits an Enemy, THE Engine SHALL play the Weapon's `hit_sound`, or the event `enemy_hit` for a hit that damages when the Weapon has none, and SHALL play `enemy_death` instead when the hit kills the Enemy. WHEN a Weapon detonates, THE Engine SHALL play its `hit_sound`. WHEN a Weapon hits a Boss, THE Engine SHALL play `boss_hit`, or `boss_death` when the hit kills it. WHEN a hover starts, a frozen Enemy thaws, or an Enemy of the Fireball Archetype launches, THE Engine SHALL play `levitate`, `thaw` or `lava_fireball`. THE Build_Tool SHALL emit a Config_Error for a sound name that audio.yaml does not define, and SHALL build every hook above only in a ROM whose config names one of these events or Weapon sounds, so that every other ROM keeps its bytes.
