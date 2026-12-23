"""Figures with NumPy numbers, saved and written as Python code."""

import json

import numpy as np
import pytest

from tikzfigure import TikzFigure
from tikzfigure.codegen import literal, run_generated_code
from tikzfigure.core.serialization import plain_value
from tikzfigure.units import TikzDimension

NUMBERS = [
    np.float64(2),
    np.float64(1e-20),
    np.float32(0.1),
    np.float16(0.1),
    np.longdouble(0.5),
    np.int64(3),
    np.uint8(3),
    np.bool_(True),
    np.str_("red"),
    np.array(1.5),
]


def option(fig: TikzFigure, value) -> None:
    fig.add_node(0, 0, label="a", line_width=value)


def coordinate(fig: TikzFigure, value) -> None:
    a = fig.add_node(value, 0, label="a")
    fig.add_coordinate("b", value, value)
    fig.draw([a, (value, value)], line_width=value)


def dimension(fig: TikzFigure, value) -> None:
    fig.add_node(0, 0, label="a", line_width=TikzDimension(value, "cm"))


def shapes(fig: TikzFigure, value) -> None:
    fig.circle((value, 0), value)
    fig.rectangle((0, 0), (value, value))
    fig.arc((0, 0), start_angle=0, end_angle=value, radius=value)


def nested(fig: TikzFigure, value) -> None:
    with fig.loop("i", [value, value]) as loop:
        loop.add_node(r"\i", value)
    with fig.scope(xshift=value) as scope:
        scope.add_node(value, 0, inner_sep=value)
    spec = {"connector": "node", "at": (value, 0), "foreach": {"x": (value, 1)}}
    fig.draw([(0, 0)], segment_options=[spec])


def segments(fig: TikzFigure, value) -> None:
    fig.draw([(0, 0), (1, 1)], segment_options=[{"bend": value, "looseness": value}])


def variable(fig: TikzFigure, value) -> None:
    fig.add_variable("v", value)
    fig.add_style("big", line_width=value)


@pytest.mark.parametrize("value", NUMBERS, ids=lambda v: type(v).__name__ + str(v))
@pytest.mark.parametrize(
    "add", [option, coordinate, dimension, shapes, nested, segments, variable]
)
def test_figure_is_the_same_after_saving(add, value) -> None:
    fig = TikzFigure()
    add(fig, value)
    tikz = fig.generate_tikz()
    code = fig.to_python()
    assert "np." not in code
    assert run_generated_code(code).generate_tikz() == tikz
    saved = json.loads(json.dumps(fig.to_dict()))
    assert TikzFigure.from_dict(saved).generate_tikz() == tikz


@pytest.mark.parametrize("value", NUMBERS[:7], ids=lambda v: type(v).__name__)
def test_axis(value) -> None:
    fig = TikzFigure()
    axis = fig.axis2d(
        xlim=(0, value), ylim=(0, value), width=value, ylog=np.bool_(True)
    )
    axis.add_plot(np.array([0, 1]) * value, [value, value], line_width=value)
    axis.set_xlim(value, 1)
    axis.set_ticks("x", np.array([0, 1]) * value)
    saved = json.loads(json.dumps(fig.to_dict()))
    assert TikzFigure.from_dict(saved).generate_tikz() == fig.generate_tikz()


def test_example() -> None:
    fig = TikzFigure()
    fig.add_node(0, 0, label="a", line_width=np.float64(2))
    assert "line_width=2.0" in fig.to_python()


def test_layer() -> None:
    fig = TikzFigure()
    for layer in np.arange(2):
        fig.add_node(0, 0, content=f"N{layer}", layer=layer)
    saved = json.loads(json.dumps(fig.to_dict()))
    assert list(saved["layers"]) == ["0", "1"]
    assert run_generated_code(fig.to_python()).generate_tikz() == fig.generate_tikz()


@pytest.mark.parametrize(
    "value, plain",
    [
        (np.array([[1, 2], [3, 4]]), [[1, 2], [3, 4]]),
        (np.array([0.1], dtype="float32"), [0.1]),
        (np.array([]), []),
        ([np.int64(1)], [1]),
        ((np.float64(1), np.bool_(False)), (1.0, False)),
        ({"a": np.int64(1)}, {"a": 1}),
    ],
    ids=str,
)
def test_arrays_and_nested_numbers(value, plain) -> None:
    assert literal(value) == repr(plain)
    fig = TikzFigure()
    fig.add_node(0, 0, label="a").kwargs["data"] = value
    saved = fig.to_dict()["layers"][0][0]
    assert json.loads(json.dumps(saved))["kwargs"]["data"] == json.loads(
        json.dumps(plain)
    )


@pytest.mark.parametrize("value", [1, 1.5, True, None, "a", [1], (1, "b")])
def test_other_values_stay(value) -> None:
    plain = plain_value(value)
    assert plain == value and type(plain) is type(value)
