# Grey Sprites after the Canteen in popup_world: decisions
Decided: the fix is a second copy of the text table, `pop_text_*` in bank 7 for `popup.c`, while `msg_text_*` stays in bank 8 for `message.c`. Reason: both banks map at $8000, so neither can read the other's table; the copy costs the text bytes in bank 7 only in the `--popup` ROM.
Decided: no change to `message.c`, so bank 8 (3 bytes free in the `--game` ROM) is not touched and no code moves to bank 7.
Decided: the bug was in the `--popup` build only (table placement). The shared message code, `--game` of dust_and_iron and of popup_world, and the Boss title card of the other ROMs are correct.
Decided: the regression test is in `test_dust_grey_game.py`: all 32 palette bytes and PPUMASK are compared for every dust_and_iron case, and a popup_world test runs `--popup` and `--game`. No assertion was loosened.
Decided: the `--popup` pin moves from `c16851cb` to `ff0ff8ce`; no other pin moves.
Decided: no requirement, design or milestone text changes.
