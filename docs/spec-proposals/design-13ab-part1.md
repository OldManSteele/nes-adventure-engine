# Design edits for 13A/13B, part 1 (design.md, design/02, 03, 04)
Applied after the user approved the requirement edits of requirements-13ab-part1.md and part2.md. design/01, 05 and 06 are edited by another worker.

| File | Section | What changed |
|---|---|---|
| design.md | 1.2 item 3 (header) | Battery bit set, 8 KB PRG-RAM at $6000 for the Save_Record only (R1.5, R52.1). |
| design.md | 11, issue 4 | "Continue re-reads SRAM" now says Game Over Continue and death read RAM, title CONTINUE reads the Save_Record (R52.6, R52.7). |
| design/02 | 3.5 Game modes, BOOT, TITLE row | PRESS START replaced by NEW GAME and CONTINUE, with the erase confirmation (R52.2, R52.6). HUD split lines unchanged (HUD_Band stays 32 pixels). |
| design/03 | 5.4 states | SLIDING added to the state list and the matrix size note; Blocked_Transitions of R22.4 listed. |
| design/03 | 5.4 after Physics_Step order | New Slide paragraph (R18.12 to R18.16), 10x12 hitbox, standing hitbox for Camera and triggers; Ability effects list gains slide and key. |
| design/03 | 5.19 Camera | Exact centre (pixel 128, Playfield centre), standing Player_Hitbox position, clamped at bounds (R10.13, R10.14). |
| design/03 | 5.19 Door trigger | Locked Door plays the blocked sound only (R11.25). |
| design/03 | 5.19 new Environments and key items | 16-bit Ability_Mask, key effect, `drain` and `dark` environments (R6.3, R10.26, R39.15). |
| design/04 | 5.5 new Weapons bullet | Whip as melee Main_Weapon, guns only as Temporary_Weapons or Special_Items, 256-pixel range rule, removed weapons (R23.1, R23.22, R23.42, R23.47, R48.6). |
| design/04 | 5.5 Aim | Two Player aim directions, no diagonal or downward; Enemy aim unchanged (R23.8, R23.21). |
| design/04 | 5.5 new Lasso upgrade; Grapple | Lasso as `upgrade_main_weapon` held in the Flag_Bitfield; grapple as a Main_Weapon property with Swing fallback (R23.43 to R23.45, R39.13, R39.14). |
| design/04 | 5.5 Weapon runtime state | Rounds spending and pickup rules (R23.46). |
| design/04 | 5.5 Damage resolution | Armor progression whip 0, dynamite 1, armor-piercing ammo 2, cannon level 2 (R48.40). |
| design/04 | 5.7 Boss framework | New Weak_Point reachability warning (R35.16). |
| design/04 | 5.18 Items | `upgrade_main_weapon` is a Protected_Item (R41.2). |

Not decided: the State_Byte id of SLIDING (the design lists 4 reserved ids after CLIMBING; the id is left to task 13A.9).
