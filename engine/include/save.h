/* The Save_Slot code of task 13A.4 part B (R52.1 to R52.5, R52.9; design 5.9). Built and linked only with -D FLOW (`build --flow`); code bank 7 (save.c; the --flow ROM maps PRG bank 7 at $8000). The layout is the Build_Tool's (save_record.h, nesbuild/save.py).
 * Only the Save_Record is stored in the PRG-RAM at $6000 (segment SAVE). Never call from the NMI. The title menu and the write points are task 13A.5.
 *   save_read_slot()  checks both Save_Records (a wrong checksum is ignored), keeps the choice of the newer one in a static; returns 1 when a valid record exists, else 0 (NEW GAME only).
 *   save_write()      writes the current RAM state to the older record with the Sequence_Counter plus one: payload first, checksum last; the PRG-RAM is write enabled during the call only. One call, no step.
 *   save_load()       save_read_slot, then (valid) restores the Flag_Bitfield, Ability_Mask, Item_Ammo, maximum Health, Main_Weapon and Respawn_Location; lives = START_LIVES, Health = maximum, no Temporary_Weapon.
 *                     It does not call wpn_new_game with the Starting_State's weapon. Returns 1 when restored, 0 when no valid record (nothing changes).
 *   save_erase()      both records invalid (the slot is zero filled; a zero record has a wrong checksum).
 *   save_probe(op)    the entry of the harness (flow_probe): 0 save_read_slot, 1 save_write, 2 save_load, 3 save_erase; returns the result. */
#ifndef SAVE_H
#define SAVE_H
#include "mmc3.h"
#include "save_points.h"
#ifndef SAVES                                   /* task 15F.4 (R52.11): a flow ROM of a project without `saves: true` has no save.c: no Save_Record exists, so the calls are constants */
#define save_read_slot()    ((unsigned char)0)
#define save_write()        ((void)0)
#define save_load()         ((unsigned char)0)
#define save_erase()        ((void)0)
#define save_request(k)     ((void)0)
#define save_probe(op)      ((unsigned char)0)
#else
#ifndef IN_BANK7
#pragma wrapped-call(push, call_bank, 7)
#endif
unsigned char save_read_slot(void);
void save_write(void);
unsigned char save_load(void);
void save_erase(void);
#ifdef SAVE_FILTER
void save_request(unsigned char k);    /* task 15F.4: the request of flow_frame, filtered by the Save_Points that are off, then save_write */
#endif
unsigned char save_probe(unsigned char op);
#ifndef IN_BANK7
#pragma wrapped-call(pop)
#endif
#endif
#endif
