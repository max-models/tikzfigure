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
#: A comment, with the line end and the indentation that TeX leaves out after it.
_COMMENT = re.compile(r"(?<!\\)((?:\\\\)*)%[^\n]*(?:\n[ \t]*)?")
#: The start of the definition of a style or another key, also the old way.
_STYLE = re.compile(
    r"(?P<name>[^{}\[\],/=]+)/\.(?P<handler>[^{}=,]*)=\s*"
    r"|\\tikzstyle\s*\{?(?P<old_name>[^{}=+]+)\}?\s*\+?=\s*"
)
_TRANSFORMATION = re.compile(r"shift|scale|rotate|slant|cm=|\b[xyz]=|transform")

#: The transformations of the scopes around an item. Only places in the same frame
#: can be compared.
Frame = tuple[str, ...]


def _group_end(text: str, start: int) -> int:
    """The end of the group in braces or brackets at ``start``, or of an option."""
    depth = 0
    for place in re.compile(r"\\.|[{}\[\],]", re.DOTALL).finditer(text, start):
        if place[0] in "{[":
            depth += 1
        elif place[0] in "}]":
            depth -= 1
            if depth <= 0:
                return place.end() if depth == 0 else place.start()
        elif place[0] == "," and depth == 0:
            return place.start()
    return len(text)


def _split_styles(text: str) -> tuple[str, list[tuple[str, str]]]:
    """TikZ code without its definitions of styles, and these by name."""
    text = _COMMENT.sub(r"\1", text)
    rest, styles, end = "", [], 0
    while match := _STYLE.search(text, end):
        rest += text[end : match.start()]
        start, end = match.end(), _group_end(text, match.end())
        if "args" in (match["handler"] or "") and text[end : end + 1] == "{":
            # the first group is the pattern or the number of the arguments
            start, end = end, _group_end(text, end)
        styles.append(((match["name"] or match["old_name"]).strip(), text[start:end]))
    return rest + text[end:], styles


def opens_spy_scope(options: str, around: str = "", setup: str = "") -> bool:
    """Whether TikZ options make a scope one whose spies copy what is in it.

    Args:
        options: The options of the scope, which can use and define styles.
        around: The options of the picture, which can define the styles it uses.
        setup: The code before the picture, which can do so too. What cannot be read
            there, such as an option in a macro, counts as used.
    """
    used, styles = _split_styles(options)
    unread, defined = _split_styles(setup)
    if _SPY_OPTION.search(unread):
        return True
    styles += _split_styles(around)[1] + defined
    used += ",every scope"
    while not _SPY_OPTION.search(used):
        found = [
            style
            for style in styles
            if re.search(rf"(?:^|[,{{=/])\s*{re.escape(style[0])}\s*(?:$|[,}}=])", used)
        ]
        if not found:
            return False
        styles = [style for style in styles if style not in found]
        used = ",".join([used, *(body for _, body in found)])
    return True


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
    own_labels = {node.label for node, _ in _nodes(items)}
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
        found += [
            (spy, node)
            for node in others
            if node.label not in own_labels and _is_named(node, spy.on)
        ]
    return found
