"""The range of a 3D axis without a plot.

pgfplots takes the range of an axis from its plots only: with nothing but nodes and
paths it is empty, and pgfplots then draws none of them.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from typing import Any

from tikzfigure.core.coordinate import TikzCoordinate
from tikzfigure.core.loop import Loop
from tikzfigure.core.scope import Scope

Point = tuple[str, str, str]


def _points(item: Any, output_unit: str | None) -> list[Point]:
    """The points that an object is drawn at, without those it only refers to."""
    values: list[Any] = []
    for value in getattr(item, "__dict__", {}).values():
        values.extend(value if isinstance(value, (list, tuple)) else [value])
    points = []
    for value in values:
        if isinstance(value, TikzCoordinate):
            x, y, z = (*value.coordinate, 0)[:3]
            points.append(
                (
                    TikzCoordinate._format_component(x, output_unit),
                    TikzCoordinate._format_component(y, output_unit),
                    TikzCoordinate._format_component(z, output_unit),
                )
            )
    return points


def _corners(points: Iterable[Point]) -> list[Point]:
    """Fewer points with the same range: two for all those that are numbers."""
    numbers: list[tuple[float, float, float]] = []
    others: list[Point] = []
    for point in points:
        try:
            x, y, z = (float(component) for component in point)
        except ValueError:  # an expression, for TeX to work out
            others.append(point)
            continue
        if all(map(math.isfinite, (x, y, z))):
            numbers.append((x, y, z))
    corners: list[Point] = []
    if numbers:
        columns = list(zip(*numbers, strict=True))
        for x, y, z in (map(min, columns), map(max, columns)):
            corners.append((f"{x:.12g}", f"{y:.12g}", f"{z:.12g}"))
    return list(dict.fromkeys(corners + others))


def _plot(points: list[Point]) -> str:
    """An invisible plot, which pgfplots counts for the range."""
    coordinates = " ".join(f"({{{x}}}, {{{y}}}, {{{z}}})" for x, y, z in points)
    return f"\\addplot3[draw=none, forget plot] coordinates {{{coordinates}}};\n"


def _render(items: Iterable[Any], output_unit: str | None) -> str:
    points: list[Point] = []
    loops = ""
    pending = list(items)
    while pending:
        item = pending.pop(0)
        if isinstance(item, Loop):
            body = _render(item.items, output_unit)
            if body:
                loops += item.wrap(body)
        elif isinstance(item, Scope):
            pending.extend(item.items)
        else:
            points.extend(_points(item, output_unit))
    corners = _corners(points)
    return (_plot(corners) if corners else "") + loops


def render_axis_range(items: Iterable[Any], output_unit: str | None = None) -> str:
    """The code that gives an axis without a plot a range with all items in it.

    Args:
        items: The objects in the axis, on any layer.
        output_unit: Unit to convert the lengths to.

    Returns:
        Invisible plots of the points of the items. Without a known point, as with
        raw TikZ code, the range is 0 to 1.
    """
    return _render(items, output_unit) or _plot([("0", "0", "0"), ("1", "1", "1")])
