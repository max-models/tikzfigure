"""3D figures without a plot."""

import re
import shutil
from pathlib import Path

import pytest

from tikzfigure import TikzFigure
from tikzfigure.math import Var
from tikzfigure.units import cm

pdflatex = pytest.mark.skipif(
    shutil.which("pdflatex") is None, reason="pdflatex not installed"
)
RED, BLUE, BLACK = (255, 0, 0), (0, 0, 255), (0, 0, 0)
DPI = 100


class Page:
    """The drawn page: the centers of its texts, and its pixels."""

    def __init__(self, fig: TikzFigure, path: Path) -> None:
        pymupdf = pytest.importorskip("pymupdf")
        fig.compile_pdf(path)
        with pymupdf.open(path) as pdf:
            assert len(pdf) == 1
            self.words = {
                word[4]: ((word[0] + word[2]) / 2, (word[1] + word[3]) / 2)
                for word in pdf[0].get_text("words")
            }
            self.pixels = pdf[0].get_pixmap(dpi=DPI)

    def count(self, color: tuple[int, int, int]) -> int:
        samples = bytes(self.pixels.samples)
        return sum(
            tuple(samples[i : i + 3]) == color for i in range(0, len(samples), 3)
        )

    def dark(self) -> int:
        samples = bytes(self.pixels.samples)
        return sum(max(samples[i : i + 3]) < 128 for i in range(0, len(samples), 3))


def axis_points(fig: TikzFigure) -> list[str]:
    """The coordinates of the invisible plots."""
    code = fig.generate_tikz()
    return re.findall(
        r"\\addplot3\[draw=none, forget plot\] coordinates \{(.*)\};", code
    )


def two_nodes(layer: int | str = 1, **options) -> TikzFigure:
    fig = TikzFigure(ndim=3, **options)
    fig.add_node(0, 0, 0, content="A")
    fig.add_node(1, 0, 0, content="B", layer=layer)
    return fig


@pytest.mark.latex
@pdflatex
@pytest.mark.parametrize("layer", [0, 1, "main"])
@pytest.mark.parametrize(
    "options", [{}, {"grid": True}, {"show_axes": True}], ids=["plain", "grid", "axes"]
)
def test_nodes_are_drawn(layer, options, tmp_path) -> None:
    words = Page(two_nodes(layer, **options), tmp_path / "a.pdf").words
    assert words["B"][0] - words["A"][0] > 50


@pytest.mark.latex
@pdflatex
@pytest.mark.parametrize("grid", [False, True])
@pytest.mark.parametrize("above", [1, "main"])
def test_the_higher_layer_is_on_top(above, grid, tmp_path) -> None:
    fig = TikzFigure(ndim=3, grid=grid)
    fig.add_node(0, 0, 0, fill="blue", minimum_size="1cm", layer=above)
    fig.add_node(0, 0, 0, fill="red", minimum_size="2cm")
    page = Page(fig, tmp_path / "a.pdf")
    blue = (DPI / 2.54) ** 2
    assert page.count(BLUE) == pytest.approx(blue, rel=0.1)
    if not grid:  # nothing is cut
        assert page.count(RED) == pytest.approx(3 * blue, rel=0.1)


@pytest.mark.latex
@pdflatex
def test_only_a_path(tmp_path) -> None:
    fig = TikzFigure(ndim=3)
    fig.draw([(0, 0, 0), (1, 1, 1)], line_width="2pt")
    page = Page(fig, tmp_path / "a.pdf")
    assert page.pixels.width > 200
    assert page.dark() > 200


@pytest.mark.latex
@pdflatex
def test_a_path_to_a_node_on_a_higher_layer(tmp_path) -> None:
    fig = TikzFigure(ndim=3)
    b = fig.add_node(1, 0, 2, content="B", layer=1)
    middle = {"content": "M"}
    fig.draw([(0, 0, 0), b], center=True, segment_options=[{"node": middle}])
    fig.add_node(0, 0, 0, content="A")
    words = Page(fig, tmp_path / "a.pdf").words
    for a, m, b in zip(words["A"], words["M"], words["B"], strict=True):
        assert m == pytest.approx((a + b) / 2, abs=0.5)


@pytest.mark.latex
@pdflatex
def test_expressions_and_variables(tmp_path) -> None:
    fig = TikzFigure(ndim=3)
    fig.add_variable("q", 2)
    fig.add_node(0, 0, 0, content="A")
    fig.add_node(r"\q*cos(60)", "max(0,0)", 0, content="B")
    fig.add_node(Var("q"), 0, 0, content="C")
    words = Page(fig, tmp_path / "a.pdf").words
    assert words["C"][0] - words["A"][0] == pytest.approx(
        2 * (words["B"][0] - words["A"][0]), abs=0.5
    )


@pytest.mark.latex
@pdflatex
def test_only_raw_code_and_a_node_beside_another(tmp_path) -> None:
    fig = TikzFigure(ndim=3)
    fig.add_raw(r"\node (a) at (axis cs:3,0,0) {A};")
    fig.add_node(content="B", right_of="a")
    assert axis_points(fig) == ["({0}, {0}, {0}) ({1}, {1}, {1})"]
    words = Page(fig, tmp_path / "a.pdf").words
    assert words["B"][0] > words["A"][0]


@pytest.mark.latex
@pdflatex
def test_the_range_with_a_loop_compiles(tmp_path) -> None:
    fig = TikzFigure(ndim=3)
    fig.add_node(0, 0, 0, content="A")
    fig.add_node(1, 0, 0, content="B")
    with fig.add_loop("i", [0, 4]) as i:
        with fig.add_loop("j", [1, 2]) as j:
            fig.add_node(i, j, 0)
    code = fig.generate_standalone()
    assert axis_points(fig) == ["({0}, {0}, {0}) ({1}, {0}, {0})", r"({\i}, {\j}, {0})"]
    # a loop is not drawn in an axis yet: compile its part of the range alone
    ranges, _ = code.split(r"\node", 1)
    other = TikzFigure(ndim=3)
    other.add_raw(
        ranges.split("]\n", 2)[-1] + r"\node at (axis cs:0,0,0) {A};"
        r"\node at (axis cs:1,0,0) {B};"
    )
    near = Page(two_nodes(), tmp_path / "a.pdf").words
    wide = Page(other, tmp_path / "b.pdf").words
    ratio = (wide["B"][0] - wide["A"][0]) / (near["B"][0] - near["A"][0])
    assert ratio == pytest.approx(1 / 4, rel=0.05)


def test_the_points_of_all_kinds_of_objects() -> None:
    fig = TikzFigure(ndim=3)
    fig.circle((1, 7), 0.5)
    fig.rectangle((0, 0), (3, 2), layer=1)
    fig.add_coordinate("c", 2, 2, -4)
    with fig.add_scope() as scope:
        scope.draw([(0, 0, 9), (1, 1, 1)])
        with fig.add_scope() as inner:
            inner.add_node(-5, 0, 0)
    assert axis_points(fig) == ["({-5}, {0}, {-4}) ({3}, {7}, {9})"]


def test_values_that_are_written() -> None:
    fig = TikzFigure(ndim=3)
    fig.add_node(1234567.5, 1e-9, 0)
    assert axis_points(fig) == ["({1234567.5}, {1e-09}, {0})"]
    fig = TikzFigure(ndim=3)
    fig.add_node(1 * cm, 0, 0)
    fig.add_node(float("nan"), 0, 0)
    length = (1 * cm).to("mm")
    code = fig.generate_tikz(output_unit="mm")
    assert f"coordinates {{({{{length}}}, {{0}}, {{0}})}};" in code


def test_other_figures_have_no_extra_plot() -> None:
    plot = TikzFigure(ndim=3)
    plot.plot3d([0, 1], [0, 1], [0, 1])
    raw = TikzFigure(ndim=3)
    raw.add_raw(r"\addplot3 coordinates {(0,0,0) (1,1,1)};")
    flat = TikzFigure()
    for fig in (plot, raw, flat):
        fig.add_node(0, 0, 0 if fig.ndim == 3 else None, layer=1)
    for fig in (plot, raw, flat, TikzFigure(ndim=3)):
        code = fig.generate_tikz()
        assert "forget plot" not in code
        assert "clip=false" not in code


def test_only_the_grid_is_clipped() -> None:
    assert "clip=false" in two_nodes().generate_tikz()
    assert "clip=false" not in two_nodes(grid=True).generate_tikz()
