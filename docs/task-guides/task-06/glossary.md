# Task 6 glossary
Terms used across tasks are in [../glossary.md](../glossary.md).

| Term | Meaning |
|---|---|
| Archetype settings | The tuning values of one Archetype, written under a `params` key. Each Archetype declares its own, with a range and a default. |
| Build root | The folder that holds all build output. Each game's output goes in a folder named for the game. |
| Checked copy | A copy of a config file after checking, with every default filled in. Later build steps use it. |
| Default | The value a field gets when the designer leaves an optional field out. |
| Definition | A field that creates a name, such as the name of an Enemy. |
| Loader | Code that reads one kind of file: YAML, JSON or Tiled maps. |
| Reference | A field that holds the name of something defined elsewhere, such as an Enemy naming its sprite. |
| Round trip | Reading a file, writing it back and reading it again. Nothing may change. |
| Schema error | The file is valid YAML or JSON, but a field is missing, has the wrong type or is out of range. |
| Split file | A config file kind that can be written in several files whose lists add up, such as one enemies file for each Area. |
| Syntax error | The file is not valid YAML or JSON at all, for example a missing bracket or a tab. |
| Validator | Code that checks what was read: the Schemas, the names, the duplicates and the defaults. |
| YAML | The text format of the config files. Indentation matters. |
