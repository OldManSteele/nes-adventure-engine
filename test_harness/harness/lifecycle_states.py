"""The State_Transition_Table of the Lifecycle_State of an Enemy, machine-readable (task 10.2 part B; R31.1 to R31.4, R31.12, R31.13, R31.26; design 5.6; property P13).
This is the harness's own copy, as `player_states.py` is for the Player. The ROM has its table in `engine/src/enemy.c` (`enemy_trans`), the developer guide has the readable one in
`engine/docs/lifecycle.md`, and `test_enemy.py` makes the three agree: it asks the ROM for every move (`enemy_set_state`) and compares the answers with `ALLOWED`, it compares
the bytes of `enemy_trans` with `rows()`, and it parses the matrix of the guide. To add a state, add its name to `STATES`, its row and column to `ALLOWED` and its reasons to
`_reason`, and the same in `enemy.c` and the guide. Bosses and Minibosses (task 11) share the table.
`ALLOWED[s]` is the set of states that an entry in state `s` may move to. A move to the same state is not a transition and is always refused.
"""
from __future__ import annotations
STATES = ["DESPAWNED", "SPAWNING", "ACTIVE", "STUNNED", "KNOCKED_BACK", "DYING"]
DESPAWNED, SPAWNING, ACTIVE, STUNNED, KNOCKED_BACK, DYING = range(6)
COUNT = len(STATES)
ALLOWED: dict[int, set[int]] = {
    DESPAWNED:    {SPAWNING},
    SPAWNING:     {DESPAWNED, ACTIVE},
    ACTIVE:       {DESPAWNED, STUNNED, KNOCKED_BACK, DYING},
    STUNNED:      {DESPAWNED, ACTIVE, DYING},
    KNOCKED_BACK: {DESPAWNED, ACTIVE, DYING},
    DYING:        {DESPAWNED},
}
def _reason(s: int, t: int) -> str:
    """The blocking condition of a refused move s -> t."""
    if s == t:
        return "same state: not a transition"
    if s == DESPAWNED:
        return "a free entry holds no Enemy; only enemy_spawn fills it, and it starts spawning (R31.4)"
    if t == SPAWNING:
        return "spawning is entered only from a free entry, by enemy_spawn (R31.4)"
    if s == SPAWNING:
        return "no damage and so no Hit_Reaction or defeat while spawning (R31.12)"
    if s == DYING:
        return "no damage while dying; the defeat animation runs to its end and the entry is then freed (R31.12, R31.13)"
    if t == DYING and s in (DESPAWNED, SPAWNING):
        raise KeyError((s, t))
    if {s, t} == {STUNNED, KNOCKED_BACK}:
        return "a running Hit_Reaction is not restarted or extended, and one Hit_Reaction is one state (R26.9, R31.10)"
    raise KeyError((s, t))
REASONS: dict[tuple[int, int], str] = {
    (s, t): _reason(s, t) for s in range(COUNT) for t in range(COUNT) if t not in ALLOWED[s] and s != t
}
def rows() -> list[int]:
    """One byte per state: bit t is set when s -> t is allowed (the layout of `enemy_trans`)."""
    return [sum(1 << t for t in ALLOWED[s]) for s in range(COUNT)]
