"""Build the items of a saved figure, scope or loop from their dictionaries."""

from __future__ import annotations

from collections.abc import Mapping
from functools import cache
from typing import Any

from tikzfigure.core.coordinate import Coordinate
from tikzfigure.core.node import Node


@cache
def _item_types() -> dict[str, Any]:
    """The classes of the items, by the ``type`` in their dictionaries."""
    from tikzfigure.core.arc import Arc
    from tikzfigure.core.circle import Circle
    from tikzfigure.core.ellipse import Ellipse
    from tikzfigure.core.fit import Fit
    from tikzfigure.core.gantt import GanttChart
    from tikzfigure.core.grid import Grid
    from tikzfigure.core.line import Line
    from tikzfigure.core.loop import Loop
    from tikzfigure.core.matrix import Matrix
    from tikzfigure.core.parabola import Parabola
    from tikzfigure.core.path import TikzPath
    from tikzfigure.core.plot import Plot3D, TikzPlot
    from tikzfigure.core.polygon import Polygon, Square, Triangle
    from tikzfigure.core.raw import RawTikz
    from tikzfigure.core.rectangle import Rectangle
    from tikzfigure.core.scope import Scope
    from tikzfigure.core.spy import Spy

    return {
        "Arc": Arc,
        "Circle": Circle,
        "Ellipse": Ellipse,
        "Fit": Fit,
        "GanttChart": GanttChart,
        "Grid": Grid,
        "Line": Line,
        "Loop": Loop,
        "Matrix": Matrix,
        "Parabola": Parabola,
        "Path": TikzPath,
        "Plot3D": Plot3D,
        "Polygon": Polygon,
        "RawTikz": RawTikz,
        "Rectangle": Rectangle,
        "Scope": Scope,
        "Spy": Spy,
        "Square": Square,
        "TikzPlot": TikzPlot,
        "Triangle": Triangle,
    }


def restore_item(item: Any, node_lookup: Mapping[str, Node | Coordinate]) -> Any:
    """Build one item of a figure, scope or loop.

    Args:
        item: A deserialized dictionary, or a node or coordinate that
            :func:`restore_nodes` has built.
        node_lookup: The nodes that paths and spies can refer to, by label.

    Returns:
        The item as an object.

    Raises:
        ValueError: If the dictionary has an unknown type.
    """
    if isinstance(item, (Node, Coordinate)):
        return item
    item_type = item.get("type")
    if item_type not in _item_types():
        raise ValueError(f"Cannot restore an item of type {item_type!r}.")
    if item_type in ("Path", "Scope", "Loop", "Spy", "Fit"):
        return _item_types()[item_type].from_dict(item, node_lookup=node_lookup)
    return _item_types()[item_type].from_dict(item)


def restore_nodes(items: list[Any]) -> list[Any]:
    """Replace the nodes and coordinates of serialized items by new objects.

    Every node is built once, also inside scopes and loops, so that a path anywhere
    in a figure can hold it.

    Args:
        items: Deserialized dictionaries of items. Items that are objects already
            are kept.

    Returns:
        The same items, in which nodes and coordinates are objects.
    """
    restored: list[Any] = []
    for item in items:
        if not isinstance(item, dict):
            restored.append(item)
        elif item.get("type") == "Node":
            restored.append(Node.from_dict(item))
        elif item.get("type") == "Coordinate":
            restored.append(Coordinate.from_dict(item))
        elif item.get("type") in ("Scope", "Loop"):
            restored.append({**item, "items": restore_nodes(item.get("items", []))})
        else:
            restored.append(item)
    return restored


def nodes_by_label(items: list[Any]) -> dict[str, Node | Coordinate]:
    """Map the labels of the nodes and coordinates in *items* to the objects.

    Of nodes with the same label, one in *items* itself goes before one in a scope or
    loop, and a later one before an earlier one.

    Args:
        items: The result of :func:`restore_nodes`.

    Returns:
        The nodes and coordinates that have a label.
    """
    nodes: dict[str, Node | Coordinate] = {}
    for item in items:
        if isinstance(item, dict) and item.get("type") in ("Scope", "Loop"):
            nodes.update(nodes_by_label(item["items"]))
    for item in items:
        if isinstance(item, (Node, Coordinate)) and item.label:
            nodes[item.label] = item
    return nodes
