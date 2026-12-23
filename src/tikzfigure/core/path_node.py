"""Nodes on a path: ``\\draw (0,0) node foreach \\x in {1,2} at (\\x,0) {\\x};``."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from typing import Any

from tikzfigure.core.coordinate import Coordinate, TikzCoordinate
from tikzfigure.core.node import Node
from tikzfigure.core.serialization import plain_value
from tikzfigure.math import Expr
from tikzfigure.options import normalize_options
from tikzfigure.units import TikzDimension

# the keys of a node that are not TikZ options
_STRUCTURE = {"connector", "content", "options", "at", "foreach"}


def compact_range(values: Sequence[Any]) -> list[Any]:
    """The values of a range as ``start, next, ..., last``."""
    if len(values) < 3:
        return list(values)
    return [values[0], values[1], "...", values[-1]]


def _format(value: object, output_unit: str | None) -> str:
    if isinstance(value, TikzDimension) and output_unit is not None:
        return str(value.to(output_unit))
    return str(value)


def _plain(value: Any) -> Any:
    """Turn expressions into text, which can be saved."""
    value = plain_value(value)
    if type(value) in (int, float, str) or isinstance(value, TikzDimension):
        return value
    return str(value)


def _position(at: Any) -> str | tuple[Any, ...]:
    if isinstance(at, (Node, Coordinate)):
        if not at.label:
            raise ValueError("The position of a node on a path needs a label.")
        return f"({at.label})"
    if isinstance(at, str) and at.strip():
        return at if at.startswith("(") else f"({at})"
    if not isinstance(at, (TikzCoordinate, tuple, list)):
        raise ValueError(f"{at!r} is no position of a node on a path.")
    point = at if isinstance(at, TikzCoordinate) else TikzCoordinate(tuple(at))
    return tuple(_plain(v) for v in point.coordinate)


def _loop_values(variable: str, values: Iterable[Any]) -> list[Any]:
    if not re.fullmatch("[A-Za-z]+", variable):
        raise ValueError(
            f"A foreach variable is a name of letters, without a backslash, "
            f"not {variable!r}."
        )
    if isinstance(values, (str, Mapping)) or not isinstance(values, Iterable):
        raise TypeError(f"The values of the foreach variable {variable!r} are a list.")
    items = compact_range(values) if isinstance(values, range) else list(values)
    if not items:
        raise ValueError(f"The foreach variable {variable!r} has no values.")
    return [_plain(value) for value in items]


def _normalize_node(spec: Any) -> Any:
    if not isinstance(spec, Mapping):
        return spec
    node = {k: str(v) if isinstance(v, Expr) else v for k, v in spec.items()}
    if node.get("at") is not None:
        node["at"] = _position(node["at"])
    if node.get("foreach") is not None:
        if not isinstance(node["foreach"], Mapping) or not node["foreach"]:
            raise ValueError("foreach needs a variable, as in {'x': [1, 2, 3]}.")
        node["foreach"] = {
            variable: _loop_values(variable, values)
            for variable, values in node["foreach"].items()
        }
    return node


def normalize_segment(segment: Any) -> Any:
    """Check the node of a path segment, and write it in values that can be saved.

    Raises:
        ValueError: If a ``foreach`` has no variable or no values, or a position is
            a node without a label or belongs to a node between two points, where
            TikZ ignores it. If a segment that is no node has a ``foreach``.
    """
    if not isinstance(segment, Mapping):
        return segment
    if segment.get("connector") == "node":
        return _normalize_node(segment)
    if "foreach" in segment:
        raise ValueError("foreach belongs to a node of a path, not to a segment.")
    if "node" in segment:
        spec = segment["node"]
        if isinstance(spec, Mapping) and spec.get("at") is not None:
            raise ValueError(
                "A node between two points has no position of its own ('at'). Make it "
                "a segment, {'connector': 'node', 'at': ...}, after a point."
            )
        return {**segment, "node": _normalize_node(spec)}
    return segment


def path_nodes(segments: Iterable[Any]) -> Iterator[Mapping[str, Any]]:
    """The nodes in the segments of a path that are given as dictionaries."""
    for segment in segments:
        if isinstance(segment, Mapping):
            is_node = segment.get("connector") == "node"
            spec = segment if is_node else segment.get("node")
            if isinstance(spec, Mapping):
                yield spec


def path_node_options(spec: Mapping[str, Any], output_unit: str | None = None) -> str:
    """The TikZ options of a node on a path."""
    flags = [_format(o, output_unit) for o in normalize_options(spec.get("options"))]
    values = []
    for key, value in spec.items():
        if key in _STRUCTURE:
            continue
        name = key.replace("_", " ")
        if value is True:
            flags.append(name)
        else:
            values.append(f"{name}={_format(value, output_unit)}")
    return ", ".join(flags + values)


def _format_loop_value(value: Any) -> str:
    from tikzfigure.parser.syntax import unbrace_component

    text = str(value).strip()
    in_braces = unbrace_component(text) != text
    # a comma would end the value, and an empty one would be no value
    return f"{{{text}}}" if not text or ("," in text and not in_braces) else text


def format_loop_values(values: Iterable[Any]) -> str:
    """The values of a ``foreach`` of a node, as in ``{1,2,...,5}``."""
    return ",".join(map(_format_loop_value, values))


def _format_position(
    at: str | Iterable[Any], output_unit: str | None, in_loop: bool
) -> str:
    if isinstance(at, str):
        # foreach reads a position up to the first closing bracket
        return f"{{{at}}}" if in_loop and ")" in at[:-1] else at
    components = [_format(value, output_unit) for value in at]
    # a bracket or comma would end the component
    braced = [f"{{{c}}}" if re.search(r"[(),]", c) else c for c in components]
    return f"({', '.join(braced)})"


def format_path_node(
    spec: Mapping[str, Any] | str, output_unit: str | None = None
) -> str:
    """Write a node on a path as TikZ code.

    Args:
        spec: The text after ``node``, such as ``"[above] {text}"``, or a dictionary
            with the ``"content"``, the position ``"at"``, the loops ``"foreach"``,
            the flag-style ``"options"`` and other TikZ options.
        output_unit: Unit to convert the lengths to.

    Returns:
        For example ``node foreach \\x in {1,2} [red] at (\\x, 0) {\\x}``.
    """
    if isinstance(spec, str):
        return f"node{spec}"
    code = "node"
    for variable, values in (spec.get("foreach") or {}).items():
        code += f" foreach \\{variable} in {{{format_loop_values(values)}}}"
    if options := path_node_options(spec, output_unit):
        code += f" [{options}]" if spec.get("foreach") else f"[{options}]"
    if spec.get("at") is not None:
        in_loop = bool(spec.get("foreach"))
        code += f" at {_format_position(spec['at'], output_unit, in_loop)}"
    return f"{code} {{{spec.get('content', '')}}}"
