"""Brackets in the components of a coordinate."""

import shutil
from pathlib import Path

import pytest

from tikzfigure import TikzFigure
from tikzfigure.core.coordinate import TikzCoordinate
from tikzfigure.math import Var

PRODUCT = "(1+1)*(2+1)"


@pytest.mark.parametrize(
    "value, text",
    [
        (PRODUCT, PRODUCT),
        (r"(\i+1)*(\i+2)", r"(\i+1)*(\i+2)"),
        ("(1)+2*(3)", "(1)+2*(3)"),
        (r"(\i+1)", r"\i+1"),
        ("(max(1,2)+1)", "max(1,2)+1"),
        ("((1+1)*2)", "((1+1)*2)"),
        ("((1+1)*(2+1))", "((1+1)*(2+1))"),
        ("(1))+((2)", "(1))+((2)"),
        ("((1)", "((1)"),
        ("(1+(2)", "(1+(2)"),
        ("(", "("),
        ("", ""),
        (-1, "-1"),
    ],
    ids=str,
)
def test_only_a_pair_around_everything_is_removed(value, text) -> None:
    assert TikzCoordinate(value, 0).to_tikz() == f"({{{text}}}, {{0}})"
    assert TikzCoordinate(0, value).to_tikz() == f"({{0}}, {{{text}}})"
    assert (
        TikzCoordinate(0, 1, value).to_tikz() == f"(axis cs:{{0}}, {{1}}, {{{text}}})"
    )


def test_expression() -> None:
    i = Var("i")
    assert TikzCoordinate((i + 1) * (i + 2), i + 1).to_tikz() == (
        r"({((\i + 1) * (\i + 2))}, {\i + 1})"
    )


@pytest.mark.parametrize(
    "value, text",
    [
        (PRODUCT, f"{{{PRODUCT}}}"),
        (f"{{{PRODUCT}}}", f"{{{PRODUCT}}}"),
        ("max(1,2)", "{max(1,2)}"),
        ("(1+max(1,2))", "{1+max(1,2)}"),
        (r"(\i+1)", r"\i+1"),
        ("1+1", "1+1"),
        (2, "2"),
    ],
    ids=str,
)
def test_points_of_a_path(value, text) -> None:
    path = TikzFigure().draw([(value, 0), (0, value)])
    assert path.label_list == [f"({text}, 0)", f"(0, {text})"]


def x_of_words(fig: TikzFigure, path: Path) -> dict[str, float]:
    """The place of each word on the page, in cm to the right of the word A."""
    pymupdf = pytest.importorskip("pymupdf")
    fig.compile_pdf(path)
    with pymupdf.open(path) as pdf:
        x = {w[4]: (w[0] + w[2]) / 2 for w in pdf[0].get_text("words")}
    return {word: (place - x["A"]) * 2.54 / 72 for word, place in x.items()}


@pytest.mark.latex
@pytest.mark.skipif(shutil.which("pdflatex") is None, reason="pdflatex not installed")
def test_products_are_drawn_at_their_place(tmp_path) -> None:
    fig = TikzFigure()
    fig.add_node(0, 0, content="A")
    fig.add_node(PRODUCT, 0, content="B")
    with fig.loop("i", [1]) as i:
        fig.add_node((i + 1) * (i + 4), 1, content="C")
        fig.add_node(r"(\i+1)*(\i+3)", 2, content="D")
    at_the_end = {"connector": "node", "content": "E"}
    fig.draw([(0, 3), (PRODUCT, 3)], segment_options=[{}, at_the_end])
    places = x_of_words(fig, tmp_path / "a.pdf")
    assert places == pytest.approx({"A": 0, "B": 6, "C": 10, "D": 8, "E": 6}, abs=0.05)
