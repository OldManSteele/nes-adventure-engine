# Design edits for tasks 13A and 13B, part 2 (saves, HUD, text, verification)
Status: APPLIED to design/01, design/05 and design/06 to match the approved requirements (R52, R45, R47, R39.15, R10.26).

| File | Section | What changed |
|---|---|---|
| design/01-architecture-and-build.md | 2.1 Repository layout (`cfg/`) | Names the PRG-RAM segment at $6000 to $7FFF (R1.5, R52.1). |
| design/01-architecture-and-build.md | 2.2 Build flow, stages 6 to 8 | The iNES header has the battery bit and 8 KB PRG-RAM; cites R1.5. |
| design/01-architecture-and-build.md | 2.6 Limit_Report contents | New PRG-RAM row (Save_Slot use). |
| design/01-architecture-and-build.md | 6.1 ROM_Data_Tables, `hud_table` | Row names the new HUD elements; no lives counter, Special_Item row or message line. |
| design/01-architecture-and-build.md | 6.2 Room blob, Gates line | Removes the gate "message key" (R11.25: blocked sound only). |
| design/05-progression-saves-presentation.md | 5.8 Ability pickup, Death | Full-screen message, key items, lasso as permanent upgrade; title CONTINUE restores from the Save_Record. |
| design/05-progression-saves-presentation.md | 5.9 Save system (R52) | Replaces the removed note: PRG-RAM, Save_Record content, read, write, power loss, title menu. |
| design/05-progression-saves-presentation.md | 5.10 HUD | New layout paragraph, bar labels, two-digit Weapon_Meter, inventory icons (R45.22, 128-Tile bank check); HUD_Message_Line paragraph replaced by a "no message line" note. |
| design/05-progression-saves-presentation.md | 5.13 Text | No `hud_messages`; acquisition message is full screen. |
| design/05-progression-saves-presentation.md | 5.21 | Title, Starting a game, Respawn location, Continue, Save_Point, Rewards updated; new Environments paragraph (drain, dark). |
| design/06-verification.md | Property table P32, P33, P34 | P32 save round trip, P33 Continue state, P34 power loss. |
| design/06-verification.md | 9.2 Save power loss | Cut after every byte, corrupt record ignored, one-frame write. |
| design/06-verification.md | Build_Tool-only checks | Adds R45.22, R45.27, R45.29, slide low-passage (R18.16), Weak_Point reachability warning (R35.16), HUD Tile bank limit, environment and key item validation, title text keys. |

## Open points
- The glossary Save_Record entry lists "the lives", but R52.3 and R52.6 save no lives (CONTINUE gives the starting lives). The design follows R52.3; the glossary entry needs the word "lives" removed.
- The design does not fix the write slice size or the checksum algorithm (a task decision).
