"""The State_Transition_Table of the Player, machine-readable (task 8.4; R22.3, R22.4, R22.11; design 5.4; property P12).

This is the harness's own copy. The ROM has its table in `engine/src/physics.s` (`ph_trans`), the developer guide has the readable one in
`engine/docs/player-states.md`, and `test_player_state.py` makes the three agree: it asks the ROM for every move and compares the answers with
`ALLOWED`, and it parses the matrix of the guide and compares it with `ALLOWED` as well. To add a state (task 10.6 added GRAPPLING = 9) add its name to
`STATES`, its row and column to `ALLOWED` and its reasons to `REASONS`, and the same in `physics.s` and the guide.

`ALLOWED[s]` is the set of states that a Player in state `s` may move to. A move to the same state is not a transition and is always refused.
`REASONS[(s, t)]` is the blocking condition of each refused move (R22.4).
"""
from __future__ import annotations

STATES = ["GROUNDED", "AIRBORNE", "CRAWLING", "CLIMBING", "SWIMMING", "KNOCKED_BACK", "DEAD", "FROZEN", "IN_TRANSITION", "GRAPPLING"]
GROUNDED, AIRBORNE, CRAWLING, CLIMBING, SWIMMING, KNOCKED_BACK, DEAD, FROZEN, IN_TRANSITION, GRAPPLING = range(10)
COUNT = len(STATES)

ALLOWED: dict[int, set[int]] = {
    GROUNDED:      {AIRBORNE, CRAWLING, CLIMBING, SWIMMING, KNOCKED_BACK, DEAD, FROZEN, IN_TRANSITION, GRAPPLING},
    AIRBORNE:      {GROUNDED, CLIMBING, SWIMMING, KNOCKED_BACK, DEAD, FROZEN, IN_TRANSITION, GRAPPLING},
    CRAWLING:      {GROUNDED, SWIMMING, KNOCKED_BACK, DEAD, FROZEN, IN_TRANSITION},
    CLIMBING:      {GROUNDED, AIRBORNE, SWIMMING, KNOCKED_BACK, DEAD, FROZEN, IN_TRANSITION},
    SWIMMING:      {GROUNDED, AIRBORNE, KNOCKED_BACK, DEAD, FROZEN, IN_TRANSITION},
    KNOCKED_BACK:  {GROUNDED, AIRBORNE, SWIMMING, DEAD, FROZEN, IN_TRANSITION},
    DEAD:          {GROUNDED},
    FROZEN:        {GROUNDED, AIRBORNE, CRAWLING, CLIMBING, SWIMMING, KNOCKED_BACK},
    IN_TRANSITION: {GROUNDED, AIRBORNE, CLIMBING},
    GRAPPLING:     {GROUNDED, DEAD, FROZEN, IN_TRANSITION},
}

# The pad bits of pad_read, and what each state lets through to the Physics_Step (physics.s `ph_mask`).
PAD_RIGHT, PAD_LEFT, PAD_DOWN, PAD_UP, PAD_START, PAD_SELECT, PAD_B, PAD_A = 0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80
MASK = {
    GROUNDED: 0xFF, AIRBORNE: 0xFF, CRAWLING: 0xFF & ~PAD_A, CLIMBING: 0xFF & ~(PAD_LEFT | PAD_RIGHT | PAD_B), SWIMMING: 0xFF,
    KNOCKED_BACK: PAD_B | PAD_SELECT | PAD_START, DEAD: 0, FROZEN: 0, IN_TRANSITION: 0, GRAPPLING: 0,
}
HELD = {DEAD, FROZEN, IN_TRANSITION}        # states in which no Physics_Step runs (and in which Start does not pause)


def _reason(s: int, t: int) -> str:
    """The blocking condition of a refused move s -> t."""
    if s == t:
        return "same state: not a transition"
    if t == CRAWLING:
        return {AIRBORNE: "crawling starts while standing (R18.5)",
                CLIMBING: "no switch to crawling while climbing (R22.4)",
                SWIMMING: "no switch to crawling while swimming (R22.4)",
                KNOCKED_BACK: "input-driven moves are blocked while knocked back (R19.3, R22.4)",
                DEAD: "input-driven moves are blocked while dead (R22.4)",
                IN_TRANSITION: "input is ignored in a Room_Transition (R14.2)",
                GRAPPLING: "input is ignored while grappling (R23.39)"}[s]
    if t == CLIMBING:
        return {CRAWLING: "a ladder is grabbed only while grounded or airborne (R20.3)",
                SWIMMING: "a ladder is grabbed only while grounded or airborne (R20.3)",
                KNOCKED_BACK: "input-driven moves are blocked while knocked back (R19.3, R22.4)",
                DEAD: "input-driven moves are blocked while dead (R22.4)",
                GRAPPLING: "the pull ignores input (R23.39)"}[s]
    if t == AIRBORNE:
        return {CRAWLING: "a crawling Player that loses support stays crawling; crawling ends only by standing up (R18.7)",
                DEAD: "the only way out of dead is the respawn, which stands the Player on its feet (R14.23)",
                GRAPPLING: "the pull ends on the ground: arrival stands the Player (R23.39)"}[s]
    if t == GROUNDED:
        raise KeyError((s, t))                       # every other state may stand up
    if t == SWIMMING:
        return {DEAD: "a dead Player enters no water", IN_TRANSITION: "no physics in a Room_Transition (R14.3)",
                                                      GRAPPLING: "the pull ignores the water; it ends on the ground (R23.39)"}[s]
    if t == KNOCKED_BACK:
        return {DEAD: "no damage to a dead Player", IN_TRANSITION: "no damage in a Room_Transition (R14.5)",
                        GRAPPLING: "damage while grappling lowers Health with no Knockback and no state change (decision 7 of task 10.6)"}[s]
    if t == DEAD:
        return {FROZEN: "nothing happens to a frozen Player (R22.9)", IN_TRANSITION: "no damage in a Room_Transition (R14.5)"}[s]
    if t == FROZEN:
        return {DEAD: "a dead Player picks nothing up", IN_TRANSITION: "no Item pick-up in a Room_Transition (R14.3)"}[s]
    if t == GRAPPLING:
        return {CRAWLING: "the grapple starts only from GROUNDED or AIRBORNE (decision 7 of task 10.6)",
                CLIMBING: "the grapple starts only from GROUNDED or AIRBORNE (decision 7 of task 10.6)",
                SWIMMING: "the grapple starts only from GROUNDED or AIRBORNE (decision 7 of task 10.6)",
                KNOCKED_BACK: "the grapple starts only from GROUNDED or AIRBORNE (decision 7 of task 10.6)",
                DEAD: "a dead Player does not grapple",
                FROZEN: "nothing happens to a frozen Player (R22.9)",
                IN_TRANSITION: "no input in a Room_Transition (R14.2)"}[s]
    if t == IN_TRANSITION:
        return {DEAD: "the respawn is a Direct_Load, not a Room_Transition (R40.2)", FROZEN: "no Doorway while frozen (R22.9)"}[s]
    raise KeyError((s, t))


REASONS: dict[tuple[int, int], str] = {
    (s, t): _reason(s, t) for s in range(COUNT) for t in range(COUNT) if t not in ALLOWED[s]
}


def rows_as_words() -> list[int]:
    """One 16 bit word per state: bit t is set when s -> t is allowed (the layout of `ph_trans`)."""
    return [sum(1 << t for t in ALLOWED[s]) for s in range(COUNT)]
