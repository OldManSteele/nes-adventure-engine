# Proposed spec wording for task 13A.11 (removal of the HUD_Message_Line)

Status: proposal. No spec file was edited. Each item gives the place and what the wording must say once the user approves it.

## R45.27 (HUD_Message_Line, `message_frames`)
Delete the criterion. Replace its number with: "R45.27 (removed in task 13A.11): `hud.yaml` has no message line. An `elements.message_line` key is a Config_Error naming `config/hud.yaml` and the key `elements.message_line`."

## R11.25 (message part)
Remove the sentence that a locked Door shows the `locked_door` HUD message. New text for that part: "A locked Door (an Ability_Gate the Player does not hold the Ability for) plays the blocked sound and stays shut. It shows no message and changes no HUD row."

## R47 (HUD_Message_Line in the text rules)
- R47.1: remove `hud_messages` from the list of text.yaml keys. A `hud_messages` key in `text.yaml` is a Config_Error naming `config/text.yaml` and the key `hud_messages`.
- R47.2 and R47.3: remove "hud_messages" from the list of texts that go through the character map and from the Title_Safe and width checks. The character map and the checks for `strings` (Ability messages, Boss title card, Message_Screen), the flow texts, `areas` and the story stay as they are.
- Remove every sentence that defines the HUD_Message_Line width (8 to 28 Tiles) and the message id as the position in `hud_messages`.

## Glossary
- Delete the entry "HUD_Message_Line".
- In the entries that mention it (HUD_Band, HUD_Safe_Area, Title_Safe_Area), remove the mention.

## Design (for the user's information; a worker may not edit design files)
- design 5.13 and the HUD table layout: header bytes 17 to 21 (message line x, y, width, `message_frames`) and bit 3 of the flags byte are reserved and always 0, as bytes 1 to 3 were after the Player name was removed. The header stays 24 bytes and the offsets do not move.
- `hud_msgs.s`, `hud_msg_count`, `hud_msg_ptr` and the generated `MSG_HUD_LOCKED_DOOR` define are removed.
