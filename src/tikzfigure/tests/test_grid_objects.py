"""What a figure draws itself beside a grid of subfigures."""

import pickle
from pathlib import Path

import pytest

from tikzfigure import TikzFigure
from tikzfigure.tests.test_mixed_grid import drawn, pdflatex


def add_axis(fig: TikzFigure, title: str) -> None:
    axis = fig.subfigure_axis(
        xlim=(0, 1), ylim=(0, 1), title=title, width=0.4, axis_width="5cm"
    )
    axis.add_plot([0, 1], [0, 1])


def figure(kind: str, **kwargs) -> TikzFigure:
    """Two subfigures: AXIS, and next to it a second axis or a node S on layer 3."""
    if kind != "side by side":
        kwargs |= {"rows": 1, "cols": 2}
    fig = TikzFigure(**kwargs)
    add_axis(fig, "AXIS")
    if kind == "mixed":
        subfigure = fig.add_subfigure(width=0.4)
        subfigure.add_node(0, 0, label="s", content="S", layer=3)
    else:
        add_axis(fig, "SECOND")
    return fig


def two_subfigures() -> tuple[TikzFigure, TikzFigure, TikzFigure]:
    fig = TikzFigure(rows=1, cols=2)
    return fig, fig.add_subfigure(width=0.4), fig.add_subfigure(width=0.4)


KINDS = ["axes", "mixed", "side by side"]


@pytest.mark.latex
@pdflatex
@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("layer", [-1, 0, 1, "main", "notes"])
def test_an_object_is_on_its_layer(kind, layer, tmp_path) -> None:
    fig = figure(kind)
    fig.add_node(0, 0, content="OWN", layer=layer)
    words = drawn(fig, tmp_path / "a.pdf")
    assert (words["OWN"].order > words["AXIS"].order) == (layer != -1)
    if kind == "mixed":  # S is on layer 3
        in_front = isinstance(layer, str)
        assert (words["OWN"].order > words["S"].order) == in_front
        # the second cell starts after the width of the first one and a gap
        assert words["S"].x - words["OWN"].x == pytest.approx(7.1, abs=0.05)
        assert words["S"].y == pytest.approx(words["OWN"].y, abs=0.05)
    else:
        assert "SECOND" in words


@pytest.mark.latex
@pdflatex
@pytest.mark.parametrize("kind", KINDS)
def test_the_origin_is_the_corner_of_the_first_axis(kind, tmp_path) -> None:
    fig = figure(kind)
    fig.add_node(0, 0, content="O")
    fig.add_node(0, 5, content="UP", layer=2)
    words = drawn(fig, tmp_path / "a.pdf")
    origin = words["O"]
    assert words["UP"].x == pytest.approx(origin.x, abs=0.05)
    assert words["UP"].y - origin.y == pytest.approx(5, abs=0.05)
    # the title is over the middle of the axis, which is less than 5 cm wide
    assert 1.5 < words["AXIS"].x - origin.x < 2.5
    assert origin.y < words["AXIS"].y < words["UP"].y


@pytest.mark.latex
@pdflatex
@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("layer", [-1, 0, 2])
def test_an_axis_beside_the_grid(kind, layer, tmp_path) -> None:
    fig = figure(kind)
    own = fig.axis2d(xlim=(0, 1), ylim=(0, 1), title="OWN", layer=layer)
    own.add_plot([0, 1], [1, 0])
    words = drawn(fig, tmp_path / "a.pdf")
    assert (words["OWN"].order > words["AXIS"].order) == (layer != -1)


@pytest.mark.parametrize("kind", KINDS)
def test_one_layer_needs_no_declaration(kind) -> None:
    fig = figure(kind)
    fig.add_node(0, 0, content="OWN", layer=0)
    code = fig.generate_tikz()
    assert ("layer" in code) == (kind == "mixed")
    assert code.index("OWN") > code.index("AXIS")
    fig.add_node(0, 0, content="TOP", layer=1)
    assert r"\pgfsetlayers{main,0,1" in fig.generate_tikz()
    code = fig.generate_tikz(use_layers=False)
    assert "layer" not in code
    assert code.index("OWN") > code.index("AXIS")


def test_a_layer_of_the_figure_and_a_subfigure_is_declared_once() -> None:
    fig, first, second = two_subfigures()
    first.add_node(0, 0, content="A", layer=3)
    second.add_node(0, 0, content="B", layer=1)
    fig.add_node(0, 0, content="C", layer=3)
    code = fig.generate_tikz()
    assert code.count(r"\pgfdeclarelayer{3}") == 1
    assert r"\pgfsetlayers{main,1,3}" in code
    second._layers._layers.clear()
    assert "layer" not in fig.generate_tikz()


@pytest.mark.latex
@pdflatex
def test_everything_in_a_subfigure_gets_a_layer(tmp_path) -> None:
    fig, first, second = two_subfigures()
    add_axis(first, "FIRST")
    second.axis2d(title="SECOND", layer=1).add_plot([0, 1], [0, 1])
    second.layers.add_layer(5)  # empty
    fig.add_node(0, 0, content="LOW", layer=-1)
    fig.add_node(0, 0, content="HIGH", layer=2)
    words = drawn(fig, tmp_path / "a.pdf")
    orders = [words[name].order for name in ("LOW", "FIRST", "SECOND", "HIGH")]
    assert orders == sorted(orders)


def test_a_figure_without_objects_of_its_own_is_as_before() -> None:
    fig = figure("mixed")
    code = fig.generate_tikz()
    fig.layers.add_layer(4)  # empty
    fig.add_variable("v", 1)
    assert "layer" not in fig.generate_tikz()
    assert code.split("\n", 1)[1] in fig.generate_tikz()


@pytest.mark.parametrize("kind", KINDS)
def test_the_background_grid_is_behind(kind) -> None:
    for use_layers in (True, False):
        fig = figure(kind, grid=True)
        code = fig.generate_tikz(use_layers=use_layers)
        assert code.count("grid (10,10)") == 1
        assert code.index("grid (10,10)") < code.index("AXIS")
        fig.add_node(0, 0, content="LOW", layer=-1)
        code = fig.generate_tikz(use_layers=use_layers)
        assert (r"\pgfsetlayers{main,background grid,-1,0" in code) == use_layers


def test_three_dimensions_are_left_out() -> None:
    fig = figure("axes", ndim=3)
    code = fig.generate_tikz()
    fig.add_node(0, 0, 0, content="OWN")
    assert fig.generate_tikz() == code


def arrow_length(fig: TikzFigure, path: Path) -> tuple[float, float]:
    """The size in cm of the only red line on the page."""
    pymupdf = pytest.importorskip("pymupdf")
    fig.compile_pdf(path)
    with pymupdf.open(path) as pdf:
        (line,) = [d for d in pdf[0].get_drawings() if d["color"] == (1, 0, 0)]
    return line["rect"].width * 2.54 / 72, line["rect"].height * 2.54 / 72


@pytest.mark.latex
@pdflatex
@pytest.mark.parametrize("by", ["object", "label", "anchor", "scope", "loop"])
def test_a_path_to_a_node_of_a_subfigure(by, tmp_path) -> None:
    fig = figure("mixed")
    subfigure = fig._figures()[1]
    node = subfigure.layers.get_node("s")
    start = node if by == "object" else "s.center" if by == "anchor" else "s"
    target, options = fig, {"layer": 2}
    if by == "scope":
        target, options = fig.scope(), {}
    elif by == "loop":
        target, options = fig.loop("i", [1]), {}
    target.draw([start, (7.1, 3)], color="red", **options)
    width, height = arrow_length(fig, tmp_path / "a.pdf")
    assert width == pytest.approx(0, abs=0.05)
    assert height == pytest.approx(3 if by == "anchor" else 2.8, abs=0.1)
    for clone in (fig.copy(), pickle.loads(pickle.dumps(fig))):
        assert clone == fig
        assert clone.generate_tikz() == fig.generate_tikz()


@pytest.mark.latex
@pdflatex
def test_fit_around_nodes_of_subfigures(tmp_path) -> None:
    fig, first, second = two_subfigures()
    a = first.add_node(0, 0, label="a", content="A")
    second.add_node(0, 0, label="b", content="B")
    fig.add_fit([a, "b", "b.north"], options=["draw"], color="red")
    width, _ = arrow_length(fig, tmp_path / "a.pdf")
    assert 7.1 < width < 8.5


def test_a_name_that_two_nodes_have_is_refused() -> None:
    fig, first, second = two_subfigures()
    a = first.add_node(0, 0, content="A")
    b = second.add_node(0, 0, content="B")
    message = "several nodes of the picture"
    with pytest.raises(ValueError, match=message):
        fig.draw(["node0", (0, 1)])
    with pytest.raises(ValueError, match=message):
        fig.add_fit([b])
    fig.draw([a, (0, 1)])
    with pytest.raises(ValueError, match=message):
        fig.generate_tikz()
    # also when the other one is in the figure itself
    fig, first, _ = two_subfigures()
    a = first.add_node(0, 0, content="A")
    own = fig.add_node(0, 0, content="OWN")
    fig.draw([own, (0, 1)])
    fig.draw(["node0", (0, 1)])
    fig.generate_tikz()
    fig.draw([a, own])
    with pytest.raises(ValueError, match=message):
        fig.generate_tikz()


def test_names_in_options() -> None:
    fig, first, second = two_subfigures()
    for sub in (first, second):
        sub.add_node(0, 0, label="a", content="A")
        sub.add_node(0, 0, label="b", content="B")
    fig.add_node(0, 0, label="b", content="OWN")
    fig.add_node(content="C", right_of="b")
    fig.add_node(content="C", right_of="b.north")
    fig.generate_tikz()  # an own node that is drawn before goes first
    fig.add_node(content="C", right_of="a.north")
    with pytest.raises(ValueError, match="refers to 'a'"):
        fig.generate_tikz()
    fig, first, _ = two_subfigures()
    first.add_node(0, 0, label="a", content="A")
    fig.add_node(content="C", right_of="a")
    fig.generate_tikz()
    fig.add_node(0, 0, label="a", content="OWN")  # after what refers to it
    with pytest.raises(ValueError, match="refers to 'a'"):
        fig.generate_tikz()


def test_own_nodes_can_share_automatic_labels() -> None:
    fig, *subfigures = two_subfigures()
    for sub in subfigures:
        sub.add_node(0, 0, content="A")
        sub.add_matrix([["x", "y"]], label="m")
    own = fig.add_node(0, 0, content="OWN")
    own.right_of(content="BESIDE")
    fig.add_fit([own], options=["draw"])
    fig.draw([own, (0, 1)], layer=1)
    assert fig.copy().generate_tikz() == fig.generate_tikz()


def test_a_node_beside_one_with_its_own_label() -> None:
    fig, *subfigures = two_subfigures()
    for sub in subfigures:
        sub.add_node(0, 0, content="A")
    fig.add_node(content="C", right_of="node0")  # is node0 too
    with pytest.raises(ValueError, match="refers to 'node0'"):
        fig.generate_tikz()


def test_a_matrix_with_arrows_can_share_its_label() -> None:
    fig, *subfigures = two_subfigures()
    for figure in (fig, *subfigures):
        matrix = figure.add_matrix([["x", "y"]], label="m")
        matrix.arrow("m-1-1.east", (1, 2))
    fig.generate_tikz()


@pytest.mark.parametrize("container", ["scope", "loop"])
def test_names_inside_a_scope_or_loop_of_the_figure(container) -> None:
    def inside(fig: TikzFigure):
        return fig.scope() if container == "scope" else fig.loop("i", [1])

    fig, first, _ = two_subfigures()
    node = first.add_node(0, 0, label="s", content="A")
    fig.draw([node, (0, 3)])
    fig.generate_tikz()
    inside(fig).add_node(3, 3, label="s", content="OWN")
    with pytest.raises(ValueError, match="refers to 's'"):
        fig.generate_tikz()

    fig, *subfigures = two_subfigures()
    for sub in subfigures:
        sub.add_node(0, 0, label="s", content="A")
    inside(fig).add_node(content="C", right_of="s")
    with pytest.raises(ValueError, match="refers to 's'"):
        fig.generate_tikz()


def test_two_nodes_of_one_subfigure_with_a_name() -> None:
    fig, first, _ = two_subfigures()
    node = first.add_node(0, 0, label="s", content="A")
    with first.scope() as scope:
        scope.add_node(5, 0, label="s", content="B")
    with pytest.raises(ValueError, match="refers to 's'"):
        fig.draw(["s", (0, 3)])
    fig.draw([node, (0, 3)])
    with pytest.raises(ValueError, match="refers to 's'"):
        fig.generate_tikz()


@pytest.mark.parametrize("where", ["figure", "scope", "loop"])
def test_a_figure_with_a_shared_name_is_not_saved(where) -> None:
    fig, first, _ = two_subfigures()
    with first.scope() as inner:
        node = inner.add_node(0, 0, label="s", content="A")
    target = {
        "figure": lambda: fig,
        "scope": fig.scope,
        "loop": lambda: fig.loop("i", [1]),
    }[where]()
    target.draw([node, (0, 3)])
    fig.copy()
    fig.add_node(3, 3, label="s", content="OWN")
    assert fig == fig
    for save in (fig.copy, fig.to_dict, fig.generate_tikz):
        with pytest.raises(ValueError, match="refers to 's'"):
            save()


@pytest.mark.parametrize("target", ["object", "s", "s.north"])
@pytest.mark.parametrize("layer", [-1, 0, 1])
@pytest.mark.parametrize("copied", [False, True])
def test_a_fit_keeps_its_node(target, layer, copied) -> None:
    fig, first, _ = two_subfigures()
    node = first.add_node(0, 0, label="s", content="A")
    fig.add_fit([node if target == "object" else target])
    if copied:
        fig = fig.copy()
    fig.generate_tikz()
    fig.add_node(3, 3, label="s", content="OWN", layer=layer)
    with pytest.raises(ValueError, match="refers to 's'"):
        fig.generate_tikz()


@pytest.mark.latex
@pdflatex
def test_a_name_in_an_option_is_the_own_node_on_another_layer(tmp_path) -> None:
    fig, first, _ = two_subfigures()
    first.add_node(0, 0, label="a", content="A")
    fig.add_node(content="C", right_of="a", node_distance="1cm")
    fig.add_node(3, 3, label="a", content="OWN", layer=1)
    words = drawn(fig, tmp_path / "a.pdf")
    assert words["C"].x - words["OWN"].x == pytest.approx(1, abs=0.05)
    assert words["C"].y == pytest.approx(words["OWN"].y, abs=0.05)


@pytest.mark.latex
@pdflatex
def test_an_axis_after_a_whole_figure(tmp_path) -> None:
    fig = TikzFigure(rows=1, cols=3)
    fig.add_subfigure(width=0.2).add_node(0, 0, content="S", layer=3)
    add_axis(fig, "AXIS")
    fig.add_subfigure(width=0.2).add_node(0, 0, content="T", layer=3)
    fig.add_node(0, 0, content="OWN", layer=1)
    words = drawn(fig, tmp_path / "a.pdf")
    orders = [words[name].order for name in ("AXIS", "OWN", "S", "T")]
    assert orders == sorted(orders)
    assert words["S"].x == pytest.approx(words["OWN"].x, abs=0.2)


def test_an_unknown_name_is_refused() -> None:
    fig = figure("mixed")
    for name in ("t", "t.north"):
        with pytest.raises(ValueError, match="Node with label t"):
            fig.draw([name, (0, 0)])


def test_a_midpoint_needs_the_coordinates_of_the_figure() -> None:
    fig, first, _ = two_subfigures()
    a = first.add_node(0, 0, label="a", content="A")
    own = fig.add_node(2, 0, label="own", content="OWN")
    with pytest.raises(ValueError, match="coordinates of its own"):
        fig.midpoint(a, own)
    with pytest.raises(ValueError, match="coordinates of its own"):
        fig.midpoint(own, a)
    assert fig.midpoint(own, own).x == 2


@pytest.mark.latex
@pdflatex
def test_spies_on_one_layer(tmp_path) -> None:
    pymupdf = pytest.importorskip("pymupdf")
    fig, first, _ = two_subfigures()
    first.add_node(0, 0, content="SUB")
    first.spy((0, 0), at=(3, 3), size="2cm", magnification=2)
    fig.add_node(0, -4, content="OWN")
    fig.spy((0, -4), at=(3, -4), size="2cm", magnification=2)
    fig.compile_pdf(tmp_path / "a.pdf")
    with pymupdf.open(tmp_path / "a.pdf") as pdf:
        words = [word[4] for word in pdf[0].get_text("words")]
    assert sorted(words) == ["OWN", "OWN", "SUB", "SUB"]
