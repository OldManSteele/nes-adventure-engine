"""Task 13A.3 part A: the Item effect `upgrade_main_weapon` in the Items schema, the item table and the Config_Errors. Build_Tool only, no emulator.
The project is a copy of the schema fixture `valid_game` with the melee Main_Weapons `knife` (8 wide, the upgrade) and `base_blade` (4 wide, the new Starting_State: the fixture's short_blade is 12 wide) added and the Items below. The names are the fixture's; no Weapon name is in the Engine."""
from __future__ import annotations
import shutil
import pytest
from nesbuild.diagnostics import ConfigErrors, ErrorList
from nesbuild.items import EFFECTS, NONE, check_items, decode_item_table, emit_item_table
from nesbuild.sprites import read_sprite_defs
from test_sprites import FIXTURE, edit, load
KNIFE = "  - name: knife\n    kind: melee\n    damage: 1\n    melee_hitbox: {width: 8, height: 8, offset_x: 8, offset_y: 4}\n    startup_frames: 1\n    active_frames: 2\n    recovery_frames: 2\n"
@pytest.fixture
def project(tmp_path):
    proj = tmp_path / "game"
    shutil.copytree(FIXTURE, proj)
    edit(proj, "weapons.yaml", "temporary_weapons:\n", KNIFE + KNIFE.replace("knife", "base_blade").replace("width: 8", "width: 4") + "temporary_weapons:\n")
    edit(proj, "starting_state.yaml", "main_weapon: short_blade", "main_weapon: base_blade")
    (proj / "config" / "items.yaml").write_text(
        (proj / "config" / "items.yaml").read_text() + "  - name: sharper\n    effect: upgrade_main_weapon\n    main_weapon: knife\n    sprite: coin\n")
    return proj
def errors_of(proj) -> list[str]:
    with pytest.raises(ConfigErrors) as caught:
        load(proj)
    return [e.format() for e in caught.value.errors]
def test_the_effect_is_appended_so_the_existing_indices_stay():
    assert EFFECTS == ("restore_health", "add_temporary_weapon", "add_item_ammo", "raise_max_health", "grant_ability", "extra_life", "upgrade_main_weapon",
                       "mana", "raise_max_mana")        # task 28.6 appended the two Mana effects: the indices 0 to 6 stay
def test_an_upgrade_item_loads_and_its_table_row_names_the_weapon_table_row_of_the_replacement(project):
    ctx = load(project)
    errors = ErrorList()
    check_items(ctx.models, errors)
    assert not errors.errors
    index = {d.name: i for i, d in enumerate(read_sprite_defs(ctx.models))}
    names = sorted(i["name"] for i in ctx.models["items.yaml"]["items"])
    rows = dict(zip(names, decode_item_table(emit_item_table(ctx.models, index))))
    mains = sorted(w["name"] for w in ctx.models["weapons.yaml"]["main_weapons"])
    assert rows["sharper"] == (EFFECTS.index("upgrade_main_weapon"), 1, mains.index("knife"), NONE, index["coin"], 1)      # a Protected_Item by effect (design 04 "Main_Weapon upgrade")
    assert mains.index("knife") == 1                              # the Main_Weapons are the first rows in sorted name order: base_blade, knife, pistol, short_blade
def test_the_replacement_may_be_any_melee_main_weapon_and_the_row_follows_the_sorted_names(project):
    edit(project, "weapons.yaml", "main_weapons:\n", "main_weapons:\n" + KNIFE.replace("knife", "zzz_dagger"))
    edit(project, "items.yaml", "main_weapon: knife", "main_weapon: zzz_dagger")
    ctx = load(project)
    index = {d.name: i for i, d in enumerate(read_sprite_defs(ctx.models))}
    names = sorted(i["name"] for i in ctx.models["items.yaml"]["items"])
    row = dict(zip(names, decode_item_table(emit_item_table(ctx.models, index))))["sharper"]
    assert row[2] == 4                                            # base_blade, knife, pistol, short_blade, zzz_dagger
def test_an_unknown_weapon_name_is_a_config_error(project):
    edit(project, "items.yaml", "main_weapon: knife", "main_weapon: laser")
    (e,) = errors_of(project)
    assert e.startswith("config/items.yaml:") and "main_weapon: expected the name of a Main_Weapon defined in weapons.yaml, found \"laser\"" in e
def test_a_name_that_is_no_main_weapon_is_a_config_error(project):
    edit(project, "items.yaml", "main_weapon: knife", "main_weapon: rapid_fire")          # a Temporary_Weapon
    (e,) = errors_of(project)
    assert e.startswith("config/items.yaml:") and "main_weapon: expected the name of a Main_Weapon defined in weapons.yaml, found \"rapid_fire\"" in e
    edit(project, "items.yaml", "main_weapon: rapid_fire", "main_weapon: dynamite_blast")          # a Special_Item
    (e,) = errors_of(project)
    assert "found \"dynamite_blast\"" in e
def test_a_missing_main_weapon_field_is_a_config_error(project):
    edit(project, "items.yaml", "    main_weapon: knife\n", "")
    (e,) = errors_of(project)
    assert e.startswith("config/items.yaml:") and "main_weapon" in e and "upgrade_main_weapon" not in e.split("main_weapon", 1)[0]
def test_a_ranged_replacement_is_a_config_error(project):
    edit(project, "items.yaml", "main_weapon: knife", "main_weapon: pistol")
    ctx = load(project)                                           # the Schema accepts any Main_Weapon; the cross-file check wants a melee one
    errors = ErrorList()
    check_items(ctx.models, errors)
    (e,) = errors.errors
    assert e.file == "config/items.yaml" and e.field == "items[sharper].main_weapon" and "melee Main_Weapon" in e.format() and "pistol" in e.format()
def test_the_field_is_refused_on_another_effect_and_an_amount_on_the_upgrade(project):
    edit(project, "items.yaml", "effect: extra_life\n", "effect: extra_life\n    main_weapon: knife\n")
    (e,) = errors_of(project)
    assert "main_weapon" in e
    edit(project, "items.yaml", "effect: extra_life\n    main_weapon: knife\n", "effect: extra_life\n")
    edit(project, "items.yaml", "effect: upgrade_main_weapon\n", "effect: upgrade_main_weapon\n    amount: 2\n")
    (e,) = errors_of(project)
    assert "amount" in e
def _start_with(project, start: str, width: int) -> None:
    """The Starting_State names a melee start `start` (Melee_Hitbox `width` wide); the upgrade Item names knife (8 wide)."""
    edit(project, "weapons.yaml", "main_weapons:\n", "main_weapons:\n" + KNIFE.replace("knife", start).replace("width: 8", f"width: {width}"))
    edit(project, "starting_state.yaml", "main_weapon: base_blade", f"main_weapon: {start}")
@pytest.mark.parametrize("width", [8, 9])
def test_an_upgrade_that_is_not_wider_than_the_start_main_weapon_is_a_config_error_naming_both(project, width):
    _start_with(project, "aaa_start", width)
    ctx = load(project)
    errors = ErrorList()
    check_items(ctx.models, errors)
    (e,) = errors.errors
    assert e.file == "config/weapons.yaml" and e.field == "main_weapons[knife].melee_hitbox.width"
    assert "aaa_start" in e.format() and "knife" in e.format() and "R23.43" in e.format()
def test_an_upgrade_wider_than_the_start_main_weapon_is_accepted(project):
    _start_with(project, "aaa_start", 7)
    ctx = load(project)
    errors = ErrorList()
    check_items(ctx.models, errors)
    assert not errors.errors
