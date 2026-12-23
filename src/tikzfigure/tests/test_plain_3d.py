"""3D figures without a plot."""

import math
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
    assert axis_points(fig) == ["({-5}, {0}, {-4}) ({3}, {7.5}, {9})"]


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


def limits(fig: TikzFigure) -> tuple[list[float], list[float]]:
    """The lowest and the highest corner, of a figure with numbers only."""
    (points,) = axis_points(fig)
    columns = zip(
        *(
            [float(v) for v in re.findall(r"\{(.*?)\}", point)]
            for point in points.split(") (")
        ),
        strict=True,
    )
    low, high = zip(*((min(c), max(c)) for c in columns), strict=True)
    return list(low), list(high)


SHAPES = {
    "circle": (lambda f: f.circle((1, 2, 3), 100), [-99, -98, 3], [101, 102, 3]),
    "ellipse": (lambda f: f.ellipse((0, 0), 100, 50), [-100, -50, 0], [100, 50, 0]),
    "arc": (lambda f: f.arc((100, 0), 0, 90, 100), [0, 0, 0], [100, 100, 0]),
    "half": (lambda f: f.arc((0, 0), 180, -30, 50), [0, -25, 0], [100, 50, 0]),
    "square": (lambda f: f.square((0, 0), 10, rotation=0), [-10, -10, 0], [10, 10, 0]),
    "line": (lambda f: f.line((0, 0), (5, 200)), [0, 0, 0], [5, 200, 0]),
    "parabola": (
        lambda f: f.parabola((0, 0), (4, 0), bend=(2, 90)),
        [0, 0, 0],
        [4, 90, 0],
    ),
    "paper": (lambda f: f.circle((1, 2), "3cm"), [1, 2, 0], [1, 2, 0]),
    "no z": (lambda f: f.draw([(1, 1), (2, 2, 9)]), [1, 1, 0], [2, 2, 9]),
    "text": (
        lambda f: f.draw(
            [(0, 0, 0), (1, 0, 0)],
            segment_options=[
                {"connector": "to"},
                {"connector": "node", "at": "(axis cs:200,{1},3)", "content": "N"},
            ],
        ),
        [0, 0, 0],
        [200, 1, 3],
    ),
    "path arc": (
        lambda f: f.draw(
            [(0, 0, 0), (100, 0, 0)],
            segment_options=[
                {"connector": "to"},
                {"connector": "arc", "start_angle": 0, "end_angle": 90, "radius": 50},
                {"connector": "arc", "start_angle": 0, "end_angle": 90, "radius": 50},
            ],
        ),
        [0, 0, 0],
        [100, 100, 0],
    ),
}


ARCS = {
    "keys": {"start_angle": 0, "end_angle": 90, "x_radius": 50, "y_radius": 20},
    "delta": {"start_angle": 0, "delta_angle": 90, "radius": 50, "y_radius": 20},
    "options": {
        "options": ["start angle=0", "end angle=90", "x radius=50", "y radius=20"]
    },
    "one text": {"options": ["start angle=0, end angle=90, radius=50, y radius=20"]},
}


@pytest.mark.latex
@pdflatex
@pytest.mark.parametrize("name", ARCS)
@pytest.mark.parametrize("grid", [False, True])
def test_all_forms_of_an_arc_in_a_path(name, grid, tmp_path) -> None:
    fig = TikzFigure(ndim=3, grid=grid)
    arc = {"connector": "arc", **ARCS[name]}
    fig.draw([(0, 0, 0), (1, 0, 0)], segment_options=[{"connector": "to"}, arc])
    assert limits(fig) == (pytest.approx([-49, 0, 0]), pytest.approx([1, 20, 0]))
    assert Page(fig, tmp_path / "a.pdf").pixels.width < 5 * DPI


def test_an_arc_that_was_read_from_code() -> None:
    code = r"\draw (0,0,0) -- (1,0,0) arc[start angle=0, end angle=90, radius=50];"
    fig = TikzFigure(
        ndim=3,
        tikz_code=f"\\begin{{tikzpicture}}\n{code}\n\\end{{tikzpicture}}",
    )
    assert limits(fig) == (pytest.approx([-49, 0, 0]), pytest.approx([1, 50, 0]))


def test_a_spy_is_in_the_range() -> None:
    fig = TikzFigure(ndim=3)
    fig.add_node(0, 0, 0)
    fig.spy((3, 0), at=(0, 7), size="1cm", magnification=2)
    assert limits(fig) == ([0, 0, 0], [3, 7, 0])


@pytest.mark.latex
@pdflatex
@pytest.mark.parametrize("name", SHAPES)
@pytest.mark.parametrize("grid", [False, True])
def test_the_extent_of_a_shape(name, grid, tmp_path) -> None:
    add, low, high = SHAPES[name]
    fig = TikzFigure(ndim=3, grid=grid)
    add(fig)
    assert limits(fig) == (pytest.approx(low), pytest.approx(high))
    page = Page(fig, tmp_path / "a.pdf")
    assert max(page.pixels.width, page.pixels.height) < 5 * DPI


@pytest.mark.latex
@pdflatex
def test_the_extent_of_expressions(tmp_path) -> None:
    fig = TikzFigure(ndim=3)
    fig.add_variable("r", 100)
    fig.circle((0, 0), r"\r")
    fig.arc((0, 0), 0, r"\r", 100)
    fig.add_plot(r"\t", r"0.01*\t^2", variable="t", domain=(0, 200), samples=9)
    assert r"domain={0:200}, samples={9}] ({\t}, {0.01*\t^2}, {0});" in (
        fig.generate_tikz()
    )
    page = Page(fig, tmp_path / "a.pdf")
    assert 150 < page.pixels.width < 5 * DPI


def test_an_arc_with_an_expression_is_in_the_range() -> None:
    fig = TikzFigure(ndim=3)
    fig.arc((5, 0), 210, r"\a", 100)
    functions = {
        "cos": lambda angle: math.cos(math.radians(angle)),
        "sin": lambda angle: math.sin(math.radians(angle)),
    }
    corners = [
        [eval(value, functions) for value in re.findall(r"\{(.*?)\}", point)]
        for point in axis_points(fig)[0].split(") (")
    ]
    x, y = 5 + 100 * math.cos(math.radians(30)), 50
    assert corners == [
        pytest.approx([x - 100, y - 100, 0]),
        pytest.approx([x + 100, y + 100, 0]),
    ]


@pytest.mark.latex
@pdflatex
def test_a_function_alone(tmp_path) -> None:
    fig = TikzFigure(ndim=3, show_axes=True)
    fig.add_plot("0", domain=(0, 100))
    page = Page(fig, tmp_path / "a.pdf")
    assert "100" in page.words
    assert page.pixels.width < 5 * DPI


@pytest.mark.latex
@pdflatex
def test_nodes_with_a_place_on_a_path(tmp_path) -> None:
    fig = TikzFigure(ndim=3, grid=True)
    fig.draw(
        [(0, 0, 0), (1, 0, 0)],
        segment_options=[
            {"connector": "to"},
            {"connector": "node", "at": (200, 0, 0), "content": "N"},
            {
                "connector": "node",
                "foreach": {"x": range(100, 401, 100)},
                "at": (r"-\x", 0, 0),
                "content": r"F\x",
            },
        ],
    )
    assert axis_points(fig) == [
        "({0}, {0}, {0}) ({200}, {0}, {0})",
        r"({-\x}, {0}, {0})",
    ]
    words = Page(fig, tmp_path / "a.pdf").words
    assert words["F400"][0] < words["F100"][0] < words["N"][0]


@pytest.mark.latex
@pdflatex
def test_only_a_real_plot_counts_as_one(tmp_path) -> None:
    fig = TikzFigure(ndim=3)
    fig.add_node(0, 0, 0, content="A", comment=r"like \addplot3")
    fig.add_node(1, 0, 0, content=r"\texttt{\string\addplot}")
    fig.add_raw("% \\addplot3 coordinates {(0,0,0)};")
    assert len(axis_points(fig)) == 1
    assert "A" in Page(fig, tmp_path / "a.pdf").words
    for container in ("scope", "raw"):
        fig = TikzFigure(ndim=3)
        with fig.add_scope() as scope:
            if container == "raw":
                scope.add_raw(r"50\% \addplot3 coordinates {(0,0,0) (1,1,1)};")
            else:
                fig.plot3d([0, 1], [0, 1], [0, 1])
        assert axis_points(fig) == []


@pytest.mark.parametrize(
    "at", ["a", "a.north", "30:2cm", "$(0,0)!0.5!(1,1)$", "node cs:name=a,angle=9"]
)
def test_places_that_only_tex_knows(at) -> None:
    fig = TikzFigure(ndim=3)
    fig.add_coordinate("c", at=at)
    fig.add_node(2, 0, 0)
    assert limits(fig) == ([2, 0, 0], [2, 0, 0])
