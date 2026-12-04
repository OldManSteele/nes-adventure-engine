"""YAML loader with line marks (task 6.2; R3.1, R4.3; design 2.4, 2.5).

`load_yaml` reads one Game_Config file and returns an `LDict` (a dict that knows the line of each key), or None after it
has added Config_Errors. It reports:
- a syntax error with the file and the line (R4.3),
- a file that is not UTF-8 (R3.1),
- a key that appears twice in one mapping (YAML would silently keep the last one),
- a key that is not a string (for example the bare word `on` or `yes`, which YAML 1.1 reads as true),
- a file whose top level is not a mapping.
Safe loading only: no YAML tag can build a Python object."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from .diagnostics import ErrorList, LDict, LList, display_path, read_text

_STR_TAG = "tag:yaml.org,2002:str"
_MERGE_TAG = "tag:yaml.org,2002:merge"


class _Loader(yaml.SafeLoader):
    """SafeLoader that builds LDict and LList."""


def _construct_map(loader: _Loader, node: yaml.MappingNode) -> LDict:
    loader.flatten_mapping(node)
    out = LDict()
    out.line = node.start_mark.line + 1
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=True)
        out[key] = loader.construct_object(value_node, deep=True)
        out.key_lines.setdefault(key, key_node.start_mark.line + 1)
    return out


def _construct_seq(loader: _Loader, node: yaml.SequenceNode) -> LList:
    out = LList()
    out.line = node.start_mark.line + 1
    for item in node.value:
        out.append(loader.construct_object(item, deep=True))
        out.item_lines.append(item.start_mark.line + 1)
    return out


_Loader.add_constructor("tag:yaml.org,2002:map", _construct_map)
_Loader.add_constructor("tag:yaml.org,2002:seq", _construct_seq)


def _walk(node: yaml.Node, path: str, shown: str, errors: ErrorList, stack: set[int]) -> None:
    """Check keys before the data is built: duplicates and non-string keys, with the field path of the mapping."""
    if id(node) in stack:           # an anchor that contains itself
        return
    stack.add(id(node))
    try:
        if isinstance(node, yaml.MappingNode):
            seen: dict[str, int] = {}
            for key_node, value_node in node.value:
                line = key_node.start_mark.line + 1
                if not isinstance(key_node, yaml.ScalarNode):
                    errors.add_text(shown, line, path or "(top level)", "a string key", "a key that is a list or a mapping")
                    continue
                if key_node.tag == _MERGE_TAG:
                    _walk(value_node, path, shown, errors, stack)
                    continue
                if key_node.tag != _STR_TAG:
                    errors.add_text(shown, line, path or "(top level)", "a string key",
                                    f"{key_node.value!r}, which YAML reads as {key_node.tag.rsplit(':', 1)[-1]} (put it in quotes)")
                    continue
                key = key_node.value
                child = f"{path}.{key}" if path else key
                if key in seen:
                    errors.add_text(shown, line, child, "a key that appears once", f"the key again (first at line {seen[key]})")
                else:
                    seen[key] = line
                _walk(value_node, child, shown, errors, stack)
        elif isinstance(node, yaml.SequenceNode):
            for i, item in enumerate(node.value):
                _walk(item, f"{path}[{i}]", shown, errors, stack)
    finally:
        stack.discard(id(node))


def load_yaml_text(text: str, shown: str, errors: ErrorList) -> LDict | None:
    """Parse `text`. `shown` is the file name used in messages."""
    loader = _Loader(text)
    try:
        node = loader.get_single_node()
        if node is None:
            errors.add_text(shown, 1, "(top level)", "a mapping", "an empty file")
            return None
        before = len(errors)
        _walk(node, "", shown, errors, set())
        if len(errors) != before:
            return None
        if not isinstance(node, yaml.MappingNode):
            errors.add_text(shown, node.start_mark.line + 1, "(top level)", "a mapping", _node_kind(node))
            return None
        data: Any = loader.construct_document(node)
        return data
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None) or getattr(e, "context_mark", None)
        line = mark.line + 1 if mark is not None else 1
        problem = getattr(e, "problem", None) or str(e)
        errors.add_text(shown, line, "syntax", "valid YAML", problem)
        return None
    finally:
        loader.dispose()


class _Dumper(yaml.SafeDumper):
    """SafeDumper that writes LDict and LList like a dict and a list, with no anchors."""

    def ignore_aliases(self, data: Any) -> bool:
        return True


_LINE_BREAKS = "\x85\u2028\u2029"       # YAML line breaks that PyYAML's plain and single-quoted styles would turn into spaces


def _represent_str(dumper: yaml.SafeDumper, data: str) -> yaml.ScalarNode:
    style = '"' if any(c in data for c in _LINE_BREAKS) else None
    return dumper.represent_scalar(_STR_TAG, data, style=style)


_Dumper.add_representer(str, _represent_str)
_Dumper.add_multi_representer(dict, lambda d, data: d.represent_mapping("tag:yaml.org,2002:map", list(data.items())))
_Dumper.add_multi_representer(list, lambda d, data: d.represent_sequence("tag:yaml.org,2002:seq", list(data)))


def dump_yaml(data: Any) -> str:
    """Write `data` (the result of `load_yaml_text`) back as YAML text: the round-trip writer (R3.7, design 2.4).

    The text is deterministic: keys keep the order of the mapping, block style, two-space indent, UTF-8 characters
    written as they are, no anchors. A string that YAML would read as another type (`on`, `1.5`, `null`) is quoted, so
    reading the text gives back an equal structure."""
    return yaml.dump(data, Dumper=_Dumper, sort_keys=False, default_flow_style=False, allow_unicode=True, indent=2, width=10**9)


def _node_kind(node: yaml.Node) -> str:
    if isinstance(node, yaml.SequenceNode):
        return "a list"
    return "a single value"


def load_yaml(path: Path, project: Path, errors: ErrorList) -> LDict | None:
    shown = display_path(path, project)
    text = read_text(path, shown, errors)
    if text is None:
        return None
    return load_yaml_text(text, shown, errors)
