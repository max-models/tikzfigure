"""Spies in figures with several layers, as drawn by pdflatex."""

import shutil
from pathlib import Path
from typing import Any, NamedTuple

import pytest

from tikzfigure import TikzFigure
from tikzfigure.parser import parse_tikz

pytestmark = [
    pytest.mark.latex,
    pytest.mark.skipif(
        shutil.which("pdflatex") is None, reason="pdflatex not installed"
    ),
]
SPY: dict[str, Any] = {"at": (2, 2), "size": "1cm", "magnification": 2}


class Text(NamedTuple):
    text: str
    size: int  # 10 for a node, 20 for its copy at twice the size


def drawn(fig: TikzFigure, path: Path) -> list[Text]:
    """The texts on the page, from the lowest to the highest."""
    pymupdf = pytest.importorskip("pymupdf")
    fig.compile_pdf(path)
    with pymupdf.open(path) as pdf:
        spans = [
            span
            for block in pdf[0].get_text("rawdict", sort=False)["blocks"]
            for line in block.get("lines", [])
            for span in line["spans"]
        ]
    return [
        Text(char["c"], round(char["bbox"][3] - char["bbox"][1]))
        for span in spans
        for char in span["chars"]
    ]


def two_layers(fig: TikzFigure, low: int | str = 0, high: int | str = 1) -> None:
    fig.add_node(0, 0, content="A", layer=low)
    fig.add_node(1, 0, content="B", layer=high)


@pytest.mark.parametrize("spy_layer", [0, 1])
@pytest.mark.parametrize("grid", [False, True])
def test_a_spy_copies_what_is_on_the_layers(spy_layer, grid, tmp_path) -> None:
    fig = TikzFigure(grid=grid)
    two_layers(fig)
    fig.spy((0, 0), layer=spy_layer, **SPY)
    assert drawn(fig, tmp_path / "a.pdf") == [("A", 10), ("B", 10), ("A", 20)]


def test_a_spy_sees_every_layer(tmp_path) -> None:
    fig = TikzFigure()
    two_layers(fig)
    fig.spy((1, 0), **SPY)
    fig.spy((0, 0), **SPY | {"at": (-2, 2)}, layer=1)
    copies = [("B", 20), ("A", 20)]
    assert drawn(fig, tmp_path / "a.pdf") == [("A", 10), ("B", 10), *copies]


@pytest.mark.parametrize("subfigure", [False, True])
@pytest.mark.parametrize(
    ("low", "high"), [(9, 10), (0, "main"), ("a", "main"), ("main", "z")]
)
def test_the_copy_has_the_order_of_the_layers(low, high, subfigure, tmp_path) -> None:
    fig = TikzFigure(rows=1, cols=1) if subfigure else TikzFigure()
    drawing = fig.add_subfigure() if subfigure else fig
    drawing.add_node(0, 0, content="B", layer=high)  # first, but on top
    drawing.add_node(0, 0.1, content="A", layer=low)
    drawing.spy((0, 0), **SPY)
    texts = drawn(fig, tmp_path / "a.pdf")
    assert texts == [("A", 10), ("B", 10), ("A", 20), ("B", 20)]


@pytest.mark.parametrize("style", [False, True])
def test_a_spy_scope_on_a_layer(style, tmp_path) -> None:
    fig = TikzFigure()
    fig.add_node(1, 0, content="B", layer=1)
    if style:
        fig.usetikzlibrary("spy")
        fig.add_style("zoom", "spy using outlines")
        scope = fig.add_scope(options=["zoom"])
    else:
        scope = fig.add_spy_scope(mode="outlines")
    with scope as local:
        local.node(0, 0, content="A")
        local.spy((0, 0), **SPY)
    texts = drawn(fig, tmp_path / "a.pdf")
    assert sorted(texts) == [("A", 10), ("A", 20), ("B", 10)]


def test_a_spy_in_a_subfigure_leaves_the_others_alone(tmp_path) -> None:
    fig = TikzFigure(rows=1, cols=3)
    for column, (low, high) in enumerate(["CD", "AB", "EF"]):
        sub = fig.add_subfigure(width=0.3)
        name = f"n{column}"
        sub.add_node(0, 0, content=low, label=name, layer=0)
        sub.add_node(1, 0, content=high, layer=1)
        if column == 1:
            sub.spy(name, **SPY)
    texts = drawn(fig, tmp_path / "a.pdf")
    assert sorted(texts) == [("A", 10), ("A", 20), *((c, 10) for c in "BCDEF")]
    order = [text for text, _ in texts]
    assert max(map(order.index, "CE")) < min(map(order.index, "DF"))


@pytest.mark.parametrize("mode", ["outlines", "overlays"])
def test_a_figure_with_spy_options(mode, tmp_path) -> None:
    fig = TikzFigure()
    fig.configure_spy_scope(mode=mode, size="1cm", magnification=2)
    two_layers(fig)
    fig.spy((0, 0), at=(2, 2))
    assert drawn(fig, tmp_path / "a.pdf") == [("A", 10), ("B", 10), ("A", 20)]


def test_a_spy_scope_hidden_in_the_document_setup(tmp_path) -> None:
    fig = TikzFigure(
        figure_setup="zoom",
        document_setup=r"\usetikzlibrary{spy}\tikzset{zoom/.style={spy using outlines}}",
    )
    two_layers(fig)
    fig.add_raw(r"\spy[size=1cm, magnification=2] on (0,0) in node at (2,2);")
    assert drawn(fig, tmp_path / "a.pdf") == [("A", 10), ("B", 10), ("A", 20)]


@pytest.mark.parametrize(
    ("picture", "settings"),
    [
        (r"\tikz\node{A};", {}),
        (r"\begin{tikzpicture}\node{A};\end{tikzpicture}", {}),
        (r"\begin{pgfpicture}\pgftext{A}\end{pgfpicture}", {}),
        (r"\pgfpicture\pgftext{A}\endpgfpicture", {}),
        (r"\begin{tikzcd}A\end{tikzcd}", {"extra_packages": ["tikz-cd"]}),
        (r"\tcbox{A}", {"extra_packages": ["tcolorbox"]}),
        (r"\mine", {"document_setup": r"\newcommand{\mine}{\tikz\node{A};}"}),
    ],
)
def test_a_picture_in_a_node_is_drawn(picture, settings, tmp_path) -> None:
    fig = TikzFigure(**settings)
    fig.add_node(0, 0, content=picture)
    fig.add_node(1, 0, content="B", layer=1)
    assert drawn(fig, tmp_path / "a.pdf") == [("A", 10), ("B", 10)]


def test_a_picture_in_a_style_is_drawn(tmp_path) -> None:
    fig = TikzFigure()
    fig.add_style("mine", r"label={\tikz\node{A};}")
    fig.add_node(0, 0, content="C", options=["mine"])
    fig.add_node(3, 0, content="B", layer=1)
    assert sorted(drawn(fig, tmp_path / "a.pdf")) == [("A", 10), ("B", 10), ("C", 10)]


def test_a_subfigure_with_a_picture_and_a_spy(tmp_path) -> None:
    fig = TikzFigure(
        rows=1, cols=1, document_setup=r"\newcommand{\mine}{\tikz\node{A};}"
    )
    sub = fig.add_subfigure()
    sub.add_node(0, 0, content=r"\mine")
    sub.add_node(1, 0, content="B", layer=1)
    sub.spy((0, 0), layer=1, **SPY)
    assert drawn(fig, tmp_path / "a.pdf") == [("A", 10), ("B", 10), ("A", 20)]


@pytest.mark.parametrize("subfigure", [False, True])
@pytest.mark.parametrize("setup", [None, r"\newcommand{\R}{R}"])
@pytest.mark.parametrize("spy", [False, True])
def test_raw_tikz_can_use_the_layers(subfigure, setup, spy, tmp_path) -> None:
    grid = {"rows": 1, "cols": 1} if subfigure else {}
    fig = TikzFigure(document_setup=setup, **grid)
    drawing = fig.add_subfigure() if subfigure else fig
    drawing.add_raw(r"\begin{pgfonlayer}{1}\node at (1,0) {B};\end{pgfonlayer}")
    drawing.add_node(0, 0, content="A")
    drawing.add_node(2, 0, content="C", layer=1)
    if spy:
        drawing.spy((0, 0), **SPY)
    copy = [("A", 20)] if spy else []
    texts = drawn(fig, tmp_path / "a.pdf")
    assert texts == [("A", 10), ("B", 10), ("C", 10), *copy]


def test_an_axis_in_raw_tikz_is_drawn(tmp_path) -> None:
    fig = TikzFigure()
    fig.add_raw(
        r"\begin{axis}[hide axis]\addplot coordinates {(0,0)} node {A};\end{axis}"
    )
    fig.add_node(-1, 0, content="B", layer=1)
    assert drawn(fig, tmp_path / "a.pdf") == [("A", 10), ("B", 10)]


@pytest.mark.parametrize(
    "target", ["object", "b", "(b.north)", (1.0, 0), "(1, 0)", "1cm,0.0", ("1", "0")]
)
@pytest.mark.parametrize("layer", [0, 1])
@pytest.mark.parametrize("style", [False, True])
def test_a_spy_that_cannot_see_its_target_warns(target, layer, style) -> None:
    fig = TikzFigure()
    outside = fig.add_node(1, 0, content="B", label="b", layer=layer)
    if style:
        fig.add_style("zoom", "spy using outlines")
    local = fig.add_scope(options=["zoom"]) if style else fig.add_spy_scope()
    with local.add_scope() as inner:
        inner.node(0, 0, content="A", label="a")
        inner.spy(outside if target == "object" else target, **SPY)
    with pytest.warns(UserWarning, match="outside of its spy scope"):
        fig.generate_tikz()


@pytest.mark.filterwarnings("error")
def test_a_spy_that_sees_its_target_does_not_warn() -> None:
    fig = TikzFigure()
    two_layers(fig)
    with fig.add_spy_scope() as local:
        local.node(0, 1, content="C", label="c")
        for target in ("c", (0, 1), (5, 5)):
            local.spy(target, **SPY)
    with fig.add_spy_scope(xshift="3cm") as shifted:
        shifted.spy((0, 0), **SPY)  # not where the node of the figure is
    fig.spy((1, 0), **SPY)
    fig.generate_tikz()


def test_a_spy_loads_and_labels_nothing_more() -> None:
    fig = TikzFigure()
    two_layers(fig)
    fig.spy((0, 0), **SPY)
    code = fig.generate_standalone()
    assert "pgfplots" not in code
    assert "(node" not in code
    (last,) = [line for line in code.splitlines() if "insertlayers" in line]
    assert last == r"    \csname pgf@insertlayers\endcsname"


def test_the_code_of_the_layers_is_parsed_back() -> None:
    fig = TikzFigure()
    two_layers(fig)
    fig.spy((0, 0), **SPY)
    code = fig.generate_tikz()
    result = parse_tikz(code)
    assert [diagnostic.statement for diagnostic in result.raw] == [r"\pgfkeys"]
    assert result.figure.generate_tikz() == code
