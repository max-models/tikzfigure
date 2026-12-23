"""Spies in a figure that draws something beside its grid of subfigures."""

import pytest

from tikzfigure import TikzFigure
from tikzfigure.tests.test_grid_objects import KINDS, figure
from tikzfigure.tests.test_mixed_grid import pdflatex
from tikzfigure.tests.test_spy_layers import SPY, drawn

latex = [pytest.mark.latex, pdflatex]


def two_cells() -> tuple[TikzFigure, TikzFigure, TikzFigure]:
    fig = TikzFigure(rows=1, cols=2)
    return fig, fig.add_subfigure(width=0.4), fig.add_subfigure(width=0.4)


class TestSpyOfTheFigure:
    pytestmark = latex

    @pytest.mark.parametrize("kind", KINDS)
    @pytest.mark.parametrize("high", [1, "main"])
    @pytest.mark.parametrize("spy_layer", [0, 1])
    def test_it_copies_every_layer(self, kind, high, spy_layer, tmp_path) -> None:
        fig = figure(kind)
        fig.add_node(-3, 0, content="Q", layer=high)  # first, but on top
        fig.add_node(-3, 0.1, content="B", layer=-1)
        fig.spy((-3, 0), at=(-3, 3), size="1cm", magnification=2, layer=spy_layer)
        texts = [t for t in drawn(fig, tmp_path / "a.pdf") if t.text in "BQ"]
        assert texts == [("B", 10), ("Q", 10), ("B", 20), ("Q", 20)]

    def test_it_copies_a_node_of_a_subfigure(self, tmp_path) -> None:
        fig, first, second = two_cells()
        first.add_node(0, 0, content="B", layer=2)
        node = second.add_node(0, 0, content="C", label="c", layer=3)
        fig.add_node(-3, 0, content="D", layer=1)
        fig.spy(node, at=(-3, 3), size="1cm", magnification=2)
        assert drawn(fig, tmp_path / "a.pdf") == [
            ("D", 10),
            ("B", 10),
            ("C", 10),
            ("C", 20),
        ]


class TestSpyOfASubfigure:
    pytestmark = latex

    @pytest.mark.parametrize("layer", [-1, 0, 1, "main"])
    @pytest.mark.parametrize("own_spy", [False, True])
    def test_it_is_one_piece_on_layer_0(self, layer, own_spy, tmp_path) -> None:
        fig, first, second = two_cells()
        first.add_node(0, 0, content="B", layer=5)
        first.add_node(0, 0.1, content="C", layer=-5)
        first.spy((0, 0), **SPY)
        second.add_node(0, 0, content="D", layer=-1)
        fig.add_node(-3, 0, content="O", layer=layer)
        if own_spy:
            fig.spy((-3, 0), at=(-3, 3), size="1cm", magnification=2)
        texts = drawn(fig, tmp_path / "a.pdf")
        copy = [("O", 20)] if own_spy else []
        piece = [("C", 10), ("B", 10), ("C", 20), ("B", 20)]
        behind = [("D", 10), ("O", 10)]
        expected = [*behind, *piece] if layer == -1 else [("D", 10), *piece, ("O", 10)]
        assert texts == expected + copy

    @pytest.mark.parametrize("own_layer", [-1, 0, 1])
    def test_it_has_one_layer(self, own_layer, tmp_path) -> None:
        fig = TikzFigure(rows=1, cols=1)
        sub = fig.add_subfigure()
        sub.add_node(0, 0, content="B", layer=1)
        sub.spy((0, 0), layer=1, **SPY)
        fig.add_node(-3, 0, content="O", layer=own_layer)
        piece = [("B", 10), ("B", 20)]
        own = [("O", 10)]
        texts = drawn(fig, tmp_path / "a.pdf")
        assert texts == (own + piece if own_layer < 0 else piece + own)

    @pytest.mark.parametrize("where", ["figure", "document"])
    def test_a_style_around_it_opens_the_scope(self, where, tmp_path) -> None:
        setup = r"\usetikzlibrary{spy}"
        if where == "document":
            setup += r"\tikzset{zoom/.style={spy using outlines}}"
        fig = TikzFigure(rows=1, cols=1, document_setup=setup)
        if where == "figure":
            fig.add_style("zoom", "spy using outlines")
        sub = fig.add_subfigure()
        sub._figure_setup = "zoom"
        sub.add_node(0, 0, content="B", layer=1)
        sub.add_node(1, 0, content="C", layer=0)
        sub.add_raw(r"\spy[size=1cm, magnification=2] on (0,0) in node at (2,2);")
        fig.add_node(-3, 0, content="O", layer=-1)
        texts = drawn(fig, tmp_path / "a.pdf")
        assert texts == [("O", 10), ("C", 10), ("B", 10), ("B", 20)]


def test_the_word_spy_moves_no_layer() -> None:
    fig, first, second = two_cells()
    first.add_node(0, 0, content="spy", layer=3)
    fig.add_node(0, 0, content="OWN", layer=1)
    code = fig.generate_tikz()
    assert r"\pgfsetlayers{main,1,3}" in code or r"\pgfsetlayers{main,0,1,3}" in code
    assert code.count(r"\pgfsetlayers") == 1


@pytest.mark.parametrize("target", ["object", "b", "b.north"])
def test_a_local_spy_scope_does_not_see_a_subfigure(target) -> None:
    fig, first, _ = two_cells()
    node = first.add_node(0, 0, content="B", label="b")
    with fig.add_spy_scope() as local:
        local.node(0, 0, content="A", label="a")
        local.spy(node if target == "object" else target, **SPY)
    with pytest.warns(UserWarning, match="outside of its spy scope"):
        fig.generate_tikz()


@pytest.mark.parametrize("own", [False, True])
def test_a_local_spy_scope_in_a_subfigure_warns(own) -> None:
    fig, first, _ = two_cells()
    node = first.add_node(0, 0, content="B", label="b", layer=1)
    with first.add_spy_scope() as local:
        local.node(0, 0, content="A", label="a")
        local.spy(node, **SPY)
    if own:
        fig.add_node(0, 0, content="O", layer=-1)
    with pytest.warns(UserWarning, match="outside of its spy scope"):
        fig.generate_tikz()


@pytest.mark.latex
@pdflatex
@pytest.mark.parametrize("own_layer", [None, -1, 1])
@pytest.mark.parametrize("copied", [False, True])
def test_a_spy_in_an_axis_beside_layers(own_layer, copied, tmp_path) -> None:
    fig = TikzFigure(rows=1, cols=2)
    axis = fig.subfigure_axis(xlim=(0, 1), ylim=(0, 1), width=0.4, axis_width="5cm")
    axis.add_plot([0, 1], [0, 1])
    axis.add_raw(r"\node at (0.2,0.8) {Q};")
    axis.spy((0.2, 0.8), at=(0.8, 0.2), size="1cm", magnification=2)
    sub = fig.add_subfigure(width=0.4)
    sub.add_node(0, 0, content="B", layer=1)
    sub.add_node(1, 0, content="C", layer=0)
    if own_layer is not None:
        fig.add_node(-3, 0, content="O", layer=own_layer)
    fig = fig.copy() if copied else fig
    texts = [t for t in drawn(fig, tmp_path / "a.pdf") if t.text in "BCOQ"]
    own = [] if own_layer is None else [("O", 10)]
    assert sorted(texts) == sorted([("B", 10), ("C", 10), ("Q", 10), ("Q", 20), *own])
    assert texts[-1] == ("Q", 20)  # the copy is over all layers


@pytest.mark.latex
@pdflatex
def test_a_spy_on_a_point_in_the_second_cell(tmp_path) -> None:
    fig, first, second = two_cells()
    first.add_node(0, 0, content="B", layer=1)
    second.add_node(0, 0, content="C", layer=1)
    second.add_node(1, 0, content="D", layer=-1)
    second.spy((1, 0), **SPY)
    fig.add_node(-3, 0, content="O", layer=2)
    texts = drawn(fig, tmp_path / "a.pdf")
    assert sorted(texts) == [("B", 10), ("C", 10), ("D", 10), ("D", 20), ("O", 10)]
