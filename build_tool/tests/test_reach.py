"""Task 10.6 part D: the minimal reachability analysis of R39.13 over Doorways and Doors (nesbuild.reach). In memory, fast.
Fixture: Room A (start) has Doorway "east" to Room B (Doorway "west"), and Door "vault" to Room C (Door "back")."""
from __future__ import annotations
from nesbuild.diagnostics import ErrorList
from nesbuild.reach import analyse, unreachable_rooms
from nesbuild.rooms import World, check_world
from nesbuild.tiledload import Door, Doorway
from test_grapple_points import ABILITIES, cells, point
from test_rooms import SIZES, TABLE, link, msgs, room

LASSO = ABILITIES["Lasso"]


def mk(name, placements=(), doorways=(), doors=()):
    w, h = SIZES["Horizontal_Scrolling"]
    return room(name, "Horizontal_Scrolling", w, h, cells=cells(), placements=tuple(placements), doorways=tuple(doorways), doors=tuple(doors))


def fixture(*placements):
    east = Doorway("east", 504, 160, 8, 32, "right", 16, 160, 3)
    west = Doorway("west", 0, 160, 8, 32, "left", 480, 160, 3)
    vault, back = Door("vault", 256, 160, 16, 32, 16, 160, 4), Door("back", 256, 160, 16, 32, 256, 160, 4)
    rooms = {"A": mk("A", placements, [east], [vault]), "B": mk("B", doorways=[west]), "C": mk("C", doors=[back])}
    links = [link("A", "east", "B", "west"), link("B", "west", "A", "east"),
             link("A", "vault", "C", "back", kind="door", index=0), link("C", "back", "A", "vault", kind="door", index=1)]
    return World(rooms, TABLE, {"A": "one", "B": "one", "C": "one"}, {"one": 0}, links, declared=("A", "B", "C"), special_abilities=dict(ABILITIES))


def test_a_grapple_point_guards_a_doorway_in_the_reachability_analysis():
    w = fixture(point("g1", guards="east"))
    without = analyse(w, "A")
    assert without.rooms == {"A", "C"} and unreachable_rooms(w, without) == ["B"]
    assert without.blocked == (("A", "east", "g1"),)
    for held in ({LASSO}, ["Lasso"]):                      # ids or names
        with_it = analyse(w, "A", held)
        assert with_it.rooms == {"A", "B", "C"} and with_it.blocked == () and unreachable_rooms(w, with_it) == []
    assert analyse(w, "A", {ABILITIES["Pickaxe_Skill"]}).rooms == {"A", "C"}        # another Ability does not open it
    # a Door is guarded the same way
    d = fixture(point("g2", guards="vault"))
    assert analyse(d, "A").rooms == {"A", "B"} and analyse(d, "A", {LASSO}).rooms == {"A", "B", "C"}
    # a Grapple_Point that guards nothing changes nothing
    free = fixture(point("g3"))
    assert analyse(free, "A").rooms == {"A", "B", "C"} and analyse(free, "A").blocked == ()
    assert analyse(fixture(), "A") == analyse(free, "A")
    # the check accepts a Doorway and a Door name, and a name that is neither is a Config_Error naming file and point
    errors = ErrorList()
    check_world(fixture(point("g1", guards="east, vault")), errors)
    assert not [e for e in msgs(errors) if "guards" in e]
    errors = ErrorList()
    assert not check_world(fixture(point("g1", guards="east, nowhere")), errors).ok
    bad = [e for e in msgs(errors) if "guards" in e]
    assert len(bad) == 1 and "maps/A.json" in bad[0] and "placements[g1].guards" in bad[0] and '"nowhere"' in bad[0]
