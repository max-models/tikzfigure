"""Whole figures in a grid of subfigures next to axes."""

import shutil
from itertools import count
from pathlib import Path
from typing import NamedTuple

import pytest

from tikzfigure import TikzFigure
from tikzfigure.units import TikzDimension

pdflatex = pytest.mark.skipif(
    shutil.which("pdflatex") is None, reason="pdflatex not installed"
)
RED, GREEN, BLUE = 0xFF0000, 0x00FF00, 0x0000FF


class Word(NamedTuple):
    x: float  # cm, to the right
    y: float  # cm, upwards
    color: int
    order: int  # what is drawn later is on top


def drawn(fig: TikzFigure, path: Path) -> dict[str, Word]:
    """The texts on the page."""
    pymupdf = pytest.importorskip("pymupdf")
    fig.compile_pdf(path)
    words: dict[str, Word] = {}
    order = count()
    with pymupdf.open(path) as pdf:
        assert len(pdf) == 1
        for block in pdf[0].get_text("dict", sort=False)["blocks"]:
            for line in block.get("lines", []):
                for span in line["spans"]:
                    x0, y0, x1, y1 = (v * 2.54 / 72 for v in span["bbox"])
                    words[span["text"]] = Word(
                        (x0 + x1) / 2, -(y0 + y1) / 2, span["color"], next(order)
                    )
    return words


def grid_with_axis() -> tuple[TikzFigure, TikzFigure]:
    fig = TikzFigure(rows=1, cols=2)
    subfigure = fig.add_subfigure(width=0.4)
    axis = fig.subfigure_axis(xlim=(0, 1), ylim=(0, 1), title="AXIS")
    axis.add_plot([0, 1], [0, 1])
    return fig, subfigure


def two_subfigures() -> tuple[TikzFigure, TikzFigure, TikzFigure]:
    fig = TikzFigure(rows=1, cols=2)
    return fig, fig.add_subfigure(width=0.4), fig.add_subfigure(width=0.4)


@pytest.mark.latex
@pdflatex
def test_layers_and_colors(tmp_path) -> None:
    fig, sub = grid_with_axis()
    sub.add_node(0, 0, content="TOP", layer=1, fill="red")
    sub.add_node(0, 0, content="LOW", layer=0, fill="blue")
    sub.add_node(1, 1, content="NAMED", layer="notes")
    sub.colorlet("mine", "blue")
    sub.add_node(2, 0, content="V", text="mine")
    words = drawn(fig, tmp_path / "a.pdf")
    assert {"TOP", "LOW", "NAMED", "V", "AXIS"} <= set(words)
    assert words["TOP"].order > words["LOW"].order
    assert words["V"].color == BLUE
    assert words["V"].x - words["TOP"].x == pytest.approx(2, abs=0.05)


@pytest.mark.latex
@pdflatex
def test_each_subfigure_keeps_its_definitions(tmp_path) -> None:
    fig, *subfigures = two_subfigures()
    for number, sub in enumerate(subfigures, start=1):
        sub.colorlet("mine", ["red", "green"][number - 1])
        sub.add_variable("v", number)
        sub.declare_function("f", "x", rf"{number}*\x")
        sub.add_style("big", text=["blue", "red"][number - 1])
        sub.add_node(0, 0, content=f"O{number}", text="mine")
        sub.add_node(r"\v", 0, content=f"V{number}", options=["big"])
        sub.add_node("f(1)", 1, content=f"F{number}")
    words = drawn(fig, tmp_path / "a.pdf")
    assert [words[w].color for w in ("O1", "O2", "V1", "V2")] == [RED, GREEN, BLUE, RED]
    for name in "VF":
        for number in (1, 2):
            shift = words[f"{name}{number}"].x - words[f"O{number}"].x
            assert shift == pytest.approx(number, abs=0.05)


@pytest.mark.latex
@pdflatex
def test_a_subfigure_can_redefine_a_name_of_the_figure(tmp_path) -> None:
    fig, own, other = two_subfigures()
    for figure, number, color in [(fig, 3, "blue"), (own, 1, "red")]:
        figure.colorlet("mine", color)
        figure.add_variable("v", number)
        figure.declare_function("f", "x", rf"{number}*\x")
        figure.add_style("big", text=color)
    for name, sub in [("own", own), ("other", other)]:
        sub.add_node(0, 0, content=f"O{name}", text="mine")
        sub.add_node(r"\v", 1, content=f"V{name}", options=["big"])
        sub.add_node("f(1)", 2, content=f"F{name}")
    words = drawn(fig, tmp_path / "a.pdf")
    for name, number, color in [("own", 1, RED), ("other", 3, BLUE)]:
        origin = words[f"O{name}"]
        assert origin.color == words[f"V{name}"].color == color
        for word in (words[f"V{name}"], words[f"F{name}"]):
            assert word.x - origin.x == pytest.approx(number, abs=0.05)


@pytest.mark.latex
@pdflatex
def test_a_redeclared_function_can_have_other_arguments(tmp_path) -> None:
    fig, own, other = two_subfigures()
    fig.declare_function("f", "x", r"3*\x")
    own.declare_function("f", ["x", "y"], r"\x+2*\y")
    for name, sub, call in [("own", own, "f(1,2)"), ("other", other, "f(1)")]:
        sub.add_node(0, 0, content=f"O{name}")
        sub.add_node(call, 1, content=f"F{name}")
    words = drawn(fig, tmp_path / "a.pdf")
    for name, number in [("own", 5), ("other", 3)]:
        shift = words[f"F{name}"].x - words[f"O{name}"].x
        assert shift == pytest.approx(number, abs=0.05)


def test_a_redeclared_function_counts_as_known_code() -> None:
    fig, own, _ = two_subfigures()
    for figure in (fig, own):
        figure.declare_function("f", "x", r"2*\x")
    own.add_node("f(1)", 0, content="A")
    code = fig.generate_standalone()
    assert "pgfplots" not in code
    assert "(node" not in code
    indents = {
        command: [
            len(line) - len(line.lstrip())
            for line in code.splitlines()
            if line.lstrip().startswith(command)
        ]
        for command in (r"\begin{scope}", r"\end{scope}")
    }
    assert indents[r"\begin{scope}"] == indents[r"\end{scope}"] != []
    own.add_raw(r"\csname relax\endcsname")
    code = fig.generate_standalone()
    assert "pgfplots" in code
    assert "(node" in code


@pytest.mark.latex
@pdflatex
@pytest.mark.parametrize("node_layer", [0, 2])
def test_paths_go_to_the_nodes_of_their_figure(node_layer, tmp_path) -> None:
    fig, *subfigures = two_subfigures()
    for number, sub in enumerate(subfigures, start=1):
        sub.add_node(0, 0, content=f"O{number}")
        a = sub.add_node(2 * number, 0, label="a", content="A", layer=node_layer)
        middle = {"content": f"M{number}"}
        sub.draw([a, (0, 3)], center=True, segment_options=[{"node": middle}])
    words = drawn(fig, tmp_path / "a.pdf")
    for number in (1, 2):
        shift = words[f"M{number}"].x - words[f"O{number}"].x
        assert shift == pytest.approx(number, abs=0.05)


@pytest.mark.latex
@pdflatex
def test_libraries_packages_and_options(tmp_path) -> None:
    fig, sub = grid_with_axis()
    sub.usetikzlibrary("shapes.geometric")
    sub.add_package("siunitx")
    sub._append_figure_setup_items(["scale=2", "every node/.style={text=red}"])
    sub.add_node(0, 0, content="O", shape="star")
    sub.add_node(1, 0, content=r"\num{7}")
    sub.spy((1, 0), at=(2, 2), size="1cm", magnification=2)
    code = fig.generate_standalone()
    assert code.count("shapes.geometric") == code.count("{siunitx}") == 1
    words = drawn(fig, tmp_path / "a.pdf")
    assert words["O"].color == RED
    assert words["7"].x - words["O"].x >= 2 - 0.05


def test_names_needed_twice_are_loaded_once() -> None:
    fig, first, second = two_subfigures()
    for figure in (fig, first, second):
        figure.usetikzlibrary("shapes.geometric")
        figure.add_package("siunitx")
    code = fig.generate_standalone()
    assert code.count("shapes.geometric") == code.count("{siunitx}") == 1
    assert fig.tikz_libraries == ["shapes.geometric"]


@pytest.mark.latex
@pdflatex
def test_axes_of_a_subfigure(tmp_path) -> None:
    fig, first, second = two_subfigures()
    inner = first.axis2d(xlim=(0, 1), ylim=(0, 1), title="INNER", layer=0)
    inner.add_plot([0, 1], [0, 1])
    first.add_node(0, 0, content="N", layer=1)
    second.add_node(0, -2, content="M")
    second.subfigure_axis(axis_width="4cm", title="LEFT").add_plot([0, 1], [0, 1])
    second.subfigure_axis(axis_width="4cm", title="RIGHT").add_plot([0, 1], [1, 0])
    words = drawn(fig, tmp_path / "a.pdf")
    assert {"INNER", "N", "M", "LEFT", "RIGHT"} <= set(words)
    assert words["N"].order > words["INNER"].order
    assert words["N"].x < words["INNER"].x < words["M"].x < words["LEFT"].x


def test_a_grid_in_a_subfigure_is_refused() -> None:
    _, sub = grid_with_axis()
    with pytest.raises(ValueError, match="only be used with grid layout"):
        sub.add_subfigure()


@pytest.mark.latex
@pdflatex
def test_empty_subfigure(tmp_path) -> None:
    fig, _ = grid_with_axis()
    assert "AXIS" in drawn(fig, tmp_path / "a.pdf")
    fig, _, second = two_subfigures()
    second.add_node(0, 0, content="B")
    assert set(drawn(fig, tmp_path / "b.pdf")) == {"B"}


@pytest.mark.parametrize("label", ["main", "above"])
def test_named_layers_are_above_the_numbers(label) -> None:
    fig, sub = grid_with_axis()
    sub.add_node(0, 0, content="A", layer=label)
    sub.add_node(0, 0, content="B", layer=10)
    sub.add_node(0, 0, content="C", layer=9)
    first = "" if label == "main" else "main,"
    code = fig.generate_tikz()
    assert f"\\pgfsetlayers{{{first}9,10,{label}}}" in code
    assert "\\pgfdeclarelayer{main}" not in code
    assert "pgfonlayer" not in fig.generate_tikz(use_layers=False)


def test_one_layer_needs_no_declaration() -> None:
    fig, first, second = two_subfigures()
    first.add_node(0, 0, content="A", layer=3)
    second.add_node(0, 0, content="B", layer=1)
    assert "layer" not in fig.generate_tikz()


def test_output_unit() -> None:
    fig, sub = two_subfigures()[:2]
    sub.add_node(TikzDimension(1, "cm"), 0, content="A")
    grid = TikzFigure(rows=1, cols=2)
    for width, axis in enumerate(
        [sub.axis2d(), sub.subfigure_axis(), grid.subfigure_axis()], start=2
    ):
        axis.add_plot([0, 1], [0, 1], line_width=TikzDimension(width, "cm"))
    code = fig.generate_tikz(output_unit="mm")
    assert r"\node at ({10mm}, {0}) {A};" in code
    assert "line width=20mm" in code and "line width=30mm" in code
    assert "line width=40mm" in grid.generate_tikz(output_unit="mm")
    grid.add_subfigure()
    assert "line width=40mm" in grid.generate_tikz(output_unit="mm")


@pytest.mark.latex
@pdflatex
def test_spy(tmp_path) -> None:
    pymupdf = pytest.importorskip("pymupdf")
    fig, sub = grid_with_axis()
    sub.add_node(0, 0, content="SEEN")
    sub.spy((0, 0), at=(3, 3), size="2cm", magnification=2)
    fig.compile_pdf(tmp_path / "a.pdf")
    with pymupdf.open(tmp_path / "a.pdf") as pdf:
        heights = [
            word[3] - word[1] for word in pdf[0].get_text("words") if word[4] == "SEEN"
        ]
    assert len(heights) == 2
    assert max(heights) == pytest.approx(2 * min(heights), rel=0.01)
