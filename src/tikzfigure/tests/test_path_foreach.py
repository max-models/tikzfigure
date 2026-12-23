"""Nodes on a path, alone, at a position and repeated by foreach."""

import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from tikzfigure import TikzFigure
from tikzfigure.codegen import run_generated_code
from tikzfigure.core.coordinate import TikzCoordinate
from tikzfigure.core.node import Node
from tikzfigure.math import sin
from tikzfigure.parser import parse_tikz
from tikzfigure.units import TikzDimension

REPEATED = {
    "connector": "node",
    "content": r"\x",
    "at": (r"\x", 0),
    "foreach": {"x": [1, 2, 3]},
}
ISSUE = r"\draw (0, 0) node foreach \x in {1,2,3} at (\x, 0) {\x};"


def path_with(**node) -> str:
    fig = TikzFigure()
    path = fig.draw([(0, 0)], segment_options=[{"connector": "node", **node}])
    return path.to_tikz().strip()


def test_example() -> None:
    fig = TikzFigure()
    fig.draw([(0, 0)], segment_options=[REPEATED])
    assert ISSUE in fig.generate_tikz()


@pytest.mark.parametrize("where", ["figure", "scope", "loop"])
def test_builder(where: str) -> None:
    fig = TikzFigure()
    place = {
        "figure": lambda: fig,
        "scope": fig.add_scope,
        "loop": lambda: fig.add_loop("i", [1]),
    }[where]()
    a = place.add_node(0, 0, label="a")
    b = place.add_node(4, 0, label="b")
    node = {"content": r"\x", "at": (r"\x", 0), "foreach": {"x": [1, 2, 3]}}
    path = place.draw(
        a.to(b).node(**node, options=["draw"], fill="red").to(a), color="blue"
    )
    assert path.to_tikz() == (
        r"\draw[color=blue] (a) to (b) node foreach \x in {1,2,3} [draw, fill=red] "
        "at (\\x, 0) {\\x} to (a);\n"
    )


def test_node_of_a_segment() -> None:
    fig = TikzFigure()
    node = {"content": r"\p", "pos": r"\p", "foreach": {"p": [0.2, 0.8]}}
    path = fig.draw([(0, 0), (4, 0)], segment_options=[{"node": node}])
    assert r"to node foreach \p in {0.2,0.8} [pos=\p] {\p} (4, 0);" in path.to_tikz()


@pytest.mark.parametrize(
    "values, text",
    [
        ([5], "5"),
        (range(2), "0,1"),
        (range(10), "0,1,...,9"),
        (range(10, 0, -5), "10,5"),
        ([0, "...", 4], "0,...,4"),
        (["red", 0.5], "red,0.5"),
        ((n for n in (1, 2)), "1,2"),
        ([TikzDimension(1, "cm")], "1cm"),
        (np.array([1, 2]), "1,2"),
        (["a,b", "c"], "{a,b},c"),
        (["{a,b}", "(1,2)"], "{a,b},{(1,2)}"),
        (["{a},b", "(a),b"], "{{a},b},{(a),b}"),
        (["", " a "], "{},a"),
    ],
    ids=str,
)
def test_values(values, text: str) -> None:
    code = path_with(foreach={"x": values})
    assert code == rf"\draw (0, 0) node foreach \x in {{{text}}} {{}};"


def test_nested_loops() -> None:
    code = path_with(at=(r"\x", r"\y"), foreach={"x": [1, 2], "y": [3, 4]})
    assert r"node foreach \x in {1,2} foreach \y in {3,4} at (\x, \y) {}" in code


@pytest.mark.parametrize(
    "foreach, error",
    [
        ({"x": []}, ValueError),
        ({"x": range(0)}, ValueError),
        ({}, ValueError),
        ({r"\x": [1]}, ValueError),
        ({"x1": [1]}, ValueError),
        ({"x": "1,2"}, TypeError),
        ({"x": 3}, TypeError),
        (["x", [1]], ValueError),
    ],
    ids=str,
)
def test_no_loop(foreach, error: type[Exception]) -> None:
    with pytest.raises(error, match="foreach"):
        path_with(foreach=foreach)


@pytest.mark.parametrize(
    "at, text",
    [
        ((r"2*\x", -1), r"(2*\x, -1)"),
        ((r"sin(\x)", r"min(\x,1)"), r"({sin(\x)}, {min(\x,1)})"),
        ((r"{1,2,3}[\x]", 0), r"({{1,2,3}[\x]}, 0)"),
        ((1, 2, 3), "(1, 2, 3)"),
        ([1, 2], "(1, 2)"),
        (TikzCoordinate(1, 2), "(1, 2)"),
        ((TikzDimension(1, "cm"), 0), "(1cm, 0)"),
        ("a.north", "(a.north)"),
        (r"(30*\x:2)", r"(30*\x:2)"),
        (Node(0, 0, label="a"), "(a)"),
    ],
    ids=str,
)
def test_position(at, text: str) -> None:
    assert path_with(content="A", at=at) == rf"\draw (0, 0) node at {text} {{A}};"


def test_expressions() -> None:
    fig = TikzFigure()
    x = fig.add_loop("x", [1]).var
    code = path_with(content=x, at=(2 * x, sin(x)), foreach={"x": [1, 2]})
    assert r"{\x};" in code
    assert code.count(r"\x") == 4 and "{sin(" in code


@pytest.mark.parametrize("at", ["", " ", 5, (1,), (1, 2, 3, 4)], ids=repr)
def test_no_position(at) -> None:
    with pytest.raises(ValueError, match="position|length"):
        path_with(at=at)


def test_position_without_a_label() -> None:
    with pytest.raises(ValueError, match="label"):
        path_with(at=Node(0, 0))


def test_position_between_two_points() -> None:
    segment = {"connector": "--", "node": {"content": "A", "at": (1, 1)}}
    with pytest.raises(ValueError, match="'connector': 'node'"):
        TikzFigure().draw([(0, 0), (1, 0)], segment_options=[segment])


def test_foreach_of_a_segment() -> None:
    with pytest.raises(ValueError, match="not to a segment"):
        path = Node(0, 0, label="a").to(Node(1, 0, label="b"), foreach={"x": [1]})
        TikzFigure().draw(path)


def test_option_is_a_reference() -> None:
    fig = TikzFigure()
    fig.draw([(0, 0), (1, 1)], layer=1)
    fig.add_node(0, 0, label="a")
    node = {"connector": "node", "right_of": "a"}
    fig.draw([(0, 0)], segment_options=[node], layer=1)
    code = fig.generate_tikz()
    assert code.index(r"\node (a)") < code.index("right of=a")


def test_output_unit() -> None:
    fig = TikzFigure()
    node = {"content": "A", "at": (TikzDimension(1, "cm"), 0)}
    path = fig.draw([(0, 0)], segment_options=[{"connector": "node", **node}])
    assert "at (10mm, 0)" in path.to_tikz("mm")


def test_the_dictionary_of_the_user_is_not_changed() -> None:
    node = {"connector": "node", "foreach": {"x": range(9)}, "at": [0, 0]}
    path_with(**node)
    assert node == {"connector": "node", "foreach": {"x": range(9)}, "at": [0, 0]}


def full_figure() -> TikzFigure:
    fig = TikzFigure()
    a = fig.add_node(0, 0, content="A")
    b = fig.add_node(9, 0, label="b", content="B")
    x = fig.add_loop("i", [1]).var
    node = {"content": x, "pos": x / 9, "foreach": {"i": range(1, 9)}}
    fig.draw(a.to(b).node(r"\x", at=a, foreach={"x": [1, 2]}, yshift=r"\x cm"))
    fig.draw([(0, 0), (9, 0)], segment_options=[{"connector": "--", "node": node}])
    fig.draw([(0, 0)], segment_options=[REPEATED])
    return fig


def test_saved_and_copied() -> None:
    fig = full_figure()
    restored = TikzFigure.from_dict(json.loads(json.dumps(fig.to_dict())))
    assert str(restored) == str(fig) == str(fig.copy())
    assert run_generated_code(fig.to_python()).generate_tikz() == str(fig)


def test_parser_keeps_it_as_raw_tikz() -> None:
    code = "\\begin{tikzpicture}\n    " + ISSUE + "\n\\end{tikzpicture}"
    result = parse_tikz(code)
    assert ISSUE in result.figure.generate_tikz()
    assert ["node" in d.reason for d in result.diagnostics] == [True]


def test_position_is_a_reference() -> None:
    fig = TikzFigure()
    fig.draw([(0, 0), (1, 1)], layer=1)
    a = fig.add_node(0, 0, content="A")
    fig.add_node(1, 0, content="B")
    fig.draw([(0, 0)], segment_options=[{"connector": "node", "at": a}], layer=1)
    code = fig.generate_tikz()
    assert r"\node (node0)" in code and "node1" not in code
    assert code.index(r"\node (node0)") < code.index("node at (node0)")


def drawn_words(path: Path, **node) -> list[tuple[str, int, int]]:
    """The words on the page, with their places in mm from node A."""
    pymupdf = pytest.importorskip("pymupdf")
    fig = TikzFigure()
    fig.usetikzlibrary("calc")
    a = fig.add_node(0, 0, label="a", content="A")
    b = fig.add_node(4, 0, label="b", content="B")
    fig.draw(a.to(b).node(**node))
    fig.compile_pdf(path)
    with pymupdf.open(path) as pdf:
        words = [
            (word[4], (word[0] + word[2]) / 2, (word[1] + word[3]) / 2)
            for word in pdf[0].get_text("words")
        ]
    (_, x0, y0) = next(word for word in words if word[0] == "A")
    mm = 25.4 / 72
    return sorted((w, round((x - x0) * mm), round((y0 - y) * mm)) for w, x, y in words)


@pytest.mark.latex
@pytest.mark.skipif(shutil.which("pdflatex") is None, reason="pdflatex not installed")
@pytest.mark.parametrize(
    "at, places",
    [
        (r"$(a)!\x/4!(b)$", [(10, 0), (20, 0)]),
        (r"$(a)+(\x,\x)$", [(10, 10), (20, 20)]),
        (r"(b |- 0,\x)", [(40, 10), (40, 20)]),
        (r"([yshift=\x cm]a.center)", [(0, 10), (0, 20)]),
        ((r"\x", r"max(\x,2)"), [(10, 20), (20, 20)]),
        ((r"{1,3}[\x-1]", 1), [(10, 10), (30, 10)]),
    ],
    ids=str,
)
def test_positions_are_drawn(at, places, tmp_path) -> None:
    words = drawn_words(tmp_path / "a.pdf", content=r"\x", at=at, foreach={"x": [1, 2]})
    for number, (x, y) in enumerate(places, start=1):
        assert any(
            word == str(number) and abs(x - x1) <= 1 and abs(y - y1) <= 1
            for word, x1, y1 in words
        ), words


@pytest.mark.latex
@pytest.mark.skipif(shutil.which("pdflatex") is None, reason="pdflatex not installed")
def test_each_value_is_one_node(tmp_path) -> None:
    values = ["(a),b", "{c},d", "(1,2),(3,4)", "{e,f}", "(5,6)", "g"]
    words = drawn_words(tmp_path / "a.pdf", content=r"\x", foreach={"x": values})
    assert sorted(word for word, _, _ in words) == sorted(
        ["A", "B", "(a),b", "c,d", "(1,2),(3,4)", "e,f", "(5,6)", "g"]
    )


@pytest.mark.latex
@pytest.mark.skipif(shutil.which("pdflatex") is None, reason="pdflatex not installed")
def test_every_node_is_drawn(tmp_path) -> None:
    pymupdf = pytest.importorskip("pymupdf")
    fig = TikzFigure()
    fig.draw([(0, 0)], segment_options=[REPEATED])
    grid = {"x": [1, 2], "y": range(5, 9)}
    node = {"content": r"\x\y", "at": (r"2*\x", r"sin(\y)-\y"), "foreach": grid}
    fig.draw([(0, 0)], segment_options=[{"connector": "node", **node}])
    fig.compile_pdf(tmp_path / "a.pdf")
    with pymupdf.open(tmp_path / "a.pdf") as pdf:
        words = sorted(pdf[0].get_text().split())
    assert words == sorted("1 2 3 15 16 17 18 25 26 27 28".split())
    full_figure().compile_pdf(tmp_path / "b.pdf")
