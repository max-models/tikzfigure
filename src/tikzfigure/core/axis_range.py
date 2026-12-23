"""The range of a 3D axis without a plot.

pgfplots takes the range of an axis from its plots only: with nothing but nodes and
paths it is empty, and pgfplots then draws none of them.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Iterator, Mapping
from typing import Any

from tikzfigure.core.arc import Arc
from tikzfigure.core.circle import Circle
from tikzfigure.core.coordinate import Coordinate, TikzCoordinate
from tikzfigure.core.ellipse import Ellipse
from tikzfigure.core.loop import Loop, foreach
from tikzfigure.core.node import Node
from tikzfigure.core.path import TikzPath
from tikzfigure.core.path_node import format_loop_values, path_nodes
from tikzfigure.core.plot import Plot3D, TikzPlot
from tikzfigure.core.polygon import Polygon
from tikzfigure.core.raw import RawTikz
from tikzfigure.core.scope import Scope
from tikzfigure.core.spy import Spy
from tikzfigure.options import normalize_options
from tikzfigure.units import _TO_PT, TikzDimension

Value = float | str  # a string is an expression, for TeX to work out
Point = tuple[Value, Value, Value]

_LENGTH = re.compile(rf"[\d.]\s*({'|'.join(_TO_PT)})\s*$")
_PLOT_OPTIONS = ("variable", "domain", "samples", "samples_at")


def _value(value: Any, output_unit: str | None = None) -> Value:
    text = TikzCoordinate._format_component(value, output_unit)
    try:
        return float(text)
    except ValueError:
        return text


def _sum(a: Value, b: Value, factor: float = 1) -> Value:
    """``a + factor * b``."""
    if isinstance(a, float) and isinstance(b, float):
        return a + factor * b
    return f"({a})+({factor:.12g})*({b})"


def _point(position: Any, output_unit: str | None) -> Point | None:
    """The point of a position, or None if only TeX knows it."""
    if isinstance(position, (Node, Coordinate)):
        at = position._at if isinstance(position, Coordinate) else None
        position = position._coordinate if at is None else at
    if isinstance(position, str):
        from tikzfigure.parser.lexer import split_top_level
        from tikzfigure.parser.syntax import unbrace_component

        text = position.strip()
        if text.startswith("(") and text.endswith(")"):
            text = text[1:-1]
        text = text.strip().removeprefix("axis cs:")
        if "cs:" in text:  # another coordinate system
            return None
        position = [unbrace_component(part) for part in split_top_level(text)]
    if isinstance(position, TikzCoordinate):
        position = position.coordinate
    if not isinstance(position, (list, tuple)) or len(position) not in (2, 3):
        return None
    x, y, z = (_value(value, output_unit) for value in (*position, 0)[:3])
    return x, y, z


def _is_length(radius: Any) -> bool:
    return isinstance(radius, TikzDimension) or bool(_LENGTH.search(str(radius)))


def _box(center: Point, x_radius: Any, y_radius: Any) -> list[Point]:
    """The corners around an ellipse; a radius with a unit is a length on paper."""
    x, y, z = center
    if _is_length(x_radius) or _is_length(y_radius):
        return [center]
    a, b = _value(x_radius), _value(y_radius)
    return [(_sum(x, a, s), _sum(y, b, s), z) for s in (-1, 1)]


def _arc(
    start: Point, start_angle: Any, end_angle: Any, x_radius: Any, y_radius: Any
) -> tuple[list[Point], Point]:
    """Points with the range of an arc, and its end."""
    if _is_length(x_radius) or _is_length(y_radius):
        return [start], start
    x, y, z = start
    first, last, a, b = map(_value, (start_angle, end_angle, x_radius, y_radius))
    if any(isinstance(value, str) for value in (first, last, a, b)):
        cx = _sum(x, f"({a})*cos({first})", -1)
        cy = _sum(y, f"({b})*sin({first})", -1)
        end = _sum(cx, f"({a})*cos({last})"), _sum(cy, f"({b})*sin({last})"), z
        return _box((cx, cy, z), a, b), end

    begin, stop, width, height = (float(value) for value in (first, last, a, b))

    def at(angle: float) -> Point:
        cos, sin = (
            f(math.radians(angle)) - f(math.radians(begin))
            for f in (math.cos, math.sin)
        )
        return _sum(x, width * cos), _sum(y, height * sin), z

    low, high = sorted((begin, stop))
    quarters = range(math.ceil(low / 90), math.floor(high / 90) + 1)
    turns = [90.0 * quarter for quarter in quarters][:4]
    return [at(angle) for angle in (begin, *turns, stop)], at(stop)


def _arc_arguments(segment: Mapping[str, Any]) -> tuple[Any, Any, Any, Any] | None:
    """The angles and radii of an arc in a path, given as keys or as options."""
    from tikzfigure.parser.syntax import parse_options

    values: dict[str, Any] = {}
    for option in normalize_options(segment.get("options")):
        values.update({o.key: o.value for o in parse_options(str(option)) if o.key})
    values.update({key.replace("_", " "): value for key, value in segment.items()})
    radius = values.get("radius")
    x_radius, y_radius = values.get("x radius", radius), values.get("y radius", radius)
    if x_radius is None or y_radius is None:
        return None
    start = values.get("start angle", 0)
    end = values.get("end angle")
    if end is None:
        end = _sum(_value(start), _value(values.get("delta angle", 0)))
    return start, end, x_radius, y_radius


def _path_points(path: TikzPath, output_unit: str | None) -> Iterator[Point | None]:
    waypoints = [_point(node, output_unit) for node in path.nodes]
    yield from waypoints
    here, following = (waypoints or [None])[0], waypoints[1:]
    for segment in path.segment_options or []:
        connector = segment.get("connector") if isinstance(segment, dict) else None
        if connector == "node":
            continue
        if connector != "arc":
            here = following.pop(0) if following else None
        elif here is not None and (arguments := _arc_arguments(segment)):
            points, here = _arc(here, *arguments)
            yield from points


def _points(item: Any, output_unit: str | None) -> Iterator[Point | None]:
    """The points that an object is drawn at, with None for an unknown one."""
    if isinstance(item, (Circle, Ellipse)):
        center = _point(item.center, output_unit)
        if center is not None:
            is_circle = isinstance(item, Circle)
            x_radius = item.radius if is_circle else item.x_radius
            yield from _box(center, x_radius, x_radius if is_circle else item.y_radius)
    elif isinstance(item, Arc):
        start = _point(item.start, output_unit)
        if start is not None:
            radii = item.radius, item.radius
            yield from _arc(start, item.start_angle, item.end_angle, *radii)[0]
    elif isinstance(item, Polygon):
        yield from (_point(vertex, output_unit) for vertex in item._get_vertices())
    elif isinstance(item, TikzPath):
        yield from _path_points(item, output_unit)
    elif isinstance(item, Spy):
        yield from (_point(position, output_unit) for position in (item.on, item.at))
    elif isinstance(item, (Node, Coordinate)):
        yield _point(item, output_unit)
    else:  # the ends or corners of the other shapes
        for value in getattr(item, "__dict__", {}).values():
            if isinstance(value, TikzCoordinate):
                yield _point(value, output_unit)


def _corners(points: Iterable[Point]) -> list[Point]:
    """Fewer points with the same range: two for all those that are numbers."""
    numbers: list[Point] = []
    others: list[Point] = []
    for point in points:
        values = [value for value in point if isinstance(value, float)]
        if all(map(math.isfinite, values)):
            (numbers if len(values) == 3 else others).append(point)
    corners: list[Point] = []
    if numbers:
        columns: list[Any] = list(zip(*numbers, strict=True))
        for x, y, z in (map(min, columns), map(max, columns)):
            corners.append((x, y, z))
    return list(dict.fromkeys(corners + others))


def _plot(points: Iterable[Point]) -> str:
    """An invisible plot, which pgfplots counts for the range."""
    texts = [
        [f"{{{v:.12g}}}" if isinstance(v, float) else f"{{{v}}}" for v in point]
        for point in points
    ]
    if not texts:
        return ""
    coordinates = " ".join(f"({', '.join(text)})" for text in texts)
    return f"\\addplot3[draw=none, forget plot] coordinates {{{coordinates}}};\n"


def _curve(plot: TikzPlot) -> str:
    """The invisible plot of the function that a path draws."""
    options = ["draw=none", "forget plot", "samples y=0"]
    options += [
        f"{key.replace('_', ' ')}={{{plot.kwargs[key]}}}"
        for key in _PLOT_OPTIONS
        if key in plot.kwargs
    ]
    x, y = (plot.x, plot.y) if plot.is_parametric else (plot.kwargs["variable"], plot.x)
    return f"\\addplot3[{', '.join(options)}] ({{{x}}}, {{{y}}}, {{0}});\n"


def _path_node(spec: Mapping[str, Any], output_unit: str | None) -> str:
    """The point of a node on a path, in the loops of the node."""
    point = _point(spec.get("at"), output_unit)
    code = _plot([point]) if point is not None else ""
    if code:
        for variable, values in reversed((spec.get("foreach") or {}).items()):
            code = foreach(variable, format_loop_values(values), code)
    return code


def _render(items: Iterable[Any], output_unit: str | None) -> str:
    points: list[Point] = []
    code = ""
    pending = list(items)
    while pending:
        item = pending.pop(0)
        if isinstance(item, Loop):
            if body := _render(item.items, output_unit):
                code += item.wrap(body)
        elif isinstance(item, Scope):
            pending.extend(item.items)
        elif isinstance(item, TikzPlot):
            code += _curve(item)
        else:
            points += [p for p in _points(item, output_unit) if p is not None]
            if isinstance(item, TikzPath):
                for spec in path_nodes(item.segment_options or []):
                    if spec.get("foreach"):
                        code += _path_node(spec, output_unit)
                    elif (point := _point(spec.get("at"), output_unit)) is not None:
                        points.append(point)
    return _plot(_corners(points)) + code


def has_plot(items: Iterable[Any]) -> bool:
    """Whether one of the items is a pgfplots plot, which sets the range itself."""
    for item in items:
        if isinstance(item, (Loop, Scope)):
            if has_plot(item.items):
                return True
        elif isinstance(item, RawTikz):
            if "\\addplot" in re.sub(r"(?<!\\)%.*", "", item.tikz_code):
                return True
        elif isinstance(item, Plot3D):
            return True
    return False


def render_axis_range(items: Iterable[Any], output_unit: str | None = None) -> str:
    """The code that gives an axis without a plot a range with all items in it.

    Args:
        items: The objects in the axis, on any layer.
        output_unit: Unit to convert the lengths to.

    Returns:
        Invisible plots of the points of the items. Without a known point, as with
        raw TikZ code, the range is 0 to 1.
    """
    return _render(items, output_unit) or _plot([(0.0, 0.0, 0.0), (1.0, 1.0, 1.0)])
