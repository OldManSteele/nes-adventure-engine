# Audio of the mage game
Names say who makes the sound: `player_` for the mage, `enemy_` and `boss_` for them, `_hit_enemy` for a spell that hits one.
| File (sound name) | Used for | What it is |
|---|---|---|
| `mars.txt` | the music of both Areas and the title, ready, game over and Area intro slots (track `theme`) | the Mars song of the template |
| `player_death.txt` (sound `death`, the Engine finds it by that name) | the player dies | the CC0 test effect of games/flow_sound |
| `player_arcane_fire`, `player_frost_fire`, `player_fireball_fire`, `player_lightning_fire` | the player casts each spell (`fire_sound` in `config/weapons.yaml`) | original placeholders, CC0 |
| `arcane_hit_enemy`, `frost_hit_enemy`, `fireball_hit_enemy` | a spell hits an enemy, or the fireball explodes (`hit_sound`); the lightning strike has none | original placeholders, CC0 |
| `enemy_hit`, `enemy_death`, `enemy_thaw`, `boss_hit`, `boss_death`, `boss_defeat` | the events of the same names (`thaw` for `enemy_thaw`); `boss_defeat` is a run of 4 notes (about 1.2 seconds) | original placeholders, CC0 |
| `player_damage`, `player_item_pickup`, `player_extra_life`, `player_tome_pickup`, `player_no_mana`, `player_door_locked`, `player_levitate` | the events `damage`, `item_collect` (potions and keys), `extra_life`, `ability_acquired` (a spell tome), `insufficient_ammo` (a cast without enough Mana), `blocked` (a locked door), `levitate` | original placeholders, CC0 |
| `lava_fireball_launch` | the lava fireball launches (event `lava_fireball`) | original placeholder, CC0 |
| `theme.txt` | not used | the spike's test song |
The effects are written by `build_tool/scripts/make_mage_sounds.py` (task 29.2 audio pass) and may be replaced by files of the same name. Priorities are in `config/audio.yaml`.
