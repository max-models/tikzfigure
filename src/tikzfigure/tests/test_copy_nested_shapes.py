"""Copies keep every type of item inside scopes and loops."""

from typing import Any

import pytest

from tikzfigure import GanttChart, TikzFigure
from tikzfigure.core.arc import Arc
from tikzfigure.core.circle import Circle
from tikzfigure.core.ellipse import Ellipse
from tikzfigure.core.fit import Fit
from tikzfigure.core.grid import Grid
from tikzfigure.core.line import Line
from tikzfigure.core.loop import Loop
from tikzfigure.core.matrix import Matrix
from tikzfigure.core.node import Node
from tikzfigure.core.parabola import Parabola
from tikzfigure.core.plot import Plot3D, TikzPlot
from tikzfigure.core.polygon import Polygon, Square, Triangle
from tikzfigure.core.raw import RawTikz
from tikzfigure.core.rectangle import Rectangle
from tikzfigure.core.restore import _item_types
from tikzfigure.core.scope import Scope
from tikzfigure.core.spy import Spy

SHAPES: list[Any] = [
    Arc((0, 0), 0, 90, 1, color="red"),
    Circle((0, 0), 1, color="red"),
    Ellipse((0, 0), 2, 1),
    Fit(["a"], content="F"),
    GanttChart(1, 4),
    Grid((0, 0), (2, 2), step="5mm"),
    Line((0, 0), (1, 1), options=["thick"]),
    Matrix([["1", "2"]]),
    Parabola((0, 0), (1, 1), bend=(0.5, 0)),
    Plot3D([0, 1], [0, 1], [0, 1]),
    Polygon((0, 0), 1, 5),
    RawTikz(r"\draw (0,0) -- (1,1);"),
    Rectangle((0, 0), (1, 1)),
    Spy(on=(0, 0), at=(2, 2)),
    Square((0, 0), 1),
    TikzPlot(r"\x^2", variable=r"\x"),
    Triangle((0, 0), 1),
]


def test_every_type_is_covered() -> None:
    types = {shape.to_dict()["type"] for shape in SHAPES}
    assert types == set(_item_types()) - {"Path", "Scope", "Loop"}


@pytest.mark.parametrize("shape", SHAPES, ids=lambda shape: type(shape).__name__)
@pytest.mark.parametrize("container", ["scope", "loop", "nested", "figure"])
def test_shape_is_copied(shape: Any, container: str) -> None:
    fig = TikzFigure()
    if container == "scope":
        fig.add_scope().add(shape)
    elif container == "loop":
        fig.add_loop("i", [1, 2]).add(shape)
    elif container == "nested":
        fig.add_loop("i", [1, 2]).add_scope().add_loop("j", [3]).add(shape)
    else:
        fig.add(shape)
    clone = fig.copy()
    assert shape.to_tikz() in fig.layers.layers[0].items[0].to_tikz()
    assert clone.to_dict() == fig.to_dict()
    assert clone.generate_tikz() == fig.generate_tikz()


@pytest.mark.parametrize("container", [Scope(), Loop("i", [1, 2])])
def test_path_to_a_node_outside(container: Any) -> None:
    outside, spied = Node(0, 0, label="a"), Node(5, 5, label="s")
    container.add(Node(1, 1, label="b"))
    inner = Scope()
    inner.draw([outside, container.items[0]])
    inner.add(Spy(on=spied, at=(2, 2)))
    container.add(inner)
    clone = container.copy()
    path, spy = clone.items[1].items
    assert path._nodes[0] is outside
    assert path._nodes[1] is clone.items[0]
    assert clone.items[0] is not container.items[0]
    assert spy._on is spied
    assert clone.to_tikz() == container.to_tikz()


@pytest.mark.parametrize("container", [Scope(), Loop("i", [1, 2])])
def test_empty_container(container: Any) -> None:
    fig = TikzFigure()
    fig.add(container)
    assert container.copy() == container
    assert fig.copy().generate_tikz() == fig.generate_tikz()


@pytest.mark.parametrize("container", ["scope", "loop", "figure"])
def test_unknown_type_is_named(container: str) -> None:
    fig = TikzFigure()
    if container == "figure":
        fig.add(Circle((0, 0), 1))
        data = fig.to_dict()
        data["layers"][0][0]["type"] = "Blob"
    else:
        nested = fig.add_scope() if container == "scope" else fig.add_loop("i", [1])
        nested.add(Circle((0, 0), 1))
        data = fig.to_dict()
        data["layers"][0][0]["items"][0]["type"] = "Blob"
    with pytest.raises(ValueError, match="'Blob'"):
        TikzFigure.from_dict(data)
