"""Where spies look and put their copies, as drawn by pdflatex."""

import shutil
from pathlib import Path
from typing import Any, NamedTuple

import pytest

from tikzfigure import TikzFigure
from tikzfigure.core.spy import Spy
from tikzfigure.parser import parse_tikz

pytestmark = [
    pytest.mark.latex,
    pytest.mark.skipif(
        shutil.which("pdflatex") is None, reason="pdflatex not installed"
    ),
]
SPY: dict[str, Any] = {"size": "1cm", "magnification": 2}
CM = 72 / 2.54


class Text(NamedTuple):
    text: str
    size: int  # 10 for a node, 20 for its copy at twice the size
    x: float  # cm
    y: float


def drawn(fig: TikzFigure, path: Path) -> list[Text]:
    """The letters A to F on the page, from left to right."""
    pymupdf = pytest.importorskip("pymupdf")
    fig.compile_pdf(path)
    with pymupdf.open(path) as pdf:
        spans = [
            span
            for block in pdf[0].get_text("dict", clip=pdf[0].rect)["blocks"]
            for line in block.get("lines", [])
            for span in line["spans"]
        ]
    texts = []
    for span in spans:
        x0, y0, x1, y1 = (value / CM for value in span["bbox"])
        size = round(span["size"])
        # the baseline and the half height of a capital, not of the font
        y = -span["origin"][1] / CM + 0.34 * span["size"] / CM
        if span["text"].strip() in set("ABCDEF"):
            texts.append(Text(span["text"].strip(), size, (x0 + x1) / 2, y))
    return sorted(texts, key=lambda text: text.x)


def offsets(texts: list[Text], letter: str = "A") -> list[tuple[float, float]]:
    """From each letter of normal size to its copy, both sorted from the left."""
    nodes = [text for text in texts if text[:2] == (letter, 10)]
    copies = [text for text in texts if text[:2] == (letter, 20)]
    assert len(nodes) == len(copies) > 0, texts
    return [
        (
            pytest.approx(copy.x - node.x, abs=0.05),
            pytest.approx(copy.y - node.y, abs=0.05),
        )
        for node, copy in zip(nodes, copies)
    ]


@pytest.mark.parametrize("on", [(0, 0), "0,0", "(90:0)", "0cm,0"])
def test_a_spy_in_a_shifted_scope(on, tmp_path) -> None:
    fig = TikzFigure()
    with fig.add_scope(xshift="3cm") as shifted:
        with shifted.add_spy_scope(mode="outlines", **SPY) as spies:
            spies.node(0, 0, content="A")
            spies.spy(on, at=(2, 1))
    assert offsets(drawn(fig, tmp_path / "a.pdf")) == [(2, 1)]


def test_a_shifted_scope_in_a_spy_scope(tmp_path) -> None:
    fig = TikzFigure()
    with fig.add_spy_scope(**SPY) as spies:
        with spies.add_scope(options=["xshift=3cm", "rotate=90"]) as shifted:
            shifted.node(0, 0, content="A", label="a")
            shifted.spy("a", at=(2, 1))
    assert offsets(drawn(fig, tmp_path / "a.pdf")) == [(-1, 2)]


def test_spies_in_a_mixed_grid(tmp_path) -> None:
    fig = TikzFigure(rows=1, cols=2)
    for letter in "AB":
        sub = fig.add_subfigure()
        sub.add_node(0, 0, content=letter)
        sub.spy((0, 0), at=(2, 1), **SPY)
    texts = drawn(fig, tmp_path / "a.pdf")
    assert offsets(texts, "A") == offsets(texts, "B") == [(2, 1)]


def test_a_spy_in_a_scaled_picture(tmp_path) -> None:
    fig = TikzFigure(figure_setup="scale=2")
    fig.add_node(1, 1, content="A")
    fig.spy((1, 1), at=(2, 0.5), **SPY)
    assert offsets(drawn(fig, tmp_path / "a.pdf")) == [(2, -1)]


@pytest.mark.parametrize("place", ["figure", "grid", "mixed grid", "side by side"])
def test_spies_in_an_axis(place, tmp_path) -> None:
    fig = TikzFigure(rows=1, cols=2) if "grid" in place else TikzFigure()
    if place == "mixed grid":
        fig.add_subfigure(width=0.3).add_node(0, 0, content="E")
    limits = {"xlim": (0, 1), "ylim": (0, 1)}
    axis = fig.axis2d(**limits) if place == "figure" else fig.subfigure_axis(**limits)
    axis.add_plot([0, 1], [0, 1])
    axis.add_raw(r"\node at (0.2,0.2) {A}; \node at (0.4,0.2) {B};")
    axis.add_raw(r"\node at (0.2,0.8) {C}; \node at (0.4,0.8) {D};")
    axis.spy(on="axis cs:0.2,0.2", at=(0.2, 0.8), **SPY)
    axis.spy(on=(0.4, 0.2), at="axis cs:0.4,0.8", **SPY)
    texts = drawn(fig, tmp_path / "a.pdf")
    found = {(text.text, text.size): text for text in texts}
    for letter, there in ("AC", "BD"):
        copy, node = found[letter, 20], found[there, 10]
        assert copy.x == pytest.approx(node.x, abs=0.05)
        assert copy.y == pytest.approx(node.y, abs=0.05)


def test_a_restored_axis_of_a_grid_takes_a_spy() -> None:
    fig = TikzFigure(rows=1, cols=1)
    fig.subfigure_axis()
    copy = fig.copy()
    copy._subfigure_grid[0, 0][0].spy((0, 0), at=(1, 1), **SPY)
    assert "spy scope" in copy.generate_tikz()
    assert "spy" in copy.tikz_libraries
    assert "spy scope" not in fig.generate_tikz()


@pytest.mark.parametrize("on", [(0.5, 0.2, 0.2), "node"])
def test_a_spy_in_3d(on, tmp_path) -> None:
    fig = TikzFigure(ndim=3)
    fig.plot3d([0, 1], [0, 1], [0, 1])
    node = fig.add_node(0.5, 0.2, 0.2, content="A")
    fig.add_node(0.8, 0.5, 0.2, content="B")
    fig.spy(node if on == "node" else on, at=(0.8, 0.5, 0.2), **SPY)
    a, *_ = texts = drawn(fig, tmp_path / "a.pdf")
    (copy,) = [text for text in texts if text.size == 20]
    (b,) = [text for text in texts if text.text == "B"]
    assert (a.text, copy.text) == ("A", "A")
    assert (copy.x, copy.y) == pytest.approx((b.x, b.y), abs=0.05)


def test_a_spy_in_nested_loops(tmp_path) -> None:
    fig = TikzFigure()
    with fig.add_scope(xshift="1cm") as shifted, shifted.add_spy_scope() as spies:
        with spies.add_loop("x", [0, 1.5]) as x, x.add_loop("m", [1, 2]) as m:
            m.add_node("\\x + 4*\\m", 0, content="A")
            with m.add_scope(yshift="\\m cm") as inner:
                inner.spy(
                    ("\\x + 4*\\m", "-\\m"),
                    at=("\\x + 4*\\m", 1),
                    size="1cm",
                    magnification="\\m",
                    node_label="copy \\x",
                )
    texts = drawn(fig, tmp_path / "a.pdf")
    # the copies of m = 1, on the left, have the size of the nodes
    assert [text.size for text in texts[:4]] == [10] * 4
    assert sorted(text.size for text in texts[4:]) == [10, 10, 20, 20]
    for one, other in zip(texts[0::2], texts[1::2]):
        low, high = sorted((one, other), key=lambda text: text.y)
        rise = 2 if one in texts[:4] else 3
        assert high.y - low.y == pytest.approx(rise, abs=0.05)
        assert high.x == pytest.approx(low.x, abs=0.05)


def test_a_loop_over_pairs(tmp_path) -> None:
    fig = TikzFigure()
    with fig.add_spy_scope(**SPY) as spies:
        with spies.add_loop("x/\\y", ["0/1", "1.5/2"]) as loop:
            loop.add_node("\\x", 0, content="A")
            loop.add(Spy(("\\x", 0), at=("\\x", "\\y")))
    assert offsets(drawn(fig, tmp_path / "a.pdf")) == [(0, 1), (0, 2)]
    parsed = parse_tikz(fig.generate_standalone()).figure
    assert offsets(drawn(parsed, tmp_path / "b.pdf")) == [(0, 1), (0, 2)]


def test_a_spy_on_names_can_come_first(tmp_path) -> None:
    fig = TikzFigure()
    fig.spy("$(a)!0.5!(b)$", at="c.center", **SPY)
    fig.add_node(-1, 0, label="a")
    fig.add_node(1, 0, label="b")
    fig.add_node(0, 0, content="A")
    fig.add_node(0, 2, label="c")
    assert offsets(drawn(fig, tmp_path / "a.pdf")) == [(0, 2)]


def test_a_spy_without_a_place_for_its_copy(tmp_path) -> None:
    fig = TikzFigure(figure_setup="scale=2")
    fig.add_node(1, 0, content="A")
    fig.spy((1, 0), **SPY)
    assert offsets(drawn(fig, tmp_path / "a.pdf")) == [(0, 0)]


def test_an_overlay_spy_leaves_the_size_of_the_page(tmp_path) -> None:
    pymupdf = pytest.importorskip("pymupdf")
    sizes = []
    for name in ("without", "with"):
        fig = TikzFigure()
        fig.add_node(0, 0, content="A")
        if name == "with":
            fig.spy((0, 0), at=(5, 5), options=["overlay"], **SPY)
        fig.compile_pdf(tmp_path / f"{name}.pdf")
        with pymupdf.open(tmp_path / f"{name}.pdf") as pdf:
            sizes.append(tuple(pdf[0].rect))
    assert sizes[0] == pytest.approx(sizes[1], abs=0.1)


def two_spies() -> TikzFigure:
    fig = TikzFigure()
    fig.add_node(0, 0, content="A", label="a")
    fig.spy((0, 0), at=(0, 2), comment="first", **SPY)
    fig.spy("a", at=(2, 0), **SPY)
    return fig


def test_the_code_names_the_points() -> None:
    code = two_spies().generate_tikz(skip_header=True)
    assert [line.strip() for line in code.splitlines()[2:-1]] == [
        "% first",
        r"\coordinate (spy target 1) at ({0}, {0});",
        r"\coordinate (spy copy 1) at ({0}, {2});",
        r"\spy[magnification=2, size=1cm] on (spy target 1) in node at (spy copy 1);",
        r"\coordinate (spy copy 2) at ({2}, {0});",
        r"\spy[magnification=2, size=1cm] on (a) in node at (spy copy 2);",
    ]


@pytest.mark.parametrize("where", ["label", "document"])
def test_the_names_of_the_user_are_left_alone(where) -> None:
    fig = two_spies()
    if where == "label":
        fig.add_coordinate("spy target 1", 5, 5)
    else:
        fig = TikzFigure(document_setup=r"\def\mine{(spy copy 1)}")
        fig.spy((0, 0), at=(1, 1), **SPY)
    code = fig.generate_tikz()
    assert "coordinate (spy target 2)" in code
    assert code.count("coordinate (spy target 1)") == (where == "label")
    assert "coordinate (spy copy 1)" not in code


def test_the_code_is_parsed_back() -> None:
    code = two_spies().generate_tikz()
    assert parse_tikz(code).figure.generate_tikz() == code
