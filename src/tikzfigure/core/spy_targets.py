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
#: The definition of a style, also the old way.
_STYLE = re.compile(
    r"(?P<name>[^{}\[\],/=]+)/\.(?:append |prefix )?style\s*="
    r"\s*(?:\{(?P<body>(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*)\}|(?P<bare>[^{},]*))"
    r"|\\tikzstyle\s*\{?(?P<old_name>[^{}=+]+)\}?\s*\+?="
    r"\s*\[(?P<old_body>[^\]]*)\]"
)
_TRANSFORMATION = re.compile(r"shift|scale|rotate|slant|cm=|\b[xyz]=|transform")

#: The transformations of the scopes around an item. Only places in the same frame
#: can be compared.
Frame = tuple[str, ...]


def opens_spy_scope(options: str, definitions: str = "") -> bool:
    """Whether TikZ options make a scope one whose spies copy what is in it.

    Args:
        options: The options of the scope, which can use and define styles.
        definitions: TikZ code or options that may define the styles it uses.
    """
    styles: dict[str, str] = {}
    for match in _STYLE.finditer(f"{options},{definitions}"):
        name = (match["name"] or match["old_name"]).strip()
        body = match["body"] or match["bare"] or match["old_body"] or ""
        styles[name] = f"{styles.get(name, '')},{body}"
    used = [_STYLE.sub("", options), "every scope"]
    for text in used:  # grows by the styles that a style uses
        if _SPY_OPTION.search(text):
            return True
        for option in text.split(","):
            used.append(styles.pop(option.partition("=")[0].strip(), ""))
            if not used[-1]:
                used.pop()
    return False


def _inner_frame(item: Any, frame: Frame) -> Frame:
    options = item.tikz_options() if isinstance(item, Scope) else ""
    return (*frame, options) if _TRANSFORMATION.search(options) else frame


def _nodes(items: Iterable[Any], frame: Frame = ()) -> Iterator[tuple[Node, Frame]]:
    for item in items:
        if isinstance(item, Node):
            yield item, frame
        yield from _nodes(getattr(item, "items", None) or [], _inner_frame(item, frame))


def _spies(
    items: Iterable[Any],
    spy_styles: set[str],
    scope: Scope | None = None,
    frame: Frame = (),
) -> Iterator[tuple[Spy, Scope, Frame]]:
    """The spies in a spy scope of their own, with the innermost one."""
    for item in items:
        inner = scope
        if isinstance(item, Scope):
            options = item.tikz_options()
            names = {name.strip() for name in options.split(",")}
            if _SPY_OPTION.search(options) or names & spy_styles:
                inner = item
        if isinstance(item, Spy) and scope is not None:
            yield item, scope, frame
        inside = getattr(item, "items", None) or []
        yield from _spies(inside, spy_styles, inner, _inner_frame(item, frame))


def _component(value: Any) -> float | str:
    """A coordinate as a number if it is one, however it is written."""
    text = str(value).strip(" {}").removesuffix("cm")
    try:
        return float(text)
    except ValueError:
        return text


def _place(target: Any) -> list[float | str] | None:
    """The components of a point, or None for what is no plain point."""
    if isinstance(target, str):
        target = tuple(target.strip().removeprefix("(").removesuffix(")").split(","))
        if len(target) not in (2, 3):
            return None
    point = target if isinstance(target, TikzCoordinate) else TikzCoordinate(target)
    return [_component(v) for v in (point.x, point.y, point.z) if v is not None]


def _is_named(node: Node, target: Any) -> bool:
    """Whether *target* is the node or its name, also with an anchor."""
    if isinstance(target, (Node, Coordinate)):
        return target is node or (bool(target.label) and target.label == node.label)
    if not isinstance(target, str) or not node.label:
        return False
    names = names_in_position(target)
    return node.label in [*names, *(name.rpartition(".")[0] for name in names)]


def _is_at(node: Node, target: Any) -> bool:
    if node.coordinate is None or isinstance(target, (Node, Coordinate)):
        return False
    return _place(node.coordinate) == _place(target)


def unseen_targets(
    items: Iterable[Any],
    styles: Iterable[dict[str, Any]],
    elsewhere: Iterable[Any] = (),
) -> list[tuple[Spy, Node]]:
    """The spies that look at a node outside of their spy scope, with that node.

    TikZ copies only what is drawn in the innermost spy scope.

    Args:
        items: What the figure draws.
        styles: Its named styles, which can make a scope a spy scope.
        elsewhere: What is drawn in other coordinates, so only names can be compared.
    """
    items = list(items)
    others = [node for node, _ in _nodes(elsewhere)]
    spy_styles = {
        style["name"]
        for style in styles
        if _SPY_OPTION.search(f"{style['options']} {style['kwargs']}")
    }
    found = []
    for spy, scope, frame in _spies(items, spy_styles):
        inside = {id(node) for node, _ in _nodes(scope.items)}
        found += [
            (spy, node)
            for node, node_frame in _nodes(items)
            if id(node) not in inside
            and (
                _is_named(node, spy.on)
                or (node_frame == frame and _is_at(node, spy.on))
            )
        ]
        if not any(_is_named(node, spy.on) for node, _ in _nodes(items)):
            found += [(spy, node) for node in others if _is_named(node, spy.on)]
    return found
