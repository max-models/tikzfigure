"""Where the nodes of a figure are, so that a new node can go beside one of them."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, NamedTuple

if TYPE_CHECKING:
    from tikzfigure.core.figure import TikzFigure
    from tikzfigure.core.loop import Loop
    from tikzfigure.core.node import Node
    from tikzfigure.core.scope import Scope


class Place(NamedTuple):
    """The figure of a node, and the scope or loop, or else the layer, it is in.

    A scope or loop that is not in a figure yet has ``figure=None``.
    """

    figure: TikzFigure | None
    container: Scope | Loop | None = None
    layer: int | str = 0

    def add_node(self, **kwargs: Any) -> Node:
        """Add a node here, whatever ``with`` block is open."""
        kwargs.setdefault(
            "layer",
            self.layer if self.container is None else self.container._container_layer(),
        )
        if self.figure is None:
            assert self.container is not None
            return self.container.add_node(**kwargs)
        open_containers = self.figure._active_container_stack
        self.figure._active_container_stack = (
            [] if self.container is None else [self.container]
        )
        try:
            return self.figure.add_node(**kwargs)
        finally:
            self.figure._active_container_stack = open_containers


def set_place(item: Any, place: Place) -> None:
    """Tell *item*, and everything inside a scope or loop, that it is at *place*."""
    from tikzfigure.core.node import Node

    if isinstance(item, Node):
        item._place = place
    elif isinstance(item, ItemContainer):
        item._figure = place.figure
        item._set_places()


class ItemContainer:
    """What :class:`Scope` and :class:`Loop` share: items that know their place."""

    _items: list[Any] | tuple[()] = ()  # until a copy or pickle is rebuilt
    _figure: TikzFigure | None = None

    def _append(self, item: Any) -> None:
        assert isinstance(self._items, list)
        self._items.append(item)
        set_place(item, Place(self._figure, self))  # type: ignore[arg-type]
        if self._figure is not None:
            self._figure._learn_labels([item])

    def _set_places(self) -> None:
        for item in self._items:
            set_place(item, Place(self._figure, self))  # type: ignore[arg-type]

    def _referenced_nodes(self) -> dict[str, Any]:
        """The nodes that paths and spies in here use, by label, also outside ones."""
        from tikzfigure.core.coordinate import Coordinate
        from tikzfigure.core.node import Node
        from tikzfigure.core.path import TikzPath
        from tikzfigure.core.spy import Spy

        nodes: dict[str, Any] = {}
        for item in self._items:
            if isinstance(item, ItemContainer):
                nodes.update(item._referenced_nodes())
                continue
            targets: list[Any] = []
            if isinstance(item, TikzPath):
                targets = item._nodes
            elif isinstance(item, Spy):
                targets = [item._on, item._at]
            for node in targets:
                if isinstance(node, (Node, Coordinate)) and node.label:
                    nodes[node.label] = node
        return nodes

    def _restore_from_check_dict(self, d: dict[str, Any]) -> Any:
        # the nodes in here are built anew, the ones outside stay the same
        return type(self).from_dict(  # type: ignore[attr-defined]
            d, node_lookup=self._referenced_nodes()
        )

    def __setstate__(self, state: dict[str, Any]) -> None:
        self.__dict__.update(state)
        self._set_places()  # a node does not keep its place, see Node.__getstate__
