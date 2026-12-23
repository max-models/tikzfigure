import re
from collections.abc import Iterator, Sequence
from typing import TYPE_CHECKING, Any

from tikzfigure.core.coordinate import Coordinate
from tikzfigure.core.node import Node
from tikzfigure.core.object_repr import object_repr
from tikzfigure.core.path import TikzPath
from tikzfigure.core.placement import Place, set_place
from tikzfigure.core.references import defined_names, references
from tikzfigure.core.serialization import plain_value

if TYPE_CHECKING:
    from tikzfigure.core.axis import Axis2D
    from tikzfigure.core.figure import TikzFigure


#: Code that may draw a picture inside the picture: a command for one, an environment
#: such as an axis, or a spy, whose copy is one.
_INNER_PICTURE = re.compile(
    r"\\(?:tikz|tikzpicture|pgfpicture|spy)(?![A-Za-z])"
    r"|\\begin\s*\{(?!scope\})"
)


class Tikzlayer:
    """A single named drawing layer inside a TikZ figure.

    Layers allow controlling the z-order of elements by wrapping them
    inside ``\\begin{pgfonlayer}{label}`` … ``\\end{pgfonlayer}`` blocks.

    Attributes:
        label: Unique identifier for this layer (typically an integer).
        items: Ordered list of TikZ objects (nodes, paths, loops, …)
            belonging to this layer.
    """

    def __init__(self, label: int | str, comment: str | None = None) -> None:
        """Initialize a Tikzlayer.

        Args:
            label: Unique identifier for this layer (typically an integer).
            comment: Optional comment for documentation purposes. Currently
                unused in output generation.
        """
        self.label: int | str = label
        self.items: list[Any] = []

    def add(self, item: Any) -> None:
        """Append a TikZ object to this layer.

        Args:
            item: A TikZ object (e.g. :class:`Node`, :class:`TikzPath`)
                to add to this layer.
        """
        self.items.append(item)

    def get_reqs(self, node_layers: "NodeLayers") -> set[int | str]:
        """Return the set of layer labels this layer depends on.

        Collects the layers that draw the nodes its items refer to, also the items
        in its scopes and loops.

        Args:
            node_layers: The layers that draw each node of the figure.

        Returns:
            A set of layer labels that must be rendered before this layer.
        """

        def _references(items: list[Any]) -> Iterator[Node | Coordinate | str]:
            for item in items:
                yield from references(item)
                yield from _references(getattr(item, "items", None) or [])

        reqs: set[int | str] = set()
        for node in _references(self.items):
            drawn_on = node_layers.find(node)
            if drawn_on and self.label not in drawn_on:
                reqs.add(drawn_on[0])
        return reqs

    def generate_tikz(
        self,
        use_layers: bool = True,
        verbose: bool = False,
        output_unit: str | None = None,
        axes: "Sequence[Axis2D]" = (),
        unknown_code: bool = False,
    ) -> str:
        """Generate the TikZ code for this layer.

        Args:
            use_layers: If ``True``, wrap the output in a
                ``pgfonlayer`` environment. Defaults to ``True``.
            verbose: Unused; reserved for future debug output.
            output_unit: Unit to convert the lengths to.
            axes: Axes to draw on this layer, after its items.
            unknown_code: Whether the items may use macros that draw a picture.

        Returns:
            The complete TikZ code string for this layer, including the
            ``pgfonlayer`` wrapper when *use_layers* is ``True``.
        """
        tikz_script = ""
        if use_layers:
            tikz_script += f"\n% Layer {self.label}\n"
            tikz_script += f"\\begin{{pgfonlayer}}{{{self.label}}}\n"
        items = "".join(item.to_tikz(output_unit) for item in self.items)
        # a picture inside this one, such as an axis, is drawn on its main layer
        only_main = "\\pgfsetlayers{main}\n" if use_layers else ""
        if items and (unknown_code or _INNER_PICTURE.search(items)):
            tikz_script += only_main + items
        else:
            tikz_script += items + (only_main if axes else "")
        for axis in axes:
            tikz_script += axis.to_tikz(output_unit)
        if use_layers:
            tikz_script += f"\\end{{pgfonlayer}}{{{self.label}}}\n"
        return tikz_script

    def _get_items_by_type(self, item_type: type) -> list[Any]:
        """Return all items in this layer that are instances of *item_type*.

        Args:
            item_type: The type to filter by (e.g. :class:`Node`).

        Returns:
            A list of items whose type matches *item_type*.
        """
        return [item for item in self.items if isinstance(item, item_type)]

    def get_nodes(self) -> list[Node]:
        """Return all nodes in this layer.

        Returns:
            A list of :class:`Node` objects belonging to this layer.
        """
        return self._get_items_by_type(Node)

    def get_paths(self) -> list[TikzPath]:
        """Return all paths in this layer.

        Returns:
            A list of :class:`TikzPath` objects belonging to this layer.
        """
        return self._get_items_by_type(TikzPath)

    def __repr__(self) -> str:
        """The class name and the arguments that are set, on one line."""
        return object_repr(self)


class NodeLayers:
    """The layers that draw the nodes of a figure, and whatever else has a name.

    A node in a scope or loop is drawn on the layer of the outermost one, whatever
    its own ``layer`` says.
    """

    def _add(self, items: list[Any], layer: int | str) -> None:
        for item in items:
            if isinstance(item, (Node, Coordinate)):
                self._by_object.setdefault(id(item), []).append(layer)
            for name in defined_names(item):
                self._by_name.setdefault(name, []).append(layer)
            self._add(getattr(item, "items", None) or [], layer)

    def __init__(self, layers: "Sequence[Tikzlayer]") -> None:
        """Find the nodes on *layers*, also in their scopes and loops."""
        self._by_object: dict[int, list[int | str]] = {}
        self._by_name: dict[str, list[int | str]] = {}
        for layer in layers:
            self._add(layer.items, layer.label)

    def find(self, node: Node | Coordinate | str) -> list[int | str]:
        """Return the layers that draw *node*, or else one with its name.

        A name can end in an anchor, as in ``a.north``. A node called just that goes
        first.
        """
        if not isinstance(node, str):
            found = self._by_object.get(id(node))
            return found or self._by_name.get(node.label or "", [])
        return self._by_name.get(node) or self._by_name.get(node.rpartition(".")[0], [])


class LayerCollection:
    """An ordered collection of :class:`Tikzlayer` objects.

    Manages layer creation, item insertion, and cross-layer node lookup.
    Layers are created automatically when items are added to a layer label
    that does not yet exist.

    Attributes:
        layers: Dictionary mapping layer labels to :class:`Tikzlayer`
            objects.
        num_layers: Number of layers currently in the collection.
    """

    def __init__(self, figure: "TikzFigure | None" = None) -> None:
        """Initialize an empty LayerCollection.

        Args:
            figure: The figure that the layers belong to.
        """
        self._figure = figure
        self._layers: dict[int | str, Tikzlayer] = {}

    def draw_order(self) -> list[Tikzlayer]:
        """Return the layers in an order in which nodes come before what needs them.

        Raises:
            AssertionError: If layers need each other.
        """
        node_layers = NodeLayers(list(self.layers.values()))
        ordered: list[Tikzlayer] = []
        done: set[int | str] = set()
        waiting: list[tuple[Tikzlayer, set[int | str]]] = []
        for layer in self.layers.values():
            waiting.append((layer, layer.get_reqs(node_layers)))
            ready = True
            while ready:  # a layer that is done can free one that came before it
                ready = False
                for entry in list(waiting):
                    if entry[1] <= done:
                        ordered.append(entry[0])
                        done.add(entry[0].label)
                        waiting.remove(entry)
                        ready = True
        assert not waiting, (
            f"Layer order is impossible for layer{[layer.label for layer, _ in waiting]}"
        )
        return ordered

    def add_layer(self, layer: int | str) -> None:
        """Add a new layer to the collection.

        If a layer with the given label already exists, this is a no-op.

        Args:
            layer: Label for the new layer (typically an integer).
        """
        if layer not in self.layers:
            self._layers[layer] = Tikzlayer(layer)

    def add_item(
        self, item: Any, layer: int | str | None = 0, verbose: bool = False
    ) -> Any:
        """Add an item to a specific layer, creating the layer if needed.

        Args:
            item: A TikZ object to add (e.g. :class:`Node`,
                :class:`TikzPath`).
            layer: Label of the target layer. ``None`` is treated as ``0``.
                Defaults to ``0``.
            verbose: If ``True``, print a debug message after insertion.

        Returns:
            The *item* that was added.
        """
        layer = 0 if layer is None else plain_value(layer)

        if layer in self.layers:
            self._layers[layer].add(item)
        else:
            self.add_layer(layer)
            self._layers[layer].add(item)
        if self._figure is not None:
            set_place(item, Place(self._figure, layer=layer))
            self._figure._learn_labels([item])

        if verbose:
            print(f"Added {item} to layer {layer}, {self._layers[layer] =}")

        return item

    def get_node(self, node_label: str) -> "Node | Coordinate":
        """Retrieve a node or coordinate by its label, searching all layers.

        Args:
            node_label: The label of the node or coordinate to find.

        Returns:
            The :class:`Node` or :class:`Coordinate` with the specified label.

        Raises:
            ValueError: If no node or coordinate with the given label exists
                in any layer.
        """

        def _search(items: list[Any]) -> Node | Coordinate | None:
            for item in items:
                if isinstance(item, (Node, Coordinate)) and item.label == node_label:
                    return item
                nested_items = getattr(item, "items", None)
                if nested_items is not None:
                    found = _search(nested_items)
                    if found is not None:
                        return found
            return None

        for layer in self.layers.values():
            found = _search(layer.items)
            if found is not None:
                return found
        raise ValueError(f"Node with label {node_label} not found in any layer!")

    def _get_items_by_type(self, item_type: type) -> list[Any]:
        """Return all items of *item_type* across all layers.

        Args:
            item_type: The type to filter by (e.g. :class:`Node`).

        Returns:
            A flat list of items matching *item_type* from every layer.
        """
        items = []
        for layer in self.layers.values():
            items.extend(layer._get_items_by_type(item_type))
        return items

    def get_nodes(self) -> list[Node]:
        """Return all nodes across all layers.

        Returns:
            A flat list of all :class:`Node` objects in the collection.
        """
        return self._get_items_by_type(Node)

    def get_paths(self) -> list[TikzPath]:
        """Return all paths across all layers.

        Returns:
            A flat list of all :class:`TikzPath` objects in the collection.
        """
        return self._get_items_by_type(TikzPath)

    def get_layer_by_item(self, item: str) -> int | str:
        """Find which layer contains an item with the given label.

        Args:
            item: Label of the item to search for.

        Returns:
            The layer label containing the item.

        Raises:
            ValueError: If the item is not found in any layer.
        """
        for layer, layer_items in self._layers.items():
            if item in [layer_item.label for layer_item in layer_items.items]:
                return layer
        raise ValueError(f"Item {item} not found in any layer!")

    @property
    def layers(self) -> dict[int | str, Tikzlayer]:
        """Dictionary mapping layer labels to :class:`Tikzlayer` objects."""
        return self._layers

    @property
    def num_layers(self) -> int:
        """Number of layers currently in the collection."""
        return len(self._layers)

    def __setstate__(self, state: dict[str, Any]) -> None:
        self.__dict__.update(state)
        if self._figure is not None:
            for label, layer in self._layers.items():
                for item in layer.items:
                    set_place(item, Place(self._figure, layer=label))
