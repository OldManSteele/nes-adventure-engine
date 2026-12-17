# Decisions for task 13.4 (audio events, priorities, jingles, music switching)
Status: decided by the orchestrator on 2026-12-14 on the user's instruction "go with your recommendations". Source: `docs/maintainer-notes/task-13/13.4-plan.md` section 8. Decisions 2, 3 and 5 differ from the wording of the spec or the task bullet and are for the user to overrule.
1. **Isolation.** New behaviour is behind `-D SOUND_EVENTS` and a new ROM option `--sound` with `games/sound_demo` (copied from the tour). Existing ROMs keep their pins until part F, which deliberately changes the arena and the tour ROMs.
2. **Jingle semantics (R46.5).** A jingle is a song played over the music. At its end (frame count computed by the Build_Tool) the Area song restarts from its start. This is "suspend" rather than an exact resume; the pause-and-resume of design 5.12 is not possible with FamiStudio 4.5.4 and two effect streams without losing channels.
3. **Locked-Door sound (R11.25).** `events.blocked` is added to the audio schema (`engine/schema/audio.schema.yaml`; no requirement text changes: R11.25 names the sound, R46.1 lists the other events).
4. **`AUDIO_STOP_MUSIC`** is available only under `SOUND_EVENTS`; the `.ifdef TOUR` guard stays for the other ROMs.
5. **Item jingle.** A separate table `item_jingle` (one byte per Item, built only for `SOUND_EVENTS` ROMs) holds the jingle; `item_table` keeps 6 bytes, so the Item ROM pins do not move. This replaces the "row grows from 6 to 7 bytes" wording of the task bullet.
6. **Sound content.** Simple original effects and jingles are written as FamiStudio text files inside the Game_Projects (public domain, DR9 limits), and may be replaced by the user.
7. **Low health.** Threshold 25 percent, a pulse 2 loop of 24 frames, set in `audio.yaml`, lowest priority.
8. **Priorities (R46.9).** death 7, boss_defeat 6, damage 5, ammo_warning 4, ability 4, grapple 3, item and extra life 3, fire and swing 2, low health 0.
