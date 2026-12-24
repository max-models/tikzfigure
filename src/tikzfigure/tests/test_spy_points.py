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


@pytest.mark.parametrize("grid", [False, True])
def test_a_restored_axis_takes_a_spy(grid) -> None:
    fig = TikzFigure(rows=1, cols=1) if grid else TikzFigure()
    fig.subfigure_axis()
    copy = fig.copy()
    axis, *_ = copy._subfigure_grid[0, 0] if grid else copy._subfigure_axes[0]
    axis.spy((0, 0), at=(1, 1), **SPY)
    assert "spy scope" in copy.generate_tikz()
    assert "spy" in copy.tikz_libraries
    assert "spy scope" not in fig.generate_tikz()


@pytest.mark.parametrize("on", ["a", "node cs:name=a", "$(a)+(0,0)$", "[xshift=0]a"])
@pytest.mark.parametrize("node_first", [False, True])
def test_a_spy_on_a_name_in_an_axis(on, node_first, tmp_path) -> None:
    fig = TikzFigure()
    axis = fig.axis2d(xlim=(0, 1), ylim=(0, 1))
    axis.add_plot([0, 1], [0, 1])
    if node_first:
        axis.add_raw(r"\node (a) at (0.2,0.2) {A};")
    axis.spy(on, at="axis cs:0.2,0.8", **SPY)
    if not node_first:
        axis.add_raw(r"\node (a) at (0.2,0.2) {A};")
    axis.add_raw(r"\node at (0.2,0.8) {B};")
    texts = drawn(fig, tmp_path / "a.pdf")
    (copy,) = [text for text in texts if text.size == 20]
    (there,) = [text for text in texts if text.text == "B"]
    assert copy.text == "A"
    assert (copy.x, copy.y) == pytest.approx((there.x, there.y), abs=0.05)


def test_a_shifted_position_in_a_rotated_scope(tmp_path) -> None:
    fig = TikzFigure()
    with fig.add_spy_scope(**SPY) as spies, spies.add_scope(rotate=90) as rotated:
        rotated.node(0, 0, content="A", label="a")
        rotated.spy("a", at="[xshift=2cm]a")
    assert offsets(drawn(fig, tmp_path / "a.pdf")) == [(0, 2)]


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


@pytest.mark.parametrize("where", ["on", "at"])
def test_a_loop_over_whole_points(where, tmp_path) -> None:
    fig = TikzFigure()
    with fig.add_spy_scope(**SPY) as spies, spies.add_scope(xshift="3cm") as shifted:
        shifted.node(0, 0, content="A")
        shifted.node(4, 0, content="A")
        with shifted.add_loop("p", ["{0,0}", "{4,0}"]) as loop:
            if where == "on":
                loop.add(Spy("\\p", at="$(\\p)+(0,2)$"))
            else:
                loop.add(Spy((0, 0), at="\\p", node_style={"yshift": "2cm"}))
    assert offsets(drawn(fig, tmp_path / "a.pdf")) == [(0, 2), (0, 2)]


@pytest.mark.parametrize("command", [r"\small", r"\itshape", r"\'e"])
def test_nested_loops_over_commands(command, tmp_path) -> None:
    fig = TikzFigure()
    fig.add_node(0, 0, content="A")
    fig.configure_spy_scope(**SPY)
    with fig.add_loop("x", [2, 4]) as x, x.add_loop("c/\\y", [f"{command}/\\x"]) as c:
        c.add(Spy((0, 0), at=("\\y", 0), node_options=[r"label={\c{} B\y}"]))
    texts = drawn(fig, tmp_path / "a.pdf")
    node, *copies = [text for text in texts if text.text == "A"]
    assert [copy.x - node.x for copy in copies] == pytest.approx([2, 4], abs=0.05)
    pymupdf = pytest.importorskip("pymupdf")
    with pymupdf.open(tmp_path / "a.pdf") as pdf:
        labels = pdf[0].get_text()
    assert "B2" in labels and "B4" in labels


def test_a_loop_with_a_spy_on_a_name(tmp_path) -> None:
    fig = TikzFigure()
    fig.configure_spy_scope(size="1cm")
    fig.add_node(0, 0, content="A", label="a")
    fig.add_node(2, 0, label="b")
    with fig.add_loop("m", [2]) as loop:
        loop.add(Spy("a", at="b", magnification="\\m"))
    assert offsets(drawn(fig, tmp_path / "a.pdf")) == [(2, 0)]


@pytest.mark.parametrize("in_axis", [False, True])
def test_the_variables_of_the_figure(in_axis, tmp_path) -> None:
    fig = TikzFigure()
    fig.add_variable("two", 2)
    fig.configure_spy_scope(size="1cm")
    if in_axis:
        axis = fig.axis2d(xlim=(0, 4), ylim=(0, 4), width="6cm", height="6cm")
        axis.add_plot([0, 4], [0, 4])
        axis.add_raw(r"\node at (1,1) {A}; \node at (1,2) {B};")
        axis.spy((1, 1), at=(1, "\\two"), magnification="\\two")
    else:
        fig.add_node(0, 0, content="A")
        fig.add_node(0, 2, content="B")
        fig.spy((0, 0), at=(0, "\\two"), magnification="\\two")
    texts = drawn(fig, tmp_path / "a.pdf")
    (copy,) = [text for text in texts if text.size == 20]
    (there,) = [text for text in texts if text.text == "B"]
    assert (copy.x, copy.y) == pytest.approx((there.x, there.y), abs=0.05)


@pytest.mark.parametrize(
    ("units", "offset"),
    [("x=2cm", (4, 1)), ("y={(-1cm,0cm)}, x={(0cm,1cm)}", (-1, 2))],
)
def test_the_unit_vectors_of_a_scope(units, offset, tmp_path) -> None:
    fig = TikzFigure()
    with fig.add_spy_scope(**SPY) as spies, spies.add_scope(options=[units]) as scope:
        scope.node(1, 0, content="A")
        scope.spy((1, 0), at=(3, 1))
    assert offsets(drawn(fig, tmp_path / "a.pdf")) == [offset]


def test_a_macro_of_a_scope(tmp_path) -> None:
    fig = TikzFigure()
    with fig.add_spy_scope(**SPY) as spies, spies.add_scope() as scope:
        scope.add_raw(r"\def\r{2}")
        scope.node(0, 0, content="A")
        scope.spy("0*\\r,0", at=(0, "\\r"))
    assert offsets(drawn(fig, tmp_path / "a.pdf")) == [(0, 2)]


def test_a_hash_in_the_text(tmp_path) -> None:
    fig = TikzFigure()
    fig.add_node(0, 0, content="A")
    fig.spy((0, 0), at=(2, 1), node_options=[r"label=\#B"], **SPY)
    assert offsets(drawn(fig, tmp_path / "a.pdf")) == [(2, 1)]


def test_a_loop_over_commands_and_text(tmp_path) -> None:
    fig = TikzFigure()
    fig.add_node(0, 0, content="A")
    fig.configure_spy_scope(**SPY)
    values = [r"\small", r"\itshape", r"\textbf{u}", r"\'e", r"$\alpha$~"]
    pairs = [f"{value}/{2 * number}" for number, value in enumerate(values)]
    with fig.add_loop("c/\\x", pairs) as loop:
        loop.add(Spy((0, 0), at=("\\x", 2), node_options=[r"label=right:{\c{} B}"]))
    texts = drawn(fig, tmp_path / "a.pdf")
    node, *_ = [text for text in texts if text[:2] == ("A", 10)]
    copies = [text.x - node.x for text in texts if text.size == 20]
    assert copies == pytest.approx([0, 2, 4, 6, 8], abs=0.05)
    pymupdf = pytest.importorskip("pymupdf")
    with pymupdf.open(tmp_path / "a.pdf") as pdf:
        labels = pdf[0].get_text().replace("\n", " ")
    assert labels.count("B") == 5
    assert all(letter in labels for letter in "uα")


def test_a_loop_over_the_value_of_another_loop(tmp_path) -> None:
    fig = TikzFigure()
    fig.configure_spy_scope(**SPY)
    with fig.add_loop("x", [0, 2]) as x, x.add_loop("y", ["\\x"]) as y:
        y.add_node("\\x", 0, content="A")
        y.add(Spy(("\\y", 0), at=("\\x", "\\y+1")))
    assert offsets(drawn(fig, tmp_path / "a.pdf")) == [(0, 1), (0, 3)]


@pytest.mark.parametrize(
    "on",
    [
        "$(a)!0.5!(b)$",
        "$(a)+(1,0)$",
        "[xshift=1cm]a",
        "node cs:name=m,anchor=center",
        "barycentric cs:a=1,b=1",
    ],
)
@pytest.mark.parametrize("at", ["c.center", (0, 2), "$(m)+(0,2)$"])
def test_a_spy_can_come_before_its_nodes(on, at, tmp_path) -> None:
    fig = TikzFigure()
    fig.spy(on, at=at, **SPY)
    fig.add_node(-1, 0, label="a")
    fig.add_node(1, 0, label="b")
    fig.add_node(0, 0, content="A", label="m")
    fig.add_node(0, 2, label="c")
    assert offsets(drawn(fig, tmp_path / "a.pdf")) == [(0, 2)]


@pytest.mark.parametrize("where", ["spy", "scope"])
@pytest.mark.parametrize(
    ("options", "offset"),
    [
        ({"xshift": "1cm"}, (3, 1)),
        ({"shift": "{(0,1)}"}, (2, 2)),
        ({"rotate": 90}, (-1, 2)),
    ],
)
def test_a_transformation_of_the_spy_moves_the_copy(
    where, options, offset, tmp_path
) -> None:
    fig = TikzFigure()
    with fig.add_scope(yshift="1cm") as shifted:
        defaults, own = ({}, options) if where == "spy" else (options, {})
        with shifted.add_spy_scope(**SPY, **defaults) as spies:
            spies.node(0, 0, content="A")
            spies.spy((0, 0), at=(2, 1), **own)
    assert offsets(drawn(fig, tmp_path / "a.pdf")) == [offset]


def test_a_scope_with_a_name_prefix(tmp_path) -> None:
    fig = TikzFigure()
    with fig.add_spy_scope(**SPY) as spies:
        with spies.add_scope(options=["name prefix=q", "xshift=1cm"]) as named:
            named.node(0, 0, content="A")
            named.spy((0, 0), at=(2, 1))
    assert offsets(drawn(fig, tmp_path / "a.pdf")) == [(2, 1)]


@pytest.mark.parametrize("nested", [False, True])
def test_a_spy_scope_in_3d_is_refused(nested) -> None:
    fig = TikzFigure(ndim=3)
    around = fig.add_scope() if nested else fig
    around.add_spy_scope()
    with pytest.raises(ValueError, match=r"Use spy\(\)"):
        fig.generate_tikz()


def test_spies_in_a_loop_in_3d(tmp_path) -> None:
    fig = TikzFigure(ndim=3)
    fig.configure_spy_scope(**SPY)
    fig.plot3d([0, 1], [0, 1], [0, 1])
    fig.add_node(0.5, 0.2, 0.2, content="A")
    places = [(0.7, 0.5, 0.2), (0.9, 0.5, 0.2)]
    for x, y, z in places:
        fig.add_node(x, y, z, content="B")
    with fig.add_loop("x", [0.7, 0.9]) as loop:
        loop.add(Spy((0.5, 0.2, 0.2), at=("\\x", 0.5, 0.2)))
    texts = drawn(fig, tmp_path / "a.pdf")
    copies = [(t.x, t.y) for t in texts if t.size == 20]
    nodes = [(t.x, t.y) for t in texts if t.text == "B"]
    assert len(copies) == 2
    for copy, node in zip(copies, nodes):
        assert copy == pytest.approx(node, abs=0.05)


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


def test_the_code_of_a_spy() -> None:
    fig = two_spies()
    fig.spy("a", at="b", **SPY)
    code = fig.generate_tikz(skip_header=True)
    lines = [line.strip() for line in code.splitlines()[2:-1]]
    options = "tikz@lib@spy@style, magnification=2, size=1cm"
    assert lines[:2] == ["% first", r"\pgfkeys{/utils/exec={"]
    assert lines[2].startswith(r"\pgfgettransform{\spyframe}")
    assert lines[3].endswith(
        r"\noexpand\coordinate (spy target 1) at ({0}, {0});}, "
        rf"{options}] on (spy target 1) in node at ({{0}}, {{2}});}}"
    )
    assert lines[4:6] == [r"\spyhere", "}}"]
    assert lines[8].endswith(rf"{options}] on (a) in node at ({{2}}, {{0}});}}")
    assert lines[-1] == r"\spy[magnification=2, size=1cm] on (a) in node at (b);"


def test_the_code_of_a_spy_in_an_axis() -> None:
    fig = TikzFigure()
    fig.axis2d().spy((0, 0), at=(1, 1))
    lines = [line.strip() for line in fig.generate_tikz().splitlines()]
    assert lines[-5:-1] == [
        r"\coordinate (spy target 1) at ({0}, {0});",
        r"\coordinate (spy copy 1) at ({1}, {1});",
        r"\spy on (spy target 1) in node at (spy copy 1);",
        r"\end{axis}",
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


@pytest.mark.parametrize("loop", [False, True])
def test_the_code_is_parsed_back(loop) -> None:
    fig = two_spies()
    if loop:
        with fig.add_loop("x", [0, 1]) as x:
            x.add(Spy(("\\x", 0), at=("\\x", 1)))
    code = fig.generate_tikz()
    assert parse_tikz(code).figure.generate_tikz() == code
