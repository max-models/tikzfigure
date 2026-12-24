"""Copies and saved versions of figures with subfigures."""

import json
from collections.abc import Callable

import pytest

from tikzfigure import TikzFigure


def grid_of_axes() -> TikzFigure:
    fig = TikzFigure(rows=2, cols=2)
    for number in range(3):
        axis = fig.subfigure_axis(
            xlabel=f"x{number}", xlim=(0, 1), width=0.3, comment=f"axis {number}"
        )
        axis.add_plot([0, 1], [0, number])
    return fig


def mixed_grid() -> TikzFigure:
    fig = TikzFigure(rows=2, cols=2)
    sub = fig.add_subfigure(width=0.3, height="8cm")
    a = sub.add_node(0, 0, content="SUB", label="a", layer=1)
    sub.draw([a, (1, 1)])
    sub.colorlet("mine", "red")
    sub.declare_function("f", ["x", "y"], r"\x+\y")
    fig.subfigure_axis(width=0.4).add_plot([0, 1], [0, 1])
    fig.add_subfigure().add_node(0, 0, content="LAST")
    return fig


def axes_side_by_side() -> TikzFigure:
    fig = TikzFigure()
    for number in range(2):
        fig.subfigure_axis(ylabel=f"y{number}").add_plot([0, 1], [0, number])
    return fig


def axes_on_layers() -> TikzFigure:
    fig = TikzFigure()
    fig.add_node(0, 0, content="A")
    fig.axis2d(layer=7, comment="on top").add_plot([0, 1], [0, 1])
    return fig


figures = pytest.mark.parametrize(
    "make", [grid_of_axes, mixed_grid, axes_side_by_side, axes_on_layers]
)


@figures
def test_copies_and_saved_figures_have_the_same_code(
    make: Callable[[], TikzFigure],
) -> None:
    fig = make()
    code = fig.generate_tikz()
    saved = json.loads(json.dumps(fig.to_dict()))
    for other in (fig.copy(), TikzFigure.from_dict(saved)):
        assert other.generate_tikz() == code
        assert other == fig


def test_figures_with_other_subfigures_are_not_equal() -> None:
    fig, other = mixed_grid(), mixed_grid()
    assert fig == other
    other._subfigure_grid[(1, 0)][0].add_node(1, 0, content="MORE")
    assert fig != other
    fig, other = axes_side_by_side(), axes_side_by_side()
    other.subfigure_axes[1][0].set_title("T")
    assert fig != other
    fig, other = axes_on_layers(), axes_on_layers()
    other.axes[0]._layer = 3
    assert fig != other


def test_the_copy_is_independent() -> None:
    fig = mixed_grid()
    code = fig.generate_tikz()
    clone = fig.copy()
    clone._subfigure_grid[(0, 0)][0].add_node(3, 3, content="NEW")
    clone.subfigure_axis()
    assert fig.generate_tikz() == code
    fig.add_subfigure().add_node(0, 0, content="OWN")
    assert "NEW" in clone.generate_tikz()
    assert "OWN" not in clone.generate_tikz()


def test_a_copy_has_the_same_free_cells() -> None:
    clone = grid_of_axes().copy()
    clone.subfigure_axis(xlabel="fourth")
    assert "fourth" in clone.generate_tikz()
    with pytest.raises(ValueError, match="full"):
        clone.subfigure_axis()


def test_a_copy_with_another_grid() -> None:
    fig = mixed_grid()
    column = fig.copy(rows=4, cols=1)
    assert [cell for cell in column._subfigure_grid] == [(0, 0), (1, 0), (2, 0)]
    column.add_subfigure().add_node(0, 0, content="FOURTH")
    code = column.generate_tikz()
    assert code.index("SUB") < code.index("LAST") < code.index("FOURTH")
    with pytest.raises(ValueError, match="3 subfigures do not fit in a grid of 1x2"):
        fig.copy(rows=1)


def test_the_axis_of_a_copy_loads_what_it_needs() -> None:
    fig = axes_on_layers().copy()
    axis = fig.axes[0]
    axis.spy(axis.coordinate("p", at="axis cs:0,0"), size="1cm")
    assert "spy" in fig.tikz_libraries
    assert "spy scope" in fig.generate_tikz()


def test_a_saved_figure_goes_on_with_its_layers() -> None:
    fig = TikzFigure()
    fig.add_node(0, 0, content="A", layer=-1)
    loaded = TikzFigure.from_dict(json.loads(json.dumps(fig.to_dict())))
    loaded.add_node(1, 0, content="B", layer=-1)
    assert list(loaded.layers.layers) == [-1]
