"""Task 4.4: the fixture library (harness/fixtures.py). Host tests: no emulator.
One place loads Rooms, physics files, Game_Projects and input recordings for host tests and harness tests alike."""
import pytest
import yaml
from harness import fixtures
from harness.fixtures import FixtureError
from harness.recording import RecordingError


def test_spike_rooms_load_through_the_library():
    h, v = fixtures.load_room("spike_horizontal"), fixtures.load_room("spike_vertical")
    assert (h.width, h.height) == (81, 13) and len(h.map) == 81 * 13
    assert (v.width, v.height) == (16, 45) and len(v.map) == 16 * 45
    assert fixtures.room_names() == ["spike_horizontal", "spike_vertical"]


def test_unknown_room_names_the_choices():
    with pytest.raises(FixtureError) as e:
        fixtures.load_room("castle")
    assert str(e.value) == "room fixture 'castle': unknown (rooms: spike_horizontal, spike_vertical)"


def test_malformed_room_source_gives_the_exact_error(tmp_path):
    bad = tmp_path / "room_bad.c"
    bad.write_text("#define ROOM_WIDTH 32\n#define ROOM_HEIGHT 13\n")
    with pytest.raises(FixtureError) as e:
        fixtures.load_room("spike_horizontal", source=bad)
    assert str(e.value) == f"room fixture 'spike_horizontal' ({bad}): room_spike.c: no array 'room_map'"


def test_recordings_load_and_are_the_same_bytes_as_the_reader():
    from harness import parse_recording
    assert fixtures.load_recording("pad_buttons") == parse_recording(fixtures.RECORDINGS_DIR / "pad_buttons.txt")
    assert len(fixtures.load_recording("session_spike")) == 897
    assert {"pad_buttons", "session_spike"} <= set(fixtures.recording_names())


def test_missing_recording_gives_the_exact_error():
    with pytest.raises(FixtureError) as e:
        fixtures.load_recording("nothing_here")
    assert str(e.value) == f"recording fixture 'nothing_here': not found (looked for {fixtures.RECORDINGS_DIR / 'nothing_here.txt'})"


def test_malformed_recording_reports_file_and_line(tmp_path):
    (tmp_path / "bad.txt").write_text("-\nRight\nJump\n")
    with pytest.raises(RecordingError) as e:
        fixtures.load_recording("bad", directory=tmp_path)
    assert str(e.value) == (f"{tmp_path / 'bad.txt'}:3: unknown button 'Jump' "
                            "(buttons: A, B, Select, Start, Up, Down, Left, Right; '-' for none)")


@pytest.mark.parametrize("name", ["../x", "a b", "", "x/../../y", "/etc/passwd"])
def test_fixture_names_cannot_leave_the_fixture_directory(name):
    with pytest.raises(FixtureError) as e:
        fixtures.load_recording(name)
    assert str(e.value).startswith(f"recording fixture '{name}': the name may use only letters, digits, '_', '-' and one '/'")


def test_step_sequences_of_the_soaks_load():
    steps = fixtures.load_steps("soak_horizontal")
    assert len(steps) == 72_000 and min(steps) >= -16 and max(steps) <= 16


def test_malformed_step_sequence_gives_the_exact_error(tmp_path):
    (tmp_path / "steps.txt").write_text("1\n2\nx\n")
    with pytest.raises(FixtureError) as e:
        fixtures.load_steps("steps", directory=tmp_path)
    assert str(e.value) == f"step fixture 'steps' ({tmp_path / 'steps.txt'}:3): 'x' is not a whole number"


def test_placeholder_physics_file_loads():
    data = fixtures.load_physics("placeholder")
    assert data == {"placeholder": True}
    assert fixtures.physics_names() == ["placeholder"]


def test_missing_physics_file_gives_the_exact_error():
    with pytest.raises(FixtureError) as e:
        fixtures.load_physics("nope")
    assert str(e.value) == f"physics fixture 'nope': not found (looked for {fixtures.FIXTURES_DIR / 'physics' / 'nope.yaml'})"


def test_malformed_physics_yaml_gives_the_exact_error(tmp_path):
    (tmp_path / "bad.yaml").write_text("a: [1, 2\n")
    with pytest.raises(FixtureError) as e:
        fixtures.load_physics("bad", directory=tmp_path)
    assert str(e.value).startswith(f"physics fixture 'bad' ({tmp_path / 'bad.yaml'}): not valid YAML: ")


def test_physics_file_must_be_a_mapping(tmp_path):
    (tmp_path / "list.yaml").write_text("- 1\n- 2\n")
    with pytest.raises(FixtureError) as e:
        fixtures.load_physics("list", directory=tmp_path)
    assert str(e.value) == f"physics fixture 'list' ({tmp_path / 'list.yaml'}): the top level must be a mapping, got a list"


def test_placeholder_game_project_loads():
    p = fixtures.load_project("placeholder")
    assert p.name == "placeholder" and p.path == fixtures.FIXTURES_DIR / "projects" / "placeholder"
    assert p.config == {"config.yaml": {"placeholder": True}}
    assert fixtures.project_names() == ["placeholder"]


def test_missing_game_project_gives_the_exact_error():
    with pytest.raises(FixtureError) as e:
        fixtures.load_project("nope")
    assert str(e.value) == f"game project fixture 'nope': not found (looked for {fixtures.FIXTURES_DIR / 'projects' / 'nope'})"


def test_game_project_without_config_files_gives_the_exact_error(tmp_path):
    (tmp_path / "empty").mkdir()
    with pytest.raises(FixtureError) as e:
        fixtures.load_project("empty", directory=tmp_path)
    assert str(e.value) == f"game project fixture 'empty' ({tmp_path / 'empty'}): no .yaml files"


def test_game_project_with_bad_yaml_names_the_file(tmp_path):
    (tmp_path / "p").mkdir()
    (tmp_path / "p" / "game.yaml").write_text("a: [1\n")
    with pytest.raises(FixtureError) as e:
        fixtures.load_project("p", directory=tmp_path)
    assert str(e.value).startswith(f"game project fixture 'p' ({tmp_path / 'p' / 'game.yaml'}): not valid YAML: ")


def test_placeholders_say_that_they_are_placeholders():
    # Task 6 / 7 replace these with schema-validated files; the files must say so.
    for path in (fixtures.FIXTURES_DIR / "physics" / "placeholder.yaml", fixtures.FIXTURES_DIR / "projects" / "placeholder" / "config.yaml"):
        assert "PLACEHOLDER" in path.read_text()
        assert yaml.safe_load(path.read_text()) == {"placeholder": True}


def test_every_stored_regression_recording_loads_and_names_its_failure():
    for name in fixtures.regression_names():
        text = (fixtures.REGRESSIONS_DIR / f"{name}.txt").read_text()
        assert fixtures.load_recording(f"regressions/{name}")
        assert "# what failed:" in text, f"{name}: a regression recording must say what failed"
