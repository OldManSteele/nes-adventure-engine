"""Schema loading and per-file validation (task 6.3; R3.2, R3.6, R4.1, R4.2, R7.5 to R7.8; design 2.2, 6.5).

A Schema is a YAML file in `engine/schema/` named `<file type>.schema.yaml` (R3.6). It describes one Game_Config file type:
the fields, their types and ranges, the defaults, which fields name another definition (`ref`), which fields define a
name (`define`), and the parameter tables of the Archetypes (R7.6). The Schema language is documented in
`engine/schema/README.md`. This module reads the Schemas and checks one parsed config file against its Schema. Every
problem becomes a Config_Error `file:line: field.path: expected ..., found ...` (R4.2) and the check goes on, so one run
reports all of them (R4.10). A valid file comes back as a normalized copy with every default applied (R7.8).

Names that other files must provide (`ref`) and names that this file provides (`define`) are only collected here. The
resolution across files (unknown identifier, duplicate identifier) is in `validate.py`."""

from __future__ import annotations

import copy
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .diagnostics import MISSING, ErrorList, LDict, LList, describe
from .spike import ENGINE, BuildError
from .yamlload import load_yaml

SCHEMA_DIR = ENGINE / "schema"
SCHEMA_SUFFIX = ".schema.yaml"
BAD = object()          # a value that failed its check (the error is already in the list)
SCALARS = ("str", "int", "number", "bool")


# ------------------------------------------------------------------------------------------------ loading the Schemas

@dataclass
class Schema:
    stem: str                                   # "enemies": applies to config/enemies.yaml
    split: bool                                 # True: also config/enemies.<anything>.yaml (the lists of all files add up)
    description: str
    root: dict                                  # the expanded spec of the whole file
    tables: dict[str, dict]                     # name -> {archetype name -> entry}
    builtins: dict[str, dict]                   # kind -> {names: [...], custom: "text"}
    kinds: dict[str, str]                       # kind -> label used in messages

    @property
    def file_name(self) -> str:
        return f"{self.stem}.yaml"


class SchemaSet:
    """All Schemas of the Engine, with `use` references already expanded."""

    def __init__(self, raw: dict[str, LDict]):
        self._raw = raw
        self.schemas: dict[str, Schema] = {}
        for stem in sorted(raw):
            self.schemas[stem] = self._build(stem)
        self.kind_home: dict[str, str] = {}
        for stem, schema in self.schemas.items():
            for kind in _defined_kinds(schema.root):
                self.kind_home.setdefault(kind, schema.file_name)
        self.kind_label: dict[str, str] = {}
        for schema in self.schemas.values():
            self.kind_label.update(schema.kinds)
        self.builtins: dict[str, dict] = {}
        for schema in self.schemas.values():
            self.builtins.update(schema.builtins)

    # -- expansion
    def _find(self, ref: str, stem: str, section: str) -> tuple[str, Any]:
        if "#" in ref:
            stem, ref = ref.split("#", 1)
        if stem not in self._raw:
            raise BuildError("schema", f"Schema reference '{ref}': no Schema file for '{stem}'")
        part = self._raw[stem].get(section) or {}
        if ref not in part:
            raise BuildError("schema", f"Schema {stem}: '{ref}' is not in '{section}'")
        return stem, part[ref]

    def _expand(self, spec: Any, stem: str, depth: int = 0) -> dict:
        if depth > 30:
            raise BuildError("schema", f"Schema {stem}: 'use' references nest too deep (a cycle?)")
        spec = dict(spec)
        if "use" in spec:
            base_stem, base = self._find(spec.pop("use"), stem, "defs")
            merged = self._expand(base, base_stem, depth + 1)
            own = self._expand_children(spec, stem, depth + 1)
            for key, value in own.items():
                if key == "fields" and "fields" in merged:
                    merged["fields"] = {**merged["fields"], **value}
                else:
                    merged[key] = value
            return merged
        return self._expand_children(spec, stem, depth + 1)

    def _expand_children(self, spec: dict, stem: str, depth: int) -> dict:
        if "fields" in spec:
            spec["fields"] = {k: self._expand(v, stem, depth) for k, v in spec["fields"].items()}
        for key in ("items", "values"):
            if key in spec:
                spec[key] = self._expand(spec[key], stem, depth)
        return spec

    def table(self, ref: str, stem: str) -> dict:
        """The parameter table `ref` (`name` or `file#name`), every entry expanded."""
        table_stem, raw = self._find(ref, stem, "tables")
        return {name: self._expand_children(dict(entry), table_stem, 0) for name, entry in raw.items()}

    def _build(self, stem: str) -> Schema:
        raw = self._raw[stem]
        if raw.get("schema") != stem:
            raise BuildError("schema", f"{stem}{SCHEMA_SUFFIX}: the field 'schema' must be '{stem}'")
        if not isinstance(raw.get("root"), dict):
            raise BuildError("schema", f"{stem}{SCHEMA_SUFFIX}: the field 'root' must be a mapping")
        root = self._expand(raw["root"], stem)
        tables = {name: self.table(name, stem) for name in (raw.get("tables") or {})}
        builtins: dict[str, dict] = {}
        for kind, info in (raw.get("builtins") or {}).items():
            names = list(info["names"]) if "names" in info else list(self.table(info["table"], stem))
            builtins[kind] = {"names": names, "custom": info.get("custom", ""), "reserved": {int(i): str(n) for n, i in (info.get("reserved") or {}).items()}}
        return Schema(stem, bool(raw.get("split", False)), str(raw.get("description", "")), root, tables, builtins,
                      dict(raw.get("kinds") or {}))

    def table_for(self, ref: str, stem: str) -> dict:
        if "#" in ref:
            stem, name = ref.split("#", 1)
        else:
            name = ref
        return self.schemas[stem].tables[name]


def _defined_kinds(spec: Any) -> set[str]:
    out: set[str] = set()
    if not isinstance(spec, dict):
        return out
    d = spec.get("define")
    if isinstance(d, str):
        out.add(d)
    elif isinstance(d, list):
        out.update(d)
    dk = spec.get("define_key")
    if isinstance(dk, dict):
        out.add(dk["kind"])
    if "define_keys" in spec:
        out.add(spec["define_keys"])
    for child in (spec.get("fields") or {}).values():
        out |= _defined_kinds(child)
    for key in ("items", "values"):
        if key in spec:
            out |= _defined_kinds(spec[key])
    return out


_cache: dict[Path, SchemaSet] = {}


def load_schemas(directory: Path | None = None) -> SchemaSet:
    """Read every `<type>.schema.yaml` of `engine/schema/`. A broken Schema is an Engine bug, so it stops the build."""
    directory = Path(directory) if directory is not None else SCHEMA_DIR
    if directory in _cache:
        return _cache[directory]
    raw: dict[str, LDict] = {}
    errors = ErrorList()
    for path in sorted(directory.glob(f"*{SCHEMA_SUFFIX}")):
        data = load_yaml(path, directory, errors)
        if data is not None:
            raw[path.name[: -len(SCHEMA_SUFFIX)]] = data
    if errors.items:
        raise BuildError("schema", "\n".join(e.format() for e in errors.items))
    result = SchemaSet(raw)
    _cache[directory] = result
    return result


# ------------------------------------------------------------------------------------------------ collected names

@dataclass
class DefEntry:
    """A name that a file defines (`define`)."""
    kinds: tuple[str, ...]
    name: Any
    file: str
    line: int
    path: str
    label: str = ""


@dataclass
class RefEntry:
    """A name that a file uses (`ref`); it must be defined somewhere."""
    file: str
    line: int
    path: str
    kind: str
    value: Any


@dataclass
class Collected:
    defs: list[DefEntry] = field(default_factory=list)
    refs: list[RefEntry] = field(default_factory=list)


# ------------------------------------------------------------------------------------------------ the checker

def _number_text(x: Any) -> str:
    return repr(x) if isinstance(x, float) else str(x)


def expected_for(spec: dict) -> str:
    """The `expected` text of a scalar or list spec."""
    if "expect" in spec:
        return spec["expect"]
    t = spec["type"]
    lo, hi = spec.get("min"), spec.get("max")
    if t == "str":
        if "choices" in spec:
            return "one of " + ", ".join(str(c) for c in spec["choices"])
        if spec.get("nonempty"):
            return "a non-empty string" + (f" of at most {spec['max_len']} characters" if "max_len" in spec else "")
        return "a string"
    if t in ("int", "number"):
        noun = "an integer" if t == "int" else "a number"
        if "choices" in spec:
            text = "one of " + ", ".join(str(c) for c in spec["choices"])
        elif lo is not None and hi is not None:
            text = f"{noun} from {_number_text(lo)} to {_number_text(hi)}"
        elif lo is not None:
            text = f"{noun} of {_number_text(lo)} or more"
        elif hi is not None:
            text = f"{noun} of {_number_text(hi)} or less"
        else:
            text = noun
        if spec.get("multiple_of"):
            text += " that is a multiple of 1/256"
        if spec.get("allow"):
            text += " or " + ", ".join(spec["allow"])
        return text
    if t == "bool":
        return "true or false"
    if t == "list":
        if "size" in spec:
            return f"a list of {spec['size']} entries"
        mn, mx = spec.get("min_items"), spec.get("max_items")
        if mn is not None and mx is not None:
            return f"a list of {mn} to {mx} entries"
        if mn is not None:
            return f"a list of {mn} or more entries"
        if mx is not None:
            return f"a list of at most {mx} entries"
        return "a list"
    if t == "map":
        return "a mapping"
    return "a mapping"


class Validator:
    """Checks parsed config files against Schemas. One Validator can check many files."""

    def __init__(self, schemas: SchemaSet, errors: ErrorList, collected: Collected):
        self.schemas = schemas
        self.errors = errors
        self.collected = collected
        self.shown = ""
        self.stem = ""

    # -- helpers
    def err(self, line: int, path: str, expected: str, found: Any = MISSING) -> None:
        self.errors.add(self.shown, line, path, expected, found)

    def err_text(self, line: int, path: str, expected: str, found_text: str) -> None:
        self.errors.add_text(self.shown, line, path, expected, found_text)

    def validate_file(self, schema: Schema, shown: str, data: LDict) -> LDict | None:
        """Check one file. Returns the normalized data (defaults applied) or None if the file has a Config_Error."""
        self.shown = shown
        self.stem = schema.stem
        result = self._mapping(schema.root, data, data.line, "")
        return None if result is BAD else result

    # -- dispatch
    def _value(self, spec: dict, value: Any, line: int, path: str, record: dict | None = None) -> Any:
        t = spec["type"]
        if t == "str":
            return self._str(spec, value, line, path)
        if t == "int":
            return self._int(spec, value, line, path)
        if t == "number":
            return self._number(spec, value, line, path)
        if t == "bool":
            return self._bool(spec, value, line, path)
        if t == "list":
            return self._list(spec, value, line, path)
        if t == "map":
            return self._map(spec, value, line, path)
        if t == "mapping":
            return self._mapping(spec, value, line, path)
        raise BuildError("schema", f"{self.stem}: unknown field type '{t}' at {path or '(top level)'}")

    # -- scalars
    def _collect(self, spec: dict, value: Any, line: int, path: str) -> None:
        d = spec.get("define")
        if d is not None:
            kinds = (d,) if isinstance(d, str) else tuple(d)
            self.collected.defs.append(DefEntry(kinds, value, self.shown, line, path, spec.get("define_label", "")))
        r = spec.get("ref")
        if r is not None:
            self.collected.refs.append(RefEntry(self.shown, line, path, r, value))

    def _str(self, spec: dict, value: Any, line: int, path: str) -> Any:
        ok = isinstance(value, str)
        if ok and spec.get("nonempty") and value == "":
            ok = False
        if ok and "choices" in spec and value not in spec["choices"]:
            ok = False
        if ok and "pattern" in spec and not re.fullmatch(spec["pattern"], value):
            ok = False
        if ok and "max_len" in spec and len(value) > spec["max_len"]:
            ok = False
        if not ok:
            self.err(line, path, expected_for(spec), value)
            return BAD
        self._collect(spec, value, line, path)
        return value

    def _int(self, spec: dict, value: Any, line: int, path: str) -> Any:
        if isinstance(value, str) and value in spec.get("allow", ()):
            return value
        ok = isinstance(value, int) and not isinstance(value, bool)
        if ok and "choices" in spec and value not in spec["choices"]:
            ok = False
        if ok and ((spec.get("min") is not None and value < spec["min"]) or (spec.get("max") is not None and value > spec["max"])):
            ok = False
        if not ok:
            self.err(line, path, expected_for(spec), value)
            return BAD
        self._collect(spec, value, line, path)
        return value

    def _number(self, spec: dict, value: Any, line: int, path: str) -> Any:
        ok = isinstance(value, (int, float)) and not isinstance(value, bool)
        if ok and isinstance(value, float) and not math.isfinite(value):
            ok = False
        if ok and ((spec.get("min") is not None and value < spec["min"]) or (spec.get("max") is not None and value > spec["max"])):
            ok = False
        if ok and spec.get("multiple_of") and not float(value * 256).is_integer():
            ok = False
        if not ok:
            self.err(line, path, expected_for(spec), value)
            return BAD
        return value

    def _bool(self, spec: dict, value: Any, line: int, path: str) -> Any:
        if not isinstance(value, bool):
            self.err(line, path, expected_for(spec), value)
            return BAD
        return value

    # -- list
    @staticmethod
    def _label(spec: dict, item: Any, index: int) -> str:
        key = spec.get("label")
        if key and isinstance(item, dict) and isinstance(item.get(key), str) and item[key] != "":
            return item[key]
        return str(index)

    def _list(self, spec: dict, value: Any, line: int, path: str) -> Any:
        if not isinstance(value, list):
            self.err(line, path, expected_for(spec), value)
            return BAD
        n = len(value)
        out = LList()
        out.line = line
        ok = True
        size_wrong = ("size" in spec and n != spec["size"]) or n < spec.get("min_items", 0) or n > spec.get("max_items", 1 << 30)
        if size_wrong:
            self.err_text(out.line, path, expected_for(spec), f"{n} entr{'y' if n == 1 else 'ies'}")
            ok = False
        item_spec = spec.get("items")
        lines = getattr(value, "item_lines", [])
        seen: dict[str, dict[Any, int]] = {}
        for i, item in enumerate(value):
            item_line = lines[i] if i < len(lines) else out.line
            label = self._label(spec, item, i)
            item_path = f"{path}[{label}]"
            if item_spec is None:
                out.append(item)
                out.item_lines.append(item_line)
                continue
            result = self._value(item_spec, item, item_line, item_path)
            if result is BAD:
                ok = False
                continue
            for ukey in spec.get("unique", ()):
                if isinstance(result, dict) and ukey in result:
                    first = seen.setdefault(ukey, {})
                    if result[ukey] in first:
                        self.err_text(result.key_lines.get(ukey, item_line), f"{item_path}.{ukey}",
                                      f"{'an' if ukey[:1] in 'aeiou' else 'a'} {ukey} that appears once in this list",
                                      f"{describe(result[ukey])} again (first at line {first[result[ukey]]})")
                        ok = False
                    else:
                        first[result[ukey]] = result.key_lines.get(ukey, item_line)
            out.append(result)
            out.item_lines.append(item_line)
        must = spec.get("must_have")
        if must and item_spec is not None and ok:
            if not any(isinstance(r, dict) and r.get(must["field"]) == must["value"] for r in out):
                self.err_text(out.line, path, must["expected"], f"{n} entr{'y' if n == 1 else 'ies'}, none with {must['field']} {must['value']}")
                ok = False
        return out if ok else BAD

    # -- free-key mapping
    def _map(self, spec: dict, value: Any, line: int, path: str) -> Any:
        if not isinstance(value, dict):
            self.err(line, path, expected_for(spec), value)
            return BAD
        out = LDict()
        out.line = line
        ok = True
        key_lines = getattr(value, "key_lines", {})
        for key in value:
            kline = key_lines.get(key, out.line)
            kpath = f"{path}.{key}" if path else str(key)
            if "key_pattern" in spec and not re.fullmatch(spec["key_pattern"], str(key)):
                self.err(kline, kpath, spec.get("key_expect", "a key that matches " + spec["key_pattern"]), key)
                ok = False
                continue
            if "keys_ref" in spec:
                self.collected.refs.append(RefEntry(self.shown, kline, kpath, spec["keys_ref"], key))
            if "define_keys" in spec:
                self.collected.defs.append(DefEntry((spec["define_keys"],), key, self.shown, kline, kpath))
            result = self._value(spec["values"], value[key], kline, kpath)
            if result is BAD:
                ok = False
                continue
            out[key] = result
            out.key_lines[key] = kline
        return out if ok else BAD

    # -- record
    def _condition_holds(self, cond: dict, raw: dict, fields: dict, failed: set) -> bool | None:
        """True or False, or None when a controlling field is wrong (already reported): then no second error is made."""
        for key, allowed in cond.items():
            if key in failed:
                return None
            current = raw[key] if key in raw else fields.get(key, {}).get("default")
            if current not in allowed:
                return False
        return True

    def _mapping(self, spec: dict, value: Any, line: int, path: str) -> Any:
        if not isinstance(value, dict):
            self.err(line, path, expected_for(spec), value)
            return BAD
        fields: dict = spec.get("fields", {})
        out = LDict()
        out.line = line
        key_lines = getattr(value, "key_lines", {})
        ok = True
        failed: set[str] = set()
        for key in value:
            if key not in fields:
                names = ", ".join(fields)
                text = spec.get("unknown_text", "a field that this record declares ({names})").format(names=names or "none")
                self.err_text(key_lines.get(key, out.line), f"{path}.{key}" if path else str(key), text, f'the key "{key}"')
                ok = False
        deferred: list[tuple[str, dict]] = []
        for key, fspec in fields.items():
            fpath = f"{path}.{key}" if path else key
            cond = fspec.get("when")
            active = True if not cond else self._condition_holds(cond, value, fields, failed)
            if key in value:
                kline = key_lines.get(key, out.line)
                if active is False:
                    self.err_text(kline, fpath, self._when_text(key, cond), describe(value[key]))
                    ok = False
                    continue
                if fspec["type"] == "params":
                    deferred.append((key, fspec))
                    continue
                result = self._value(fspec, value[key], kline, fpath)
                if result is BAD:
                    ok = False
                    failed.add(key)
                else:
                    out[key] = result
                    out.key_lines[key] = kline
            elif not active:            # False, or None: the controlling field is wrong, so nothing is required
                continue
            elif fspec["type"] == "params":
                deferred.append((key, fspec))
            elif fspec.get("required"):
                self.err(out.line, fpath, expected_for(fspec), MISSING)
                ok = False
            elif "default" in fspec:
                default = copy.deepcopy(fspec["default"])
                if isinstance(default, dict) and fspec["type"] == "mapping":
                    empty = LDict()
                    empty.line = out.line
                    default = self._mapping(fspec, empty, out.line, fpath)
                    if default is BAD:
                        ok = False
                        continue
                out[key] = default
        for key, fspec in deferred:
            fpath = f"{path}.{key}" if path else key
            result = self._params(fspec, value, out, key, fpath)
            if result is BAD:
                ok = False
            elif result is not None:
                out[key] = result
        for names in spec.get("exactly_one", ()):
            present = [n for n in names if n in value]
            if len(present) != 1:
                self.err_text(out.line, path or "(top level)", "exactly one of " + ", ".join(names),
                              "none of them" if not present else "all of them" if len(present) == len(names) else "more than one")
                ok = False
        if ok:
            dk = spec.get("define_key")
            if dk:
                name = "/".join(str(out[f]) for f in dk["fields"] if f in out)
                self.collected.defs.append(DefEntry((dk["kind"],), name, self.shown, out.line, path, dk.get("label", "")))
            for check in spec.get("checks", ()):
                name, args = (check, {}) if isinstance(check, str) else (check["name"], check)
                CHECKS[name](self, args, value, out, path)
        return out if ok else BAD

    @staticmethod
    def _when_text(key: str, cond: dict) -> str:
        parts = [f"{k} is {' or '.join(str(a) for a in allowed)}" for k, allowed in cond.items()]
        return f"no field '{key}' (it applies only when {' and '.join(parts)})"

    # -- Archetype parameters
    def _params(self, spec: dict, raw: dict, out: LDict, key: str, path: str) -> Any:
        archetype = out.get(spec["by"])
        table = self.schemas.table_for(spec["table"], self.stem)
        entry = table.get(archetype) if isinstance(archetype, str) else None
        if key in raw:
            value, line = raw[key], raw.key_lines.get(key, out.line)
        else:
            value, line = LDict(), out.line
            value.line = out.line
        if entry is None:        # an unknown or custom Archetype: its name is reported by the reference check
            return value if key in raw else None
        sub = {"type": "mapping", "fields": entry.get("fields", {}),
               "unknown_text": f"a parameter that {archetype} declares ({{names}})"}
        return self._mapping(sub, value, line, path)


# ------------------------------------------------------------------------------------------------ record checks

def _table_entry(v: Validator, args: dict, out: LDict) -> dict | None:
    archetype = out.get("archetype")
    if not isinstance(archetype, str):
        return None
    return v.schemas.table_for(args["table"], v.stem).get(archetype)


def check_archetype_rules(v: Validator, args: dict, raw: LDict, out: LDict, path: str) -> None:
    """Rules that tie an Enemy_Archetype to the rest of a record: Movement_Class (R24.2, R24.8), the default
    Hit_Reaction (R26.1), the Enemy_Weapon kind (R24.15) and gravity of a flying Enemy (R24.21)."""
    entry = _table_entry(v, args, out)
    if entry is None:
        return
    archetype = out["archetype"]
    p = (lambda k: f"{path}.{k}" if path else k)
    movement = entry.get("movement")
    if movement and args.get("movement"):         # only an Enemy record has the Movement_Class fields
        if "movement_class" in raw:
            mc = out.get("movement_class")
            if mc is not None and mc not in movement["allowed"]:
                v.err(raw.key_lines.get("movement_class", out.line), p("movement_class"),
                      f"{' or '.join(movement['allowed'])} (the {archetype} archetype allows only that)", mc)
        else:
            out["movement_class"] = movement["default"]
        mc = out.get("movement_class")
        if "solid_collision" not in raw:
            out["solid_collision"] = mc == "grounded"
        if mc == "flying":
            for k in ("gravity", "terminal_fall_velocity"):
                if k in raw:
                    v.err(raw.key_lines.get(k, out.line), p(k), "no value (a flying Enemy has no gravity)", raw[k])
    if "hit_reaction" in out and "hit_reaction" not in raw and "hit_reaction_default" in entry:
        out["hit_reaction"] = entry["hit_reaction_default"]
    rule = entry.get("weapon")
    weapon = out.get("weapon")
    if rule == "ranged_required":
        if not isinstance(weapon, dict) or weapon.get("kind") != "ranged":
            found = "missing" if weapon is None else f"a {weapon.get('kind')} weapon"
            v.err_text(raw.key_lines.get("weapon", out.line), p("weapon"),
                       f"a weapon of kind ranged (the {archetype} archetype requires one)", found)
    elif rule == "not_ranged":
        if isinstance(weapon, dict) and weapon.get("kind") == "ranged":
            v.err_text(raw.key_lines.get("weapon", out.line), p("weapon"),
                       f"no weapon or a melee weapon (the {archetype} archetype accepts no ranged weapon)", "a ranged weapon")


def check_sprite_frames(v: Validator, args: dict, raw: LDict, out: LDict, path: str) -> None:
    """Each Animation step names a frame that the Sprite_Definition has (R3.10)."""
    frames = out.get("frames")
    if not isinstance(frames, int):
        return
    for anim in out.get("animations", ()):
        apath = f"{path}.animations[{anim.get('name')}]"
        for j, step in enumerate(anim.get("steps", ())):
            if step["frame"] >= frames:
                v.err_text(step.key_lines.get("frame", anim.line), f"{apath}.steps[{j}].frame",
                           f"a frame index from 0 to {frames - 1} (this Sprite_Definition has {frames} frames)", str(step["frame"]))


def check_special_item(v: Validator, args: dict, raw: LDict, out: LDict, path: str) -> None:
    """The starting Item_Ammo is at most the Item_Ammo maximum (R23.1)."""
    mx, start = out.get("item_ammo_max"), out.get("item_ammo_start")
    if isinstance(start, int) and isinstance(mx, int) and start > mx:
        v.err(out.key_lines.get("item_ammo_start", out.line), f"{path}.item_ammo_start", f"an integer from 0 to {mx} (item_ammo_max)", start)
    if "item_ammo_start" in raw and "item_ammo_max" not in raw:
        v.err_text(raw.key_lines["item_ammo_start"], f"{path}.item_ammo_start", "no value (a Special_Item with no item_ammo_max has infinite ammo)",
                   describe(raw["item_ammo_start"]))
    check_light_spell(v, args, raw, out, path)


def check_light_spell(v: Validator, args: dict, raw: LDict, out: LDict, path: str) -> None:
    """The utility archetype `light` and `light_frames` go together (task 28.5, R58.3)."""
    util = out.get("utility")
    arch = util.get("archetype") if isinstance(util, dict) else None
    if arch == "light" and "light_frames" not in raw:
        v.err_text(out.key_lines.get("utility", out.line), f"{path}.light_frames", "a light_frames from 1 to 255 (the utility archetype light turns the Player's Light on for that many frames)", "missing")
    if arch == "grapple" and "light_frames" in raw:
        v.err_text(raw.key_lines["light_frames"], f"{path}.light_frames", "no light_frames (it applies only to the utility archetype light)", describe(raw["light_frames"]))
def check_mana(v: Validator, args: dict, raw: LDict, out: LDict, path: str) -> None:
    """The starting Mana is at most the Mana maximum (R56.1, task 28.6)."""
    mx, start = out.get("max"), out.get("start")
    if isinstance(start, int) and isinstance(mx, int) and start > mx:
        v.err(out.key_lines.get("start", out.line), f"{path}.start", f"an integer from 0 to {mx} (max)", start)
def check_temporary_weapon(v: Validator, args: dict, raw: LDict, out: LDict, path: str) -> None:
    """The use limit or time limit of a Temporary_Weapon is at most its maximum (R23.18)."""
    mx = out.get("max")
    for key in ("uses", "seconds"):
        val = out.get(key)
        if isinstance(val, int) and isinstance(mx, int) and val > mx:
            v.err(raw.key_lines.get(key, out.line), f"{path}.{key}", f"an integer from 1 to {mx} (max)", val)
def check_projectile(v: Validator, args: dict, raw: LDict, out: LDict, path: str) -> None:
    """A detonation fuse is at most the projectile's lifetime (R23.40): a longer fuse never detonates."""
    det, lifetime = out.get("detonation"), out.get("lifetime")
    if isinstance(det, dict) and isinstance(lifetime, int) and isinstance(det.get("fuse"), int) and det["fuse"] > lifetime:
        shown = raw.get("detonation")
        line = shown.key_lines.get("fuse", shown.line) if isinstance(shown, LDict) and "fuse" in shown.key_lines else out.line
        v.err_text(line, f"{path}.detonation.fuse", f"a fuse of at most {lifetime} frames (the lifetime of the projectile, R23.40)",
                   f"{det['fuse']} (lifetime {lifetime})")
CHECKS: dict[str, Callable[[Validator, dict, LDict, LDict, str], None]] = {
    "archetype_rules": check_archetype_rules,
    "sprite_frames": check_sprite_frames,
    "special_item": check_special_item,
    "mana": check_mana,
    "temporary_weapon": check_temporary_weapon,
    "projectile": check_projectile,
}
