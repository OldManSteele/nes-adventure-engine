"""Task 28.9: games/study_world as a whole (R59.5, R59.6): the only place that writes a Save_Record is a Desk, and the Teleport_Menu lists exactly the Studies whose Saved flag is set.
  - the walk: through every Doorway and both Area entries (a to b a Transition_Scroll, b to c a Fade_Transition into another Area) and back, past every Desk without Up: the Save_Slot stays all zero although the
    Area entries ask for a write (sv_req is set; the Save_Point filter drops it, R52.12);
  - the property test of R59.6: for seeded random sequences of Desk uses (walk or teleport to a Study, SAVE or not), after each step the TELEPORT list is exactly the visited Studies in the order of `studies` and
    the Saved flags are the model's; after the power cycle and CONTINUE the flags and the list are the same (the Save_Record round trip);
  - the ROM: two builds are equal.
Long tests: none (about 3 minutes: the walk, three property runs)."""
from __future__ import annotations
import random
import pytest
from test_studies import build, constants, records, run, PROJECT
from nesbuild.build import build_project
pytestmark = pytest.mark.emulator
STUDIES = 4
STEPS = 12
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return build(tmp_path_factory, "study_world_walk")
def test_no_place_but_a_desk_writes_a_save_record(built):
    r = run(built, "walk")
    zero = "00" * constants(built)["SAVE_SLOT_SIZE"]
    for key in ("slot_new", "slot_d", "slot_a", "slot_c", "slot_b"):
        assert r[key] == zero, key
    assert r["pos_d"] == "3,124,136" and r["pos_a"].startswith("0,")                  # the walk really crossed all four Rooms and came back
    assert int(r["sv_seen"]) > 0, "the Area entries did ask for a write; the filter dropped them"
def plan_of(seed, first):
    """The steps of one property run: j * 4 + kind * 2 + save (kind 1: teleport from the Desk the Player is at, only to a visited Study; kind 0: walk), and the model after each step."""
    rng = random.Random(seed)
    visited, at, steps, model = set(), None, [], []
    for _ in range(STEPS):
        j = rng.randrange(STUDIES)
        kind = 1 if (at is not None and j in visited and rng.random() < 0.6) else 0
        save = 1 if rng.random() < 0.7 else 0
        steps.append(j * 4 + kind * 2 + save)
        at = j
        if save:
            visited.add(j)
        model.append((j, sum(1 << k for k in visited), ",".join(str(first + k) for k in sorted(visited))))
    return steps, model
@pytest.mark.parametrize("seed", (1, 2, 3))
def test_the_list_is_exactly_the_visited_studies_and_the_flags_survive_the_reload(built, seed):
    steps, model = plan_of(seed, constants(built)["STUDY_TEXT_FIRST"])
    r = run(built, "property", plan=steps, frames=60000, timeout_s=290)
    got = [s.split(":") for s in r["steps"].split(";")]
    assert len(got) == STEPS
    for k, ((room, flags, listed, _), (j, mask, texts)) in enumerate(zip(got, model)):
        assert (int(room), int(flags), listed) == (j, mask, texts), (seed, k, steps)
    mask = model[-1][1]
    assert int(r["final_flags"]) == mask and int(r["reload_flags"]) == mask and r["reload_list"] == model[-1][2]
    if mask:
        assert records(built, r["final_slot"])[0]["flags"] == mask                     # the newest Save_Record holds the flags
def test_two_builds_of_the_fixture_are_equal(tmp_path):
    import hashlib
    shas = []
    for n in ("one", "two"):
        assert build_project(PROJECT, tmp_path / n, game=True) == 0
        shas.append(hashlib.sha256((tmp_path / n / "study_world-game" / "study_world-game.nes").read_bytes()).hexdigest())
    assert shas[0] == shas[1]
