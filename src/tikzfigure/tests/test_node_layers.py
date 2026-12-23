"""The layer a node is drawn on decides the order of the layers."""

import re
import shutil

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


def node_on_layer_0(label: str = "a") -> TikzFigure:
    """A figure with a node on layer 0, whose layer 1 is written first."""
    fig = TikzFigure()
    fig.add_node(9, 9, layer=1)
    fig.add_node(0, 0, label=label, content="A")
    fig.add_node(4, 0, label="b", content="B")
    return fig


NEEDS_A = {
    "relative node": lambda fig: fig.add_node(right_of="a", layer=1),
    "distance": lambda fig: fig.add_node(right="2cm of a", layer=1),
    "distance and anchor": lambda fig: fig.add_node(
        above_left="2cm and 1cm of a.north east", layer=1
    ),
    "option": lambda fig: fig.add_node(options=["draw", "below=of a"], layer=1),
    "at": lambda fig: fig.add_node(at="(a.north)", layer=1),
    "fit": lambda fig: fig.add_fit(["b", "a"], layer=1),
    "fit an anchor": lambda fig: fig.add_fit(["a.north"], layer=1),
    "fit option": lambda fig: fig.add_node(fit="(b) (a)", layer=1),
    "coordinate": lambda fig: fig.add_coordinate("c", at="a.north", layer=1),
    "midpoint": lambda fig: fig.add_coordinate("c", at="$(b)!0.5!(a.north)$", layer=1),
    "corner": lambda fig: fig.add_coordinate("c", at="(b -| a.north)", layer=1),
    "shifted": lambda fig: fig.add_coordinate("c", at="([xshift=1cm]a)", layer=1),
    "spy on a node": lambda fig: fig.spy(on=fig.layers.get_node("a"), at="b", layer=1),
    "spy on a name": lambda fig: fig.spy(on="a.north", at="(b)", layer=1),
    "spy at a node": lambda fig: fig.spy(
        on=(0, 0), at=fig.layers.get_node("a"), layer=1
    ),
    "matrix": lambda fig: fig.add_matrix([["1"]], options=["right=of a"], layer=1),
    "matrix arrow": lambda fig: fig.add_matrix(
        [["1"]], label="m", options="matrix of nodes", layer=1
    ).arrow((1, 1), "a"),
    "in a scope": lambda fig: fig.add_scope(layer=1).add_node(right_of="a"),
    "in a loop": lambda fig: (
        fig.add_loop("i", [1, 2], layer=1).add_scope().add_node(right_of="a")
    ),
}


@pytest.mark.parametrize("add", NEEDS_A.values(), ids=NEEDS_A.keys())
def test_what_needs_a_node_comes_after_it(add) -> None:
    fig = node_on_layer_0()
    add(fig)
    assert drawn_layers(fig) == ["0", "1"]


@pytest.mark.latex
@pytest.mark.skipif(shutil.which("pdflatex") is None, reason="pdflatex not installed")
@pytest.mark.parametrize("add", NEEDS_A.values(), ids=NEEDS_A.keys())
def test_what_needs_a_node_compiles(add, tmp_path) -> None:
    fig = node_on_layer_0()
    fig.usetikzlibrary("positioning", "fit", "calc")
    add(fig)
    fig.compile_pdf(tmp_path / "a.pdf")


DEFINES_M = {
    "fit": lambda fig: fig.add_fit(["b"], label="m"),
    "matrix": lambda fig: fig.add_matrix([["1"]], label="m"),
    "spy": lambda fig: fig.spy(on="b", at=(1, 1), node_label="m"),
    "in a scope": lambda fig: fig.add_scope(layer=0).add_node(1, 1, label="m"),
}


@pytest.mark.parametrize("add", DEFINES_M.values(), ids=DEFINES_M.keys())
def test_everything_with_a_name_can_be_needed(add) -> None:
    fig = node_on_layer_0()
    add(fig)
    fig.add_node(right_of="m", layer=1)
    assert drawn_layers(fig) == ["0", "1"]


@pytest.mark.parametrize("cell, order", [("m-2-1", ["0", "1"]), ("m-3-1", ["1", "0"])])
def test_cell_of_a_matrix(cell: str, order: list[str]) -> None:
    fig = node_on_layer_0()
    fig.add_matrix([["1", "2"], ["3"]], label="m")
    fig.add_coordinate("c", at=cell, layer=1)
    assert drawn_layers(fig) == order


@pytest.mark.parametrize(
    "options",
    [
        {"right_of": "elsewhere"},
        {"right_of": r"n\i"},
        {"pin": "above:a"},
        {"pin": "{above:right of=a}"},
        {"label_": "(a)"},
        {"content": "(a) right of=a"},
        {"right": "2cm"},
        {"options": ["draw={"]},
        {"at": "(0, 1)"},
    ],
    ids=str,
)
def test_no_layer_is_needed(options: dict) -> None:
    fig = node_on_layer_0()
    fig.add_node(0, 1, label="0")
    fig.add_node(**options, layer=1)
    assert drawn_layers(fig) == ["1", "0"]


def test_label_with_a_dot_goes_before_an_anchor() -> None:
    fig = node_on_layer_0("a.north")
    fig.add_node(1, 1, label="a", layer=2)
    fig.add_node(right_of="a.north", layer=1)
    assert drawn_layers(fig) == ["0", "1", "2"]


def test_anchor_of_a_label_with_a_dot() -> None:
    fig = node_on_layer_0("a.b")
    fig.add_node(right_of="a.b.north", layer=1)
    assert drawn_layers(fig) == ["0", "1"]


def test_relative_nodes_that_need_each_other() -> None:
    fig = node_on_layer_0()
    fig.add_node(right_of="a", layer=1, label="c")
    fig.add_node(right_of="c", layer=0)
    with pytest.raises(AssertionError, match="impossible"):
        fig.generate_tikz()
