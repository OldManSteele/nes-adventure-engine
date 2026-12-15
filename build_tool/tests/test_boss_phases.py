"""Task 11.2 part A: the Phase_Runner checks and tables of the Build_Tool (R33.6, R33.9, R33.16, R34.2; plan docs/maintainer-notes/task-11/11.2-plan.md section 2 A).
Build_Tool only, no emulator. The project is the valid_game fixture of test_schemas.py: Boss `stone_giant`, Health 20, phases at 20 (no attack, speed 16) and 10 (Hopper, jump_height 48, speed 24)."""
from __future__ import annotations
from nesbuild.bosses import PHASE_ROW, ROW, decode_boss_table, emit_boss_phases, emit_boss_table
from nesbuild.enemies import archetype_slots
from nesbuild.limits import BLOCK_ARCHETYPE_STATE
from test_schemas import make_project, message, run_load

FIRST = "        - health_threshold: 20\n          speed: 16\n"
SECOND = "        - health_threshold: 10\n          attack:\n            archetype: Hopper\n            params: {jump_height: 48}\n          speed: 24\n"
BOSS = "  - name: stone_giant\n    archetype: Phase_Runner\n    params:\n      phases:\n"
TAIL = "    health: 20\n    contact_damage: 8\n    sprite: giant\n    music: boss_theme\n    title_card: boss.stone_giant\n    reward: {item: double_jump_boots}\n"


def _load(tmp_path, phases=None, edits=(), add=None):
    """Load the fixture with the phase list replaced by `phases` (text) and `edits` applied; returns (ctx, errors, texts)."""
    e = list(edits)
    if phases is not None:
        e.insert(0, ("bosses.yaml", FIRST + SECOND, phases))
    project, texts = make_project(tmp_path, e, add)
    ctx, errors = run_load(project)
    return ctx, errors, texts


def _expect(texts, marker, path, expected, found):
    return message(texts, "bosses.yaml", marker, path, expected, found)


def test_the_valid_list_loads_and_the_table_bytes_decode(tmp_path):
    ctx, errors, _ = _load(tmp_path)
    assert errors == []
    blob = emit_boss_table(ctx.models)
    (row,) = decode_boss_table(blob)
    assert len(blob) == 1 + ROW and len(row) == ROW
    health, contact, _card, _frames, _music, _deflect, armor, arch, phases, w, h, mode, hit_frames, gravity, terminal, first = row
    assert (health, contact, armor, arch, phases, mode, hit_frames, first) == (20, 8, 0, 0, 2, 0, 0, 0)       # Phase_Runner is the first Boss_Archetype; Hit_Reaction defaults to none (R26.14)
    sprite = next(d for d in __import__("nesbuild.sprites", fromlist=["read_sprite_defs"]).read_sprite_defs(ctx.models) if d.name == "giant")
    assert (w, h) == (sprite.hitbox.width, sprite.hitbox.height)
    assert (gravity, terminal) == (64, 96)              # the fixture's physics.yaml: 0.25 px per frame squared (x 256) and 6.0 px per frame (x 16)
    table, pool = emit_boss_phases(ctx.models)
    assert len(table) == 2 * PHASE_ROW
    hopper = archetype_slots().index("Hopper") + 1
    assert table[:PHASE_ROW] == bytes([20, 0, 16, 0])
    assert table[PHASE_ROW:] == bytes([10, hopper, 24, 0])
    assert pool == bytes([48, 60, 16, 0, 0xFF, 0])       # jump_height 48, interval 60, horizontal_speed 16, toward_player 0 (the defaults), no weapon (projectile 0xFF, damage 0)


def test_the_tables_are_deterministic_and_empty_without_a_boss(tmp_path):
    ctx, _e, _t = _load(tmp_path)
    assert emit_boss_phases(ctx.models) == emit_boss_phases(ctx.models)
    assert emit_boss_phases({}) == (b"", b"")


def test_a_non_phase_runner_has_no_phases_in_its_row(tmp_path):
    more = "bosses:\n  - name: caller\n    archetype: Summoner\n    params: {minion: rattlesnake}\n" + TAIL
    ctx, errors, _t = _load(tmp_path, add={"bosses.more.yaml": more})
    rows = decode_boss_table(emit_boss_table(ctx.models))
    assert errors == [] and len(rows) == 2
    caller = rows[0]
    assert (caller[7], caller[8]) == (5, 0)             # Summoner is the sixth Boss_Archetype; no phase list
    assert rows[1][15] == 0 and len(emit_boss_phases(ctx.models)[0]) == 2 * PHASE_ROW


def test_no_phases_and_nine_phases_are_config_errors(tmp_path):
    _c, errors, _t = _load(tmp_path, edits=[("bosses.yaml", "      phases:\n" + FIRST + SECOND, "      phases: []\n")])
    assert len(errors) == 1 and errors[0].endswith("bosses[stone_giant].params.phases: expected a list of 1 to 8 entries, found 0 entries")
    nine = FIRST + "".join(f"        - health_threshold: {9 - i}\n" for i in range(8))
    _c, errors, _t = _load(tmp_path / "n", phases=nine)
    assert len(errors) == 1 and errors[0].endswith("bosses[stone_giant].params.phases: expected a list of 1 to 8 entries, found 9 entries")


def test_the_first_threshold_must_equal_the_boss_health(tmp_path):
    _c, errors, texts = _load(tmp_path, phases="        - health_threshold: 19\n          speed: 16\n" + SECOND)
    assert errors == [_expect(texts, "health_threshold: 19", "bosses[stone_giant].params.phases[0].health_threshold",
                              "the Boss's health, 20 (the first phase starts at full Health, R34.2)", "19")]


def test_a_threshold_above_the_health_is_a_config_error(tmp_path):
    _c, errors, texts = _load(tmp_path, phases="        - health_threshold: 21\n          speed: 16\n" + SECOND)
    assert errors == [_expect(texts, "health_threshold: 21", "bosses[stone_giant].params.phases[0].health_threshold",
                              "the Boss's health, 20 (the first phase starts at full Health, R34.2)", "21")]


def test_an_equal_threshold_is_a_config_error(tmp_path):
    _c, errors, texts = _load(tmp_path, phases=FIRST + SECOND.replace("threshold: 10", "threshold: 20"))
    assert errors == [_expect(texts, ("health_threshold: 20", 2), "bosses[stone_giant].params.phases[1].health_threshold",
                              "a threshold below the 20 of the phase before (strictly descending, R34.2)", "20")]


def test_an_ascending_threshold_is_a_config_error(tmp_path):
    third = "        - health_threshold: 12\n          speed: 16\n"
    _c, errors, texts = _load(tmp_path, phases=FIRST + SECOND + third)
    assert errors == [_expect(texts, "health_threshold: 12", "bosses[stone_giant].params.phases[2].health_threshold",
                              "a threshold below the 10 of the phase before (strictly descending, R34.2)", "12")]


def test_a_speed_of_65_is_a_config_error(tmp_path):
    _c, errors, texts = _load(tmp_path, edits=[("bosses.yaml", "speed: 24", "speed: 65")])
    assert errors == [_expect(texts, "speed: 65", "bosses[stone_giant].params.phases[1].speed", "an integer from 0 to 64", "65")]


def test_the_speed_limits_are_valid(tmp_path):
    ctx, errors, _t = _load(tmp_path, edits=[("bosses.yaml", "speed: 24", "speed: 64"), ("bosses.yaml", "speed: 16", "speed: 0")])
    assert errors == []
    table, _pool = emit_boss_phases(ctx.models)
    assert (table[2], table[PHASE_ROW + 2]) == (0, 64)


def test_an_unknown_block_parameter_is_a_config_error(tmp_path):
    _c, errors, texts = _load(tmp_path, edits=[("bosses.yaml", "jump_height: 48}", "jump_height: 48, range: 3}")])
    assert len(errors) == 1 and errors[0].startswith(f"config/bosses.yaml:{texts['bosses.yaml'].splitlines().index(next(l for l in texts['bosses.yaml'].splitlines() if 'range: 3' in l)) + 1}: "
                                                      "bosses[stone_giant].params.phases[1].attack.params.range: expected a parameter that Hopper declares")


def test_an_out_of_range_block_parameter_is_a_config_error(tmp_path):
    _c, errors, texts = _load(tmp_path, edits=[("bosses.yaml", "jump_height: 48", "jump_height: 97")])
    assert errors == [_expect(texts, "jump_height: 97", "bosses[stone_giant].params.phases[1].attack.params.jump_height", "an integer from 8 to 96", "97")]


def test_a_missing_block_parameter_takes_the_schema_default(tmp_path):
    ctx, errors, _t = _load(tmp_path, edits=[("bosses.yaml", "            params: {jump_height: 48}\n", "")])
    assert errors == []
    assert emit_boss_phases(ctx.models)[1][:4] == bytes([32, 60, 16, 0])        # jump_height 32, interval 60, horizontal_speed 16, toward_player false


def test_a_phase_list_on_another_archetype_is_a_config_error(tmp_path):
    more = "bosses:\n  - name: worm\n    archetype: Duelist\n    params:\n      phases:\n" + FIRST + TAIL
    _c, errors, _t = _load(tmp_path, add={"bosses.more.yaml": more})
    assert len(errors) >= 1 and any("bosses[worm].params.phases: expected a parameter that Duelist declares" in e for e in errors)


def test_two_weapons_in_one_block_are_a_config_error(tmp_path):
    two = ("            archetype: Turret\n            weapon:\n              - {kind: ranged, damage: 1, projectile: bullet}\n"
           "              - {kind: ranged, damage: 2, projectile: bullet}\n")
    _c, errors, texts = _load(tmp_path, edits=[("bosses.yaml", "            archetype: Hopper\n            params: {jump_height: 48}\n", two)])
    assert any("bosses[stone_giant].params.phases[1].attack.weapon: expected a mapping, found a list" in e for e in errors)


def test_a_ranged_weapon_fills_the_projectile_and_damage_bytes(tmp_path):
    one = "            archetype: Turret\n            weapon: {kind: ranged, damage: 3, projectile: bullet}\n"
    ctx, errors, _t = _load(tmp_path, edits=[("bosses.yaml", "            archetype: Hopper\n            params: {jump_height: 48}\n", one)])
    assert errors == []
    table, pool = emit_boss_phases(ctx.models)
    assert table[PHASE_ROW + 1] == archetype_slots().index("Turret") + 1
    assert pool[:3] == bytes([90, 0, 0]) and pool[4] == 3 and pool[3] != 0xFF      # interval 90, aimed (0), fixed_direction left (0 in the `choices` list), the bullet's index, damage 3


def test_the_limit_report_names_the_archetype_state_of_a_used_block(tmp_path):
    from nesbuild.limits import block_state_rows
    ctx, _e, _t = _load(tmp_path)
    (row,) = block_state_rows(ctx.models)
    assert (row.name, row.used, row.maximum) == ("Archetype_State bytes of Hopper", BLOCK_ARCHETYPE_STATE["Hopper"], 8)
    assert block_state_rows({}) == []
def test_the_phase_tables_are_emitted_whenever_boss_table_exists_even_with_zero_phases():
    """Fix 1: boss_phase_table and boss_param_pool are packed with boss_table, so boss.c links under --boss-probe for a Boss project with no phase."""
    from nesbuild.sprites import SpriteBuild
    build = SpriteBuild.__new__(SpriteBuild)
    for name in ("weapon_table", "temp_weapon_table", "projectile_box_table", "enemy_table", "enemy_param_table", "sine_table", "enemy_grace_table", "boss_phase_table", "boss_param_pool"):
        object.__setattr__(build, name, b"")
    object.__setattr__(build, "boss_table", b"\x01" + bytes(16))
    names = [t.name for t in build.combat_tables()]
    assert "boss_table" in names and "boss_phase_table" in names and "boss_param_pool" in names
    object.__setattr__(build, "boss_table", b"")
    assert not {"boss_table", "boss_phase_table", "boss_param_pool"} & {t.name for t in build.combat_tables()}
# ---------------------------------------------------------------------------------------------------------------------------- task 11.2 part C: the block rows
SHOOTER = "            archetype: Shooter\n            params: {range: 7, fire_interval: 50, patrol: true}\n            weapon: {kind: ranged, damage: 4, projectile: bullet}\n"
HOPPER = "            archetype: Hopper\n            params: {jump_height: 48}\n"
def test_a_shooter_attack_gets_an_enemy_row_and_a_parameter_row_after_the_enemies(tmp_path):
    from nesbuild.bosses import emit_boss_blocks
    from nesbuild.enemies import emit_enemy_table
    from nesbuild.sprites import read_sprite_defs
    ctx, errors, _t = _load(tmp_path, edits=[("bosses.yaml", HOPPER, SHOOTER)])
    assert errors == []
    erow, prow, table = emit_boss_blocks(ctx.models)
    n = emit_enemy_table(ctx.models)[0]
    assert table == bytes([1, 0xFF, n])                     # phase 0 has no attack; phase 1's block is Enemy definition n (the first after the Enemies)
    w, h = next(d.hitbox for d in read_sprite_defs(ctx.models) if d.name == "giant").width, next(d.hitbox for d in read_sprite_defs(ctx.models) if d.name == "giant").height
    assert len(erow) == 24 and erow[23] == archetype_slots().index("Shooter") + 1
    assert (erow[0], erow[1], erow[2], erow[3]) == (20, 8, 0, 0)                     # the Boss's Health and contact damage, speed 0
    assert (erow[4], erow[5], erow[6], erow[7]) == (w & ~1, h, (-(w // 2)) & 0xFF, 0)    # a box centered on the entry's origin (the center of the Boss's box)
    assert erow[8:12] == bytes(4) and (erow[12], erow[13], erow[16]) == (1, 0, 0)  # no gravity, flying, no solid collision, no Hit_Reaction
    _phases, pool = emit_boss_phases(ctx.models)
    assert prow == pool[:5] + bytes(3) and prow[:3] == bytes([7, 50, 1]) and prow[4] == 4     # the enemy_param_table layout of a Shooter: range, fire interval, patrol, projectile, damage
def test_a_block_with_no_engine_update_has_no_row(tmp_path):
    from nesbuild.bosses import emit_boss_blocks
    ctx, errors, _t = _load(tmp_path)                        # the fixture's phase 1 is a Hopper: no Engine update before task 17.1
    assert errors == []
    assert emit_boss_blocks(ctx.models) == (b"", b"", bytes([0, 0xFF, 0xFF]))
    assert emit_boss_blocks({}) == (b"", b"", b"")
def test_more_than_32_enemies_and_shooter_attacks_together_are_a_config_error(tmp_path):
    from nesbuild.bosses import check_boss_phases
    from nesbuild.diagnostics import ErrorList
    ctx, errors, _t = _load(tmp_path, edits=[("bosses.yaml", HOPPER, SHOOTER)])
    assert errors == []
    models = dict(ctx.models)
    enemies = dict(models["enemies.yaml"])
    base = list(enemies["enemies"])
    enemies["enemies"] = base + [dict(base[0], name=f"extra{i:02d}") for i in range(32 - len(base))]
    models["enemies.yaml"] = enemies
    errs = ErrorList()
    check_boss_phases(models, errs)
    assert [e for e in errs.errors if "attack" in str(e)]
    enemies["enemies"] = enemies["enemies"][:-1]
    errs = ErrorList()
    check_boss_phases(models, errs)
    assert errs.errors == []
