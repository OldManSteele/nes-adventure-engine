# Audio of the mage game
Names say who makes the sound: `player_` for the mage, `enemy_` and `boss_` for them, `_hit_enemy` for a spell that hits one.
| File (sound name) | Used for | What it is |
|---|---|---|
| `mars.txt` | the music of both Areas and the title, ready, game over and Area intro slots (track `theme`) | the Mars song of the template |
| `player_death.txt` (sound `death`, the Engine finds it by that name) | the player dies | the CC0 test effect of games/flow_sound |
| `player_arcane_fire`, `player_frost_fire`, `player_fireball_fire`, `player_lightning_fire` | the player casts each spell (`fire_sound` in `config/weapons.yaml`) | original placeholders, CC0 |
| `arcane_hit_enemy`, `frost_hit_enemy`, `fireball_hit_enemy` | a spell hits an enemy, or the fireball explodes (`hit_sound`); the lightning strike has none | original placeholders, CC0 |
| `enemy_hit`, `enemy_death`, `enemy_thaw` | the events of the same names (`thaw` for `enemy_thaw`) | original placeholders, CC0 |
| `boss_hit` (priority 4) | the event `boss_hit`: a hit that leaves the Boss alive | original, CC0: a metal clang, 14 frames. Square1 drops A2, F2, C2 (duty 50 percent with a flickering Duty envelope, Volume decay from 15) over a short Noise crack (D#2, C2) with a fast Volume decay |
| `boss_death` (priority 5) | the event `boss_death`: the killing hit | original, CC0: an explosion and collapse, 48 frames (it ends before the fanfare, which starts about 59 frames later). Noise steps F2, D#2, C2, F#1 with one Volume fall from 15 to 0 over Square1 rumble G2, E2, C2, A1 that fades |
| `boss_defeat` (priority 6) | the event `boss_defeat`: the fanfare after the Boss's defeat sequence | original, CC0: a C major fanfare, 165 frames (2.75 seconds). Square1 (duty 25 percent): C5 E5 G5 C6, D5 F5 A5 D6, a dotted G5 G5 C6 C6, then a held C6 that fades out over 81 frames. Square2 (duty 50 percent): a bass under each figure, then E5, G5, C5 under the held chord |
| `player_damage`, `player_item_pickup`, `player_extra_life`, `player_tome_pickup`, `player_no_mana`, `player_door_locked`, `player_levitate` | the events `damage`, `item_collect` (potions and keys), `extra_life`, `ability_acquired` (a spell tome), `insufficient_ammo` (a cast without enough Mana), `blocked` (a locked door), `levitate` | original placeholders, CC0 |
| `enemy_fire` (priority 3) | the event `enemy_fire`: an enemy or a Boss attack fires an Enemy projectile (the pyromancer's `pyro_bolt`); nothing when the Sprite budget skips the shot | original, CC0: a rising whoosh, 12 frames. Square2 (duty 25 percent) rises A3, D4, A4 in three steps of 4 frames, each with a Volume decay (13 to 9, 11 to 7, 9 to 0), over a 5 frame high Noise hiss (A2, Volume 9 to 0). Higher and shorter than `player_fireball_fire` (a low Noise whoosh and Square1 C3) |
| `lava_fireball_launch` | the lava fireball launches (event `lava_fireball`) | original placeholder, CC0 |
| `theme.txt` | not used | the spike's test song |
The three Boss sounds use only Square1, Square2 and Noise (the Triangle and the DPCM belong to the music) and Volume and Duty envelopes. The effects are written by `build_tool/scripts/make_mage_sounds.py` (task 29.2 audio pass) and may be replaced by files of the same name. Priorities are in `config/audio.yaml`.
