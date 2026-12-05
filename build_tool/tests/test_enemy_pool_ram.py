"""Task 7.7, P22 (R28.24): Enemy_Pool RAM equals Max_Active_Enemies x (shared bytes + largest Archetype_State).
The Archetype_State sizes are planning values until tasks 10.2 and 11.1 give each Archetype its real size, so the formula is
checked with generated sizes: the Archetype_State constant of limits.py is replaced for the length of one example by the largest of
a generated list, and the Limit_Report must follow it. Fast; no emulator."""
from __future__ import annotations

from unittest import mock

from hypothesis import given, settings, strategies as st

from nesbuild import limits
from nesbuild.limits import (DEFAULT_MAX_ACTIVE_ENEMIES, ENEMY_ARCHETYPE_STATE, ENEMY_ENTRY_SHARED, compute_report, enemy_entry_size, ram_items)

EXAMPLES = settings(max_examples=200, deadline=None)


def pool_of(items):
    return next(i for i in items if i.name.startswith("Enemy_Pool"))


@EXAMPLES
@given(st.integers(1, 32), st.integers(0, 256), st.lists(st.integers(0, 64), min_size=1, max_size=8), st.integers(1, 64))
def test_p22_enemy_pool_ram_is_max_active_times_shared_plus_the_largest_archetype_state(max_active, placements, states, shared):
    largest = max(states)
    with mock.patch.multiple(limits, ENEMY_ARCHETYPE_STATE=largest, ENEMY_ENTRY_SHARED=shared):
        assert enemy_entry_size() == shared + largest
        assert pool_of(ram_items(max_active, placements)).bytes == max_active * (shared + largest)
        report = compute_report({"physics.yaml": {"max_active_enemies": max_active}}, {})      # the same figure through the Limit_Report
        assert pool_of(report.ram).bytes == max_active * (shared + largest)
        assert report.ram_total == sum(i.bytes for i in report.ram)


@EXAMPLES
@given(st.integers(1, 32))
def test_p22_planning_values_give_the_documented_pool(max_active):
    assert (ENEMY_ENTRY_SHARED, ENEMY_ARCHETYPE_STATE) == (16, 8)                      # ram-budget.md: 16 shared + 8 Archetype_State
    assert pool_of(ram_items(max_active, 0)).bytes == max_active * 24


def test_p22_the_default_pool_is_five_entries():
    assert pool_of(compute_report({}, {}).ram).bytes == DEFAULT_MAX_ACTIVE_ENEMIES * 24 == 120
