#ifndef MESSAGE_H
#define MESSAGE_H
/* The Message_Screen of the --message ROM (task 13.5 part F; R39.4, R22.8, R22.10, R45.25, R47.1 to R47.3; design 3.5, 5.13; decisions 1, 2, 4 and 9 of docs/spec-proposals/text-13-5.md).
 * Built and linked only with -D MESSAGES (engine/src/message.c, code bank 4 with the generated message_text.s; item.c in bank 6 calls it through call_bank). Guide: docs/maintainer-notes/task-13/13.5-plan.md, Part F result. */
#include "mmc3.h"
#define MSG_SCREEN_FRAMES   180     /* the Ability message stays 3 seconds: a fixed time, because the frozen Player ignores the controller (R22.9) and R39.4 names no button */
#if defined(GAME) && !defined(IN_BANK8)
#pragma wrapped-call(push, call_bank, 8)      /* task 14.1: in the game ROM message.c is in code bank 8 */
#elif !defined(GAME) && !defined(IN_BANK4)
#pragma wrapped-call(push, call_bank, 4)
#endif
/* The full-screen acquisition message of Ability `ability` (its row of ability_table gives the id of the text in message_text.s): freezes the Player (PH_ST_FROZEN), blanks the Playfield,
 * draws the text centred in the Title_Safe_Area, waits MSG_SCREEN_FRAMES frames (a wait_frame each), draws the Room back and leaves the frozen state. Nothing happens for an Ability without a text. */
void __fastcall__ message_ability(unsigned char ability);
/* The Boss title card (R32.5): called by the loop on a frame of gameplay while boss_seen & BS_CARD is set. Draws the text BR_CARD of the Boss with the Player frozen, calls boss_frame every frame until
 * boss_timer has run out (it clears BS_CARD), then draws the Room back and leaves the frozen state. */
void message_card(void);
#if (defined(GAME) && !defined(IN_BANK8)) || (!defined(GAME) && !defined(IN_BANK4))
#pragma wrapped-call(pop)
#endif
#ifdef POPUP
/* Task 15A.2: the Ability or key item message of a game ROM that links the Message_Popup (popup.c, code bank 7; item.c calls it in place of message_ability): the text of Ability `ability` as a popup over the
 * visible Room for MSG_SCREEN_FRAMES frames once it is drawn, the Player frozen (R22.8) and given its state back afterwards (R22.10), the Room restored cell by cell. Nothing happens for an Ability without a text. */
#ifndef IN_BANK7
#pragma wrapped-call(push, call_bank, 7)
#endif
void __fastcall__ popup_ability(unsigned char ability);
/* Task 15A.3: the Boss title card as a popup (game.c and tour.c call it in place of message_card): the text BR_CARD over the Room with the Player frozen, boss_frame each frame after the draw until boss_timer has run out, the Room restored. */
void popup_card(void);
#ifndef IN_BANK7
#pragma wrapped-call(pop)
#endif
#endif
#endif
