# Castle wall samples: notes for a future task

Status: art samples only. Not part of any game or build. No task written, no spec document changed.

## Chosen look
- **Wall:** `big_brick` (bricks 16x8 px, running bond inside one Metatile, 2 unique Tiles). Files: `big_brick.yaml`, `big_brick_tiles.png`, `make_big_brick.py`.
- **Two palettes (NES colour numbers, backdrop 15 black):** a light = `[16, 61, 32]` (top row, bottom row, columns); b dark = `[45, 0, 16]` (the wall behind and the arch). Preview RGB is approximate; judge in Mesen. Both use 2 of the 3 background palettes an Area allows (palette 3 is the HUD's).
- **Arch:** `arch_left`, `arch_right` (curved top, 2 Metatiles wide, 26 px opening) and `arch_side_left`, `arch_side_right` (straight sides, stack as tall as needed). Files: `castle_set.yaml`, `castle_set_tiles.png`, `make_castle_set.py`.
- **Columns (decoration, no collision):** the version with the shaft narrower than the Metatile on a black strip (`column_capital`, `column_shaft`, `column_base` in `castle_set.yaml`, drawn with black behind by `make_two_tone_preview.py` `column_black`; the column's own black outline becomes index 1 so a sprite cannot show through it). A full-width variant (`pilaster.yaml`, `make_pilaster.py`) also exists.
- **Approach to the columns:** each column stands in a 1-Metatile-wide black strip on both sides. The wall darkens toward it in two steps by shifting colour indices of the same brick (dim: 3->2, 2->1, 1->0; ghost: 3->1, 2->0, 1->0), no dithering, no extra palette. Preview: `room_shade_a.png`, `room_shade_b.png` (`make_shade_preview.py`, `make_fade_preview.py`). The dithered version was rejected.

## Walk-behind effect (the idea behind the black strips)
- Not supported by the engine today (searched schemas and docs; `oam_build.s` not read in full).
- Idea: the NES sprite attribute "behind background" hides a sprite behind non-black background pixels only. Set it for the Player only while the Player's hitbox overlaps a column Metatile (for example a `behind: true` flag in `metatiles.yaml`), clear it elsewhere. The black strip must be at least as wide as the Player sprite so the switch does not show.
- Alternative considered and set aside: columns drawn as sprites in front of the Player (8 sprites per scanline limit, flicker).
- In the ghost step the highlight lines are non-black, so a Player with the bit set would show thin stripes there.

## Open points
- A smoother ramp (shading within a Metatile) would cost extra Tiles; Tile count of the fade steps not checked against the limit.
- The Player's real sprite width was not checked against the 16 px black strip.
- Capital and base of the full-width pilaster are plain bands; the narrower column has wider slabs.

## Adornments and brick transition tiles (added later)
- **Five drawings** (`make_adornments.py`): `drawing_1_torches.png` (torch in a stone niche, flicker frame, unlit), `drawing_2_banners.png` (crest, striped, tattered, shield and sword), `drawing_3_wear.png` (two cracks, missing brick, cobweb), `drawing_4_gates.png` (portcullis closed and raised, wooden door), `drawing_5_windows.png` (arrow slit, arched window, rose window).
- **Worked:** torches, crest/striped/tattered banners, cracks, portcullis, door, arrow slit, rose window.
- **Weak, redraw before use:** shield and sword, missing brick, cobweb, arched window.
- **Palettes:** the wall and arch use a and b only (portcullis, cracks, hole, cobweb, arrow slit). Torch (orange/yellow), banner (red/gold), window (blue) and door (brown) each need an accent palette, and an Area has room for only one next to a and b (palette 3 is the HUD's).
- **Flat-brick box problem:** adornments that use an accent palette cannot show the brick's light top edge and dark bottom edge (those indices are accent colours), so they sit on flat brick and a faint box shows.
- **Fix: brick transition tiles** (`make_blend_tiles.py`, `blend.yaml`, `blend_tiles.png`, preview `drawing_6_transitions.png`): 8 Metatiles (`brick_blend_tl/t/tr/l/r/bl/b/br`, palette b, solid) in a one-Metatile ring around any adornment. The brick loses its light top edge first, then its dark bottom edge, ending flat like the brick behind the adornment. 14 unique Tiles; not counted against the Tile limit. The fade is one Metatile wide; two would need 8 more Tiles. The ring cannot use the palette a top and bottom rows, so adornments need a row of wall above and below. The torch (own stone frame) and the door (full width) do not need it.
- In the yaml files here, `palette: 0` is the light palette a (`castle_set.yaml`, `pilaster.yaml`, big brick files) and `palette: 1` is the dark palette b (`blend.yaml`). That numbering was not applied consistently in the older files; fix when these go into a game.

## Cave samples (added later, for the user to dissect)
- **Ice cave** (`make_ice_cave.py`, `drawing_7_ice_cave.png`): 61 unique Tiles incl. the blank one. Light ice, dark ice and a crystal accent palette. The pillar in it is not wanted: no columns outside the castle unless the place calls for them. Weak: the long stalactite is two pieces with a gap, the crystals are small and dark.
- **Geode cave** (`make_geode_cave.py`, `drawing_8_geode_cave.png`): 108 unique Tiles incl. the blank one (not checked against any Tile limit). Layers from outside in: rock rind, agate rings, druzy crystal edge, deep background with distant crystal clusters, big amethyst crystals in front. Palettes (NES numbers): rock `[8, 0, 16]`, agate `[23, 39, 56]`, amethyst `[3, 35, 51]`; the amethyst palette's index 1 also draws the distant crystals. The user likes parts of it; which parts is not decided yet.
- **Known weak points of the geode:** the agate rings read as a straight picture frame (a rounder, irregular cavity would be better), the distant clusters read as blobs and the small edge ones as drips, the floor crystal cluster has weak facets, the rock texture is busy.
- Both are previews only: no metatile yaml, no game wiring, nothing committed (no git commands run).
