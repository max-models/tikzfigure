"""Find the spies that look at something their spy scope does not have."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from typing import Any

from tikzfigure.core.coordinate import Coordinate, TikzCoordinate
from tikzfigure.core.node import Node
from tikzfigure.core.references import names_in_position
from tikzfigure.core.scope import Scope
from tikzfigure.core.spy import Spy

_SPY_OPTION = re.compile(r"spy\s+(?:scope|using)")


def _nodes(items: Iterable[Any]) -> Iterator[Node]:
    for item in items:
        if isinstance(item, Node):
            yield item
        yield from _nodes(getattr(item, "items", None) or [])


def _spies(
    items: Iterable[Any], spy_styles: set[str], scope: Scope | None = None
) -> Iterator[tuple[Spy, Scope]]:
    """The spies in a spy scope of their own, with the innermost one."""
    for item in items:
        inner = scope
        if isinstance(item, Scope):
            options = item.tikz_options()
            names = {name.strip() for name in options.split(",")}
            if _SPY_OPTION.search(options) or names & spy_styles:
                inner = item
        if isinstance(item, Spy) and scope is not None:
            yield item, scope
        yield from _spies(getattr(item, "items", None) or [], spy_styles, inner)


def _is_at(node: Node, target: Any) -> bool:
    """Whether a spy at *target* looks at *node*: the object, its name or its place."""
    if isinstance(target, (Node, Coordinate)):
        return target is node or (bool(target.label) and target.label == node.label)
    if isinstance(target, str):
        names = names_in_position(target)
        return bool(node.label) and (
            node.label in names
            or node.label in [name.rpartition(".")[0] for name in names]
        )
    place = target if isinstance(target, TikzCoordinate) else TikzCoordinate(target)
    return node.coordinate is not None and (
        (node.x, node.y, node.z) == (place.x, place.y, place.z)
    )


def unseen_targets(
    items: Iterable[Any], styles: Iterable[dict[str, Any]]
) -> list[tuple[Spy, Node]]:
    """The spies that look at a node outside of their spy scope, with that node.

    TikZ copies only what is drawn in the innermost spy scope.

    Args:
        items: What the figure draws.
        styles: Its named styles, which can make a scope a spy scope.
    """
    items = list(items)
    spy_styles = {
        style["name"]
        for style in styles
        if _SPY_OPTION.search(f"{style['options']} {style['kwargs']}")
    }
    found = []
    for spy, scope in _spies(items, spy_styles):
        inside = {id(node) for node in _nodes(scope.items)}
        found += [
            (spy, node)
            for node in _nodes(items)
            if id(node) not in inside and _is_at(node, spy.on)
        ]
    return found
