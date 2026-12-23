"""Which nodes an item of a figure defines, and which ones it needs."""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from typing import Any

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
            found += item.targets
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
            own: The items of the figure itself.
            subfigures: The items of each subfigure.
        """
        self._own = own
        self._own_names = {n for item in _with_nested(own) for n in defined_names(item)}
        self._owners: dict[str, set[int]] = {}
        self._nodes: dict[str, Node | Coordinate] = {}
        self._in_subfigures: set[int] = set()
        for number, items in enumerate(subfigures):
            for item in _with_nested(items):
                for name in defined_names(item):
                    self._owners.setdefault(name, set()).add(number)
                if isinstance(item, (Node, Coordinate)):
                    self._in_subfigures.add(id(item))
                    self._nodes.setdefault(item.label or "", item)

    def is_in_subfigure(self, node: Any) -> bool:
        """Whether *node* is an object of a subfigure."""
        return id(node) in self._in_subfigures

    def check(self, target: Node | Coordinate | str) -> None:
        """Refuse a node of a subfigure that TikZ cannot tell from another one.

        Raises:
            ValueError: If another node of the picture has the same name.
        """
        name = target if isinstance(target, str) else target.label or ""
        if name not in self._owners and isinstance(target, str):
            name = name.rpartition(".")[0]  # with an anchor
        owners = len(self._owners.get(name, ()))
        if isinstance(target, str):
            owners = 0 if name in self._own_names else owners
        elif not self.is_in_subfigure(target):
            return
        elif name in self._own_names:
            owners += 1
        if owners > 1:
            raise ValueError(
                f"The figure refers to {name!r} in a subfigure, but several nodes of "
                "the picture have this name. Give the node a label that no other has."
            )

    def check_references(self) -> None:
        """Refuse what the figure draws to a node that TikZ cannot tell from others.

        Raises:
            ValueError: If another node of the picture has the same name.
        """
        for item in _with_nested(self._own):
            for target in references(item):
                self.check(target)

    def find(self, label: str) -> Node | Coordinate | None:
        """Return the node of a subfigure with this label, if there is one.

        Raises:
            ValueError: If nodes in several subfigures have it.
        """
        if label not in self._nodes:
            return None
        self.check(label)
        return self._nodes[label]
