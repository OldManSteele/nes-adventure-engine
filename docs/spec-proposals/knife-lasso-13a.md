# Proposals for task 13A.3 (knife upgrade and lasso rope)
Status: PROPOSED, awaiting the user's approval. No requirement or design file is edited yet. These three criteria still describe the whip and the grapple Main_Weapon, which "Decided: knife and lasso" in `catalog-13b.md` dropped. The code of 13A.3 follows the decision, not these texts.
## 1. R23.45: remove the `grapple` property of a Main_Weapon
- **Now:** "THE Game_Config MAY give a melee Main_Weapon the property `grapple` ... WHEN the attack button is pressed with a Main_Weapon that has the property `grapple` ... THE Engine SHALL perform the grapple of criterion 39 ..."
- **Proposed:** "(Removed by task 13A.3: no Main_Weapon grapples; the lasso Special_Item is the grapple of criterion 39, and the attack press with a Main_Weapon always starts a Swing.)"
- Effect: none on the code. The Engine and the Build_Tool never had the property. The harness test `test_arena_rope.py::test_the_attack_press_near_a_grapple_point_swings_the_main_weapon_and_does_not_grapple` checks the proposed rule.
## 2. R48.14: the pocketknife instead of the whip
- **Now:** "THE Reference_Game SHALL define a melee whip as the Main_Weapon of the Starting_State, ..."
- **Proposed:** "THE Reference_Game SHALL define the pocketknife (melee) as the Main_Weapon of the Starting_State, ..." (the rest unchanged).
## 3. R45.4: the Weapon_Meter wording
- **Now:** "... SHALL leave it blank WHILE the Main_Weapon (the whip or the lasso) is equipped, ..."
- **Proposed:** "... SHALL leave it blank WHILE a melee Main_Weapon is equipped, ..."
- Effect: the Engine shows the infinity symbol for a Main_Weapon today. Making the digits blank is carried to task 13A.12 (the HUD redesign), with a bullet in that task.
