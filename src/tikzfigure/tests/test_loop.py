import copy
import pickle

import pytest

from tikzfigure import TikzFigure
from tikzfigure.core.loop import Loop


def test_loop_renders_python_range_with_tikz_ellipsis():
    loop = Loop("i", range(1, 11))

    assert "\\foreach \\i in {1,2,...,10}" in loop.to_tikz()


def test_loop_renders_stepped_range_with_tikz_ellipsis():
    loop = Loop("i", range(0, 11, 2))

    assert "\\foreach \\i in {0,2,...,10}" in loop.to_tikz()


def test_loop_round_trips_range_rendering_through_figure_dict():
    fig = TikzFigure()
    loop = fig.loop("i", range(1, 11))
    loop.node((0, 0), label="A", content=r"\i")

    restored = TikzFigure.from_dict(fig.to_dict())

    assert restored.generate_tikz() == fig.generate_tikz()
    assert "\\foreach \\i in {1,2,...,10}" in restored.generate_tikz()


def test_loop_context_target_is_usable_as_variable_and_builder():
    fig = TikzFigure()

    with fig.loop("i", range(3)) as i:
        i.node((2 * i, 0), content=i)

    tikz = fig.generate_tikz()

    assert str(i) == "\\i"
    assert i.var == i
    assert "\\foreach \\i in {0,1,...,2}{" in tikz
    assert "\\node () at ({2 * \\i}, {0}) {\\i};" in tikz


def test_figure_methods_attach_to_active_loop_context():
    fig = TikzFigure()

    with fig.loop("i", range(3)) as i:
        fig.node((2 * i, 0), content=i)

    tikz = fig.generate_tikz()

    assert "\\foreach \\i in {0,1,...,2}{" in tikz
    assert "\\node (node0) at ({2 * \\i}, {0}) {\\i};" in tikz


def test_figure_plot_attaches_to_active_loop_context():
    from tikzfigure.math import Var

    fig = TikzFigure()
    theta = Var("theta")

    with fig.loop("i", range(3)) as i:
        fig.plot(i * theta, variable="theta", domain=(0, 1), samples=5)

    tikz = fig.generate_tikz()

    assert "\\foreach \\i in {0,1,...,2}{" in tikz
    assert "variable=\\theta, domain=0:1, samples=5" in tikz
    assert "plot ({\\theta}, {(\\i * \\theta)});" in tikz


def test_parametric_grid_renders_both_coordinate_families():
    from tikzfigure.math import Var

    fig = TikzFigure()
    u, v = Var("u"), Var("v")

    fig.parametric_grid(
        u + v,
        u - v,
        u_variable="u",
        v_variable="v",
        u_values=[0, 0.5, 1],
        v_values=[0, 1],
        samples=7,
    )

    tikz = fig.generate_tikz()

    assert tikz.count("\\foreach \\u in {0,0.5,1}") == 1
    assert tikz.count("\\foreach \\v in {0,1}") == 1
    assert tikz.count("samples=7") == 2


@pytest.mark.parametrize(
    "rebuild",
    [copy.deepcopy, lambda obj: pickle.loads(pickle.dumps(obj))],
    ids=["deepcopy", "pickle"],
)
def test_rebuilt_figure_with_loops(rebuild):
    fig = TikzFigure()
    with fig.loop("i", [1, 2]) as i:
        with i.loop("j", range(4)) as j:
            j.node(i * 2, j + 1, label="a", content="A")
    rebuilt = rebuild(fig)
    assert rebuilt == fig
    assert str(rebuilt) == str(fig)

    outer = rebuilt.layers.layers[0].items[0]
    inner = outer.items[0]
    assert outer.var._loop is outer and inner.var._loop is inner
    outer.var.node(0, 0, label="new")
    with inner:
        rebuilt.add_node(0, 0, label="inside")
    assert [item.label for item in outer.items[1:]] == ["new"]
    assert [item.label for item in inner.items] == ["a", "inside"]
    assert rebuilt != fig
    assert "new" not in str(fig)


def test_unknown_attribute_of_a_loop_variable():
    with TikzFigure().loop("i", [1, 2]) as i:
        with pytest.raises(AttributeError, match="nothing"):
            i.nothing
