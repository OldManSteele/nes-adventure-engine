; The four Tile arrays of the Metatile_Table for the Streaming builders (task 7.9, part C). VIEWER build only: the spike and the demo
; get these symbols from room_spike.c.
;
; The Build_Tool packs the Metatile_Table as five arrays of 256 bytes in one table, `metatile_table` (build_tool/nesbuild/metatiles.py):
; tile_tl, tile_tr, tile_bl, tile_br, props. stream.s reads the first four as separate arrays, so each name is the address of its quarter
; of the table (no copy, no RAM). The fifth array is not usable as it is: `props` holds the palette in bits 3 and 4 beside the Collision_Type
; and stream.s wants the palette as a plain 0 to 3, so `mt_pal` is a table in RAM that rload.c fills from `props` (rload.c, mt_pal_init).
; `mt_props` is the fifth array as it is: the Collision_System reads the Collision_Type from its bits 0 to 2 (collide.s, task 8.1).
.export _mt_tl, _mt_tr, _mt_bl, _mt_br, _mt_pal, _mt_props
.ifdef GAME
.import _metatile_table, _mt_pal_table          ; task 14.1: the game ROM has the palettes as a ROM table (build.py mt_pal_table), not in RAM
.else
.import _metatile_table, _mt_pal_ram
.endif

_mt_props = _metatile_table + 1024
_mt_tl = _metatile_table
_mt_tr = _metatile_table + 256
_mt_bl = _metatile_table + 512
_mt_br = _metatile_table + 768
.ifdef GAME
_mt_pal = _mt_pal_table
.else
_mt_pal = _mt_pal_ram           ; the palette array is in RAM (rload.c, mt_pal_init)
.endif
