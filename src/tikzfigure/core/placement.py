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
    """Tell *item*, and everything inside a scope or loop, that it is at *place*.

    The figure also learns the labels, so that no automatic one repeats them.
    """
    from tikzfigure.core.node import Node

    if place.figure is not None:
        place.figure._sync_node_counter_from_label(getattr(item, "label", None))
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

    def _set_places(self) -> None:
        for item in self._items:
            set_place(item, Place(self._figure, self))  # type: ignore[arg-type]

    def __setstate__(self, state: dict[str, Any]) -> None:
        self.__dict__.update(state)
        self._set_places()  # a node does not keep its place, see Node.__getstate__
