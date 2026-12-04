# Game_Config Schemas

One Schema file for each Game_Config file type (R3.6): `<type>.schema.yaml` describes `config/<type>.yaml`. The Build_Tool
reads these files at the start of every build and checks each config file against its Schema (R4.1). A file type that
the Schema marks `split: true` may also be written as `config/<type>.<anything>.yaml`; the lists of all such files add up.

## Schema file layout

| Key | Meaning |
|---|---|
| `schema` | The file type. Must equal the start of the file name. |
| `split` | `true` if the lists may be split over several files (`enemies.yaml`, `enemies.forest.yaml`). Default `false`. |
| `description` | What the file holds. |
| `kinds` | Kind of name defined here -> the words used in messages. |
| `builtins` | Kind -> the names the Engine provides (`names`, or `table` for the name of an Archetype table) and the words for a custom one (`custom`). |
| `tables` | Archetype parameter tables: Archetype name -> `fields` (and the Archetype rules). |
| `defs` | Named specs that other specs reuse with `use`. |
| `root` | The spec of the whole file. |

## Spec language

A spec is a mapping with a `type`:

| `type` | Keys |
|---|---|
| `str` | `nonempty`, `choices`, `pattern`, `max_len`, `expect` (the words printed after "expected") |
| `int` | `min`, `max`, `choices`, `allow` (extra words such as `screen`) |
| `number` | `min`, `max`, `multiple_of` (the value times 256 is a whole number) |
| `bool` | |
| `list` | `items` (a spec), `min_items`, `max_items`, `size`, `unique` (field names that must differ), `label` (the field whose value names an item in error paths), `must_have` |
| `mapping` | `fields`, `exactly_one` (lists of field names), `checks`, `define_key` |
| `map` | A mapping with free keys: `values`, `key_pattern`, `key_expect`, `keys_ref`, `define_keys` |
| `params` | The parameters of an Archetype: `by` (the field that names the Archetype) and `table` |

Keys that every field spec may have: `required`, `default` (applied when the field is missing), `when` (a mapping of sibling
field to the values it must have; the field is only allowed, and only required, then), `define` (the value is a name that this
file defines, for duplicate detection), `define_label`, `ref` (the value must be a defined name of that kind), `use` (start
from a def; the `fields` of both are merged).

An unknown key in a record is a Config_Error. The names, ranges and defaults are in the Schema files themselves; they are
the reference for the Engine documentation of R1.6 and R7.6.
