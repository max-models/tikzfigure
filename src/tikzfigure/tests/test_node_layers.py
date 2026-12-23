"""The layer a node is drawn on decides the order of the layers."""

import re

import pytest

from tikzfigure import TikzFigure
from tikzfigure.core.node import Node


def drawn_layers(fig: TikzFigure) -> list[str]:
    """The layers in the order in which the TikZ code draws them."""
    return re.findall(r"begin\{pgfonlayer\}\{(\w+)\}", fig.generate_tikz())


def test_scope_on_another_layer() -> None:
    fig = TikzFigure()
    with fig.scope(layer=3) as scope:
        a = fig.add_node(1, 1)
        scope.draw([a, fig.add_node(2, 2)])
    assert r"\draw (node0) to (node1);" in fig.generate_tikz()


def test_loop_on_another_layer() -> None:
    fig = TikzFigure()
    loop = fig.add_loop("i", [1, 2], layer=3)
    a = loop.add_node(0, 0, label="a")
    loop.draw([a, (1, 1)])
    assert r"\draw (a) to" in fig.generate_tikz()


def test_nested_scope_in_a_loop() -> None:
    fig = TikzFigure()
    with fig.loop("i", [1, 2], layer=3):
        with fig.scope() as scope:
            a = fig.add_node(0, 0, label="a")
            scope.draw([a, (1, 1)])
    assert r"\draw (a) to" in fig.generate_tikz()


def test_scope_does_not_wait_for_layer_0() -> None:
    fig = TikzFigure()
    with fig.scope(layer=3) as scope:
        scope.draw([fig.add_node(1, 1), (2, 2)])
    fig.add_node(0, 0)
    assert drawn_layers(fig) == ["3", "0"]


def test_node_on_a_later_layer_comes_first() -> None:
    fig = TikzFigure()
    scope = fig.add_scope(layer=1)
    a = fig.add_scope(layer=2).add_node(0, 0, label="a")
    scope.draw([a, (1, 1)])
    assert drawn_layers(fig) == ["2", "1"]


@pytest.mark.parametrize(
    ("path_layer", "order"), [(3, ["3", "0"]), (5, ["3", "5", "0"])]
)
def test_added_node_that_says_another_layer(path_layer: int, order: list[str]) -> None:
    fig = TikzFigure()
    node = Node(0, 0, label="a")
    if path_layer == 5:
        fig.add_node(9, 9, layer=5)
    fig.add(node, layer=3)
    fig.draw([node, (1, 1)], layer=path_layer)
    fig.add_node(5, 5, layer=0)
    assert drawn_layers(fig) == order


def test_the_scope_decides_the_layer_of_its_nodes() -> None:
    fig = TikzFigure()
    with fig.scope(layer=3) as scope:
        a = fig.add_node(0, 0, label="a", layer=7)
        scope.draw([a, (1, 1)])
    assert r"\draw (a) to" in fig.generate_tikz()


def test_a_chain_of_layers() -> None:
    fig = TikzFigure()
    nodes = [Node(i, 0, label=f"n{i}") for i in range(6)]
    for i, node in enumerate(nodes):  # each layer needs the next one
        fig.add(node, layer=i)
        if i < 5:
            fig.draw([node, nodes[i + 1]], layer=i)
    assert drawn_layers(fig) == ["5", "4", "3", "2", "1", "0"]


def test_a_copied_node_is_found_by_its_label() -> None:
    fig = TikzFigure()
    fig.draw([(0, 0), (1, 1)], layer=1)
    a = fig.add_node(0, 0, label="a", layer=2)
    fig.draw([a.copy(), (1, 1)], layer=1)
    assert drawn_layers(fig) == ["2", "1"]


def test_layers_that_need_each_other() -> None:
    fig = TikzFigure()
    a = fig.add_node(0, 0, layer=1)
    b = fig.add_node(1, 1, layer=2)
    fig.draw([a, b], layer=1)
    fig.draw([a, b], layer=2)
    with pytest.raises(AssertionError, match="impossible"):
        fig.generate_tikz()
