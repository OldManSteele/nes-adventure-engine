"""Task 4.3: the per-frame state hash (harness/statehash.py). Host tests, no emulator.
Exact texts are asserted so that a change of wording is a visible change (R50.2)."""
import pytest
from harness.statehash import (StateHashError, StateRecord, compare, fnv1a32, frame_hash, record_from_info)
NAMES = ["pad", "dx", "player"]
def rec(rows, names=NAMES):
    return StateRecord(list(names), [list(r) for r in rows])
def info_for(r: StateRecord) -> dict[str, str]:
    d = {"session_fields": ",".join(r.names)}
    for i, row in enumerate(r.frames, start=1):
        d[f"sf{i}"] = ",".join(map(str, row))
    return d
def test_fnv1a32_known_values():
    # FNV-1a 32 bit (offset 0x811C9DC5, prime 0x01000193) of the bytes 00 00 00 00 and 01 00 00 00 (a value is four bytes, little endian)
    assert fnv1a32([0]) == 0x4B95F515
    assert fnv1a32([1]) == 0xFB69B604
    assert fnv1a32([]) == 0x811C9DC5
def test_negative_values_hash_as_32_bit_twos_complement():
    assert fnv1a32([-2]) == fnv1a32([0xFFFFFFFE])
def test_frame_hash_depends_on_every_field_and_on_order():
    assert frame_hash([1, 2, 3]) != frame_hash([1, 2, 4])
    assert frame_hash([1, 2, 3]) != frame_hash([3, 2, 1])
    assert frame_hash([1, 2, 3]) == frame_hash([1, 2, 3])
def test_record_hashes_are_per_frame_and_not_chained():
    a = rec([[0, 0, 0], [1, 2, 3], [4, 5, 6]])
    b = rec([[0, 0, 9], [1, 2, 3], [4, 5, 6]])
    assert len(a.hashes) == 3
    assert a.hashes[1:] == b.hashes[1:]          # a difference in frame 1 does not spread to the later frames
    assert a.hashes[0] != b.hashes[0]
def test_final_hash_changes_when_any_frame_changes():
    a = rec([[0, 0, 0], [1, 2, 3]])
    b = rec([[0, 0, 0], [1, 2, 4]])
    assert a.final_hash != b.final_hash
def test_record_round_trips_through_the_info_dict():
    a = rec([[0, -2, 7], [1, 2, 3]])
    assert record_from_info(info_for(a)) == a
def test_equal_records_compare_equal():
    a = rec([[0, 0, 0], [1, 2, 3]])
    assert compare(a, rec([[0, 0, 0], [1, 2, 3]])) is None
def test_first_differing_frame_and_fields_are_reported():
    a = rec([[0, 0, 0], [1, 2, 3], [1, 2, 5], [1, 2, 7]])
    b = rec([[0, 0, 0], [1, 2, 3], [0, 0, 5], [0, 2, 9]])
    assert compare(a, b) == ("state hashes differ at frame 3 (first of 2 differing frames): pad 1 vs 0, dx 2 vs 0")
def test_a_single_differing_field_is_named_alone():
    a = rec([[0, 0, 0], [1, 2, 3]])
    b = rec([[0, 0, 0], [1, 2, 4]])
    assert compare(a, b) == "state hashes differ at frame 2 (first of 1 differing frame): player 3 vs 4"
def test_different_lengths_are_reported_when_the_common_frames_agree():
    a = rec([[0, 0, 0], [1, 2, 3]])
    b = rec([[0, 0, 0]])
    assert compare(a, b) == "the runs have different lengths: 2 frames and 1 frame (the frames they share are equal)"
def test_a_difference_in_the_common_frames_wins_over_a_length_difference():
    a = rec([[0, 0, 0], [1, 2, 3]])
    b = rec([[0, 0, 1]])
    assert compare(a, b) == "state hashes differ at frame 1 (first of 1 differing frame): player 0 vs 1"
def test_different_field_lists_are_reported():
    a = rec([[0, 0, 0]])
    b = rec([[0, 0, 0]], names=["pad", "dx", "cam"])
    assert compare(a, b) == "the runs record different fields: pad,dx,player and pad,dx,cam"
def test_info_without_fields_is_an_error():
    with pytest.raises(StateHashError) as e:
        record_from_info({})
    assert str(e.value) == "the run recorded no per-frame state (no session_fields key; did the script reach finish()?)"
def test_info_with_a_missing_frame_is_an_error():
    d = info_for(rec([[0, 0, 0], [1, 2, 3], [4, 5, 6]]))
    del d["sf2"]
    with pytest.raises(StateHashError) as e:
        record_from_info(d)
    assert str(e.value) == "the run recorded 2 frames of state but the last is frame 3: frame 2 is missing"
def test_info_with_a_wrong_field_count_is_an_error():
    d = info_for(rec([[0, 0, 0]]))
    d["sf1"] = "0,0"
    with pytest.raises(StateHashError) as e:
        record_from_info(d)
    assert str(e.value) == "frame 1 has 2 values but the run names 3 fields (pad,dx,player)"
