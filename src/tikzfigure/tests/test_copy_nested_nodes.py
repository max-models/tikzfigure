"""Copies of figures whose paths refer to nodes inside scopes and loops."""

from collections.abc import Callable
from typing import Any

import pytest

from tikzfigure import TikzFigure


def path_to_scoped_node(fig: TikzFigure) -> None:
    a = fig.add_scope().add_node(0, 0, label="a")
    fig.draw([a, fig.add_node(1, 1, label="b")])


def path_to_scoped_coordinate(fig: TikzFigure) -> None:
    a = fig.add_scope().add_coordinate("a", 0, 0)
    fig.draw([a, (1, 1)])


def path_to_nested_scope(fig: TikzFigure) -> None:
    a = fig.add_scope().add_scope(xshift="1cm").add_node(0, 0, label="a")
    fig.draw([a, (1, 1)])


def path_to_loop_node(fig: TikzFigure) -> None:
    a = fig.add_loop("i", [1, 2]).add_node(0, 0, label="a")
    fig.draw([a, (1, 1)])


def path_between_scopes(fig: TikzFigure) -> None:
    first, second = fig.add_scope(), fig.add_scope()
    b = second.add_node(1, 1, label="b")
    first.draw([first.add_node(0, 0, label="a"), b])


def path_before_its_node(fig: TikzFigure) -> None:
    scope = fig.add_scope()
    inner = scope.add_scope()
    inner.draw([scope.add_node(1, 1, label="b"), (0, 0)])


def layer_of_the_path_first(fig: TikzFigure) -> None:
    fig.draw([(0, 0), (1, 0)], layer=1)
    a = fig.add_scope(layer=0).add_node(0, 0, label="a", layer=0)
    fig.draw([a, (1, 1)], layer=1)


def spy_on_scoped_node(fig: TikzFigure) -> None:
    a = fig.add_scope().add_node(0, 0, label="a")
    fig.add_spy(on=a, at=(2, 2))


@pytest.mark.parametrize(
    "build",
    [
        path_to_scoped_node,
        path_to_scoped_coordinate,
        path_to_nested_scope,
        path_to_loop_node,
        path_between_scopes,
        path_before_its_node,
        layer_of_the_path_first,
        spy_on_scoped_node,
    ],
)
def test_copy_is_equal(build: Callable[[TikzFigure], None]) -> None:
    fig = TikzFigure()
    build(fig)
    clone = fig.copy()
    assert clone.to_dict() == fig.to_dict()
    assert clone.generate_tikz() == fig.generate_tikz()


def items(fig: Any, layer: int = 0) -> list[Any]:
    return fig.layers.layers[layer].items


def test_the_path_holds_the_node_of_the_copy() -> None:
    fig = TikzFigure()
    path_to_scoped_node(fig)
    scope, b, path = items(fig.copy())
    assert path._nodes[0] is scope.items[0]
    assert path._nodes[1] is b
    assert path._nodes[0] is not items(fig)[0].items[0]


def test_equal_labels_stay_separate_nodes() -> None:
    fig = TikzFigure()
    fig.add_scope().add_node(1, 0, label="a")
    fig.add_node(0, 0, label="a")
    fig.add_node(5, 0, label="a")
    scope = fig.add_scope()
    own = scope.add_node(2, 0, label="a")
    scope.draw([own, (0, 0)])
    fig.draw([items(fig)[2], (0, 0)])
    clone = fig.copy()
    assert clone.generate_tikz() == fig.generate_tikz()
    _, _, last, scope, path = items(clone)
    assert path._nodes[0] is last  # not the later one inside a scope
    assert scope.items[1]._nodes[0] is scope.items[0]


def test_a_node_outside_the_figure_is_named() -> None:
    fig = TikzFigure()
    fig.draw([TikzFigure().add_node(0, 0, label="lost"), (1, 1)])
    with pytest.raises(ValueError, match="'lost'"):
        fig.copy()
