"""Spies in a figure that draws something beside its grid of subfigures."""

import pytest

from tikzfigure import TikzFigure
from tikzfigure.core.spy_targets import opens_spy_scope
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


@pytest.mark.latex
@pdflatex
def test_the_copy_shows_an_axis_beside_the_objects_of_a_subfigure(tmp_path) -> None:
    fig = TikzFigure(rows=1, cols=1)
    sub = fig.add_subfigure()
    sub.add_node(0, 0, content="B", layer=2)
    axis = sub.subfigure_axis(xlim=(0, 1), ylim=(0, 1), title="T", axis_width="4cm")
    axis.add_plot([0, 1], [0, 1])
    sub.spy((1.2, 2.9), at=(6, 2), size="3cm", magnification=2)
    fig.add_node(-3, 0, content="O", layer=1)
    texts = [t for t in drawn(fig, tmp_path / "a.pdf") if t.text == "T"]
    assert texts == [("T", 10), ("T", 20)]


SPY_STYLE = "zoom/.style={spy using outlines={circle, size=1cm}}"


@pytest.mark.parametrize("used", [False, True])
@pytest.mark.parametrize(
    "where", ["figure", "subfigure", "figure_setup", "document", "tikzstyle", "chain"]
)
def test_only_a_spy_style_in_use_makes_one_piece(where, used) -> None:
    setups = {
        "figure_setup": {"figure_setup": SPY_STYLE},
        "document": {"document_setup": rf"\tikzset{{{SPY_STYLE}}}"},
        "tikzstyle": {"document_setup": r"\tikzstyle{zoom}=[spy using outlines]"},
        "chain": {
            "document_setup": rf"\tikzset{{zoom/.style={{far}}, {SPY_STYLE.replace('zoom', 'far')}}}"
        },
    }
    fig = TikzFigure(rows=1, cols=1, **setups.get(where, {}))
    sub = fig.add_subfigure()
    if used:
        sub._figure_setup = "scale=1, zoom"
    if where in ("figure", "subfigure"):
        styled = fig if where == "figure" else sub
        styled.add_style("zoom", "spy using outlines")
    sub.add_node(0, 0, content="S", layer=3)
    fig.add_node(0, 0, content="O", layer=1)
    code = fig.generate_tikz()
    assert ("{subfigures with spies}" in code) == used


@pytest.mark.parametrize(
    ("options", "definitions", "expected"),
    [
        ("zoom=1", "zoom/.style 2 args={spy using outlines={#1}{#2}}", True),
        ("zoom=1", "zoom/.style args={#1 and #2}{spy using outlines}", True),
        ("zoom", "zoom/.style n args={1}{red}, spy using outlines", False),
        ("zoom", "zoom/.style={spy using outlines={a={b={c={d={e}}}}}}", True),
        ("style={zoom}", "zoom/.style={spy scope}", True),
        ("style=zoom", "/tikz/zoom/.style=spy scope", True),
        ("zoom", "zoom/.append style={spy scope}, zoom/.append style=red", True),
        ("zoom", "zoom/.style={far}, far/.style={zoom}", False),
        ("zoom", r"\tikzstyle{zoom}=[red, spy using outlines={circle}]", True),
        ("my zoom, zoomed", "zoom/.style={spy scope}", False),
        ("zoom/.style={spy scope}, red", "", False),
        ("zoom/.style={spy scope}, zoom", "", True),
        ("zoom", "zoom/.style={spy scope", True),
        ("zoom", "zoom/.style=", False),
        ("zoom", "zoom/.style={far}, far/.style={text=\\}}, spy scope", False),
        ("", "", False),
        ("red, % c\n  zoom", "zoom/.style={spy scope}", True),
        ("red, % zoom", "zoom/.style={spy scope}", False),
        ("zoom", "a/.style={red}, % red :-}\n  zoom/.style={spy scope}", True),
        ("zoom", "text=5\\%, zoom/.style={spy scope}", True),
        ("zoom", "zoom/.code={\\pgfkeysalso{spy scope}}", True),
        ("red", "zoom/.code={\\pgfkeysalso{spy scope}}", False),
        ("zoom", "zoom/.style/.expanded={spy scope}", True),
        ("zoom", "red, spy scope", False),
    ],
)
def test_the_options_that_open_a_spy_scope(options, definitions, expected) -> None:
    assert opens_spy_scope(options, definitions) == expected


@pytest.mark.parametrize(
    ("setup", "expected"),
    [
        ("\\tikzset{%\n  zoom/.style={spy scope},%\n}", True),
        ("\\tikzset{\n  % the magnifier\n  far/.style={spy scope},\n}", False),
        ("% spy scope", False),
        (r"\usetikzlibrary{spy}", False),
        # nobody can tell whether the options use the macro
        (r"\newcommand{\zoom}{spy scope}", True),
    ],
)
def test_the_code_before_the_picture_opens_a_spy_scope(setup, expected) -> None:
    assert opens_spy_scope("red, zoom", setup=setup) == expected


@pytest.mark.latex
@pdflatex
@pytest.mark.parametrize(
    "style",
    [
        "%\n  zoom/.style={{{spy}}}",
        "a/.style={{red}}, % red\n  zoom/.style={{{spy}}}",
        "zoom/.code={{\\pgfkeysalso{{{spy}}}}}",
    ],
)
def test_a_style_beside_comments_or_from_code_makes_a_copy(style, tmp_path) -> None:
    style = style.format(spy="spy using outlines={circle, size=1cm, magnification=2}")
    setup = f"\\usetikzlibrary{{spy}}\n\\tikzset{{{style}}}"
    fig = TikzFigure(rows=1, cols=1, document_setup=setup)
    sub = fig.add_subfigure()
    sub._figure_setup = "zoom"
    sub.add_node(0, 0, content="B", layer=2)
    sub.add_node(0, 0.1, content="C", layer=0)
    sub.add_raw(r"\spy on (0,0) in node at (3,3);")
    fig.add_node(-3, 0, content="O", layer=1)
    texts = drawn(fig, tmp_path / "a.pdf")
    assert sorted(texts) == [("B", 10), ("B", 20), ("C", 10), ("C", 20), ("O", 10)]


@pytest.mark.parametrize("position", ["$(x)!0.5!(y)$", "$(y)!0.5!(x)$"])
def test_a_position_between_an_own_node_and_one_of_a_subfigure_warns(position) -> None:
    fig = TikzFigure(rows=1, cols=1)
    fig.add_subfigure().add_node(1, 0, content="B", label="y")
    with fig.add_spy_scope() as local:
        local.node(-3, 0, content="A", label="x")
        local.spy(position, **SPY)
    with pytest.warns(UserWarning, match="outside of its spy scope") as warned:
        fig.generate_tikz()
    assert len(warned) == 1


def test_every_scope_can_be_a_spy_scope() -> None:
    fig = TikzFigure(
        rows=1,
        cols=1,
        document_setup=r"\tikzset{every scope/.style={spy using outlines}}",
    )
    fig.add_subfigure().add_node(0, 0, content="S", layer=3)
    fig.add_node(0, 0, content="O", layer=1)
    assert "{subfigures with spies}" in fig.generate_tikz()


@pytest.mark.filterwarnings("error")
@pytest.mark.parametrize("target", ["object", "x"])
def test_a_name_in_the_scope_and_in_a_subfigure_does_not_warn(target) -> None:
    fig = TikzFigure(rows=1, cols=1)
    fig.add_subfigure().add_node(0, 0, content="B", label="x")
    with fig.add_spy_scope() as local:
        node = local.node(0, 0, content="A", label="x")
        local.spy(node if target == "object" else target, **SPY)
    fig.generate_tikz()


def test_the_warning_comes_once() -> None:
    fig = TikzFigure(rows=1, cols=1)
    fig.add_subfigure().add_node(0, 0, content="B", label="b")
    with fig.add_spy_scope() as local:
        local.spy("b", **SPY)
    with pytest.warns(UserWarning, match="outside of its spy scope") as warned:
        fig._render_marked()
    assert len(warned) == 1


@pytest.mark.parametrize("setup", [None, r"\usetikzlibrary{spy}"])
def test_a_grid_that_only_mentions_spies_is_as_before(setup) -> None:
    fig, first, second = two_cells()
    fig._document_setup = setup
    fig.add_style("spyglass", "red")
    first.add_node(0, 0, content="B", layer=1)
    first.add_node(1, 0, content="C", layer="main")
    second.add_node(0, 0, content="D", layer=-1)
    code = fig.generate_tikz()
    assert r"\pgfsetlayers{1,main}" in code
    # a subfigure draws its layers itself, but the picture does not
    assert code.split(r"\end{scope}")[-1].split() == [r"\end{tikzpicture}"]


@pytest.mark.parametrize("spied", [None, "spy", "raw"])
def test_only_an_axis_with_a_spy_copies_the_layers_of_a_grid(spied) -> None:
    fig = TikzFigure(rows=1, cols=2, document_setup=r"\usetikzlibrary{spy}")
    axis = fig.subfigure_axis(xlim=(0, 1), ylim=(0, 1), width=0.4)
    axis.add_raw(r"\node at (0.2,0.8) {spy, \spyglass};")
    if spied == "spy":
        axis.spy((0.2, 0.8), **SPY)
    elif spied == "raw":
        axis.add_raw(r"\spy on (0.2,0.8) in node at (0.8,0.2);")
    sub = fig.add_subfigure(width=0.4)
    sub.add_node(0, 0, content="B", layer=1)
    sub.add_node(1, 0, content="C", layer=-1)
    code = fig.generate_tikz()
    end = code.split(r"\end{scope}")[-1]
    assert (r"\csname pgf@insertlayers\endcsname" in end) == bool(spied)


def test_a_spy_in_axes_side_by_side_copies_the_layers() -> None:
    fig = TikzFigure()
    fig.subfigure_axis(width=0.4)
    fig.subfigure_axis(width=0.4).spy((0.2, 0.8), **SPY)
    assert fig._axes_have_spies()
