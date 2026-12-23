"""Which nodes an item of a figure defines, and which ones it needs."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Collection, Iterator, Sequence
from typing import Any, NoReturn

from tikzfigure.core.coordinate import Coordinate
from tikzfigure.core.fit import Fit
from tikzfigure.core.matrix import Matrix, MatrixLibrary
from tikzfigure.core.node import Node
from tikzfigure.core.path import TikzPath
from tikzfigure.core.path_node import path_node_options, path_nodes
from tikzfigure.core.spy import Spy

# ``right of=a``, and ``right=2cm of a`` of the positioning library
_PLACEMENT_KEY = re.compile(
    r"(?:(?:above|below|base|mid)(?: left| right)?|left|right)(?P<of> of)?"
)
_OF = re.compile(r"\bof\b(?P<target>.*)", re.DOTALL)
_COORDINATE_KEYS = {"at", "fit"}


def names_in_position(position: str) -> list[str]:
    """The names a TikZ position may refer to, with their anchors.

    ``$(a)!0.5!(b.north)$`` gives ``a`` and ``b.north``, among parts such as
    ``!0.5!`` that no node can be called.
    """
    without_options = re.sub(r"\[[^\[\]]*\]", "", position)
    parts = re.split(r"\|-|-\||[()$]", without_options)
    return [name for part in parts if (name := part.strip(" \t\n{}"))]


def _names_in_options(options: str) -> list[str]:
    from tikzfigure.parser.lexer import TikzParseError
    from tikzfigure.parser.syntax import parse_options

    try:
        parsed = parse_options(options)
    except TikzParseError:  # drawn as it is, so it is not refused here
        return []
    names: list[str] = []
    for option in parsed:
        if option.key is None or option.value is None:
            continue
        if option.key in _COORDINATE_KEYS:
            names += names_in_position(option.value)
        elif match := _PLACEMENT_KEY.fullmatch(option.key):
            if match["of"]:
                names += names_in_position(option.value)
            elif target := _OF.search(option.value):
                names += names_in_position(target["target"])
    return names


def defined_names(item: Any) -> list[str]:
    """The names that other items can use for what *item* draws."""
    if isinstance(item, (Node, Coordinate, Fit)):
        return [item.label] if item.label else []
    if isinstance(item, Spy):
        return [item.node_label] if item.node_label else []
    if isinstance(item, Matrix) and item.label:
        return [item.label] + [
            MatrixLibrary.cell_name(item.label, row, column)
            for row, cells in enumerate(item.rows, start=1)
            for column in range(1, len(cells) + 1)
        ]
    return []


def references(item: Any) -> list[Node | Coordinate | str]:
    """The nodes *item* cannot be drawn without, as objects or possible names.

    Raw TikZ and the text of a node are not searched.
    """
    found: list[Node | Coordinate | str] = []
    if isinstance(item, TikzPath):
        found += [n for n in item.nodes if isinstance(n, (Node, Coordinate))]
        for spec in path_nodes(item.segment_options or []):
            found += _names_in_options(path_node_options(spec))
            if isinstance(spec.get("at"), str):
                found += names_in_position(spec["at"])
        return found
    if isinstance(item, Coordinate):
        return [*names_in_position(item.at or "")]
    if isinstance(item, Spy):
        for target in (item.on, item.at):
            if isinstance(target, (Node, Coordinate)):
                found.append(target)
            elif isinstance(target, str):
                found += names_in_position(target)
    elif isinstance(item, (Node, Fit, Matrix)):
        found += _names_in_options(item.tikz_options())
        if isinstance(item, Fit):
            found += [
                target if node is None else node
                for target, node in zip(item.targets, item.nodes)
            ]
        elif isinstance(item, Matrix):
            for arrow in item.arrows:
                ends = (arrow["source"], arrow["target"])
                found += [end for end in ends if isinstance(end, str)]
    return found


def _with_nested(items: Sequence[Any]) -> Iterator[Any]:
    """Every item, also in scopes and loops."""
    for item in items:
        yield item
        yield from _with_nested(getattr(item, "items", None) or [])


class PictureNames:
    """The names in a picture with a grid of subfigures, which share them.

    TikZ goes to the node that got a name last, so a figure can only reach a node of a
    subfigure whose name nothing else in the picture has.
    """

    def __init__(self, own: Sequence[Any], subfigures: Sequence[Sequence[Any]]) -> None:
        """Find the names.

        Args:
            own: The items of the figure itself, in the order in which they are drawn.
            subfigures: The items of each subfigure.
        """
        self._own = own
        self._own_names = {n for item in _with_nested(own) for n in defined_names(item)}
        self._count: Counter[str] = Counter()  # only of what is in the subfigures
        #: The nodes and coordinates in the subfigures, by label.
        self.subfigure_nodes: dict[str, Node | Coordinate] = {}
        self._in_subfigures: set[int] = set()
        for items in subfigures:
            for item in _with_nested(items):
                self._count.update(defined_names(item))
                if isinstance(item, (Node, Coordinate)):
                    self._in_subfigures.add(id(item))
                    if item.label:
                        self.subfigure_nodes.setdefault(item.label, item)

    @staticmethod
    def _refuse(name: str) -> NoReturn:
        raise ValueError(
            f"The figure refers to {name!r} in a subfigure, but several nodes of "
            "the picture have this name. Give the node a label that no other has."
        )

    def is_in_subfigure(self, node: Any) -> bool:
        """Whether *node* is an object of a subfigure."""
        return id(node) in self._in_subfigures

    def check(self, node: Node | Coordinate) -> None:
        """Refuse a node of a subfigure that TikZ cannot tell from another one.

        Raises:
            ValueError: If another node of the picture has the same name.
        """
        name = node.label or ""
        if self.is_in_subfigure(node) and (
            self._count[name] > 1 or name in self._own_names
        ):
            self._refuse(name)

    def _check_text(self, name: str, drawn: Collection[str]) -> None:
        """The same for a name in an option, which means a node in *drawn* first."""
        if name not in self._count and name not in self._own_names:
            name = name.rpartition(".")[0]  # with an anchor
        if name in drawn:
            return
        if self._count[name] > 1 or (self._count[name] and name in self._own_names):
            self._refuse(name)

    def check_nodes(self) -> None:
        """Refuse the nodes the figure refers to that a name does not tell apart.

        Raises:
            ValueError: If another node of the picture has the same name.
        """
        for item in _with_nested(self._own):
            for target in references(item):
                if not isinstance(target, str):
                    self.check(target)

    def check_names(self) -> None:
        """Do :meth:`check_nodes`, and the same for the names in options.

        Raises:
            ValueError: If another node of the picture has the same name.
        """
        self.check_nodes()
        drawn: set[str] = set()
        for item in _with_nested(self._own):
            names = defined_names(item)
            if isinstance(item, Matrix):  # its arrows come after its cells
                drawn.update(names)
            for target in references(item):
                if isinstance(target, str):
                    self._check_text(target, drawn)
            drawn.update(names)

    def find(self, label: str) -> Node | Coordinate | None:
        """Return the node of a subfigure with this label, if there is one.

        Raises:
            ValueError: If several nodes in subfigures have it.
        """
        node = self.subfigure_nodes.get(label)
        if node is not None:
            self.check(node)
        return node
