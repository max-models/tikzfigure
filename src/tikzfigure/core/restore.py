"""Build the nodes of a saved figure before the paths that refer to them."""

from __future__ import annotations

from typing import Any

from tikzfigure.core.coordinate import Coordinate
from tikzfigure.core.node import Node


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
