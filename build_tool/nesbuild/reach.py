"""Reachability analysis (R39.13), minimal form (task 10.6 part D): a fixpoint over Doorways and Doors only.

A Doorway or Door is passable when no Grapple_Point whose Ability is not held guards it. Rooms are reachable from the Starting_State
Room through passable Doorways and Doors, following the connection records (`World.links`, one record per direction, so a one-way
connection has only its forward record). Task 16.1 extends this with Ability_Gates, Placed_Items and Items that grant an Ability:
`analyse` takes the held Abilities as an argument, and `passable` is the one place that decides whether a Doorway or Door can be used.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Iterable
from .rooms import World, grapple_points_of


@dataclass(frozen=True)
class Reach:
    rooms: frozenset[str]                       # the reachable Rooms
    blocked: tuple[tuple[str, str, str], ...]   # (Room, Doorway or Door name, Grapple_Point name) still guarded by a missing Ability, sorted
    held: frozenset[int]                        # the Ability ids held at the fixpoint


def guard_table(world: World) -> dict[tuple[str, str], list[tuple[int, str]]]:
    """(Room, Doorway or Door name) -> [(Ability id, Grapple_Point name)] for every guarding Grapple_Point."""
    table: dict[tuple[str, str], list[tuple[int, str]]] = {}
    for room_name in sorted(world.rooms):
        for g in grapple_points_of(world.rooms[room_name], world.special_abilities, world.hitbox):
            for name in g.guards:
                table.setdefault((room_name, name), []).append((g.ability, g.name))
    return table


def passable(guards: dict[tuple[str, str], list[tuple[int, str]]], room: str, name: str, held: Iterable[int]) -> bool:
    """True when no Grapple_Point guarding the Doorway or Door `name` of `room` has an Ability outside `held`. Task 16.1 adds the Ability_Gate test here."""
    held = set(held)
    return all(ability in held for ability, _ in guards.get((room, name), ()))


def analyse(world: World, start_room: str, held: Iterable[int | str] = ()) -> Reach:
    """The Rooms reachable from `start_room` with the Abilities `held` (ids, or names from `world.special_abilities`), and the guarded
    Doorways and Doors that stay blocked. Nothing grants an Ability yet, so `held` is the whole Starting_State set; the loop is already
    the fixpoint shape (grow the set, repeat until no Room is added) so that task 16.1 can add Items that grant an Ability."""
    ids = {world.special_abilities.get(a, a) if isinstance(a, str) else a for a in held}
    guards = guard_table(world)
    seen = {start_room} if start_room in world.rooms else set()
    changed = True
    while changed:
        changed = False
        for link in world.links:
            if link.room in seen and link.to_room not in seen and link.to_room in world.rooms and passable(guards, link.room, link.name, ids):
                seen.add(link.to_room)
                changed = True
    blocked = tuple(sorted((room, name, point) for (room, name), gs in guards.items()
                           for ability, point in gs if ability not in ids))
    return Reach(frozenset(seen), blocked, frozenset(i for i in ids if isinstance(i, int)))


def unreachable_rooms(world: World, reach: Reach) -> list[str]:
    return [r for r in world.room_order() if r not in reach.rooms]
