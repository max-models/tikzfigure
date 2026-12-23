"""``repr`` of the TikZ objects: one line with the arguments that are set."""

import inspect

import pytest

import tikzfigure.core as core
from tikzfigure import GanttChart, Node, TikzCoordinate, TikzFigure, TikzVector, colors
from tikzfigure.core.arc import Arc
from tikzfigure.core.axis import Axis2D
from tikzfigure.core.base import TikzObject
from tikzfigure.core.circle import Circle
from tikzfigure.core.color import Color
from tikzfigure.core.coordinate import Coordinate
from tikzfigure.core.declared_function import DeclaredFunction
from tikzfigure.core.ellipse import Ellipse
from tikzfigure.core.fit import Fit
from tikzfigure.core.graphics import AxisGraphics
from tikzfigure.core.grid import Grid
from tikzfigure.core.layer import Tikzlayer
from tikzfigure.core.line import Line
from tikzfigure.core.loop import Loop
from tikzfigure.core.matrix import Matrix
from tikzfigure.core.parabola import Parabola
from tikzfigure.core.path import TikzPath
from tikzfigure.core.plot import Plot2D, Plot3D, TikzPlot
from tikzfigure.core.polygon import Polygon, Square, Triangle
from tikzfigure.core.raw import RawTikz
from tikzfigure.core.rectangle import Rectangle
from tikzfigure.core.scope import Scope
from tikzfigure.core.spy import Spy
from tikzfigure.core.variable import Variable
from tikzfigure.core.wrapper import TikzWrapper

A = Node(0, 0, label="a", content="A")
LONG = "a long text\n" * 100

OBJECTS = [
    (Node(1, 2, label="n", content="N"), "Node(x=1, y=2, label='n', content='N')"),
    (Node(), "Node()"),
    (
        Node(1, 2, fill=colors.red, options=["thick"], line_width="1pt"),
        "Node(x=1, y=2, options=['thick'], fill=TikzColor('red'), line_width='1pt')",
    ),
    (TikzCoordinate(1, 2), "TikzCoordinate(x=1, y=2)"),
    (TikzVector(1, 2, 3), "TikzVector(x=1, y=2, z=3)"),
    (Coordinate("c", 1, 2), "Coordinate(label='c', x=1, y=2)"),
    (
        Line((0, 0), (1, 1)),
        "Line(start=TikzCoordinate(x=0, y=0), end=TikzCoordinate(x=1, y=1))",
    ),
    (Circle((0, 0), 2), "Circle(center=TikzCoordinate(x=0, y=0), radius=2)"),
    (Arc((0, 0), 0, 90, 1), None),
    (Ellipse((0, 0), 1, 2), None),
    (Rectangle((0, 0), (1, 1)), None),
    (Grid((0, 0), (1, 1)), None),
    (Parabola((0, 0), (1, 1)), None),
    (Polygon((0, 0), 1, 5), None),
    (Triangle((0, 0), 1), "Triangle(center=TikzCoordinate(x=0, y=0), radius=1)"),
    (Square((0, 0), 1), "Square(center=TikzCoordinate(x=0, y=0), radius=1)"),
    (
        TikzPath([A, A], cycle=True),
        "TikzPath(nodes=[<Node 'a'>, <Node 'a'>], cycle=True)",
    ),
    (TikzPlot("x^2"), "TikzPlot(x='x^2')"),
    (Plot2D([0, 1], [2, 3]), "Plot2D(x=[0, 1], y=[2, 3])"),
    (
        Plot3D(list(range(99)), [0] * 99, [1] * 99),
        "Plot3D(x=[0, 1, 2, 3, ...], y=[0, 0, 0, 0, ...], z=[1, 1, 1, 1, ...])",
    ),
    (Axis2D(xlabel="x"), "Axis2D(xlabel='x')"),
    (AxisGraphics(0, 1, 0, 1, path="a.png"), None),
    (Fit(["a", "b"]), "Fit(targets=['a', 'b'])"),
    (Matrix([["a", "b"]]), "Matrix(rows=[['a', 'b']])"),
    (Loop("i", [1, 2]), "Loop(variable='i', values=[1, 2])"),
    (Loop("i", range(1000)), "Loop(variable='i', values=[0, 1, 2, 3, ...])"),
    (Scope(color="red"), "Scope(color='red')"),
    (Spy("a"), "Spy(on='a')"),
    (Variable("r", 2), "Variable(label='r', value=2)"),
    (DeclaredFunction("f", "x", "x^2"), None),
    (GanttChart(0, 5), "GanttChart(start=0, end=5)"),
    # not TikzObjects
    (Color("red!20"), "Color(color_spec='red!20')"),
    (RawTikz(r"\draw (0,0);"), r"RawTikz(tikz_code='\\draw (0,0);')"),
    (RawTikz(LONG), None),
    (Tikzlayer(1), "Tikzlayer(label=1)"),
    (TikzWrapper("x", content=LONG), None),
]


def _subclasses(cls: type) -> set[type]:
    found = {cls}
    for sub in cls.__subclasses__():
        found |= _subclasses(sub)
    return found


@pytest.mark.parametrize("obj, expected", OBJECTS, ids=lambda x: type(x).__name__)
def test_repr_is_one_short_line(obj, expected):
    text = repr(obj)
    assert text.startswith(f"{type(obj).__name__}(")
    assert "\n" not in text
    assert "None" not in text
    assert len(text) < 200
    if expected is not None:
        assert text == expected


def test_every_object_class_is_tested():
    classes = {
        cls
        for cls in _subclasses(TikzObject)
        if cls.__module__.startswith(core.__name__) and cls is not TikzObject
    }
    assert classes <= {type(obj) for obj, _ in OBJECTS}


def test_repr_of_objects_with_arrays():
    np = pytest.importorskip("numpy")
    plot = Plot2D(np.zeros((50, 50)), np.arange(3))
    assert "\n" not in repr(plot)
    assert "y=array([0, 1, 2])" in repr(plot)
    assert len(repr(plot)) < 200


def test_repr_of_objects_in_a_figure():
    fig = TikzFigure()
    a = fig.node(0, 0, content="A")
    loop = fig.loop("i", range(3))
    with loop as i:
        loop.node(i, 0)
    with fig.scope(color="red") as scope:
        scope.node(0, 0)
    assert repr(a) == "Node(x=0, y=0, label='node0', content='A')"
    assert repr(loop) == "Loop(variable='i', values=[0, 1, 2])"
    assert repr(scope) == "Scope(color='red')"
    assert "at 0x" not in "".join(map(repr, [*fig.layers.layers[0].items, *loop.items]))


def test_figure_repr_is_a_summary():
    assert repr(TikzFigure()) == "<TikzFigure: empty>"
    fig = TikzFigure(label="fig:a")
    fig.add_variable("r", 2)
    a, b = fig.node(0, 0), fig.node(1, 1, layer=1)
    fig.draw([a, b])
    fig.axis2d()
    assert repr(fig) == (
        "<TikzFigure 'fig:a': 1 Variable, 2 Node, 1 TikzPath, 1 Axis2D>"
    )
    assert "\\begin{tikzpicture}" in str(fig)

    grid = TikzFigure(figsize=(12, 5))
    grid.subfigure_axis(width=0.4)
    assert repr(grid) == "<TikzFigure: 1 Axis2D>"


def test_no_rich_display():
    """Jupyter shows a figure with ``show()`` only, as before."""
    for obj in (TikzFigure(), A):
        assert not [
            name for name, _ in inspect.getmembers(obj) if name.startswith("_repr_")
        ]
